#!/usr/bin/env python3
"""Bounded read-only Shelly HTTP RPC transport used by standalone inventory."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
import re
import subprocess
import threading
import time
from typing import Any
from urllib.parse import urlsplit


RPC_CONTRACT_VERSION = 4
CONNECT_TIMEOUT_S = 1.5
TOTAL_TIMEOUT_S = 6
RETRYABLE_CURL_CODES = {7, 18, 52, 56}
REDACTED_KEYS = {
    "password", "passwd", "jwt", "jti", "cloud_key", "cloudkey",
    "qr_code", "manual_code", "setup_code", "passcode",
}
META = "\n__SHELLY_CURL_META__"


@dataclass(frozen=True)
class RpcResult:
    state: str
    result: Any = None
    http_status: int | None = None
    rpc_error: dict[str, Any] | None = None
    reason: str = ""
    remote_ip: str | None = None
    scheme: str = "http"

    @property
    def fetched(self) -> bool:
        return self.state == "fetched"


def redact(value: Any) -> Any:
    """Recursively remove known secret-bearing values before persistence."""
    if isinstance(value, dict):
        return {
            str(key): "[redacted]" if str(key).casefold() in REDACTED_KEYS else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def _bounded(value: Any, limit: int = 240) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", str(value)).strip()
    return text[:limit]


def _curl_config(password: str | None) -> bytes:
    if not password:
        return b""
    if any(char in password for char in "\r\n\x00"):
        raise ValueError("password contains an unsupported control character")
    escaped = password.replace("\\", "\\\\").replace('"', '\\"')
    return f'user = "admin:{escaped}"\nanyauth\n'.encode()


def _decode_output(stdout: bytes) -> tuple[bytes, int, str | None, str | None]:
    marker = META.encode()
    position = stdout.rfind(marker)
    if position < 0:
        raise ValueError("curl response metadata missing")
    body = stdout[:position]
    fields = stdout[position + len(marker):].decode("utf-8", "replace").split("\t")
    if len(fields) != 3 or not fields[0].isdigit():
        raise ValueError("curl response metadata invalid")
    return body, int(fields[0]), fields[1] or None, fields[2] or None


def _redirected_url(target: str, redirect: str | None) -> str | None:
    if not redirect:
        return None
    parsed = urlsplit(redirect)
    expected = target.casefold().rstrip(".")
    if parsed.scheme != "https" or (parsed.hostname or "").casefold().rstrip(".") != expected:
        return None
    if parsed.username or parsed.password:
        return None
    return redirect


class ShellyRpc:
    """Run curl with global concurrency, IPv4, bounded retry and redaction."""

    def __init__(self, password: str | None = None, max_requests: int = 16) -> None:
        self.password = password or None
        self._limit = threading.BoundedSemaphore(max_requests)
        self._curl = "curl.exe" if os.name == "nt" else "curl"

    def _request(
        self,
        target: str,
        path: str,
        payload: dict[str, Any] | None,
        *,
        authenticated: bool,
    ) -> RpcResult:
        url = f"http://{target}{path}"
        for attempt in range(2):
            result = self._run_curl(url, target, payload, authenticated, insecure=False)
            if result.state != "redirect":
                if result.state == "retryable" and attempt == 0:
                    time.sleep(0.25)
                    continue
                return result
            secure = _redirected_url(target, result.reason)
            if not secure:
                return RpcResult(
                    "failed", http_status=result.http_status,
                    reason="redirect did not preserve the exact target over HTTPS",
                    remote_ip=result.remote_ip,
                )
            return self._run_curl(secure, target, payload, authenticated, insecure=True)
        return RpcResult("failed", reason="read failed")

    def _run_curl(
        self,
        url: str,
        target: str,
        payload: dict[str, Any] | None,
        authenticated: bool,
        *,
        insecure: bool,
    ) -> RpcResult:
        args = [
            self._curl, "-sS", "-4", "--connect-timeout", str(CONNECT_TIMEOUT_S),
            "--max-time", str(TOTAL_TIMEOUT_S), "--config", "-", "--output", "-",
            "--write-out", META + "%{http_code}\t%{remote_ip}\t%{redirect_url}",
        ]
        if insecure:
            args.append("-k")
        if payload is not None:
            args.extend([
                "-H", "Content-Type: application/json", "--data-binary",
                json.dumps(payload, separators=(",", ":")),
            ])
        args.append(url)
        config = _curl_config(self.password if authenticated else None)
        try:
            with self._limit:
                completed = subprocess.run(
                    args,
                    input=config,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    check=False,
                    timeout=TOTAL_TIMEOUT_S + 1,
                )
        except subprocess.TimeoutExpired:
            return RpcResult("failed", reason="local request deadline exceeded")
        except OSError as exc:
            return RpcResult("failed", reason=f"curl could not start: {_bounded(exc)}")
        if completed.returncode:
            reason = _bounded(completed.stderr.decode("utf-8", "replace"))
            state = "retryable" if completed.returncode in RETRYABLE_CURL_CODES else "failed"
            if completed.returncode == 28:
                reason = "request timed out"
            return RpcResult(state, reason=reason or f"curl exit {completed.returncode}")
        try:
            body, status, remote_ip, redirect = _decode_output(completed.stdout)
        except ValueError as exc:
            return RpcResult("failed", reason=str(exc))
        scheme = "https" if insecure else "http"
        if status in {301, 302, 307, 308}:
            return RpcResult(
                "redirect", http_status=status, reason=redirect or "",
                remote_ip=remote_ip, scheme=scheme,
            )
        if status == 401:
            return RpcResult("bad-password", http_status=status, reason="HTTP 401", remote_ip=remote_ip, scheme=scheme)
        if status == 429:
            return RpcResult("throttled", http_status=status, reason="HTTP 429", remote_ip=remote_ip, scheme=scheme)
        if not 200 <= status < 300:
            return RpcResult("failed", http_status=status, reason=f"HTTP {status}", remote_ip=remote_ip, scheme=scheme)
        try:
            decoded = json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return RpcResult("error", http_status=status, reason="invalid JSON response", remote_ip=remote_ip, scheme=scheme)
        if isinstance(decoded, dict) and "error" in decoded:
            error = decoded.get("error") if isinstance(decoded.get("error"), dict) else {}
            code = error.get("code") if isinstance(error.get("code"), int) else None
            state = "unsupported" if code == -32601 else "error"
            rpc_error = {"code": code, "message": _bounded(error.get("message", "RPC error"))}
            return RpcResult(state, http_status=status, rpc_error=rpc_error, reason=rpc_error["message"], remote_ip=remote_ip, scheme=scheme)
        if payload is not None:
            if not isinstance(decoded, dict) or decoded.get("id") != 1 or "result" not in decoded:
                return RpcResult(
                    "error", http_status=status,
                    reason="invalid JSON-RPC success envelope",
                    remote_ip=remote_ip, scheme=scheme,
                )
            result = decoded["result"]
        else:
            result = decoded
        return RpcResult("fetched", redact(result), status, remote_ip=remote_ip, scheme=scheme)

    def identity(self, target: str) -> RpcResult:
        return self._request(target, "/rpc/Shelly.GetDeviceInfo", None, authenticated=False)

    def call(self, target: str, method: str, params: dict[str, Any] | None = None) -> RpcResult:
        if not (method.startswith("Shelly.Get") or method.startswith("Shelly.List")):
            raise ValueError(f"read-only method rejected: {method}")
        payload = {"id": 1, "method": method, "params": params or {}}
        return self._request(target, "/rpc", payload, authenticated=True)
