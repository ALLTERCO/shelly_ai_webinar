from __future__ import annotations

import json
import queue
import threading
import time
import zlib
from dataclasses import dataclass
from typing import Any

import serial


@dataclass
class RpcFailure(Exception):
    layer: str
    message: str
    rpc_id: int
    duration_s: float
    code: int | None = None

    def __str__(self) -> str:
        prefix = f"{self.code}: " if self.code is not None else ""
        return f"{prefix}{self.message}"


class SerialRpc:
    """Small pyserial JSON-RPC transport for a Shelly BLU Assistant."""

    transport_name = "assistant_serial"

    def __init__(self, port: str, *, baudrate: int = 115200) -> None:
        self.serial = serial.Serial(
            port=port,
            baudrate=baudrate,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=0.1,
            write_timeout=2.0,
            xonxoff=False,
            rtscts=False,
            dsrdtr=False,
        )
        self.serial.reset_input_buffer()
        self._next_id = 2
        self._id_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._pending: dict[int, queue.Queue[object]] = {}
        self._pending_lock = threading.Lock()
        self._closed = threading.Event()
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    @staticmethod
    def frame(request: dict[str, Any]) -> bytes:
        body = json.dumps(
            request, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        crc = f"{zlib.crc32(body) & 0xFFFFFFFF:08x}".encode("ascii")
        return body + crc + b"\n"

    @staticmethod
    def decode_line(line: bytes) -> dict[str, Any] | None:
        raw = line.rstrip(b"\r\n")
        if not raw.lstrip().startswith(b"{"):
            return None
        text = raw.decode("utf-8")
        value, end = json.JSONDecoder().raw_decode(text)
        if not isinstance(value, dict):
            return None
        body = text[:end].encode("utf-8")
        tail = text[end:].strip()
        if tail:
            if len(tail) != 8 or any(c not in "0123456789abcdefABCDEF" for c in tail):
                raise ValueError("invalid response suffix")
            expected = f"{zlib.crc32(body) & 0xFFFFFFFF:08x}"
            if tail.lower() != expected:
                raise ValueError("response CRC mismatch")
        return value

    def _allocate_id(self) -> int:
        with self._id_lock:
            rpc_id = self._next_id
            self._next_id += 1
            return rpc_id

    def _read_loop(self) -> None:
        buffer = bytearray()
        while not self._closed.is_set():
            try:
                chunk = self.serial.read(self.serial.in_waiting or 1)
                if not chunk:
                    continue
                buffer.extend(chunk)
                while b"\n" in buffer:
                    raw, _, remainder = buffer.partition(b"\n")
                    buffer[:] = remainder
                    self._route_line(raw)
            except Exception as exc:
                if self._closed.is_set():
                    return
                self._fail_all(exc)
                return

    def _route_line(self, line: bytes) -> None:
        try:
            response = self.decode_line(line)
        except Exception as exc:
            self._fail_all(exc)
            return
        if response is None or not isinstance(response.get("id"), int):
            return
        rpc_id = response["id"]
        with self._pending_lock:
            waiter = self._pending.pop(rpc_id, None)
        if waiter is not None:
            waiter.put(response)

    def _fail_all(self, exc: Exception) -> None:
        with self._pending_lock:
            pending, self._pending = self._pending, {}
        for waiter in pending.values():
            waiter.put(exc)

    def call(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        timeout_s: float = 8.0,
    ) -> tuple[int, Any, float]:
        rpc_id = self._allocate_id()
        request = {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "method": method,
            "params": params or {},
        }
        waiter: queue.Queue[object] = queue.Queue(maxsize=1)
        with self._pending_lock:
            self._pending[rpc_id] = waiter

        started = time.monotonic()
        try:
            payload = self.frame(request)
            with self._write_lock:
                written = self.serial.write(payload)
                if written != len(payload):
                    raise OSError(f"short serial write: {written}/{len(payload)}")
                self.serial.flush()
            try:
                response = waiter.get(timeout=timeout_s)
            except queue.Empty as exc:
                raise RpcFailure(
                    "local_timeout", "response deadline expired", rpc_id,
                    time.monotonic() - started,
                ) from exc
            if isinstance(response, Exception):
                raise response
            if not isinstance(response, dict):
                raise ValueError("invalid response")
            duration = time.monotonic() - started
            if isinstance(response.get("error"), dict):
                error = response["error"]
                code = error.get("code") if isinstance(error.get("code"), int) else None
                message = str(error.get("message") or "RPC error")
                raise RpcFailure("rpc_error", message, rpc_id, duration, code)
            if "result" not in response:
                raise RpcFailure("protocol", "missing result", rpc_id, duration)
            return rpc_id, response["result"], duration
        except RpcFailure:
            raise
        except Exception as exc:
            raise RpcFailure(
                "transport", str(exc), rpc_id, time.monotonic() - started
            ) from exc
        finally:
            with self._pending_lock:
                self._pending.pop(rpc_id, None)

    def close(self) -> None:
        if self._closed.is_set():
            return
        self._closed.set()
        self._fail_all(RuntimeError("serial closed"))
        self.serial.close()
        self._reader.join(timeout=1.0)

    def __enter__(self) -> "SerialRpc":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
