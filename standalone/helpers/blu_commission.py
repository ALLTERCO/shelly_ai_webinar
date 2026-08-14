#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import concurrent.futures
import datetime as dt
import glob
import hashlib
import html
import ipaddress
import json
import os
import re
import stat
import sys
import termios
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from blu_http import AssistantHttpRpc
from blu_rpc import RpcFailure, SerialRpc


SCAN_PARAMS = {
    "active": False,
    "duration_ms": 2000,
    "window_ms": 95,
    "interval_ms": 100,
    "rssi_thr": -70,
}
RPC_TIMEOUT_S = 8.0
STATUS_INITIAL_DELAY_S = 10.0
STATUS_RETRY_DELAY_S = 3.0
MAX_WORKERS = 4
PERMANENT_ERRORS = (
    "invalid", "method not found", "not supported", "unsupported",
    "authentication", "unauthorized", "forbidden",
)
MODEL_CODE = re.compile(r"[A-Za-z0-9_-]+")
PRODUCT_IMAGE_URL = "https://control.shelly.cloud/images/device_images/{model}.png"


def elapsed(started: float) -> str:
    return f"[+{time.monotonic() - started:.1f}s]"


def stage(started: float, number: int, message: str) -> None:
    print(f"{elapsed(started)} Stage {number}/8  {message}", flush=True)


def discover_port(explicit: str | None) -> str:
    if explicit:
        if not os.path.exists(explicit) or not stat.S_ISCHR(os.stat(explicit).st_mode):
            raise RuntimeError(f"not a character device: {explicit}")
        return explicit
    patterns = (
        ["/dev/ttyACM*", "/dev/serial/by-id/*", "/dev/ttyUSB*"]
        if sys.platform.startswith("linux")
        else ["/dev/cu.usbmodem*", "/dev/cu.usbserial*"]
    )
    ports: list[str] = []
    physical: set[str] = set()
    for pattern in patterns:
        for candidate in sorted(glob.glob(pattern)):
            if not os.path.exists(candidate) or not stat.S_ISCHR(os.stat(candidate).st_mode):
                continue
            resolved = os.path.realpath(candidate)
            if resolved not in physical:
                physical.add(resolved)
                ports.append(candidate)
    if len(ports) != 1:
        raise RuntimeError(f"expected one physical USB serial device; found {len(ports)}")
    return ports[0]


def read_password() -> str:
    if not sys.stdin.isatty():
        raise RuntimeError("protected Wi-Fi password requires an interactive TTY")
    fd = sys.stdin.fileno()
    previous = termios.tcgetattr(fd)
    hidden = termios.tcgetattr(fd)
    hidden[3] &= ~(termios.ECHO | termios.ECHONL)
    try:
        termios.tcsetattr(fd, termios.TCSADRAIN, hidden)
        print("Secret input ready — echo disabled", flush=True)
        value = sys.stdin.readline().rstrip("\r\n")
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, previous)
        print(flush=True)
    if not value:
        raise RuntimeError("empty protected Wi-Fi password")
    return value


def scan_rows(result: Any) -> list[Any] | None:
    if isinstance(result, list):
        return result
    if isinstance(result, dict):
        rows: list[Any] = []
        recognized = False
        for key in ("results", "devices"):
            if isinstance(result.get(key), list):
                recognized = True
                rows.extend(result[key])
        return rows if recognized else None
    return None


def parse_address(value: Any) -> tuple[str, str] | None:
    if not isinstance(value, str):
        return None
    address, comma, suffix = value.strip().partition(",")
    if comma and not (suffix.isdecimal() or suffix.lower() in {"p", "rs", "rn", "rr"}):
        return None
    compact = address.replace(":", "").replace("-", "")
    if not re.fullmatch(r"[0-9a-fA-F]{12}", compact):
        return None
    normalized = ":".join(compact[i:i + 2] for i in range(0, 12, 2)).upper()
    return normalized, value.strip()


def is_shelly_advertisement(raw: bytes) -> tuple[bool, bool]:
    offset = 0
    while offset < len(raw):
        size = raw[offset]
        if size == 0:
            return False, offset + 1 == len(raw)
        end = offset + size + 1
        if end > len(raw) or size < 1:
            return False, False
        ad_type = raw[offset + 1]
        data = raw[offset + 2:end]
        if ad_type == 0xFF and data.startswith(b"\xA9\x0B"):
            return True, True
        offset = end
    return False, offset == len(raw)


def observation(row: Any, rejected: dict[str, int]) -> dict[str, Any] | None:
    if not isinstance(row, dict):
        rejected["non_object"] += 1
        return None
    rssi = row.get("rssi")
    if (
        isinstance(rssi, bool)
        or not isinstance(rssi, (int, float))
        or rssi < SCAN_PARAMS["rssi_thr"]
    ):
        rejected["invalid_rssi"] += 1
        return None
    parsed = parse_address(row.get("addr", row.get("address")))
    if parsed is None:
        rejected["invalid_address"] += 1
        return None
    adv = row.get("adv_data")
    if not isinstance(adv, str) or len(adv) % 2 or not re.fullmatch(r"[0-9a-fA-F]*", adv):
        rejected["invalid_hex"] += 1
        return None
    try:
        shelly, complete = is_shelly_advertisement(bytes.fromhex(adv))
    except ValueError:
        rejected["invalid_hex"] += 1
        return None
    if not complete:
        rejected["malformed_ad"] += 1
        return None
    if not shelly:
        rejected["non_shelly_manufacturer"] += 1
        return None
    mac, gattc_address = parsed
    return {
        "ble_address": mac,
        "gattc_address": gattc_address,
        "strongest_rssi": int(rssi),
        "scan_ids": [],
        "identity": {},
        "attempts": [],
        "wifi_write": {"status": "not_started", "attempts": 0, "error": None},
        "wifi_status": {"status": "not_started", "attempts": 0, "error": None},
        "provisioned": False,
        "ipv4": None,
    }


def record_call(
    rpc: Any,
    device: dict[str, Any],
    stage_name: str,
    method: str,
    target_method: str,
    params: dict[str, Any],
    attempt: int,
) -> Any:
    try:
        rpc_id, result, duration = rpc.call(method, params, timeout_s=RPC_TIMEOUT_S)
        device["attempts"].append({
            "stage": stage_name, "method": target_method, "attempt": attempt,
            "transport": rpc.transport_name,
            "rpc_id": rpc_id, "duration_s": round(duration, 3), "outcome": "result",
            "error_layer": None, "error_code": None, "error": None,
        })
        return result
    except RpcFailure as exc:
        device["attempts"].append({
            "stage": stage_name, "method": target_method, "attempt": attempt,
            "transport": rpc.transport_name,
            "rpc_id": exc.rpc_id, "duration_s": round(exc.duration_s, 3),
            "outcome": "error", "error_layer": exc.layer,
            "error_code": exc.code, "error": exc.message,
        })
        raise


def target_params(device: dict[str, Any], method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"addr": device["gattc_address"], "method": method, "params": params or {}}


def read_identity(rpc: Any, device: dict[str, Any]) -> None:
    try:
        result = record_call(
            rpc, device, "identity", "GATTC.Call", "Shelly.GetDeviceInfo",
            target_params(device, "Shelly.GetDeviceInfo"), 1,
        )
        if isinstance(result, dict):
            device["identity"] = {
                key: result[key] for key in ("name", "id", "model", "app", "gen", "fw_id", "ver")
                if key in result and result[key] not in (None, "")
            }
            device["identity_outcome"] = {"status": "success", "error": None}
            return
        raise ValueError("identity result is not an object")
    except Exception as exc:
        device["identity_outcome"] = {"status": "failed", "error": str(exc)}


def valid_status(result: Any, ssid: str) -> str | None:
    if not isinstance(result, dict) or result.get("ssid") != ssid or result.get("status") != "got ip":
        return None
    try:
        address = ipaddress.IPv4Address(result.get("sta_ip"))
    except Exception:
        return None
    return str(address) if not address.is_unspecified else None


def check_status(rpc: Any, device: dict[str, Any], ssid: str) -> tuple[str | None, bool, str | None]:
    responded = False
    last_error: str | None = None
    first_attempt = 1 + sum(1 for item in device["attempts"] if item["stage"] == "status")
    for offset in range(2):
        attempt = first_attempt + offset
        try:
            result = record_call(
                rpc, device, "status", "GATTC.Call", "Wifi.GetStatus",
                target_params(device, "Wifi.GetStatus"), attempt,
            )
            responded = True
            address = valid_status(result, ssid)
            if address:
                return address, True, None
            last_error = "status fields did not match SSID/got ip/IPv4"
        except RpcFailure as exc:
            last_error = f"{exc.layer}: {exc}"
        if offset == 0:
            time.sleep(STATUS_RETRY_DELAY_S)
    return None, responded, last_error


def provision_device(rpc: Any, device: dict[str, Any], ssid: str, password: str | None) -> None:
    acknowledged = False
    final_error: str | None = None
    for write_attempt in range(1, 4):
        sent_at = time.monotonic()
        try:
            result = record_call(
                rpc, device, "wifi_write", "GATTC.Call", "Wifi.SetConfig",
                target_params(device, "Wifi.SetConfig", {
                    "config": {"sta": {"ssid": ssid, "pass": password, "enable": True}}
                }), write_attempt,
            )
            if not isinstance(result, dict):
                raise ValueError("Wi-Fi write result is not an object")
            acknowledged = True
            final_error = None
        except RpcFailure as exc:
            final_error = f"{exc.layer}: {exc}"
            lowered = exc.message.lower()
            if any(token in lowered for token in PERMANENT_ERRORS):
                device["wifi_write"] = {
                    "status": "rejected", "attempts": write_attempt, "error": final_error,
                }
                return
            if exc.layer == "rpc_error" and exc.code not in (408, 504) and write_attempt < 3:
                time.sleep(0.25)
                continue
        except Exception as exc:
            final_error = str(exc)

        device["wifi_write"] = {
            "status": "acknowledged" if acknowledged else "unconfirmed",
            "attempts": write_attempt, "error": final_error,
        }
        time.sleep(max(0.0, sent_at + STATUS_INITIAL_DELAY_S - time.monotonic()))
        address, status_responded, status_error = check_status(rpc, device, ssid)
        device["wifi_status"] = {
            "status": "got_ip" if address else "failed",
            "attempts": sum(1 for a in device["attempts"] if a["stage"] == "status"),
            "error": status_error,
        }
        if address:
            device["provisioned"] = True
            device["ipv4"] = address
            return
        if not status_responded or write_attempt == 3:
            return
        # The target answered and explicitly was not connected; retry the write.


def write_device_only(rpc: Any, device: dict[str, Any], ssid: str, password: str | None) -> None:
    """Write over serial before switching transport; never blindly replay a timeout."""
    for attempt in range(1, 4):
        device["_last_write_at"] = time.monotonic()
        try:
            result = record_call(
                rpc, device, "wifi_write", "GATTC.Call", "Wifi.SetConfig",
                target_params(device, "Wifi.SetConfig", {
                    "config": {"sta": {"ssid": ssid, "pass": password, "enable": True}}
                }), attempt,
            )
            if not isinstance(result, dict):
                raise ValueError("Wi-Fi write result is not an object")
            device["wifi_write"] = {
                "status": "acknowledged", "attempts": attempt, "error": None,
            }
            return
        except RpcFailure as exc:
            error = f"{exc.layer}: {exc}"
            lowered = exc.message.lower()
            if any(token in lowered for token in PERMANENT_ERRORS):
                device["wifi_write"] = {
                    "status": "rejected", "attempts": attempt, "error": error,
                }
                return
            device["wifi_write"] = {
                "status": "unconfirmed", "attempts": attempt, "error": error,
            }
            if exc.layer == "rpc_error" and exc.code not in (408, 504) and attempt < 3:
                time.sleep(0.25)
                continue
            return
        except Exception as exc:
            device["wifi_write"] = {
                "status": "unconfirmed", "attempts": attempt, "error": str(exc),
            }
            return


def verify_device(rpc: Any, device: dict[str, Any], ssid: str) -> None:
    if device["wifi_write"]["status"] == "rejected":
        return
    ready_at = float(device.pop("_last_write_at", time.monotonic())) + STATUS_INITIAL_DELAY_S
    time.sleep(max(0.0, ready_at - time.monotonic()))
    address, _, error = check_status(rpc, device, ssid)
    device["wifi_status"] = {
        "status": "got_ip" if address else "failed",
        "attempts": sum(1 for item in device["attempts"] if item["stage"] == "status"),
        "error": error,
    }
    if address:
        device["provisioned"] = True
        device["ipv4"] = address


def verify_http_identity(rpc: AssistantHttpRpc, assistant: dict[str, Any]) -> dict[str, Any]:
    try:
        identity, duration = rpc.get_identity(timeout_s=5.0)
        if not assistant.get("id") or identity.get("id") != assistant["id"]:
            raise RpcFailure("identity", "Assistant HTTP identity mismatch", 0, duration)
        return {
            "verified": True, "duration_s": round(duration, 3),
            "id": identity.get("id"), "model": identity.get("model"), "error": None,
        }
    except RpcFailure as exc:
        return {
            "verified": False, "duration_s": round(exc.duration_s, 3),
            "id": None, "model": None,
            "error": {"layer": exc.layer, "code": exc.code, "message": exc.message},
        }


def verify_http_target_identity(rpc: AssistantHttpRpc, device: dict[str, Any]) -> None:
    try:
        result = record_call(
            rpc, device, "http_identity", "GATTC.Call", "Shelly.GetDeviceInfo",
            target_params(device, "Shelly.GetDeviceInfo"), 1,
        )
        if not isinstance(result, dict) or not isinstance(result.get("id"), str) or not result["id"]:
            raise ValueError("target HTTP identity is invalid")
        expected = device.get("identity", {}).get("id")
        actual = result["id"]
        if expected and actual != expected:
            raise ValueError("target identity mismatch")
        device["http_identity_outcome"] = {"status": "success", "error": None}
    except Exception as exc:
        device["http_identity_outcome"] = {"status": "failed", "error": str(exc)}


def identity_value(device: dict[str, Any], key: str) -> str:
    value = device.get("identity", {}).get(key)
    return str(value) if value not in (None, "") else "-"


def safe_error(device: dict[str, Any]) -> str:
    if device.get("provisioned"):
        return str(device.get("ipv4"))
    status = device.get("wifi_status", {})
    write = device.get("wifi_write", {})
    return str(status.get("error") or write.get("error") or "not provisioned")


def fetch_product_image(model: str) -> tuple[str, str | None, str]:
    if not MODEL_CODE.fullmatch(model):
        return model, None, "not-available"
    try:
        request = urllib.request.Request(
            PRODUCT_IMAGE_URL.format(model=model), headers={"User-Agent": "Shelly-site-report/1"}
        )
        with urllib.request.urlopen(request, timeout=4.0) as response:
            data = response.read(2_000_001)
        if len(data) > 2_000_000 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
            return model, None, "invalid"
        encoded = base64.b64encode(data).decode("ascii")
        return model, f"data:image/png;base64,{encoded}", "embedded"
    except (OSError, urllib.error.URLError, ValueError):
        return model, None, "unavailable"


def atomic_write(path: Path, content: str) -> None:
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def render_html(payload: dict[str, Any], image_uris: dict[str, str] | None = None) -> str:
    esc = lambda value: html.escape(str(value))
    rows = []
    attempts = []
    tiles = []
    image_uris = image_uris or {}
    for device in payload["devices"]:
        rows.append("<tr>" + "".join(f"<td>{esc(value)}</td>" for value in (
            device["ble_address"], device["strongest_rssi"], identity_value(device, "name"),
            identity_value(device, "app"), identity_value(device, "model"),
            identity_value(device, "gen"), identity_value(device, "id"),
            device["wifi_write"]["status"], safe_error(device),
        )) + "</tr>")
        for item in device["attempts"]:
            attempts.append("<tr>" + "".join(f"<td>{esc(value)}</td>" for value in (
                device["ble_address"], item["transport"], item["stage"], item["method"], item["attempt"],
                item["rpc_id"], item["duration_s"], item["outcome"],
                item["error_layer"] or "-", item["error_code"] or "-", item["error"] or "-",
            )) + "</tr>")
        model = str(device.get("identity", {}).get("model") or "")
        image_uri = image_uris.get(model)
        if image_uri:
            name = identity_value(device, "name")
            product = identity_value(device, "app")
            state_text = "Provisioned" if device.get("provisioned") else "Needs attention"
            tiles.append(
                '<li class="device-tile"><div class="device-image">'
                f'<img src="{image_uri}" alt="{esc(product if product != "-" else model)}"></div>'
                f'<h3>{esc(name if name != "-" else device["ble_address"])}</h3>'
                f'<p>{esc(product if product != "-" else model)}</p>'
                f'<span class="device-state">{esc(state_text)}</span></li>'
            )
    state = str(payload["terminal_state"])
    status_class = "ok" if state == "success" else "warn" if state in {"partial", "no-devices"} else "problem"
    provisioned = sum(bool(device["provisioned"]) for device in payload["devices"])
    device_count = len(payload["devices"])
    usable_scans = sum(bool(item["usable"]) for item in payload["scans"]["outcomes"])
    identified = sum(device["identity_outcome"]["status"] == "success" for device in payload["devices"])
    acknowledged = sum(device["wifi_write"]["status"] == "acknowledged" for device in payload["devices"])
    identify_class = "done" if identified == device_count else "warn" if device_count else "pending"
    wifi_class = "done" if acknowledged == device_count else "warn" if acknowledged else "problem" if device_count else "pending"
    ipv4_class = "done" if provisioned == device_count else "warn" if provisioned else "problem" if device_count else "pending"
    device_rows = "".join(rows) or '<tr><td colspan="9" class="empty">No Shelly devices found</td></tr>'
    attempt_rows = "".join(attempts) or '<tr><td colspan="11" class="empty">No RPC attempts</td></tr>'
    gallery = (
        '<section class="report-section"><h2>Devices</h2><ul class="device-gallery">'
        + "".join(tiles) + "</ul></section>"
    ) if tiles else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BLU commissioning | Shelly</title><link rel="stylesheet" href="../../assets/pack.css"><script src="../../assets/report.js" defer></script></head>
<body class="standalone">
<header class="report-header">
 <div class="report-bar"><span class="brand-lockup"><img src="../../assets/shelly-logo.svg" alt="Shelly"><span class="document-kind">BLU commissioning</span></span><span class="report-kind">USB / BLE</span></div>
 <div class="report-intro">
  <div><span class="report-status {status_class}">{esc(state)}</span><h1>BLU commissioning</h1><p class="report-summary">{device_count} Shelly devices · {provisioned} provisioned · {device_count - provisioned} need attention</p></div>
  <dl class="report-metrics">
   <div><dt>Devices</dt><dd>{device_count}</dd></div>
   <div><dt>Provisioned</dt><dd>{provisioned}</dd></div>
   <div><dt>Issues</dt><dd>{device_count - provisioned}</dd></div>
  </dl>
 </div>
 <ol class="report-progress" aria-label="Commissioning progress">
  <li class="{'done' if usable_scans >= 2 else 'problem'}"><span>Scan</span><small>{usable_scans}/3 usable</small></li>
  <li class="{identify_class}"><span>Identify</span><small>{identified}/{device_count} read</small></li>
  <li class="{wifi_class}"><span>Wi-Fi</span><small>{acknowledged}/{device_count} acknowledged</small></li>
  <li class="{ipv4_class}"><span>IPv4</span><small>{provisioned}/{device_count} verified</small></li>
 </ol>
</header>
<main class="report-main">
 {gallery}
 <section class="report-section"><h2>{'Details' if tiles else 'Devices'}</h2><div class="table-scroll" role="region" tabindex="0" aria-label="BLU commissioning devices"><table data-filterable><thead><tr><th>BLE address</th><th>RSSI</th><th>Name</th><th>App</th><th>Model</th><th>Gen</th><th>Device ID</th><th>Wi-Fi write</th><th>IPv4/error</th></tr></thead><tbody>{device_rows}</tbody></table></div></section>
 <details class="report-details"><summary>Technical details</summary>
  <p>Transport: {esc(payload['status_transport'])} · Serial: {esc(payload['serial_port'])} · Total: {esc(payload['total_duration_seconds'])}s</p>
  <p>Returned target IPv4 addresses were recorded only and were not contacted.</p>
  <div class="table-scroll" role="region" tabindex="0" aria-label="BLU RPC attempts"><table class="compact-table"><thead><tr><th>BLE address</th><th>Transport</th><th>Stage</th><th>Method</th><th>Attempt</th><th>RPC ID</th><th>Seconds</th><th>Outcome</th><th>Error source</th><th>Code</th><th>Message</th></tr></thead><tbody>{attempt_rows}</tbody></table></div>
 </details>
</main></body></html>"""


def print_device_table(devices: list[dict[str, Any]]) -> None:
    print("BLE address  Signal  Name  Product/app  Model  Gen  Device ID  Wi-Fi result  IPv4/error")
    for device in devices:
        print("  ".join((
            device["ble_address"], str(device["strongest_rssi"]), identity_value(device, "name"),
            identity_value(device, "app"), identity_value(device, "model"),
            identity_value(device, "gen"), identity_value(device, "id"),
            device["wifi_write"]["status"], safe_error(device),
        )))


def main() -> int:
    parser = argparse.ArgumentParser(description="Shelly BLU commissioning helper")
    parser.add_argument("--port")
    parser.add_argument("--out", type=Path, default=Path("standalone/out"))
    parser.add_argument("--ssid")
    parser.add_argument("--security", choices=("protected", "open"), default="protected")
    parser.add_argument(
        "--status-transport", choices=("serial", "assistant-http"), default="serial"
    )
    parser.add_argument("--read-only", action="store_true")
    args = parser.parse_args()
    if not args.read_only and not args.ssid:
        parser.error("--ssid is required for commissioning")

    started = time.monotonic()
    stage_started = started
    durations: dict[str, float] = {}
    rejected = {key: 0 for key in (
        "non_object", "invalid_rssi", "invalid_address", "invalid_hex",
        "malformed_ad", "non_shelly_manufacturer",
    )}
    stage(started, 1, "Using stable commissioning helper")
    port = discover_port(args.port)
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    password = None if args.read_only or args.security == "open" else read_password()
    stage(started, 2, "Output and secret ready")
    durations["preflight"] = time.monotonic() - stage_started

    devices_by_mac: dict[str, dict[str, Any]] = {}
    devices: list[dict[str, Any]] = []
    scan_outcomes: list[dict[str, Any]] = []
    image_pool: concurrent.futures.ThreadPoolExecutor | None = None
    image_futures: list[concurrent.futures.Future[tuple[str, str | None, str]]] = []
    assistant: dict[str, Any] = {}
    assistant_ipv4: str | None = None
    assistant_http_info: dict[str, Any] = {"requested": args.status_transport == "assistant-http"}
    rpc = SerialRpc(port)
    try:
        stage(started, 3, f"Serial port open: {port}")
        if args.status_transport == "assistant-http" and not args.read_only:
            try:
                rpc_id, current, duration = rpc.call("Wifi.GetStatus", timeout_s=5.0)
                assistant_http_info["initial_wifi_status"] = {
                    "rpc_id": rpc_id, "duration_s": round(duration, 3),
                    "outcome": "result", "error": None,
                }
            except RpcFailure as exc:
                current = None
                assistant_http_info["initial_wifi_status"] = {
                    "rpc_id": exc.rpc_id, "duration_s": round(exc.duration_s, 3),
                    "outcome": "error", "error": {
                        "layer": exc.layer, "code": exc.code, "message": exc.message,
                    },
                }
            if not valid_status(current, args.ssid):
                config_started = time.monotonic()
                try:
                    rpc_id, result, duration = rpc.call("Wifi.SetConfig", {
                        "config": {"sta": {
                            "ssid": args.ssid, "pass": password, "enable": True,
                        }}
                    }, timeout_s=RPC_TIMEOUT_S)
                    if not isinstance(result, dict):
                        raise ValueError("Assistant Wi-Fi write result is not an object")
                    assistant_http_info["wifi_config"] = {
                        "rpc_id": rpc_id, "duration_s": round(duration, 3),
                        "outcome": "acknowledged", "error": None,
                    }
                    stage(started, 3, "Assistant Wi-Fi configuration acknowledged")
                except RpcFailure as exc:
                    assistant_http_info["wifi_config"] = {
                        "rpc_id": exc.rpc_id, "duration_s": round(exc.duration_s, 3),
                        "outcome": "unconfirmed", "error": {
                            "layer": exc.layer, "code": exc.code, "message": exc.message,
                        },
                    }
                except Exception as exc:
                    assistant_http_info["wifi_config"] = {
                        "rpc_id": None,
                        "duration_s": round(time.monotonic() - config_started, 3),
                        "outcome": "unconfirmed", "error": {
                            "layer": "validation", "code": None, "message": str(exc),
                        },
                    }
            else:
                assistant_http_info["wifi_config"] = {
                    "rpc_id": None, "duration_s": 0.0,
                    "outcome": "already_connected", "error": None,
                }
        stage_started = time.monotonic()
        for scan_number in range(1, 4):
            stage(started, 4, f"Scan {scan_number}/3 sent")
            try:
                rpc_id, result, duration = rpc.call("GATTC.Scan", SCAN_PARAMS, timeout_s=8.0)
                rows = scan_rows(result)
                usable = rows is not None
                scan_outcomes.append({
                    "scan": scan_number, "rpc_id": rpc_id, "usable": usable,
                    "duration_s": round(duration, 3), "rows": len(rows or []),
                })
                if rows is not None:
                    strongest_in_scan: dict[str, dict[str, Any]] = {}
                    for row in rows:
                        item = observation(row, rejected)
                        if item and (
                            item["ble_address"] not in strongest_in_scan
                            or item["strongest_rssi"] > strongest_in_scan[item["ble_address"]]["strongest_rssi"]
                        ):
                            strongest_in_scan[item["ble_address"]] = item
                    for mac, item in strongest_in_scan.items():
                        existing = devices_by_mac.get(mac)
                        if existing is None or item["strongest_rssi"] > existing["strongest_rssi"]:
                            saved_ids = existing["scan_ids"] if existing else []
                            item["scan_ids"] = saved_ids
                            devices_by_mac[mac] = item
                        devices_by_mac[mac]["scan_ids"].append(rpc_id)
                stage(started, 4, f"Scan {scan_number}/3 received: {len(rows or [])} rows")
            except RpcFailure as exc:
                scan_outcomes.append({
                    "scan": scan_number, "rpc_id": exc.rpc_id, "usable": False,
                    "duration_s": round(exc.duration_s, 3), "error_layer": exc.layer,
                    "error_code": exc.code, "error": exc.message,
                })
                stage(started, 4, f"Scan {scan_number}/3 failed: {exc.layer}: {exc}")
        durations["scan"] = time.monotonic() - stage_started
        if sum(bool(item["usable"]) for item in scan_outcomes) < 2:
            raise RuntimeError("fewer than two usable scans")

        devices = sorted(
            devices_by_mac.values(), key=lambda item: (-item["strongest_rssi"], item["ble_address"])
        )
        try:
            _, result, _ = rpc.call("Shelly.GetDeviceInfo", timeout_s=5.0)
            if isinstance(result, dict):
                assistant = {key: result[key] for key in ("id", "model", "gen", "fw_id") if key in result}
        except RpcFailure as exc:
            assistant = {"error": f"{exc.layer}: {exc}"}

        stage(started, 5, f"{len(devices)} unique Shelly devices; reading identities")
        stage_started = time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            list(pool.map(lambda device: read_identity(rpc, device), devices))
        durations["identity"] = time.monotonic() - stage_started
        print(f"Unique Shelly devices found: {len(devices)}", flush=True)
        print(f"Device information read: {sum(d['identity_outcome']['status'] == 'success' for d in devices)}/{len(devices)}", flush=True)
        print_device_table(devices)

        if not args.read_only:
            distinct_models = sorted({
                str(device.get("identity", {}).get("model"))
                for device in devices if device.get("identity", {}).get("model")
            })
            if distinct_models:
                image_pool = concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS)
                image_futures = [image_pool.submit(fetch_product_image, model) for model in distinct_models]

        if args.read_only and args.status_transport == "serial":
            for device in devices:
                if device["identity_outcome"]["status"] == "success":
                    continue
                attempt = device["attempts"][-1]
                code = f" code={attempt['error_code']}" if attempt["error_code"] is not None else ""
                print(
                    f"{device['ble_address']} identity failed: {attempt['error_layer']}{code} "
                    f"after {attempt['duration_s']}s: {attempt['error']}",
                    flush=True,
                )
            print("Read-only serial checks complete.", flush=True)

        if not args.read_only:
            stage(started, 6, f"Wi-Fi queue started: {len(devices)} devices")
            stage_started = time.monotonic()
            worker = provision_device if args.status_transport == "serial" else write_device_only
            with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
                list(pool.map(lambda device: worker(rpc, device, args.ssid, password), devices))
            password = None
            durations["wifi_serial"] = time.monotonic() - stage_started
            stage(started, 6, "Wi-Fi queue complete")

        if args.status_transport == "assistant-http":
            status_started = time.monotonic()
            try:
                rpc_id, result, duration = rpc.call("Wifi.GetStatus", timeout_s=5.0)
                assistant_http_info["serial_wifi_status"] = {
                    "rpc_id": rpc_id, "duration_s": round(duration, 3), "outcome": "result",
                    "error": None,
                }
                assistant_ipv4 = valid_status(result, args.ssid)
                if not assistant_ipv4:
                    raise ValueError("Assistant is not connected to the target SSID with IPv4")
                assistant["ipv4"] = assistant_ipv4
            except RpcFailure as exc:
                assistant_http_info["serial_wifi_status"] = {
                    "rpc_id": exc.rpc_id, "duration_s": round(exc.duration_s, 3),
                    "outcome": "error", "error": {
                        "layer": exc.layer, "code": exc.code, "message": exc.message,
                    },
                }
            except Exception as exc:
                assistant_http_info["serial_wifi_status"] = {
                    "rpc_id": None, "duration_s": round(time.monotonic() - status_started, 3),
                    "outcome": "error", "error": {
                        "layer": "validation", "code": None, "message": str(exc),
                    },
                }
    finally:
        password = None
        rpc.close()
        stage(started, 7, "Serial closed")

    if args.status_transport == "assistant-http":
        stage_started = time.monotonic()
        if assistant_ipv4:
            http_rpc = AssistantHttpRpc(assistant_ipv4)
            assistant_http_info["identity"] = verify_http_identity(http_rpc, assistant)
            if assistant_http_info["identity"]["verified"]:
                if args.read_only:
                    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
                        list(pool.map(lambda device: verify_http_target_identity(http_rpc, device), devices))
                else:
                    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
                        list(pool.map(lambda device: verify_device(http_rpc, device, args.ssid), devices))
            elif not args.read_only:
                error = assistant_http_info["identity"]["error"]
                for device in devices:
                    if device["wifi_write"]["status"] != "rejected":
                        device["wifi_status"] = {
                            "status": "failed", "attempts": 0,
                            "error": f"Assistant HTTP identity failed: {error['layer']}: {error['message']}",
                        }
        else:
            assistant_http_info["identity"] = {
                "verified": False, "duration_s": 0.0, "id": None, "model": None,
                "error": {"layer": "prerequisite", "code": None, "message": "Assistant IPv4 unavailable"},
            }
            if not args.read_only:
                for device in devices:
                    if device["wifi_write"]["status"] != "rejected":
                        device["wifi_status"] = {
                            "status": "failed", "attempts": 0,
                            "error": "Assistant IPv4 unavailable",
                        }
        durations["assistant_http"] = time.monotonic() - stage_started
        stage(started, 7, "Assistant HTTP identity and nested BLE calls complete")

    if args.read_only:
        if args.status_transport == "serial":
            print("Read-only test complete; no Wi-Fi writes or LAN requests were made.", flush=True)
            stage(started, 8, "Read-only test complete")
            return 0
        verified = bool(assistant_http_info.get("identity", {}).get("verified"))
        if not verified:
            error = assistant_http_info.get("identity", {}).get("error", {})
            print(
                "Assistant HTTP failure: "
                f"{error.get('layer', 'unknown')}: {error.get('message', 'unknown error')}",
                flush=True,
            )
        nested_ok = sum(
            device.get("http_identity_outcome", {}).get("status") == "success"
            for device in devices
        )
        print(
            f"Assistant HTTP verified: {'yes' if verified else 'no'}; "
            f"nested target identities: {nested_ok}/{len(devices)}",
            flush=True,
        )
        print("Read-only Assistant HTTP test complete; no Wi-Fi writes were made.", flush=True)
        stage(started, 8, "Read-only test complete")
        return 0 if verified else 2

    for device in devices:
        for key in [key for key in device if key.startswith("_")]:
            device.pop(key, None)
    stage(started, 8, "Writing final artifacts")

    image_uris: dict[str, str] = {}
    image_states: dict[str, str] = {}
    for future in image_futures:
        model, uri, image_state = future.result()
        image_states[model] = image_state
        if uri:
            image_uris[model] = uri
    if image_pool:
        image_pool.shutdown()
    for device in devices:
        model = str(device.get("identity", {}).get("model") or "")
        device["image"] = {
            "model": model or None,
            "state": image_states.get(model, "not-available"),
        }

    provisioned = sum(bool(device["provisioned"]) for device in devices)
    state = (
        "no-devices" if not devices else "success" if provisioned == len(devices)
        else "partial" if provisioned else "failed"
    )
    source = Path(__file__).read_bytes()
    payload = {
        "schema_version": 1,
        "terminal_state": state,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "serial_port": port,
        "assistant": assistant,
        "status_transport": args.status_transport,
        "assistant_http": assistant_http_info,
        "scans": {"settings": SCAN_PARAMS, "outcomes": scan_outcomes, "safe_rejections": rejected},
        "wifi": {"ssid": args.ssid, "security": args.security, "password_stored": False},
        "stage_durations_seconds": {key: round(value, 3) for key, value in durations.items()},
        "total_duration_seconds": round(time.monotonic() - started, 3),
        "runtime": {
            "contract": "5-blu-provision/9", "python_version": sys.version.split()[0],
            "pyserial_version": __import__("serial").VERSION,
            "helper_sha256": hashlib.sha256(source).hexdigest(),
        },
        "errors": [
            {
                "ble_address": device["ble_address"], "stage": item["stage"],
                "method": item["method"], "attempt": item["attempt"],
                "rpc_id": item["rpc_id"], "duration_s": item["duration_s"],
                "layer": item["error_layer"], "code": item["error_code"],
                "message": item["error"],
            }
            for device in devices for item in device["attempts"]
            if item["outcome"] == "error"
        ],
        "devices": devices,
    }
    atomic_write(args.out / "5-blu-results.json", json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    atomic_write(args.out / "report.html", render_html(payload, image_uris))

    print("Final BLU commissioning summary")
    print(f"State: {state}   Total: {payload['total_duration_seconds']}s   Serial: {port}")
    print(
        f"Usable scans: {sum(bool(item['usable']) for item in scan_outcomes)}/3 "
        f"at {SCAN_PARAMS['rssi_thr']} dBm"
    )
    print(f"Unique Shelly devices found: {len(devices)}   Wi-Fi devices attempted: {len(devices)}")
    print(f"Device information read: {sum(d['identity_outcome']['status'] == 'success' for d in devices)}/{len(devices)}")
    write_counts = {
        status: sum(device["wifi_write"]["status"] == status for device in devices)
        for status in ("acknowledged", "rejected", "unconfirmed", "not_started")
    }
    print(
        "Wi-Fi writes: "
        f"acknowledged {write_counts['acknowledged']}   rejected {write_counts['rejected']}   "
        f"unconfirmed {write_counts['unconfirmed']}   not started {write_counts['not_started']}"
    )
    print(f"Provisioned with IPv4: {provisioned}   Pending/failed: {len(devices) - provisioned}")
    print(f"Assistant: {assistant.get('id', '-')}   {assistant.get('model', '-')}")
    print(f"Target status transport: {args.status_transport}")
    print_device_table(devices)
    print("Report: standalone/out/report.html")
    print("The returned target IPv4 addresses were not contacted.")
    print("Commissioning finished. No other prompt was started.")
    return 0 if state in ("success", "no-devices") else 2


if __name__ == "__main__":
    raise SystemExit(main())
