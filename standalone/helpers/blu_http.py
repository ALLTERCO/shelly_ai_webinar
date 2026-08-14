from __future__ import annotations

import http.client
import ipaddress
import json
import threading
import time
from typing import Any

from blu_rpc import RpcFailure


class AssistantHttpRpc:
    """Direct IPv4 HTTP RPC transport for an identity-verified BLU Assistant."""

    transport_name = "assistant_http"

    def __init__(
        self, ipv4: str, *, source: str = "blu_commission", port: int = 80
    ) -> None:
        address = ipaddress.IPv4Address(ipv4)
        if address.is_unspecified:
            raise ValueError("Assistant IPv4 is unspecified")
        self.ipv4 = str(address)
        self.source = source
        self.port = int(port)
        self._next_id = 1
        self._id_lock = threading.Lock()

    def _allocate_id(self) -> int:
        with self._id_lock:
            rpc_id = self._next_id
            self._next_id += 1
            return rpc_id

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None,
        timeout_s: float,
        rpc_id: int,
    ) -> tuple[Any, float]:
        started = time.monotonic()
        connection = http.client.HTTPConnection(self.ipv4, self.port, timeout=timeout_s)
        try:
            headers = {"Accept": "application/json"}
            if body is not None:
                headers["Content-Type"] = "application/json"
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            raw = response.read(1_000_001)
            duration = time.monotonic() - started
            if len(raw) > 1_000_000:
                raise RpcFailure("protocol", "HTTP response too large", rpc_id, duration)
            if not 200 <= response.status < 300:
                raise RpcFailure(
                    "http_status", f"HTTP {response.status}", rpc_id, duration,
                    response.status,
                )
            try:
                value = json.loads(raw.decode("utf-8"))
            except Exception as exc:
                raise RpcFailure("protocol", "invalid HTTP JSON", rpc_id, duration) from exc
            return value, duration
        except RpcFailure:
            raise
        except Exception as exc:
            raise RpcFailure(
                "http_transport", str(exc), rpc_id, time.monotonic() - started
            ) from exc
        finally:
            connection.close()

    def get_identity(self, *, timeout_s: float = 5.0) -> tuple[dict[str, Any], float]:
        value, duration = self._request(
            "GET", "/shelly", body=None, timeout_s=timeout_s, rpc_id=0
        )
        if not isinstance(value, dict) or not isinstance(value.get("id"), str):
            raise RpcFailure("protocol", "invalid Assistant identity", 0, duration)
        return value, duration

    def call(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        timeout_s: float = 8.0,
    ) -> tuple[int, Any, float]:
        rpc_id = self._allocate_id()
        request = {
            "id": rpc_id,
            "src": self.source,
            "method": method,
            "params": params or {},
        }
        body = json.dumps(
            request, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        value, duration = self._request(
            "POST", "/rpc", body=body, timeout_s=timeout_s, rpc_id=rpc_id
        )
        if not isinstance(value, dict) or value.get("id") != rpc_id:
            raise RpcFailure("protocol", "HTTP RPC ID mismatch", rpc_id, duration)
        if isinstance(value.get("error"), dict):
            error = value["error"]
            code = error.get("code") if isinstance(error.get("code"), int) else None
            raise RpcFailure(
                "rpc_error", str(error.get("message") or "RPC error"),
                rpc_id, duration, code,
            )
        if "result" not in value:
            raise RpcFailure("protocol", "missing HTTP RPC result", rpc_id, duration)
        return rpc_id, value["result"], duration
