"""Pure-Python stdlib OSC 1.0 codec and AbletonOSC UDP client."""

from __future__ import annotations

import errno
import socket
import struct
import threading
import time
from collections.abc import Sequence
from typing import Any

OSCArg = int | float | str | bool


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
        self._query_lock = threading.Lock()

    def _bind_reply_host(self) -> str:
        return "127.0.0.1" if self.host in ("127.0.0.1", "localhost") else ""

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
        timeout: float = 0.35,
    ) -> dict[str, Any]:
        """Send an OSC query and wait up to ``timeout`` seconds for a single reply packet."""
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

        bind_host = self._bind_reply_host()
        preferred_port = 0 if self.reply_port == self.port else self.reply_port
        deadline = time.monotonic() + max(0.01, float(timeout))
        allow_wildcard = "*" in address

        with self._query_lock:
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    try:
                        sock.bind((bind_host, preferred_port))
                    except OSError as bind_err:
                        if preferred_port != 0 and bind_err.errno in (errno.EADDRINUSE, errno.EACCES):
                            sock.bind((bind_host, 0))
                        else:
                            raise

                    sock.sendto(packet, (self.host, self.port))
                    while True:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise TimeoutError("timed out waiting for matching OSC reply")
                        sock.settimeout(remaining)
                        reply_bytes, _ = sock.recvfrom(65535)
                        reply_address, reply_args = decode_osc_packet(reply_bytes)
                        if allow_wildcard or reply_address == address:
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

    def ping(self, timeout: float = 0.3) -> dict[str, Any]:
        """Probe AbletonOSC reachability via ``/live/application/get/version``."""
        if self.dry_run:
            return {
                "reachable": False,
                "version": None,
                "host": self.host,
                "port": self.port,
                "dry_run": True,
            }

        res = self.query("/live/application/get/version", timeout=timeout)
        if not res["ok"]:
            return {
                "reachable": False,
                "version": None,
                "host": self.host,
                "port": self.port,
                "dry_run": False,
            }

        reply = res.get("reply") or []
        version: str | None = ".".join(str(part) for part in reply) if reply else "unknown"
        return {
            "reachable": True,
            "version": version,
            "host": self.host,
            "port": self.port,
            "dry_run": False,
        }
