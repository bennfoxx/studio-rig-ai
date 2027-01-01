"""Pure-Python stdlib OSC 1.0 codec and AbletonOSC UDP client."""

from __future__ import annotations

import errno
import socket
import struct
import threading
import time
from collections.abc import Sequence
from typing import Any

OSCArg = int | float | str | bool | None


def _encode_osc_string(value: str) -> bytes:
    """Encode an ASCII/UTF-8 string as null-terminated, 4-byte padded OSC bytes."""
    if "\x00" in value:
        raise ValueError(f"OSC string must not contain null bytes: {value!r}")
    raw = value.encode("utf-8") + b"\x00"
    pad = (-len(raw)) % 4
    return raw + (b"\x00" * pad)


def _decode_osc_string(data: bytes, offset: int) -> tuple[str, int]:
    """Decode a null-terminated, 4-byte padded OSC string starting at offset."""
    if offset >= len(data):
        raise ValueError("Truncated OSC packet while reading string")
    end = data.find(b"\x00", offset)
    if end == -1:
        raise ValueError("Unterminated OSC string")
    text = data[offset:end].decode("utf-8")
    next_offset = end + 1
    next_offset += (-next_offset) % 4
    if next_offset > len(data):
        raise ValueError("Truncated OSC string padding")
    return text, next_offset


def encode_osc_message(address: str, args: Sequence[OSCArg] = ()) -> bytes:
    """Encode a single OSC 1.0 message using typetags `,ifs` (bools become int32 0/1)."""
    if not isinstance(address, str) or not address.startswith("/"):
        raise ValueError(f"OSC address must be a string starting with '/': {address!r}")

    typetags = [","]
    payload = bytearray()

    for arg in args:
        if isinstance(arg, bool):
            typetags.append("i")
            payload.extend(struct.pack("!i", 1 if arg else 0))
        elif isinstance(arg, int):
            if not (-(2**31) <= arg <= 2**31 - 1):
                raise ValueError(f"OSC int32 out of range: {arg}")
            typetags.append("i")
            payload.extend(struct.pack("!i", arg))
        elif isinstance(arg, float):
            typetags.append("f")
            payload.extend(struct.pack("!f", arg))
        elif isinstance(arg, str):
            typetags.append("s")
            payload.extend(_encode_osc_string(arg))
        elif arg is None:
            typetags.append("N")
        else:
            raise TypeError(f"Unsupported OSC argument type {type(arg).__name__}: {arg!r}")

    return _encode_osc_string(address) + _encode_osc_string("".join(typetags)) + bytes(payload)


def decode_osc_packet(data: bytes) -> tuple[str, list[Any]]:
    """Decode a single OSC 1.0 message packet into (address, args)."""
    if not data:
        raise ValueError("Empty OSC packet")
    if data.startswith(b"#bundle\x00"):
        raise ValueError("OSC bundles are not supported by decode_osc_packet")

    address, offset = _decode_osc_string(data, 0)
    if not address.startswith("/"):
        raise ValueError(f"Decoded OSC address must start with '/': {address!r}")

    if offset >= len(data):
        return address, []

    typetag_str, offset = _decode_osc_string(data, offset)
    if not typetag_str.startswith(","):
        raise ValueError(f"Invalid OSC typetag string: {typetag_str!r}")

    args: list[Any] = []
    for tag in typetag_str[1:]:
        if tag == "i":
            if offset + 4 > len(data):
                raise ValueError("Truncated OSC int32 argument")
            (val,) = struct.unpack_from("!i", data, offset)
            args.append(val)
            offset += 4
        elif tag == "f":
            if offset + 4 > len(data):
                raise ValueError("Truncated OSC float32 argument")
            (val,) = struct.unpack_from("!f", data, offset)
            args.append(val)
            offset += 4
        elif tag == "s":
            val, offset = _decode_osc_string(data, offset)
            args.append(val)
        elif tag == "T":
            args.append(True)
        elif tag == "F":
            args.append(False)
        elif tag == "N":
            args.append(None)
        elif tag == "h":
            if offset + 8 > len(data):
                raise ValueError("Truncated OSC int64 argument")
            (val,) = struct.unpack_from("!q", data, offset)
            args.append(val)
            offset += 8
        elif tag == "d":
            if offset + 8 > len(data):
                raise ValueError("Truncated OSC float64 argument")
            (val,) = struct.unpack_from("!d", data, offset)
            args.append(val)
            offset += 8
        elif tag == "b":
            if offset + 4 > len(data):
                raise ValueError("Truncated OSC blob length")
            (blob_len,) = struct.unpack_from("!i", data, offset)
            offset += 4
            if blob_len < 0 or offset + blob_len > len(data):
                raise ValueError("Invalid OSC blob length")
            args.append(data[offset : offset + blob_len])
            offset += blob_len
            offset += (-offset) % 4
            if offset > len(data):
                raise ValueError("Truncated OSC blob padding")
        else:
            raise ValueError(f"Unsupported OSC typetag: {tag!r}")

    return address, args


def _drain_socket(sock: socket.socket) -> None:
    """Drain stale buffered UDP packets from a bound reply socket."""
    prev_timeout = sock.gettimeout()
    try:
        sock.setblocking(False)
        for _ in range(256):
            try:
                sock.recvfrom(65535)
            except (BlockingIOError, InterruptedError):
                break
            except OSError:
                break
    finally:
        sock.settimeout(prev_timeout)


def _query_match_key(address: str, args: Sequence[Any]) -> tuple[Any, ...]:
    """Compute a demux key matching AbletonOSC's reply prefix convention."""
    if address.startswith(("/live/track/get/", "/live/scene/get/")):
        if args and not isinstance(args[0], bool) and isinstance(args[0], int):
            return (address, int(args[0]))
    elif address.startswith(("/live/clip_slot/get/", "/live/clip/get/")):
        if (
            len(args) >= 2
            and not isinstance(args[0], bool)
            and not isinstance(args[1], bool)
            and isinstance(args[0], int)
            and isinstance(args[1], int)
        ):
            return (address, int(args[0]), int(args[1]))
    return (address,)


def _reply_match_key(reply_address: str, reply_args: Sequence[Any]) -> tuple[Any, ...]:
    """Compute the demux key from an incoming AbletonOSC reply packet."""
    return _query_match_key(reply_address, reply_args)


class AbletonOSCClient:
    """Lightweight UDP client for AbletonOSC (default 127.0.0.1:11000 / reply 11001)."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 11000,
        reply_port: int = 11001,
        dry_run: bool = False,
    ) -> None:
        self.host = host
        self.port = int(port)
        self.reply_port = int(reply_port)
        self.dry_run = bool(dry_run)
        self.last_osc_error: str | None = None
        self._query_lock = threading.Lock()

    def _bind_reply_host(self) -> str:
        return "127.0.0.1" if self.host in ("127.0.0.1", "localhost") else ""

    def _bind_reply_socket(self) -> tuple[socket.socket, int]:
        bind_host = self._bind_reply_host()
        preferred_port = 0 if self.reply_port == self.port else self.reply_port
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((bind_host, preferred_port))
        except OSError as bind_err:
            if preferred_port != 0 and bind_err.errno in (errno.EADDRINUSE, errno.EACCES):
                sock.bind((bind_host, 0))
            else:
                sock.close()
                raise
        bound_port = int(sock.getsockname()[1])
        if preferred_port != 0 and bound_port == preferred_port:
            _drain_socket(sock)
        return sock, bound_port

    def send(self, address: str, args: Sequence[OSCArg] | None = None) -> dict[str, Any]:
        """Encode and transmit one OSC message over UDP without waiting for a reply."""
        arg_list = list(args or [])
        packet = encode_osc_message(address, arg_list)

        if self.dry_run:
            return {
                "sent": False,
                "dry_run": True,
                "address": address,
                "args": arg_list,
                "bytes": len(packet),
                "error": None,
            }

        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.sendto(packet, (self.host, self.port))
            return {
                "sent": True,
                "dry_run": False,
                "address": address,
                "args": arg_list,
                "bytes": len(packet),
                "error": None,
            }
        except OSError as exc:
            return {
                "sent": False,
                "dry_run": False,
                "address": address,
                "args": arg_list,
                "bytes": len(packet),
                "error": str(exc),
            }

    def query(
        self,
        address: str,
        args: Sequence[OSCArg] | None = None,
        timeout: float = 0.45,
    ) -> dict[str, Any]:
        """Send an OSC query and wait up to ``timeout`` seconds for a matching reply packet."""
        arg_list = list(args or [])
        packet = encode_osc_message(address, arg_list)

        if self.dry_run:
            return {
                "ok": False,
                "dry_run": True,
                "address": address,
                "args": arg_list,
                "reply_address": None,
                "reply": [],
                "bytes": len(packet),
                "error": "dry_run",
            }

        deadline = time.monotonic() + max(0.01, float(timeout))
        allow_wildcard = "*" in address
        expected_key = _query_match_key(address, arg_list)

        with self._query_lock:
            try:
                sock, _ = self._bind_reply_socket()
                with sock:
                    sock.sendto(packet, (self.host, self.port))
                    while True:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise TimeoutError("timed out waiting for matching OSC reply")
                        sock.settimeout(remaining)
                        reply_bytes, _ = sock.recvfrom(65535)
                        reply_address, reply_args = decode_osc_packet(reply_bytes)
                        if reply_address == "/live/error":
                            err_msg = str(reply_args[0]) if reply_args else "AbletonOSC error"
                            self.last_osc_error = err_msg
                            return {
                                "ok": False,
                                "dry_run": False,
                                "address": address,
                                "args": arg_list,
                                "reply_address": "/live/error",
                                "reply": reply_args,
                                "bytes": len(packet),
                                "error": f"ableton_osc_error: {err_msg}",
                            }
                        if allow_wildcard or _reply_match_key(reply_address, reply_args) == expected_key:
                            return {
                                "ok": True,
                                "dry_run": False,
                                "address": address,
                                "args": arg_list,
                                "reply_address": reply_address,
                                "reply": reply_args,
                                "bytes": len(packet),
                                "error": None,
                            }
                        # Ignore stale buffered packets from prior timed-out queries.
            except TimeoutError:
                return {
                    "ok": False,
                    "dry_run": False,
                    "address": address,
                    "args": arg_list,
                    "reply_address": None,
                    "reply": [],
                    "bytes": len(packet),
                    "error": "timeout",
                }
            except (OSError, ValueError) as exc:
                return {
                    "ok": False,
                    "dry_run": False,
                    "address": address,
                    "args": arg_list,
                    "reply_address": None,
                    "reply": [],
                    "bytes": len(packet),
                    "error": str(exc),
                }

    def query_batch(
        self,
        queries: Sequence[tuple[str, Sequence[OSCArg]]],
        timeout: float = 0.55,
    ) -> list[dict[str, Any]]:
        """Send multiple OSC queries in one burst and demux replies in input order."""
        if not queries:
            return []

        encoded: list[tuple[str, list[OSCArg], bytes, tuple[Any, ...]]] = []
        results: list[dict[str, Any]] = []
        for address, raw_args in queries:
            arg_list = list(raw_args or [])
            packet = encode_osc_message(address, arg_list)
            key = _query_match_key(address, arg_list)
            encoded.append((address, arg_list, packet, key))
            results.append(
                {
                    "ok": False,
                    "dry_run": self.dry_run,
                    "address": address,
                    "args": arg_list,
                    "reply_address": None,
                    "reply": [],
                    "bytes": len(packet),
                    "error": "dry_run" if self.dry_run else "timeout",
                }
            )

        if self.dry_run:
            return results

        pending: dict[tuple[Any, ...], list[int]] = {}
        for idx, (_, _, _, key) in enumerate(encoded):
            pending.setdefault(key, []).append(idx)
        remaining_count = len(encoded)
        deadline = time.monotonic() + max(0.02, float(timeout))
        batch_error: str | None = None

        with self._query_lock:
            try:
                sock, _ = self._bind_reply_socket()
                with sock:
                    for _, _, packet, _ in encoded:
                        sock.sendto(packet, (self.host, self.port))
                    while remaining_count > 0:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            break
                        sock.settimeout(remaining)
                        try:
                            reply_bytes, _ = sock.recvfrom(65535)
                        except TimeoutError:
                            break
                        try:
                            reply_address, reply_args = decode_osc_packet(reply_bytes)
                        except ValueError:
                            continue
                        if reply_address == "/live/error":
                            err_msg = str(reply_args[0]) if reply_args else "AbletonOSC error"
                            self.last_osc_error = err_msg
                            batch_error = f"ableton_osc_error: {err_msg}"
                            continue
                        rkey = _reply_match_key(reply_address, reply_args)
                        queue = pending.get(rkey)
                        if queue:
                            idx = queue.pop(0)
                            if not queue:
                                pending.pop(rkey, None)
                            remaining_count -= 1
                            results[idx]["ok"] = True
                            results[idx]["reply_address"] = reply_address
                            results[idx]["reply"] = reply_args
                            results[idx]["error"] = None
            except OSError as exc:
                for res in results:
                    if not res["ok"]:
                        res["error"] = str(exc)
                return results

        if batch_error:
            for res in results:
                if not res["ok"] and res["error"] == "timeout":
                    res["error"] = batch_error
        return results

    def ping(self, timeout: float = 0.45) -> dict[str, Any]:
        """Probe AbletonOSC reachability via ``/live/application/get/version``."""
        if self.dry_run:
            return {
                "reachable": False,
                "version": None,
                "host": self.host,
                "port": self.port,
                "dry_run": True,
                "last_osc_error": self.last_osc_error,
            }

        res = self.query("/live/application/get/version", timeout=timeout)
        if not res["ok"]:
            return {
                "reachable": False,
                "version": None,
                "host": self.host,
                "port": self.port,
                "dry_run": False,
                "error": res.get("error"),
                "last_osc_error": self.last_osc_error,
            }

        reply = res.get("reply") or []
        version: str | None = ".".join(str(part) for part in reply) if reply else "unknown"
        return {
            "reachable": True,
            "version": version,
            "host": self.host,
            "port": self.port,
            "dry_run": False,
            "last_osc_error": self.last_osc_error,
        }

    def test_ping(self, timeout: float = 0.5) -> dict[str, Any]:
        """Trigger AbletonOSC ``/live/test`` banner and verify ``get/version`` reply."""
        if self.dry_run:
            return {
                "ok": False,
                "reachable": False,
                "test_ok": False,
                "version": None,
                "dry_run": True,
                "error": "dry_run",
            }
        t_res = self.query("/live/test", timeout=timeout)
        p_res = self.ping(timeout=timeout)
        reachable = bool(p_res.get("reachable") or t_res.get("ok"))
        return {
            "ok": reachable,
            "reachable": reachable,
            "test_ok": bool(t_res.get("ok")),
            "version": p_res.get("version"),
            "host": self.host,
            "port": self.port,
            "dry_run": False,
            "error": None if reachable else (t_res.get("error") or p_res.get("error")),
            "last_osc_error": self.last_osc_error,
        }
