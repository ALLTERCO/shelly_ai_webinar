#!/usr/bin/env python3
"""Checked-in concurrent read-only runner for standalone Prompt 2."""

from __future__ import annotations

import argparse
import concurrent.futures
from collections import Counter
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import time
from typing import Any

try:
    from .report import atomic_write, render_report, validate_renderer
    from .shelly_rpc import RpcResult, ShellyRpc
except ImportError:
    from report import atomic_write, render_report, validate_renderer
    from shelly_rpc import RpcResult, ShellyRpc


INVENTORY_CONTRACT_VERSION = 8
BLE_ADDRESS = re.compile(r"^[0-9A-F]{2}(?::[0-9A-F]{2}){5}$")
SAFE_MODEL = re.compile(r"^[A-Za-z0-9_-]+$")
OUTPUT = re.compile(r"^(switch|light|cover|cb):(\d+)$")
READ_NAMES = ("methods", "components", "config", "status")


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_time(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("source generated_at is missing")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("source generated_at has no timezone")
    return parsed.astimezone(timezone.utc)


def fresh(value: Any, maximum_seconds: int) -> None:
    age = (datetime.now(timezone.utc) - parse_time(value)).total_seconds()
    if age < -30 or age > maximum_seconds:
        raise ValueError(f"source evidence is stale ({age:.0f} seconds old)")


def load_object(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"required prerequisite missing: {path.name}") from exc
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid JSON prerequisite: {path.name}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"invalid object prerequisite: {path.name}")
    return value


def valid_ipv4(value: Any) -> str | None:
    try:
        parsed = ipaddress.ip_address(str(value))
    except ValueError:
        return None
    return str(parsed) if isinstance(parsed, ipaddress.IPv4Address) and not parsed.is_unspecified else None


def _mdns_targets(out: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    source = load_object(out / "1-discovered.json")
    if source.get("schema_version") != 1:
        raise ValueError("1-discovered.json schema is incompatible")
    fresh(source.get("generated_at"), 3600)
    if not (out / "_complete").is_file() or "1-discover" not in (out / "_complete").read_text(encoding="utf-8"):
        raise ValueError("_complete containing 1-discover is required")
    if (out / "_failed").exists():
        raise ValueError("Prompt 1 is marked failed")
    targets: dict[str, dict[str, Any]] = {}
    for key, confirmed in (("confirmed_devices", True), ("unresolved_aliases", False)):
        for row in source.get(key, []):
            if not isinstance(row, dict):
                continue
            for host in row.get("hosts", []):
                if isinstance(host, str) and host:
                    item = targets.setdefault(host.casefold(), {"target": host, "confirmed": confirmed, "source": row})
                    item["confirmed"] = bool(item["confirmed"] or confirmed)
    if not targets:
        raise ValueError("Prompt 1 contains no selected hostnames")
    return source, sorted(targets.values(), key=lambda item: item["target"].casefold())


def _blu_targets(out: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    source = load_object(out / "5-blu-results.json")
    if source.get("schema_version") != 1:
        raise ValueError("5-blu-results.json schema is incompatible")
    fresh(source.get("generated_at"), 600)
    assistant = source.get("assistant") if isinstance(source.get("assistant"), dict) else {}
    if not assistant.get("id") or not isinstance(assistant.get("gen"), int) or assistant["gen"] < 2:
        raise ValueError("BLU Assistant identity is invalid")
    targets: dict[str, dict[str, Any]] = {}
    for row in source.get("devices", []):
        if not isinstance(row, dict) or row.get("provisioned") is not True:
            continue
        ip = valid_ipv4(row.get("ipv4"))
        ble = str(row.get("ble_address", "")).upper()
        gattc = row.get("gattc_address")
        if not ip or not BLE_ADDRESS.fullmatch(ble) or not isinstance(gattc, str) or not gattc:
            raise ValueError("BLU handoff contains an invalid provisioned target")
        targets.setdefault(ip, {"target": ip, "confirmed": True, "source": row})
    if not targets:
        raise ValueError("BLU handoff has no provisioned IPv4 targets")
    return source, sorted(
        targets.values(),
        key=lambda item: ipaddress.IPv4Address(item["target"]),
    )


def source_targets(out: Path, source_name: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    return _mdns_targets(out) if source_name == "mdns" else _blu_targets(out)


def unresolved(target: str, result: RpcResult, reason: str | None = None) -> dict[str, Any]:
    row = {"host": target, "state": result.state, "reason": reason or result.reason or "identity unavailable"}
    if result.http_status is not None:
        row["http_status"] = result.http_status
    return row


def read_identity(rpc: ShellyRpc, item: dict[str, Any], source_name: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    target = item["target"]
    result = rpc.identity(target)
    if not result.fetched or not isinstance(result.result, dict):
        return None, unresolved(target, result)
    info = result.result
    device_id = info.get("id")
    generation = info.get("gen")
    remote_ip = valid_ipv4(result.remote_ip)
    if not isinstance(device_id, str) or not device_id.strip():
        return None, unresolved(target, result, "identity has no authoritative ID")
    if not isinstance(generation, int) or isinstance(generation, bool) or generation < 2:
        return None, unresolved(target, result, "identity is not Gen2+")
    if not remote_ip:
        return None, unresolved(target, result, "curl did not report a usable remote IPv4")
    if source_name == "blu-handoff" and remote_ip != target:
        return None, unresolved(target, result, "actual remote IPv4 did not match BLU handoff")
    row = {
        "id": device_id.strip().casefold(),
        "target": target,
        "confirmed": bool(item["confirmed"]),
        "ipv4": remote_ip,
        "scheme": result.scheme,
        "device_info": info,
        "source": item["source"],
    }
    return row, None


def call_state(result: RpcResult) -> dict[str, Any]:
    return {
        "state": result.state,
        "http_status": result.http_status,
        "rpc_error": result.rpc_error,
        "reason": result.reason,
    }


def read_components(rpc: ShellyRpc, target: str) -> tuple[RpcResult, Any]:
    offset = 0
    combined: list[Any] = []
    envelope: dict[str, Any] = {}
    for _page_number in range(128):
        result = rpc.call(
            target,
            "Shelly.GetComponents",
            {"offset": offset, "include": ["config", "status"]},
        )
        if not result.fetched or not isinstance(result.result, dict):
            return result, None
        page = result.result
        values = page.get("components") if isinstance(page.get("components"), list) else []
        combined.extend(values)
        envelope.update({key: value for key, value in page.items() if key != "components"})
        returned_offset = page.get("offset")
        total = page.get("total")
        if not isinstance(returned_offset, int) or not isinstance(total, int) or not values:
            break
        next_offset = returned_offset + len(values)
        if next_offset >= total or next_offset <= offset:
            break
        offset = next_offset
    else:
        return RpcResult("failed", reason="component pagination limit exceeded"), None
    def key(value: Any) -> str:
        if not isinstance(value, dict):
            return str(value)
        return str(value.get("key") or value.get("id") or value)
    envelope["components"] = sorted(combined, key=key)
    return result, envelope


def read_inventory(rpc: ShellyRpc, target: str) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    calls = {
        "methods": ("Shelly.ListMethods", {}),
        "config": ("Shelly.GetConfig", {}),
        "status": ("Shelly.GetStatus", {}),
    }
    outcomes: dict[str, RpcResult] = {}
    evidence: dict[str, Any] = {name: None for name in READ_NAMES}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(rpc.call, target, method, params): name for name, (method, params) in calls.items()}
        futures[pool.submit(read_components, rpc, target)] = "components"
        for future in concurrent.futures.as_completed(futures):
            name = futures[future]
            try:
                value = future.result()
            except Exception as exc:
                result = RpcResult(
                    "failed",
                    reason=f"local read error: {type(exc).__name__}: {exc}",
                )
                data = None
            else:
                if name == "components":
                    result, data = value
                else:
                    result, data = value, value.result
            outcomes[name] = result
            evidence[name] = data if result.fetched else None
    methods = evidence.get("methods")
    if isinstance(methods, dict) and isinstance(methods.get("methods"), list):
        methods["methods"] = sorted({str(value) for value in methods["methods"]})
    return {name: call_state(outcomes[name]) for name in READ_NAMES}, evidence


def _config_summary(config: Any, components: Any) -> dict[str, Any]:
    config = config if isinstance(config, dict) else {}
    values = components.get("components", []) if isinstance(components, dict) else []
    types = []
    for item in values:
        if isinstance(item, dict) and isinstance(item.get("key"), str):
            types.append(item["key"].split(":", 1)[0])
    counts = Counter(types)
    inputs, outputs, breakers = {}, {}, {}
    for key, value in config.items():
        if not isinstance(value, dict):
            continue
        if key.startswith("input:"):
            inputs[key] = value.get("type")
        elif key.startswith(("switch:", "light:")):
            outputs[key] = value.get("in_mode")
        elif key.startswith("cb:"):
            breakers[key] = {
                name: value.get(name) for name in (
                    "undervoltage_limit", "voltage_limit", "reaction_delay",
                    "autorecovery_enable", "autorecovery_delay",
                ) if name in value
            }
    sys_cfg = config.get("sys") if isinstance(config.get("sys"), dict) else {}
    debug = sys_cfg.get("debug") if isinstance(sys_cfg.get("debug"), dict) else {}
    websocket = debug.get("websocket") if isinstance(debug.get("websocket"), dict) else {}
    udp = debug.get("udp") if isinstance(debug.get("udp"), dict) else {}
    ble = config.get("ble") if isinstance(config.get("ble"), dict) else {}
    rpc = ble.get("rpc") if isinstance(ble.get("rpc"), dict) else {}
    wifi = config.get("wifi") if isinstance(config.get("wifi"), dict) else {}
    sta = wifi.get("sta") if isinstance(wifi.get("sta"), dict) else {}
    ap = wifi.get("ap") if isinstance(wifi.get("ap"), dict) else {}
    eth = config.get("eth") if isinstance(config.get("eth"), dict) else {}
    return {
        "component_counts": dict(sorted(counts.items())),
        "component_types": sorted(counts),
        "input_modes": inputs,
        "output_modes": outputs,
        "breaker_limits": breakers,
        "debug_websocket": websocket.get("enable"),
        "debug_udp": udp.get("addr"),
        "ble_rpc": rpc.get("enable"),
        "ethernet": eth.get("enable"),
        "wifi_station": sta.get("enable"),
        "wifi_ap": ap.get("enable"),
        "profile": sys_cfg.get("device", {}).get("profile") if isinstance(sys_cfg.get("device"), dict) else None,
    }


def _status_summary(status: Any) -> tuple[int | None, bool, Any, int | float | None, list[dict[str, Any]], float]:
    status = status if isinstance(status, dict) else {}
    sys_status = status.get("sys") if isinstance(status.get("sys"), dict) else {}
    wifi = status.get("wifi") if isinstance(status.get("wifi"), dict) else {}
    outputs, total = [], 0.0
    for key, value in status.items():
        if not OUTPUT.fullmatch(str(key)) or not isinstance(value, dict):
            continue
        power = value.get("apower") if isinstance(value.get("apower"), (int, float)) and not isinstance(value.get("apower"), bool) else None
        if power is not None:
            total += float(power)
        outputs.append({"component": key, "output": value.get("output"), "power_w": power})
    outputs.sort(key=lambda item: item["component"])
    return (
        sys_status.get("uptime") if isinstance(sys_status.get("uptime"), int) else None,
        sys_status.get("restart_required") is True,
        sys_status.get("available_updates", {}),
        wifi.get("rssi") if isinstance(wifi.get("rssi"), (int, float)) else None,
        outputs,
        round(total, 3),
    )


def aggregate_state(reads: dict[str, dict[str, Any]]) -> tuple[str, str]:
    states = [reads[name]["state"] for name in READ_NAMES]
    reasons = [reads[name]["reason"] for name in READ_NAMES if reads[name]["reason"]]
    if "bad-password" in states:
        return "bad-password", reasons[0] if reasons else "password rejected"
    fetched = states.count("fetched")
    if fetched == len(READ_NAMES):
        return "complete", ""
    if fetched:
        return "partial", reasons[0] if reasons else "some inventory reads failed"
    if "throttled" in states:
        return "throttled", reasons[0] if reasons else "requests throttled"
    if "error" in states or "unsupported" in states:
        return "error", reasons[0] if reasons else "RPC read error"
    return "failed", reasons[0] if reasons else "inventory reads failed"


def build_device(identity: dict[str, Any], reads: dict[str, dict[str, Any]], evidence: dict[str, Any], hostnames: list[str], source_name: str, out: Path) -> dict[str, Any]:
    info = identity["device_info"]
    state, reason = aggregate_state(reads)
    config_summary = _config_summary(evidence.get("config"), evidence.get("components"))
    uptime, restart, updates, rssi, outputs, total = _status_summary(evidence.get("status"))
    model = info.get("model")
    image_path = out / "_work" / "device-images" / f"{model}.png" if isinstance(model, str) and SAFE_MODEL.fullmatch(model) else None
    image_state = "cached" if image_path and image_path.is_file() else "missing" if image_path else "not-available"
    row = {
        "id": identity["id"], "name": info.get("name"), "hostnames": sorted(hostnames),
        "ipv4": identity["ipv4"], "scheme": identity["scheme"], "mac": info.get("mac"),
        "model": model, "app": info.get("app"), "gen": info.get("gen"),
        "firmware": info.get("ver") or info.get("fw_id"), "profile": info.get("profile"),
        "image": {"model": model, "state": image_state},
        "auth_state": "unlocked" if info.get("auth_en") else "open",
        "read_state": state, "reason": reason, "rssi_dbm": rssi,
        "uptime_s": uptime, "restart_required": restart, "available_updates": updates,
        "outputs": outputs, "total_power_w": total, "config_summary": config_summary,
        "reads": reads,
        "evidence": {"device_info": info, **evidence},
    }
    if source_name == "blu-handoff":
        source = identity["source"]
        row.update({
            "target_source": "blu-handoff", "ble_address": source.get("ble_address"),
            "gattc_address": source.get("gattc_address"),
        })
    return row


def validate_payload(payload: dict[str, Any]) -> None:
    devices = payload["devices"]
    unresolved_rows = payload["unresolved_hosts"]
    ids = [item["id"] for item in devices]
    if len(ids) != len(set(ids)):
        raise ValueError("inventory contains duplicate authoritative IDs")
    expected = sorted(devices, key=lambda item: (str(item.get("name") or "").casefold(), item["id"]))
    if devices != expected:
        raise ValueError("inventory devices are not deterministically sorted")
    counts = payload["counts"]
    if counts["unique_devices"] != len(devices) or counts["unreachable"] != len(unresolved_rows):
        raise ValueError("inventory counts do not match rows")
    derived = {
        "complete_reads": sum(item.get("read_state") == "complete" for item in devices),
        "partial_reads": sum(item.get("read_state") == "partial" for item in devices),
        "locked": sum(item.get("read_state") == "locked" for item in devices),
        "bad_password": sum(item.get("read_state") == "bad-password" for item in devices),
    }
    if any(counts.get(key) != value for key, value in derived.items()):
        raise ValueError("inventory state counts do not match devices")
    for item in devices:
        if item["id"] != item["id"].casefold() or not valid_ipv4(item.get("ipv4")):
            raise ValueError("inventory device identity or IPv4 is invalid")
        if set(item.get("reads", {})) != set(READ_NAMES):
            raise ValueError("inventory device read states are incomplete")
    json.dumps(payload)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only Shelly inventory")
    parser.add_argument("--source", choices=("mdns", "blu-handoff"), default="mdns")
    parser.add_argument("--out", type=Path, default=Path("standalone/out"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    started = time.monotonic()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "2-complete").unlink(missing_ok=True)
    print("Inventory 1/4  Validating selected source", flush=True)
    if not shutil.which("curl.exe" if os.name == "nt" else "curl"):
        raise SystemExit("curl is required")
    source, targets = source_targets(out, args.source)
    report_enabled = True
    try:
        validate_renderer()
    except Exception as exc:
        report_enabled = False
        report_error = f"{type(exc).__name__}: {exc}"
    rpc = ShellyRpc(os.environ.get("SHELLY_PASSWORD"), max_requests=16)
    identity_started = time.monotonic()
    identities, unresolved_rows = [], []
    print(f"Inventory 2/4  Reading identities — 0/{len(targets)} targets", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(16, len(targets))) as pool:
        futures = {pool.submit(read_identity, rpc, item, args.source): item for item in targets}
        for done, future in enumerate(concurrent.futures.as_completed(futures), 1):
            try:
                identity, failure = future.result()
            except Exception as exc:
                item = futures[future]
                identity = None
                failure = {
                    "host": item["target"], "state": "failed",
                    "reason": f"local identity error: {type(exc).__name__}: {exc}",
                }
            if identity:
                identities.append(identity)
            if failure:
                unresolved_rows.append(failure)
            print(f"Inventory 2/4  Reading identities — {done}/{len(targets)} targets", flush=True)
    identity_ms = int((time.monotonic() - identity_started) * 1000)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for identity in identities:
        grouped.setdefault(identity["id"], []).append(identity)
    selected = []
    for device_id, aliases in grouped.items():
        aliases.sort(key=lambda item: (not item["confirmed"], item["target"].casefold()))
        chosen = aliases[0]
        chosen["hostnames"] = sorted({item["target"] for item in aliases}) if args.source == "mdns" else []
        selected.append(chosen)
    inventory_started = time.monotonic()
    devices = []
    print(f"Inventory 3/4  Reading methods/components/config/status — 0/{len(selected)} devices", flush=True)
    def inspect(identity: dict[str, Any]) -> dict[str, Any]:
        info = identity["device_info"]
        if info.get("auth_en") is True and not rpc.password:
            reads = {name: {"state": "not-asked", "http_status": None, "rpc_error": None, "reason": "authentication enabled; no password supplied"} for name in READ_NAMES}
            evidence = {name: None for name in READ_NAMES}
            row = build_device(identity, reads, evidence, identity["hostnames"], args.source, out)
            row["auth_state"] = "locked"
            row["read_state"] = "locked"
            row["reason"] = "authentication enabled; no password supplied"
            return row
        reads, evidence = read_inventory(rpc, identity["ipv4"])
        row = build_device(identity, reads, evidence, identity["hostnames"], args.source, out)
        if row["read_state"] == "bad-password":
            row["auth_state"] = "bad-password"
        return row
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(16, max(1, len(selected)))) as pool:
        futures = {pool.submit(inspect, identity): identity for identity in selected}
        for done, future in enumerate(concurrent.futures.as_completed(futures), 1):
            try:
                devices.append(future.result())
            except Exception as exc:
                identity = futures[future]
                reads = {
                    name: {
                        "state": "failed", "http_status": None, "rpc_error": None,
                        "reason": f"local inventory error: {type(exc).__name__}: {exc}",
                    }
                    for name in READ_NAMES
                }
                devices.append(build_device(
                    identity, reads, {name: None for name in READ_NAMES},
                    identity["hostnames"], args.source, out,
                ))
            print(f"Inventory 3/4  Reading methods/components/config/status — {done}/{len(selected)} devices", flush=True)
    inventory_ms = int((time.monotonic() - inventory_started) * 1000)
    summarize_started = time.monotonic()
    devices.sort(key=lambda item: (str(item.get("name") or "").casefold(), item["id"]))
    unresolved_rows.sort(key=lambda item: str(item.get("host", "")).casefold())
    counts = {
        ("announced_hosts" if args.source == "mdns" else "handoff_addresses"): len(targets),
        "unique_devices": len(devices), "aliases_merged": len(identities) - len(devices),
        "complete_reads": sum(item["read_state"] == "complete" for item in devices),
        "partial_reads": sum(item["read_state"] == "partial" for item in devices),
        "locked": sum(item["read_state"] == "locked" for item in devices),
        "bad_password": sum(item["read_state"] == "bad-password" for item in devices),
        "unreachable": len(unresolved_rows),
    }
    payload = {
        "schema_version": 2, "generated_at": now(),
        "source": {"file": "1-discovered.json" if args.source == "mdns" else "5-blu-results.json", "generated_at": source["generated_at"]},
        "coverage": {
            "method": "mdns_only" if args.source == "mdns" else "blu_handoff",
            "browse_seconds": source.get("coverage", {}).get("browse_seconds") if args.source == "mdns" else None,
            "lower_bound": source.get("coverage", {}).get("lower_bound", True),
        },
        "timings_ms": {"identity": identity_ms, "inventory_reads": inventory_ms, "summarize_and_write": 0, "render": 0, "total": 0},
        "counts": counts, "devices": devices, "unresolved_hosts": unresolved_rows,
    }
    validate_payload(payload)
    payload["timings_ms"]["summarize_and_write"] = int((time.monotonic() - summarize_started) * 1000)
    atomic_write(out / "2-inventory.json", json.dumps(payload, indent=2, sort_keys=True) + "\n")
    if report_enabled:
        render_started = time.monotonic()
        try:
            render_report(out)
            report_state = "written"
        except Exception as exc:
            report_state = "unavailable"
            report_error = f"{type(exc).__name__}: {exc}"
            (out / "report.html").unlink(missing_ok=True)
        payload["timings_ms"]["render"] = int((time.monotonic() - render_started) * 1000)
    else:
        report_state = "unavailable"
        (out / "report.html").unlink(missing_ok=True)
    payload["timings_ms"]["total"] = int((time.monotonic() - started) * 1000)
    validate_payload(payload)
    atomic_write(out / "2-inventory.json", json.dumps(payload, indent=2, sort_keys=True) + "\n")
    atomic_write(out / "2-complete", "2-inventory\n")
    print(f"Inventory 4/4  Evidence written — report {report_state}", flush=True)
    lead = "Announced hosts" if args.source == "mdns" else "Handoff targets"
    source_count = counts["announced_hosts" if args.source == "mdns" else "handoff_addresses"]
    print(f"{lead} {source_count}   Unique device IDs {counts['unique_devices']}   Complete reads {counts['complete_reads']}   Partial {counts['partial_reads']}", flush=True)
    numeric_rssi = [(item["rssi_dbm"], item.get("name") or item["id"]) for item in devices if isinstance(item.get("rssi_dbm"), (int, float))]
    if numeric_rssi:
        weakest = min(numeric_rssi)
        print(f"Weakest RSSI {weakest[0]} dBm on {weakest[1]}", flush=True)
    for label, key in (("Aliases", "aliases_merged"), ("Locked", "locked"), ("Bad password", "bad_password"), ("Unreachable", "unreachable")):
        if counts[key]:
            print(f"{label} {counts[key]}", flush=True)
    print("Report " + (str(args.out / "report.html") if report_state == "written" else f"unavailable — {report_error}"), flush=True)
    timings = payload["timings_ms"]
    print(f"Timing identity {timings['identity']/1000:.1f}s   inventory reads {timings['inventory_reads']/1000:.1f}s   processing {timings['summarize_and_write']/1000:.1f}s   render {timings['render']/1000:.1f}s   total {timings['total']/1000:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
