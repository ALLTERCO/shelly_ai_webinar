#!/usr/bin/env python3
"""Validate the shipped prompt repository without contacting any device."""

from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
import importlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {".git", ".claude", "__pycache__", "node_modules", "out", "sites"}
LINK = re.compile(r"!?\[[^\]]*\]\((<[^>]+>|[^)\s]+)")
FENCED_CODE = re.compile(r"^(```|~~~).*?^\1[ \t]*$", re.MULTILINE | re.DOTALL)
REQUIRED = (
    ".gitattributes",
    ".gitignore",
    ".markdownlint-cli2.jsonc",
    "assets/pack-template.html",
    "assets/pack.css",
    "assets/report.js",
    "assets/shelly-logo.svg",
    "assets/device-images/_placeholder.svg",
    "assets/examples/device-images/S3DM-0A1WW.png",
    "assets/examples/device-images/S3PL-00112EU.png",
    "assets/examples/device-images/S3SW-002P16EU.png",
    "assets/examples/device-images/S4SW-001P8EU.png",
    "assets/examples/device-images/SNSW-102P16EU.png",
    "standalone/out/.gitkeep",
    "standalone/out/_work/.gitkeep",
    "standalone/helpers/mdns_discover.py",
    "standalone/helpers/inventory.py",
    "standalone/helpers/report.py",
    "standalone/helpers/report_format.py",
    "standalone/helpers/shelly_rpc.py",
    "standalone/helpers/blu_commission.py",
    "standalone/helpers/blu_http.py",
    "standalone/helpers/blu_rpc.py",
)
REPORT_CONTRACT_FILES = (
    "standalone/00-reference.md",
    "standalone/2-inventory.md",
    "standalone/3-configure.md",
    "standalone/4-document.md",
)


def files(suffix: str) -> list[Path]:
    return sorted(
        path
        for path in ROOT.rglob(f"*{suffix}")
        if not any(part in EXCLUDED for part in path.relative_to(ROOT).parts)
    )


def check_required(errors: list[str]) -> None:
    for relative in REQUIRED:
        if not (ROOT / relative).is_file():
            errors.append(f"missing required file: {relative}")


def check_json(errors: list[str]) -> None:
    for path in files(".json"):
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            errors.append(f"invalid JSON: {path.relative_to(ROOT)}: {exc}")


def check_markdown_links(errors: list[str]) -> None:
    for path in files(".md"):
        text = FENCED_CODE.sub("", path.read_text(encoding="utf-8"))
        for match in LINK.finditer(text):
            raw = match.group(1).strip("<>")
            target = unquote(raw.split("#", 1)[0])
            if not target or "://" in target or target.startswith("mailto:"):
                continue
            if not (path.parent / target).resolve().exists():
                errors.append(
                    f"broken local link: {path.relative_to(ROOT)} -> {raw}"
                )


def check_python(errors: list[str]) -> None:
    helper_dir = ROOT / "standalone" / "helpers"
    for path in sorted(helper_dir.glob("*.py")):
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except (OSError, UnicodeError, SyntaxError) as exc:
            errors.append(f"invalid Python: {path.relative_to(ROOT)}: {exc}")

    sys.path.insert(0, str(helper_dir))
    try:
        mdns = importlib.import_module("mdns_discover")
        inventory = importlib.import_module("inventory")
        report = importlib.import_module("report")
        report_format = importlib.import_module("report_format")
        shelly_rpc = importlib.import_module("shelly_rpc")
        for name in ("blu_rpc", "blu_http"):
            importlib.import_module(name)
        blu_commission = importlib.import_module("blu_commission")
        if blu_commission.SCAN_PARAMS.get("rssi_thr") != -70:
            errors.append("BLU scan RSSI threshold must be -70 dBm")
        display_cases = (
            (None, "—"),
            ("", "—"),
            (False, "Off"),
            (True, "On"),
            (0, "0"),
        )
        for value, expected in display_cases:
            if report_format.display_text(value) != expected:
                errors.append(f"report display formatter failed for {value!r}")
        if report_format.html_text("<device>") != "&lt;device&gt;":
            errors.append("report HTML formatter escaping self-check failed")
        if "None" in report_format.html_list([None, 0, False]):
            errors.append("report list formatter exposed a None placeholder")
        nested_display = report_format.display_text({
            "settings": {"missing": None, "enabled": False},
            "values": [0, None],
        })
        if "None" in nested_display or "missing: —" not in nested_display:
            errors.append("report nested formatter exposed a None placeholder")
        if inventory.INVENTORY_CONTRACT_VERSION != 8:
            errors.append("checked inventory helper version must be 8")
        if report.REPORT_CONTRACT_VERSION != 12:
            errors.append("checked report helper version must be 12")
        if shelly_rpc.RPC_CONTRACT_VERSION != 4:
            errors.append("checked RPC helper version must be 4")
        if shelly_rpc.redact({"password": "secret", "value": 0}) != {
            "password": "[redacted]",
            "value": 0,
        }:
            errors.append("RPC redaction self-check failed")
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            fixture = {
                "schema_version": 2,
                "generated_at": "2026-01-01T00:00:00Z",
                "source": {
                    "file": "1-discovered.json",
                    "generated_at": "2026-01-01T00:00:00Z",
                },
                "coverage": {
                    "method": "mdns_only",
                    "browse_seconds": 60,
                    "lower_bound": True,
                },
                "timings_ms": {},
                "counts": {
                    "announced_hosts": 1,
                    "unique_devices": 1,
                    "aliases_merged": 0,
                    "complete_reads": 0,
                    "partial_reads": 1,
                    "locked": 0,
                    "bad_password": 0,
                    "unreachable": 0,
                },
                "devices": [{
                    "id": "shelly-test",
                    "name": None,
                    "hostnames": ["shelly-test.local"],
                    "ipv4": "192.0.2.5",
                    "scheme": "http",
                    "mac": "AABBCCDDEEFF",
                    "model": "TEST",
                    "app": "Test",
                    "gen": 2,
                    "firmware": "1.0.0",
                    "profile": None,
                    "auth_state": "open",
                    "read_state": "partial",
                    "reason": "request timed out",
                    "rssi_dbm": 0,
                    "uptime_s": 0,
                    "restart_required": False,
                    "available_updates": {"stable": None},
                    "outputs": [],
                    "total_power_w": 0.0,
                    "config_summary": {
                        "switch:0": {"name": None, "enabled": False},
                    },
                    "reads": {
                        name: {
                            "state": "failed" if name == "config" else "fetched",
                            "http_status": None if name == "config" else 200,
                            "rpc_error": None,
                            "reason": "request timed out" if name == "config" else "",
                        }
                        for name in inventory.READ_NAMES
                    },
                    "evidence": {
                        "device_info": {},
                        "methods": {"methods": []},
                        "components": {},
                        "config": None,
                        "status": {},
                    },
                }],
                "unresolved_hosts": [],
            }
            inventory.validate_payload(fixture)
            (out / "2-inventory.json").write_text(
                json.dumps(fixture), encoding="utf-8"
            )
            rendered = report.render_report(out).read_text(encoding="utf-8")
            if (
                "None" in rendered
                or rendered.count("<table") != 1
                or "request timed out" not in rendered
                or '<li class="current"><span>Inventory</span>' not in rendered
            ):
                errors.append("checked report renderer fixture failed")
            changes = {
                "schema_version": 2,
                "source_inventory_generated_at": fixture["generated_at"],
                "changes": [{
                    "device_id": "shelly-test",
                    "result": "applied",
                    "reason": "",
                }],
                "compliant": [],
                "skips": [],
                "reboots": [],
            }
            (out / "3-changes.json").write_text(
                json.dumps(changes), encoding="utf-8"
            )
            configured = report.render_report(out).read_text(encoding="utf-8")
            if (
                "Configuration recorded" not in configured
                or '<li class="current"><span>Configure</span>' not in configured
                or configured == rendered
            ):
                errors.append("checked report configuration merge failed")
            document = {
                "schema_version": 2,
                "sources": {"inventory": fixture["generated_at"]},
                "devices": fixture["devices"],
                "configuration": changes,
                "gaps": [{
                    "device_id": "shelly-test",
                    "field": "clock",
                    "state": "Not answered",
                    "reason": "unknown",
                }],
                "diagnostics": [],
                "timings_ms": {},
                "topology": {"state": "dot-not-installed", "svg": None},
            }
            (out / "4-report.json").write_text(
                json.dumps(document), encoding="utf-8"
            )
            documented = report.render_report(out).read_text(encoding="utf-8")
            if (
                "Needs attention" not in documented
                or documented.count("<table") != 1
                or '<li class="current"><span>Document</span>' not in documented
                or documented == configured
            ):
                errors.append("checked report document merge failed")
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            discovered = {
                "schema_version": 1,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "coverage": {
                    "method": "mdns_only",
                    "browse_seconds": 60,
                    "lower_bound": True,
                },
                "confirmed_devices": [{
                    "device_hint": "shelly-test",
                    "hosts": ["shelly-test.local"],
                }],
                "unresolved_aliases": [],
            }
            (out / "1-discovered.json").write_text(
                json.dumps(discovered), encoding="utf-8"
            )
            (out / "_complete").write_text("1-discover\n", encoding="utf-8")

            class FakeRpc:
                def __init__(self, password: str | None, max_requests: int) -> None:
                    self.password = password

                def identity(self, target: str) -> object:
                    return shelly_rpc.RpcResult(
                        "fetched",
                        {
                            "id": "shelly-test",
                            "name": None,
                            "mac": "AABBCCDDEEFF",
                            "model": "TEST",
                            "app": "Test",
                            "gen": 2,
                            "ver": "1.0.0",
                            "auth_en": False,
                        },
                        200,
                        remote_ip="192.0.2.5",
                    )

                def call(
                    self,
                    target: str,
                    method: str,
                    params: dict[str, object] | None = None,
                ) -> object:
                    results = {
                        "Shelly.ListMethods": {"methods": ["Shelly.GetStatus"]},
                        "Shelly.GetComponents": {
                            "offset": 0,
                            "total": 1,
                            "components": [{"key": "switch:0"}],
                        },
                        "Shelly.GetConfig": {"switch:0": {"in_mode": "follow"}},
                        "Shelly.GetStatus": {
                            "sys": {
                                "uptime": 0,
                                "restart_required": False,
                                "available_updates": {},
                            },
                            "wifi": {"rssi": 0},
                            "switch:0": {"output": False, "apower": 0.0},
                        },
                    }
                    return shelly_rpc.RpcResult(
                        "fetched", results[method], 200,
                        remote_ip="192.0.2.5",
                    )

            original_rpc = inventory.ShellyRpc
            original_argv = sys.argv
            inventory.ShellyRpc = FakeRpc
            sys.argv = [
                "inventory.py", "--source", "mdns", "--out", str(out),
            ]
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    return_code = inventory.main()
            finally:
                inventory.ShellyRpc = original_rpc
                sys.argv = original_argv
            result = json.loads((out / "2-inventory.json").read_text(encoding="utf-8"))
            if (
                return_code != 0
                or result["counts"]["complete_reads"] != 1
                or (out / "2-complete").read_text(encoding="utf-8") != "2-inventory\n"
                or not (out / "report.html").is_file()
            ):
                errors.append("checked inventory end-to-end fixture failed")
        sample = (
            '=;en0;IPv4;shellyplus1pm-aabbccddeeff;_shelly._tcp;local;'
            'shellyplus1pm-aabbccddeeff.local;192.0.2.5;80;'
            '"gen=2" "app=Plus1PM" "ver=1.4.4"'
        )
        parsed = mdns.parse_avahi(sample, "_shelly._tcp")
        if not parsed or parsed["txt"] != {
            "app": "Plus1PM",
            "gen": "2",
            "ver": "1.4.4",
        }:
            errors.append("mDNS Avahi TXT parser self-check failed")
        announcements, classified = mdns.classify([parsed] if parsed else [])
        if len(announcements) != 1 or len(classified["confirmed"]) != 1:
            errors.append("mDNS classification self-check failed")
        dns_sd = mdns.parse_dns_sd_resolve(
            "Example can be reached at shellyplus1pm-aabbccddeeff.local.:80\n"
            " gen=2 app=Plus1PM ver=1.4.4\n",
            "_shelly._tcp",
            "shellyplus1pm-aabbccddeeff",
        )
        if not dns_sd or dns_sd["host"] != "shellyplus1pm-aabbccddeeff.local":
            errors.append("mDNS dns-sd resolver parser self-check failed")
        if mdns.parse_args(["--duration", "150"]).duration != 150:
            errors.append("mDNS duration argument self-check failed")
    except Exception as exc:
        errors.append(
            "runtime helper import failed; install requirements-blu.txt: "
            f"{type(exc).__name__}: {exc}"
        )
    finally:
        sys.path.pop(0)


def check_stale_paths(errors: list[str]) -> None:
    stale = re.compile(
        r"standalone/blu_(?:commission|http|rpc)\.py|"
        r"standalone/out/_work/(?:discover|inventory|report|shelly_rpc)\.py"
    )
    for path in files(".md"):
        if stale.search(path.read_text(encoding="utf-8")):
            errors.append(f"stale BLU helper path: {path.relative_to(ROOT)}")


def check_report_contract(errors: list[str]) -> None:
    for relative in REPORT_CONTRACT_FILES:
        text = (ROOT / relative).read_text(encoding="utf-8")
        checked_path = "standalone/helpers/report.py" in text
        checked_import = "standalone.helpers.report" in text
        if not (checked_path or checked_import) and relative != "standalone/00-reference.md":
            errors.append(f"missing checked report helper path: {relative}")
    inventory = (ROOT / "standalone/2-inventory.md").read_text(encoding="utf-8")
    launch = "python3 standalone/helpers/inventory.py --source <mdns|blu-handoff> --out standalone/out"
    if launch not in inventory:
        errors.append("Prompt 2 checked inventory launch command is missing")
    configure = (ROOT / "standalone/3-configure.md").read_text(encoding="utf-8")
    if "CONFIGURE_CONTRACT_VERSION = 6" not in configure:
        errors.append("missing configure contract version 6")
    if "CONFIGURE_CONTRACT_VERSION = 5" in configure:
        errors.append("stale configure contract version 5")
    document = (ROOT / "standalone/4-document.md").read_text(encoding="utf-8")
    if "DOCUMENT_CONTRACT_VERSION = 5" not in document:
        errors.append("missing document contract version 5")
    if "DOCUMENT_CONTRACT_VERSION = 4" in document:
        errors.append("stale document contract version 4")


def run_markdownlint(errors: list[str]) -> None:
    executable = shutil.which("npx")
    if not executable:
        errors.append("npx is required for the maintainer Markdown check")
        return
    result = subprocess.run(
        [executable, "--yes", "markdownlint-cli2@0.23.2"],
        cwd=ROOT,
        check=False,
    )
    if result.returncode:
        errors.append(f"markdownlint-cli2 failed with exit code {result.returncode}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-markdownlint",
        action="store_true",
        help="run offline checks only",
    )
    args = parser.parse_args()
    errors: list[str] = []
    check_required(errors)
    check_json(errors)
    check_markdown_links(errors)
    check_python(errors)
    check_stale_paths(errors)
    check_report_contract(errors)
    if not args.skip_markdownlint:
        run_markdownlint(errors)
    if errors:
        print("Repository check failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print("Repository check passed; no device access was used.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
