#!/usr/bin/env python3
"""Shared full/standalone mDNS discovery helper; never sends device HTTP."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from functools import partial
import html
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any


SERVICES = ("_shelly._tcp", "_http._tcp")
DEFAULT_DURATION_S = 60
MAX_DURATION_S = 180
MAC = re.compile(r"(?:^|[-_])([0-9a-f]{12})$", re.IGNORECASE)
SHELLY_NAME = re.compile(r"^shelly.+-[0-9a-f]{6,12}$", re.IGNORECASE)
DNS_ESCAPE = re.compile(r"\\(\d{3}|.)")
RAW_FILENAMES = {
    "_shelly._tcp": "mdns-shelly.raw",
    "_http._tcp": "mdns-http.raw",
}
OBSOLETE_REPORTS = (
    "1-discovered.html",
    "2-inventory.html",
    "3-changes.html",
    "3-rollback-result.html",
    "4-report.html",
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def atomic_write(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, path)


def escape(value: Any) -> str:
    return html.escape(str(value))


def dns_unescape(value: str) -> str:
    def replace(match: re.Match[str]) -> str:
        token = match.group(1)
        return chr(int(token, 10)) if token.isdigit() else token

    return DNS_ESCAPE.sub(replace, value).rstrip(".")


def txt_map(values: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for value in values:
        token = value.strip().strip('"')
        if "=" not in token:
            continue
        key, item = token.split("=", 1)
        if key:
            result[dns_unescape(key)] = dns_unescape(item)
    return dict(sorted(result.items()))


def split_txt_fields(fields: list[str]) -> list[str]:
    tokens: list[str] = []
    for field in fields:
        try:
            tokens.extend(shlex.split(field))
        except ValueError:
            tokens.extend(field.split())
    return tokens


def announcement(
    service: str,
    instance: str,
    host: str,
    port: int,
    txt: dict[str, str],
) -> dict[str, Any]:
    return {
        "instance": dns_unescape(instance),
        "host": dns_unescape(host),
        "port": int(port),
        "service": service.rstrip("."),
        "txt": dict(sorted(txt.items())),
    }


def parse_avahi(line: str, service: str) -> dict[str, Any] | None:
    if not line.startswith("="):
        return None
    try:
        row = next(csv.reader([line], delimiter=";", quotechar='"'))
        if len(row) < 10 or row[2] != "IPv4":
            return None
        if row[4].rstrip(".") != service:
            return None
        return announcement(
            service,
            row[3],
            row[6],
            int(row[8]),
            txt_map(split_txt_fields(row[9:])),
        )
    except (ValueError, csv.Error):
        return None


def browse_instance(line: str, service: str) -> str | None:
    parts = line.split()
    for index, token in enumerate(parts):
        if token.rstrip(".") == service and index + 1 < len(parts):
            if "Add" not in parts[:index]:
                return None
            return dns_unescape(" ".join(parts[index + 1 :]))
    return None


def parse_dns_sd_resolve(
    output: str,
    service: str,
    instance: str,
) -> dict[str, Any] | None:
    reached = re.search(r"can be reached at\s+(\S+?):(\d+)\b", output)
    if not reached:
        return None
    txt_lines = [line for line in output.splitlines() if "=" in line]
    return announcement(
        service,
        instance,
        reached.group(1),
        int(reached.group(2)),
        txt_map(split_txt_fields(txt_lines)),
    )


def resolve_dns_sd(
    executable: str,
    service: str,
    instance: str,
    raw: dict[str, list[str]],
    raw_lock: threading.Lock,
) -> dict[str, Any] | None:
    process = subprocess.Popen(
        [executable, "-L", instance, service, "local."],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    lines: list[str] = []
    reached = threading.Event()

    def collect() -> None:
        assert process.stdout is not None
        for line in process.stdout:
            lines.append(line)
            if "can be reached at" in line:
                reached.set()

    reader = threading.Thread(target=collect, daemon=True)
    reader.start()
    if reached.wait(timeout=4.0):
        time.sleep(0.2)
    stop_process(process)
    reader.join(timeout=1.0)
    output = "".join(lines)
    with raw_lock:
        raw[service].append(f"\n# resolve {instance}\n{output}")
    return parse_dns_sd_resolve(output, service, instance)


def stop_process(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=2.0)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=1.0)


def command_candidates() -> list[tuple[str, str]]:
    system = platform.system()
    candidates: list[tuple[str, str]] = []
    if system == "Darwin" and shutil.which("dns-sd"):
        candidates.append(("macOS dns-sd", shutil.which("dns-sd") or "dns-sd"))
    if system == "Windows" and shutil.which("dns-sd.exe"):
        candidates.append(
            ("Windows dns-sd.exe", shutil.which("dns-sd.exe") or "dns-sd.exe")
        )
    if system == "Linux" and shutil.which("avahi-browse"):
        candidates.append(
            ("Linux avahi-browse", shutil.which("avahi-browse") or "avahi-browse")
        )
    return candidates


def browse_command(executable: str, service: str, dns_sd: bool) -> list[str]:
    if dns_sd:
        return [executable, "-B", service, "local."]
    return [executable, "--parsable", "--resolve", "--no-db-lookup", service]


def run_command_route(
    route: str,
    executable: str,
    raw: dict[str, list[str]],
    duration_s: float,
) -> tuple[list[dict[str, Any]], float]:
    dns_sd = "dns-sd" in route
    processes = {
        service: subprocess.Popen(
            browse_command(executable, service, dns_sd),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            bufsize=1,
        )
        for service in SERVICES
    }
    time.sleep(0.6)
    failed = [service for service, process in processes.items() if process.poll()]
    if failed:
        for process in processes.values():
            stop_process(process)
        output = []
        for service, process in processes.items():
            if process.stdout:
                output.extend(process.stdout.read().splitlines())
        raise RuntimeError(f"{route} backend unavailable: {'; '.join(output[-4:])}")

    print(f"mDNS route       {route}", flush=True)
    found: list[dict[str, Any]] = []
    found_lock = threading.Lock()
    raw_lock = threading.Lock()
    requested: set[tuple[str, str]] = set()
    request_lock = threading.Lock()
    resolver_pool = ThreadPoolExecutor(max_workers=16)
    def add_result(value: dict[str, Any] | None) -> None:
        if value:
            with found_lock:
                found.append(value)

    def resolver_done(
        future: Future[dict[str, Any] | None],
        *,
        service: str,
        instance: str,
    ) -> None:
        try:
            add_result(future.result())
        except Exception as exc:
            with raw_lock:
                raw[service].append(
                    f"! resolve {instance}: {type(exc).__name__}: {exc}"
                )

    def read(service: str, process: subprocess.Popen[str]) -> None:
        assert process.stdout is not None
        for line in process.stdout:
            line = line.rstrip("\r\n")
            with raw_lock:
                raw[service].append(line)
            if dns_sd:
                instance = browse_instance(line, service)
                if not instance:
                    continue
                key = (service, instance)
                with request_lock:
                    if key in requested:
                        continue
                    requested.add(key)
                future = resolver_pool.submit(
                    resolve_dns_sd, executable, service, instance, raw, raw_lock
                )
                future.add_done_callback(
                    partial(resolver_done, service=service, instance=instance)
                )
            else:
                add_result(parse_avahi(line, service))

    readers = [
        threading.Thread(target=read, args=(service, process), daemon=True)
        for service, process in processes.items()
    ]
    for thread in readers:
        thread.start()
    started = time.monotonic()
    deadline = started + duration_s
    next_progress = started
    try:
        while time.monotonic() < deadline:
            if any(process.poll() is not None for process in processes.values()):
                raise RuntimeError(f"{route} listener exited before the fixed deadline")
            current = time.monotonic()
            if current >= next_progress:
                with found_lock:
                    count = len(found)
                print(
                    f"Listening         {current - started:5.1f}s   resolved {count}",
                    flush=True,
                )
                next_progress += 5.0
            time.sleep(min(0.1, max(0.0, deadline - current)))
        listen_s = time.monotonic() - started
    finally:
        for process in processes.values():
            stop_process(process)
        for thread in readers:
            thread.join(timeout=2.0)
        resolver_pool.shutdown(wait=True, cancel_futures=False)
    return found, listen_s


def run_dbus_route(
    raw: dict[str, list[str]],
    duration_s: float,
) -> tuple[list[dict[str, Any]], float]:
    try:
        import dbus  # type: ignore[import-not-found]
        from dbus.mainloop.glib import DBusGMainLoop  # type: ignore[import-not-found]
        from gi.repository import GLib  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(f"Avahi D-Bus Python route unavailable: {exc}") from exc

    DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    server_object = bus.get_object("org.freedesktop.Avahi", "/")
    server = dbus.Interface(server_object, "org.freedesktop.Avahi.Server")
    found: list[dict[str, Any]] = []
    found_lock = threading.Lock()
    raw_lock = threading.Lock()
    requested: set[tuple[int, int, str, str, str]] = set()
    pool = ThreadPoolExecutor(max_workers=16)

    def resolve(key: tuple[int, int, str, str, str]) -> None:
        interface, protocol, name, service, domain = key
        try:
            value = server.ResolveService(
                interface, protocol, name, service, domain, 0, 0
            )
            host, address, port, values = str(value[5]), str(value[7]), int(value[8]), value[9]
            if ":" in address:
                return
            decoded = [bytes(item).decode("utf-8", "replace") for item in values]
            item = announcement(service, name, host, port, txt_map(decoded))
            with found_lock:
                found.append(item)
            with raw_lock:
                raw[service].append(f"=;D-Bus;IPv4;{name};{service};{domain};{host};{address};{port};{decoded!r}")
        except Exception as exc:
            with raw_lock:
                raw[service].append(f"! resolve {name}: {type(exc).__name__}: {exc}")

    browsers = []
    for service in SERVICES:
        path = server.ServiceBrowserNew(-1, 0, service, "local", 0)
        obj = bus.get_object("org.freedesktop.Avahi", path)
        browser = dbus.Interface(obj, "org.freedesktop.Avahi.ServiceBrowser")

        def item_new(
            interface: int,
            protocol: int,
            name: str,
            kind: str,
            domain: str,
            _flags: int,
        ) -> None:
            key = (int(interface), int(protocol), str(name), str(kind), str(domain))
            if key in requested:
                return
            requested.add(key)
            pool.submit(resolve, key)

        obj.connect_to_signal("ItemNew", item_new, dbus_interface="org.freedesktop.Avahi.ServiceBrowser")
        browsers.append(browser)

    print("mDNS route       Linux Avahi D-Bus", flush=True)
    loop = GLib.MainLoop()
    started = time.monotonic()
    deadline = started + duration_s

    def progress() -> bool:
        current = time.monotonic()
        with found_lock:
            count = len(found)
        print(f"Listening         {current - started:5.1f}s   resolved {count}", flush=True)
        if current >= deadline:
            loop.quit()
            return False
        return True

    def stop_loop() -> bool:
        loop.quit()
        return False

    GLib.timeout_add_seconds(5, progress)
    GLib.timeout_add(int(duration_s * 1000), stop_loop)
    try:
        progress()
        loop.run()
        listen_s = time.monotonic() - started
    finally:
        for browser in browsers:
            try:
                browser.Free()
            except Exception:
                pass
        pool.shutdown(wait=True, cancel_futures=False)
    return found, listen_s


def classify(values: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    unique: dict[tuple[str, str, str], dict[str, Any]] = {}
    for value in values:
        key = (value["service"], value["instance"], value["host"])
        if key not in unique:
            unique[key] = value
            continue
        current = unique[key]
        current["txt"] = dict(sorted({**current["txt"], **value["txt"]}.items()))
        if not current["port"] and value["port"]:
            current["port"] = value["port"]
    def announcement_key(item: dict[str, Any]) -> tuple[str, str, str]:
        return (
            item["service"],
            item["instance"].casefold(),
            item["host"].casefold(),
        )

    announcements = sorted(unique.values(), key=announcement_key)
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    gen1 = invalid = ignored = 0
    for item in announcements:
        txt = item["txt"]
        hint = item["host"].removesuffix(".local")
        evidence = (
            item["service"] == "_shelly._tcp"
            or SHELLY_NAME.match(hint) is not None
            or SHELLY_NAME.match(item["instance"]) is not None
            or all(key in txt for key in ("app", "ver", "gen"))
        )
        if not evidence:
            ignored += 1
            continue
        generation = txt.get("gen", "")
        if not generation.isdigit():
            invalid += 1
            continue
        if int(generation) < 2:
            gen1 += 1
            continue
        suffix = MAC.search(hint) or MAC.search(item["instance"])
        mac_raw = suffix.group(1).upper() if suffix else ""
        key = ("mac", mac_raw) if mac_raw else ("alias", item["host"])
        row = groups.setdefault(
            key,
            {
                "device_hint": hint,
                "mac": ":".join(mac_raw[index : index + 2] for index in range(0, 12, 2)) if mac_raw else "unknown",
                "gen": generation,
                "app": txt.get("app", ""),
                "firmware": txt.get("ver", ""),
                "hosts": set(),
                "instances": set(),
                "services": set(),
                "port": item["port"],
            },
        )
        row["hosts"].add(item["host"])
        row["instances"].add(item["instance"])
        row["services"].add(item["service"])
        for source, target in (("app", "app"), ("ver", "firmware")):
            if not row[target] and txt.get(source):
                row[target] = txt[source]
    confirmed, aliases = [], []
    for (kind, _), row in groups.items():
        row["hosts"] = sorted(row["hosts"])
        row["instances"] = sorted(row["instances"])
        row["services"] = sorted(row["services"])
        (confirmed if kind == "mac" else aliases).append(row)
    def device_key(row: dict[str, Any]) -> str:
        return row["device_hint"].casefold()

    confirmed.sort(key=device_key)
    aliases.sort(key=device_key)
    payload = {
        "announcements": announcements,
        "confirmed": confirmed,
        "aliases": aliases,
        "gen1": gen1,
        "invalid": invalid,
        "ignored": ignored,
    }
    return announcements, payload


def render(payload: dict[str, Any]) -> str:
    rows = []
    for state, values in (
        ("Confirmed by mDNS", payload["confirmed_devices"]),
        ("Unresolved mDNS alias", payload["unresolved_aliases"]),
    ):
        for item in values:
            rows.append(
                "<tr>"
                f"<td><strong>{escape(item['device_hint'])}</strong><small>{escape(item['mac'])}</small></td>"
                f"<td>{escape(item['app'] or 'Not announced')}<small>Gen {escape(item['gen'])} · {escape(item['firmware'] or 'firmware not announced')}</small></td>"
                f"<td>{escape(', '.join(item['hosts']))}<small>{escape(', '.join(item['services']))}</small></td>"
                "<td>Not read yet</td><td>Not read yet</td><td>Not read yet</td>"
                f"<td><span class=\"state\">{escape(state)}</span></td></tr>"
            )
    counts = payload["counts"]
    successful = payload["state"] == "success"
    status = "Discovery complete" if successful else "Discovery incomplete"
    summary = (
        "mDNS lower bound."
        if successful
        else "No confirmed Gen2+ Shelly announcement was captured."
    )
    metrics = [
        f"<div><dt>Devices</dt><dd>{counts['confirmed_devices']}</dd></div>"
    ]
    if counts["unresolved_aliases"]:
        metrics.append(
            f"<div><dt>Aliases</dt><dd>{counts['unresolved_aliases']}</dd></div>"
        )
    if counts["invalid_shelly_excluded"]:
        metrics.append(
            f"<div><dt>Issues</dt><dd>{counts['invalid_shelly_excluded']}</dd></div>"
        )
    progress_class = "current" if successful else "problem"
    progress_value = "complete" if successful else "incomplete"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Shelly discovery</title><link rel="stylesheet" href="../../assets/pack.css"><script src="../../assets/report.js" defer></script></head>
<body class="standalone"><header class="report-header"><div class="report-bar"><span class="brand-lockup"><img src="../../assets/shelly-logo.svg" alt="Shelly"><span class="document-kind">Site discovery</span></span><span>mDNS only</span></div><div class="report-intro"><div><p class="report-status">{status}</p><h1>Shelly devices</h1><p class="report-summary">{summary}</p></div><dl class="report-metrics">{''.join(metrics)}</dl></div></header>
<ol class="report-progress" aria-label="Workflow progress"><li class="{progress_class}">Discovery<small>{progress_value}</small></li><li class="pending">Inventory<small>pending</small></li><li class="pending">Configure<small>pending</small></li><li class="pending">Document<small>pending</small></li></ol>
<main class="report-main"><section class="report-section"><div class="table-scroll" role="region" tabindex="0" aria-label="Discovered Shelly devices"><table id="devices" data-filterable><caption>Devices and unresolved aliases announced through mDNS.</caption><thead><tr>{''.join(f'<th scope="col">{name}</th>' for name in ('Device','Product','Network','I/O','Configuration','Live','Result'))}</tr></thead><tbody>{''.join(rows)}</tbody></table></div></section>
<details class="report-details"><summary>Technical details</summary><p>Announcements {counts['announcements']} · Gen1 excluded {counts['gen1_shelly_excluded']} · invalid Shelly {counts['invalid_shelly_excluded']} · other services ignored {counts['not_a_shelly_ignored']}</p><p>Listen {payload['timings_ms']['listen']} ms · processing {payload['timings_ms']['normalize_and_write']} ms · render {payload['timings_ms']['render']} ms</p></details></main></body></html>"""


def validate(payload: dict[str, Any], document: str) -> None:
    counts = payload["counts"]
    if counts["confirmed_devices"] != len(payload["confirmed_devices"]):
        raise ValueError("confirmed device count mismatch")
    if counts["unresolved_aliases"] != len(payload["unresolved_aliases"]):
        raise ValueError("unresolved alias count mismatch")
    for key in ("confirmed_devices", "unresolved_aliases"):
        hints = [item["device_hint"].casefold() for item in payload[key]]
        if hints != sorted(hints):
            raise ValueError(f"{key} is not sorted")
    if document.count("<table") != 1 or 'id="devices"' not in document:
        raise ValueError("report must contain exactly one canonical device table")
    if "None" in document:
        raise ValueError("report contains a Python None placeholder")
    json.dumps(payload)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only Shelly mDNS discovery")
    parser.add_argument("--out", type=Path, default=Path("standalone/out"))
    parser.add_argument("--duration", type=int, default=DEFAULT_DURATION_S)
    args = parser.parse_args(argv)
    if not 1 <= args.duration <= MAX_DURATION_S:
        parser.error(f"--duration must be between 1 and {MAX_DURATION_S} seconds")
    return args


def prepare_output(out: Path) -> Path:
    work = out / "_work"
    work.mkdir(parents=True, exist_ok=True)
    for marker in (out / "_complete", out / "_failed"):
        marker.unlink(missing_ok=True)
    for obsolete in OBSOLETE_REPORTS:
        (out / obsolete).unlink(missing_ok=True)
    return work


def discover(
    raw: dict[str, list[str]],
    duration_s: float,
) -> tuple[list[dict[str, Any]], float, str, list[str]]:
    route_checks: list[str] = []
    values: list[dict[str, Any]] = []
    listen_s = 0.0
    route = "unavailable"
    for candidate, executable in command_candidates():
        try:
            values, listen_s = run_command_route(
                candidate,
                executable,
                raw,
                duration_s,
            )
            route = candidate
            break
        except Exception as exc:
            route_checks.append(f"{candidate}: {type(exc).__name__}: {exc}")
    else:
        if platform.system() == "Linux":
            try:
                values, listen_s = run_dbus_route(raw, duration_s)
                route = "Linux Avahi D-Bus"
            except Exception as exc:
                route_checks.append(
                    f"Linux Avahi D-Bus: {type(exc).__name__}: {exc}"
                )
    return values, listen_s, route, route_checks


def build_result(
    values: list[dict[str, Any]],
    listen_s: float,
    route: str,
    route_checks: list[str],
    started: float,
    duration_s: float,
) -> tuple[list[dict[str, Any]], dict[str, Any], str, int]:
    errors: list[str] = []

    if route == "unavailable":
        errors.extend(route_checks or ["no supported mDNS route is installed"])
    if route != "unavailable" and not duration_s <= listen_s <= duration_s + 1.0:
        errors.append(f"invalid fixed listen duration: {listen_s:.3f}s")

    processing_started = time.monotonic()
    announcements, classified = classify(values)
    normalize_ms = int((time.monotonic() - processing_started) * 1000)
    counts = {
        "announcements": len(announcements),
        "confirmed_devices": len(classified["confirmed"]),
        "unresolved_aliases": len(classified["aliases"]),
        "gen1_shelly_excluded": classified["gen1"],
        "invalid_shelly_excluded": classified["invalid"],
        "not_a_shelly_ignored": classified["ignored"],
    }
    if not counts["confirmed_devices"] and not counts["unresolved_aliases"]:
        errors.append(
            "no Gen2+ Shelly announcement; multicast may be blocked or the network may be wrong"
        )
    payload = {
        "schema_version": 1,
        "generated_at": now(),
        "state": "success"
        if not errors and (counts["confirmed_devices"] or counts["unresolved_aliases"])
        else "failed",
        "coverage": {
            "method": "mdns_only",
            "browse_seconds": int(duration_s),
            "lower_bound": True,
        },
        "route": route,
        "route_checks": route_checks,
        "timings_ms": {
            "listen": int(listen_s * 1000),
            "normalize_and_write": normalize_ms,
            "render": 0,
            "total": 0,
        },
        "counts": counts,
        "confirmed_devices": classified["confirmed"],
        "unresolved_aliases": classified["aliases"],
        "errors": errors,
    }
    render_started = time.monotonic()
    document = render(payload)
    payload["timings_ms"]["render"] = int((time.monotonic() - render_started) * 1000)
    payload["timings_ms"]["total"] = int((time.monotonic() - started) * 1000)
    document = render(payload)
    validate(payload, document)
    return announcements, payload, document, normalize_ms


def write_artifacts(
    out: Path,
    work: Path,
    raw: dict[str, list[str]],
    announcements: list[dict[str, Any]],
    payload: dict[str, Any],
    document: str,
) -> None:
    for service, filename in RAW_FILENAMES.items():
        atomic_write(work / filename, "\n".join(raw[service]) + "\n")
    atomic_write(out / "announcements.json", json.dumps(announcements, indent=2) + "\n")
    atomic_write(out / "1-discovered.json", json.dumps(payload, indent=2) + "\n")
    atomic_write(out / "report.html", document)
    marker = out / ("_complete" if payload["state"] == "success" else "_failed")
    marker_text = (
        "1-discover\n"
        if payload["state"] == "success"
        else "no Gen2+ Shelly announcement\n"
    )
    atomic_write(marker, marker_text)


def print_summary(
    payload: dict[str, Any],
    listen_s: float,
    normalize_ms: int,
    display_out: Path,
) -> None:
    counts = payload["counts"]
    errors = payload["errors"]

    print("Normalization     complete", flush=True)
    print(f"Announcements       {counts['announcements']}", flush=True)
    print(f"Confirmed devices   {counts['confirmed_devices']}   lower bound", flush=True)
    print("Coverage            mDNS only; no scan, sweep, HTTP or unicast probe", flush=True)
    print(f"Report              {display_out / 'report.html'}", flush=True)
    print(
        f"Timing              listen {listen_s:.1f}s   processing {normalize_ms / 1000:.1f}s   "
        f"render {payload['timings_ms']['render'] / 1000:.1f}s   total {payload['timings_ms']['total'] / 1000:.1f}s",
        flush=True,
    )
    if errors:
        print("Errors              " + " | ".join(errors), flush=True)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    started = time.monotonic()
    out = args.out.resolve()
    work = prepare_output(out)
    raw = {service: [] for service in SERVICES}
    values, listen_s, route, route_checks = discover(raw, args.duration)
    announcements, payload, document, normalize_ms = build_result(
        values,
        listen_s,
        route,
        route_checks,
        started,
        args.duration,
    )
    write_artifacts(out, work, raw, announcements, payload, document)
    print_summary(payload, listen_s, normalize_ms, args.out)
    return 0 if payload["state"] == "success" else 2


if __name__ == "__main__":
    raise SystemExit(main())
