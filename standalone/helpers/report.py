#!/usr/bin/env python3
"""Canonical standalone report renderer for inventory, configure and document."""

from __future__ import annotations

import base64
from collections import Counter, defaultdict
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from typing import Any

try:
    from .report_format import display_text, html_list, html_text
except ImportError:
    from report_format import display_text, html_list, html_text


REPORT_CONTRACT_VERSION = 12
HEADERS = ("Device", "Product", "Network", "I/O", "Configuration", "Live", "Result")
SAFE_MODEL = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def atomic_write(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def load_json(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def validate_renderer() -> None:
    assert html_text(None) == "—"
    assert html_text("") == "—"
    assert html_text(False) == "Off"
    assert html_text(True) == "On"
    assert html_text(0) == "0"
    assert html_text("<device>") == "&lt;device&gt;"
    assert "None" not in html_list([None, 0, False])


def fact(label: str, value: Any, *, missing: str = "—") -> str:
    return f"<small><b>{html_text(label)}</b> {html_text(value, missing=missing)}</small>"


def primary(value: Any, fallback: Any = "—") -> str:
    shown = fallback if value is None or value == "" else value
    return f"<strong class=\"device-primary\">{html_text(shown)}</strong>"


def cell(main: Any, facts: list[tuple[str, Any]], *, state: str | None = None) -> str:
    state_html = f'<span class="state">{html_text(state)}</span>' if state else primary(main)
    details = "".join(fact(label, value) for label, value in facts if value is not None and value != "")
    return f"<td>{state_html}<span class=\"device-facts\">{details}</span></td>"


def _read(device: dict[str, Any], name: str) -> dict[str, Any]:
    reads = device.get("reads") if isinstance(device.get("reads"), dict) else {}
    value = reads.get(name)
    return value if isinstance(value, dict) else {
        "state": "not recorded",
        "reason": "read state is absent",
    }


def _read_facts(device: dict[str, Any], name: str) -> list[tuple[str, Any]]:
    read = _read(device, name)
    return [
        ("Read", read.get("state")),
        ("Reason", read.get("reason")),
        ("HTTP", read.get("http_status")),
    ]


def _read_main(device: dict[str, Any], name: str, available: Any) -> Any:
    return available if _read(device, name).get("state") == "fetched" else "Not read"


def _component_summary(device: dict[str, Any]) -> tuple[str, str, str]:
    summary = device.get("config_summary") if isinstance(device.get("config_summary"), dict) else {}
    counts = summary.get("component_counts") if isinstance(summary.get("component_counts"), dict) else {}
    types = summary.get("component_types") if isinstance(summary.get("component_types"), list) else []
    count_text = ", ".join(f"{key} {counts[key]}" for key in sorted(counts)) if counts else "Not read"
    input_modes = summary.get("input_modes")
    output_modes = summary.get("output_modes") or summary.get("switch_light_modes")
    return count_text, display_text(input_modes), display_text(output_modes or types)


def _network_facts(device: dict[str, Any]) -> list[tuple[str, Any]]:
    summary = device.get("config_summary") if isinstance(device.get("config_summary"), dict) else {}
    status = device.get("evidence", {}).get("status") if isinstance(device.get("evidence"), dict) else None
    wifi = status.get("wifi") if isinstance(status, dict) and isinstance(status.get("wifi"), dict) else {}
    return [
        ("IPv4", device.get("ipv4")),
        ("Scheme", device.get("scheme")),
        ("Hosts", ", ".join(device.get("hostnames") or [])),
        ("Wi-Fi", wifi.get("status") or summary.get("wifi_station")),
        ("SSID", wifi.get("ssid")),
        ("Ethernet", summary.get("ethernet")),
        ("AP", summary.get("wifi_ap")),
    ]


def _live_facts(device: dict[str, Any]) -> list[tuple[str, Any]]:
    outputs = device.get("outputs") if isinstance(device.get("outputs"), list) else []
    output_text = ", ".join(
        f"{item.get('component', 'output')} {display_text(item.get('output'))} {display_text(item.get('power_w'))} W"
        for item in outputs if isinstance(item, dict)
    )
    updates = device.get("available_updates")
    update_text = "No updates" if updates == {} or updates == [] else updates
    return [
        ("Outputs", output_text),
        ("Total", f"{device.get('total_power_w', 0.0)} W"),
        ("RSSI", f"{device['rssi_dbm']} dBm" if isinstance(device.get("rssi_dbm"), (int, float)) else None),
        ("Uptime", f"{device['uptime_s']} s" if isinstance(device.get("uptime_s"), (int, float)) else None),
        ("Updates", update_text),
        ("Restart", device.get("restart_required")),
    ]


def _change_index(changes: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = defaultdict(lambda: {"applied": 0, "failed": 0, "compliant": 0, "skipped": 0, "reboots": [], "reasons": []})
    if not changes:
        return indexed
    for key, bucket in (("changes", "applied"), ("compliant", "compliant"), ("skips", "skipped")):
        for item in changes.get(key, []):
            device_id = item.get("id") or item.get("device_id") if isinstance(item, dict) else None
            if not device_id:
                continue
            row = indexed[str(device_id).casefold()]
            result = item.get("result")
            row["failed" if result in {"failed", "rejected"} else bucket] += 1
            if item.get("reason"):
                row["reasons"].append(str(item["reason"]))
    for item in changes.get("reboots", []):
        device_id = item.get("id") or item.get("device_id") if isinstance(item, dict) else None
        if device_id:
            indexed[str(device_id).casefold()]["reboots"].append(item.get("result"))
    return indexed


def _device_row(device: dict[str, Any], change: dict[str, Any] | None) -> str:
    summary = device.get("config_summary") if isinstance(device.get("config_summary"), dict) else {}
    methods = device.get("evidence", {}).get("methods") if isinstance(device.get("evidence"), dict) else None
    method_list = methods.get("methods") if isinstance(methods, dict) and isinstance(methods.get("methods"), list) else []
    component_counts, input_modes, output_modes = _component_summary(device)
    result_main = "Inventory read only"
    result_facts: list[tuple[str, Any]] = [
        ("Methods", len(method_list)),
        *_read_facts(device, "methods"),
    ]
    if change:
        result_main = "Configuration recorded"
        result_facts = [
            ("Applied", change["applied"]), ("Compliant", change["compliant"]),
            ("Failed", change["failed"]), ("Skipped", change["skipped"]),
            ("Reboot", ", ".join(display_text(item) for item in change["reboots"])),
            ("Reason", change["reasons"][0] if change["reasons"] else None),
            *result_facts,
        ]
    elif device.get("read_state") != "complete":
        result_main = device.get("read_state") or "unread"
        result_facts.append(("Reason", device.get("reason")))
    configuration = [
        ("Debug WS", summary.get("debug_websocket")),
        ("Debug UDP", summary.get("debug_udp")),
        ("BLE RPC", summary.get("ble_rpc")),
        ("Breaker", summary.get("breaker_limits")),
    ]
    product = device.get("app") or device.get("model") or "Product unknown"
    cells = [
        cell(device.get("name") or device.get("id"), [
            ("ID", device.get("id")), ("MAC", device.get("mac")),
            ("Auth", device.get("auth_state")), ("Read", device.get("read_state")),
        ]),
        cell(product, [
            ("Model", device.get("model")), ("Profile", device.get("profile")),
            ("Generation", device.get("gen")), ("Firmware", device.get("firmware")),
        ]),
        cell(device.get("ipv4"), _network_facts(device)),
        cell(_read_main(device, "components", component_counts), [
            *_read_facts(device, "components"),
            ("Inputs", input_modes), ("Outputs", output_modes),
        ]),
        cell(_read_main(device, "config", "Configuration read"), [
            *_read_facts(device, "config"), *configuration,
        ]),
        cell(_read_main(device, "status", "Live status"), [
            *_read_facts(device, "status"), *_live_facts(device),
        ]),
        cell(result_main, result_facts),
    ]
    return "<tr>" + "".join(cells) + "</tr>"


def _unresolved_row(item: dict[str, Any]) -> str:
    target = item.get("host") or item.get("ipv4") or "Unresolved target"
    cells = [
        cell(target, [("State", item.get("state")), ("Reason", item.get("reason"))]),
        cell("Not identified", []), cell(target, []), cell("Not read", []),
        cell("Not read", []), cell("Not read", []),
        cell(item.get("state") or "unresolved", [("Reason", item.get("reason"))]),
    ]
    return "<tr>" + "".join(cells) + "</tr>"


def _gallery(out_dir: Path, devices: list[dict[str, Any]]) -> str:
    tiles = []
    image_dir = out_dir / "_work" / "device-images"
    for device in devices:
        model = device.get("model")
        image = image_dir / f"{model}.png" if isinstance(model, str) and SAFE_MODEL.fullmatch(model) else None
        if not image or not image.is_file():
            continue
        data = image.read_bytes()
        if len(data) > 5_000_000 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
            continue
        uri = base64.b64encode(data).decode("ascii")
        tiles.append(
            '<li class="device-tile"><img alt="" src="data:image/png;base64,' + uri + '">'
            + primary(device.get("name") or device.get("id"))
            + fact("Product", device.get("app") or model)
            + fact("State", device.get("read_state")) + "</li>"
        )
    return '<ul class="device-gallery">' + "".join(tiles) + "</ul>" if tiles else ""


def _select(out_dir: Path) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any] | None]:
    inventory = load_json(out_dir / "2-inventory.json")
    if not inventory or inventory.get("schema_version") != 2:
        raise ValueError("compatible 2-inventory.json is required")
    changes = load_json(out_dir / "3-changes.json")
    if not changes or changes.get("schema_version") != 2 or changes.get("source_inventory_generated_at") != inventory.get("generated_at"):
        changes = None
    document = load_json(out_dir / "4-report.json")
    if not document or document.get("schema_version") != 2 or document.get("sources", {}).get("inventory") != inventory.get("generated_at"):
        document = None
    return inventory, changes, document


def _render(out_dir: Path) -> tuple[str, int]:
    inventory, changes, document = _select(out_dir)
    device_source = document if document and isinstance(document.get("devices"), list) else inventory
    devices = device_source.get("devices") if isinstance(device_source.get("devices"), list) else []
    unresolved = inventory.get("unresolved_hosts") if isinstance(inventory.get("unresolved_hosts"), list) else []
    configuration = document.get("configuration") if document and isinstance(document.get("configuration"), dict) else changes
    indexed = _change_index(configuration)
    rows = [_device_row(device, indexed.get(str(device.get("id", "")).casefold())) for device in devices]
    rows.extend(_unresolved_row(item) for item in unresolved)
    complete = sum(device.get("read_state") == "complete" for device in devices)
    issues = len(unresolved) + sum(device.get("read_state") != "complete" for device in devices)
    phase = "Document" if document else "Configure" if changes else "Inventory"
    summary = "mDNS lower bound" if inventory.get("coverage", {}).get("method") == "mdns_only" else "BLU verified set"
    report_state = "Complete" if not issues else "Needs attention"
    state_class = "ok" if not issues else "warn"
    metrics = [
        f"<div><dt>Devices</dt><dd>{html_text(len(devices))}</dd></div>",
        f"<div><dt>Complete</dt><dd>{html_text(complete)}</dd></div>",
    ]
    if issues:
        metrics.append(f"<div><dt>Issues</dt><dd>{html_text(issues)}</dd></div>")
    progress = []
    for name in ("Discovery", "Inventory", "Configure", "Document"):
        if name == phase:
            css, small = "current", "current"
        elif ("Discovery", "Inventory", "Configure", "Document").index(name) < ("Discovery", "Inventory", "Configure", "Document").index(phase):
            css, small = "done", "complete"
        else:
            css, small = "pending", "pending"
        progress.append(f'<li class="{css}"><span>{name}</span><small>{small}</small></li>')
    technical = {
        "coverage": inventory.get("coverage"),
        "source": inventory.get("source"),
        "timings_ms": inventory.get("timings_ms"),
        "counts": inventory.get("counts"),
    }
    if document:
        technical.update({
            "document_sources": document.get("sources"),
            "document_timings_ms": document.get("timings_ms"),
            "diagnostics": document.get("diagnostics"),
            "gaps": document.get("gaps"),
        })
    gaps = document.get("gaps", []) if document and isinstance(document.get("gaps"), list) else []
    issue_items = []
    for gap in gaps:
        if not isinstance(gap, dict):
            continue
        issue_items.append(
            "<li>" + primary(gap.get("field") or gap.get("state") or "Issue")
            + fact("Device", gap.get("device") or gap.get("device_id"))
            + fact("Reason", gap.get("reason")) + "</li>"
        )
    issues_html = (
        '<section class="report-section"><h2>Needs attention</h2><ul class="findings">'
        + "".join(issue_items) + "</ul></section>"
        if issue_items else ""
    )
    topology = document.get("topology", {}) if document and isinstance(document.get("topology"), dict) else {}
    topology_html = ""
    svg_name = topology.get("svg")
    if svg_name == "4-topology.svg" and (out_dir / svg_name).is_file():
        topology_html = (
            '<section class="report-section"><h2>Source map</h2><img src="'
            + html_text(svg_name) + '" alt="Shelly inventory source map"></section>'
        )
    document_html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Shelly site inventory</title><link rel="stylesheet" href="../../assets/pack.css"><script src="../../assets/report.js" defer></script></head>
<body class="standalone"><header class="report-header"><div class="report-bar"><span class="brand-lockup"><img src="../../assets/shelly-logo.svg" alt="Shelly"><span class="document-kind">Site documentation</span></span><span class="report-kind">{html_text(summary)}</span></div>
<div class="report-intro"><div><p class="report-status {state_class}">{html_text(report_state)}</p><h1>Shelly devices</h1><p class="report-summary">{html_text(summary)}.</p></div><dl class="report-metrics">{''.join(metrics)}</dl></div></header>
<ol class="report-progress" aria-label="Workflow progress">{''.join(progress)}</ol><main class="report-main">
{_gallery(out_dir, devices)}<section class="report-section"><div class="table-scroll" role="region" tabindex="0" aria-label="Shelly device inventory"><table id="devices" data-filterable><caption>Authoritative device inventory and unresolved selected targets.</caption><thead><tr>{''.join(f'<th scope="col">{header}</th>' for header in HEADERS)}</tr></thead><tbody>{''.join(rows)}</tbody></table></div></section>{issues_html}{topology_html}
<details class="report-details"><summary>Technical details</summary><pre>{html_text(json.dumps(technical, indent=2, sort_keys=True))}</pre></details></main></body></html>"""
    return document_html, len(rows)


class ReportParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables = 0
        self.device_tables = 0
        self.in_device_table = False
        self.in_heading = False
        self.headings: list[str] = []
        self.rows = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "table":
            self.tables += 1
            self.in_device_table = values.get("id") == "devices"
            self.device_tables += int(self.in_device_table)
        elif tag == "th" and self.in_device_table:
            self.in_heading = True
        elif tag == "tr" and self.in_device_table:
            self.rows += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "table":
            self.in_device_table = False
        elif tag == "th":
            self.in_heading = False

    def handle_data(self, data: str) -> None:
        if self.in_heading:
            self.headings.append(data.strip())


def validate_report(document: str, expected_rows: int) -> None:
    parser = ReportParser()
    parser.feed(document)
    if parser.tables != 1 or parser.device_tables != 1:
        raise ValueError("report must contain exactly one canonical device table")
    if tuple(item for item in parser.headings if item) != HEADERS:
        raise ValueError("report device headers are invalid")
    if parser.rows - 1 != expected_rows:
        raise ValueError("report device row count is invalid")
    if "None" in document:
        raise ValueError("report contains a Python None placeholder")


def render_report(out_dir: Path) -> Path:
    validate_renderer()
    document, expected_rows = _render(out_dir)
    validate_report(document, expected_rows)
    target = out_dir / "report.html"
    atomic_write(target, document)
    return target
