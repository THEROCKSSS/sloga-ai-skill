#!/usr/bin/env python3
"""sloga_ws.py - listen to the Sloga events WebSocket with zero dependencies.

Sloga's event server speaks the Revolt/Stoat event protocol:

    client -> {"type": "Authenticate", "token": "<bot or session token>"}
    server -> {"type": "Authenticated"}
    server -> {"type": "Ready", "users": [...], "servers": [...], "channels": [...], ...}
    server -> {"type": "Message", ...}, {"type": "InteractionCreate", ...}, ...

Two rules that matter:

* **The server never pings you.** Send ``Ping`` every 10-30 seconds and treat a
  missing ``Pong`` as a dead socket, or your bot stays "online" while nothing is
  listening.
* **Bots get everything they can see**; ``Subscribe`` has no effect for them.

This file implements just enough of RFC 6455 (the WebSocket wire format) to
connect, authenticate, keep alive and print events, using only the standard
library. That keeps the skill runnable on a bare machine.

Usage
-----
    sloga_ws.py                       # print every event as one JSON line
    sloga_ws.py --events Message,InteractionCreate
    sloga_ws.py --seconds 60 --out events.jsonl
    sloga_ws.py --raw                 # also print Authenticated / Pong

Environment: SLOGA_BOT_TOKEN or SLOGA_SESSION_TOKEN, SLOGA_WS_URL
(default ``wss://app.sloga.gg/ws``).
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import select
import socket
import ssl
import struct
import sys
import time
import urllib.parse
from typing import Iterator

DEFAULT_WS = "wss://app.sloga.gg/ws"
PING_INTERVAL = 20.0


# ---------------------------------------------------------------------------
# Minimal RFC 6455 client
# ---------------------------------------------------------------------------


class WebSocket:
    OP_CONT, OP_TEXT, OP_BINARY = 0x0, 0x1, 0x2
    OP_CLOSE, OP_PING, OP_PONG = 0x8, 0x9, 0xA

    def __init__(self, url: str, user_agent: str = "sloga-ai-skill/1.0",
                 timeout: float = 30.0):
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme not in ("ws", "wss"):
            raise ValueError(f"not a websocket url: {url}")
        self.secure = parsed.scheme == "wss"
        self.host = parsed.hostname or ""
        self.port = parsed.port or (443 if self.secure else 80)
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query

        raw = socket.create_connection((self.host, self.port), timeout=timeout)
        if self.secure:
            ctx = ssl.create_default_context()
            raw = ctx.wrap_socket(raw, server_hostname=self.host)
        raw.settimeout(timeout)
        self.sock = raw
        self._buf = b""
        self._closed = False
        self._handshake(path, user_agent)

    # -- handshake ---------------------------------------------------------

    def _handshake(self, path: str, user_agent: str) -> None:
        key = base64.b64encode(os.urandom(16)).decode()
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {self.host}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            f"User-Agent: {user_agent}\r\n"
            "\r\n"
        )
        self.sock.sendall(request.encode())

        response = b""
        while b"\r\n\r\n" not in response:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("server closed during handshake")
            response += chunk
        head, _, rest = response.partition(b"\r\n\r\n")
        self._buf = rest
        status = head.split(b"\r\n", 1)[0].decode("latin-1")
        if "101" not in status:
            raise ConnectionError(f"websocket upgrade refused: {status}")

    # -- framing -----------------------------------------------------------

    def _send(self, opcode: int, payload: bytes = b"") -> None:
        header = bytearray([0x80 | opcode])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 1 << 16:
            header.append(0x80 | 126)
            header += struct.pack("!H", length)
        else:
            header.append(0x80 | 127)
            header += struct.pack("!Q", length)
        mask = os.urandom(4)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def send_json(self, obj: dict) -> None:
        self._send(self.OP_TEXT, json.dumps(obj).encode())

    def _fill(self, deadline: float | None) -> bool:
        """Read more bytes into the buffer. False on timeout."""
        pending = self.sock.pending() if self.secure else 0
        if not pending:
            timeout = 1.0
            if deadline is not None:
                timeout = max(0.0, min(1.0, deadline - time.monotonic()))
            ready, _, _ = select.select([self.sock], [], [], timeout)
            if not ready:
                return False
        chunk = self.sock.recv(65536)
        if not chunk:
            raise ConnectionError("server closed the connection")
        self._buf += chunk
        return True

    def _next_frame(self, deadline: float | None):
        while True:
            buf = self._buf
            if len(buf) >= 2:
                b0, b1 = buf[0], buf[1]
                fin = bool(b0 & 0x80)
                opcode = b0 & 0x0F
                masked = bool(b1 & 0x80)
                length = b1 & 0x7F
                offset = 2
                if length == 126:
                    if len(buf) < 4:
                        self._fill(deadline)
                        continue
                    length = struct.unpack("!H", buf[2:4])[0]
                    offset = 4
                elif length == 127:
                    if len(buf) < 10:
                        self._fill(deadline)
                        continue
                    length = struct.unpack("!Q", buf[2:10])[0]
                    offset = 10
                mask_key = b""
                if masked:
                    if len(buf) < offset + 4:
                        self._fill(deadline)
                        continue
                    mask_key = buf[offset:offset + 4]
                    offset += 4
                if len(buf) < offset + length:
                    if not self._fill(deadline):
                        return None
                    continue
                payload = buf[offset:offset + length]
                if masked:
                    payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
                self._buf = buf[offset + length:]
                return fin, opcode, payload

            if not self._fill(deadline):
                return None

    def events(self, deadline: float | None = None,
               ping_interval: float = PING_INTERVAL) -> Iterator[dict]:
        """Yield decoded JSON events, answering control frames as needed."""
        fragments = bytearray()
        last_ping = time.monotonic()

        while not self._closed:
            frame = self._next_frame(deadline)
            if frame is None:
                if deadline is not None and time.monotonic() >= deadline:
                    return
                now = time.monotonic()
                if now - last_ping >= ping_interval:
                    self.send_json({"type": "Ping", "data": int(now)})
                    last_ping = now
                continue

            fin, opcode, payload = frame
            if opcode == self.OP_PING:
                self._send(self.OP_PONG, payload)
                continue
            if opcode == self.OP_PONG:
                continue
            if opcode == self.OP_CLOSE:
                self._closed = True
                return
            if opcode in (self.OP_TEXT, self.OP_BINARY):
                fragments = bytearray(payload)
            elif opcode == self.OP_CONT:
                fragments += payload
            else:
                continue

            if fin and fragments:
                try:
                    yield json.loads(fragments.decode("utf-8"))
                except json.JSONDecodeError:
                    yield {"type": "_unparsed", "raw": fragments.decode("utf-8", "replace")}
                fragments = bytearray()

    def close(self) -> None:
        if self._closed:
            return
        try:
            self._send(self.OP_CLOSE, struct.pack("!H", 1000))
        except OSError:
            pass
        self._closed = True
        try:
            self.sock.close()
        except OSError:
            pass


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def resolve_token() -> str:
    token = os.environ.get("SLOGA_BOT_TOKEN") or os.environ.get("SLOGA_SESSION_TOKEN")
    if not token:
        raise SystemExit("set SLOGA_BOT_TOKEN or SLOGA_SESSION_TOKEN")
    return token


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Listen to Sloga events.")
    ap.add_argument("--url", default=os.environ.get("SLOGA_WS_URL", DEFAULT_WS))
    ap.add_argument("--events", help="comma-separated event types to print")
    ap.add_argument("--seconds", type=float, help="stop after N seconds")
    ap.add_argument("--out", help="append JSON lines to this file")
    ap.add_argument("--raw", action="store_true",
                    help="also print Authenticated / Pong / Ready summary")
    args = ap.parse_args(argv)

    wanted = {e.strip() for e in args.events.split(",")} if args.events else None
    deadline = time.monotonic() + args.seconds if args.seconds else None

    ws = WebSocket(args.url)
    out = open(args.out, "a", encoding="utf-8") if args.out else None
    try:
        ws.send_json({"type": "Authenticate", "token": resolve_token()})
        for event in ws.events(deadline):
            kind = event.get("type", "?")
            if args.raw and kind in ("Authenticated", "Pong"):
                sys.stdout.write(json.dumps({"type": kind}) + "\n")
                sys.stdout.flush()
                continue
            if kind == "Ready" and args.raw:
                summary = {
                    "type": "Ready",
                    "users": len(event.get("users") or []),
                    "servers": len(event.get("servers") or []),
                    "channels": len(event.get("channels") or []),
                    "servers_list": [
                        {"id": s.get("_id"), "name": s.get("name")}
                        for s in event.get("servers") or []
                    ],
                }
                sys.stdout.write(json.dumps(summary) + "\n")
                sys.stdout.flush()
            if wanted and kind not in wanted:
                continue
            line = json.dumps(event, ensure_ascii=False)
            if out:
                out.write(line + "\n")
                out.flush()
            if kind in ("Error", "Authenticated") or (wanted and kind in wanted):
                print(line, flush=True)
            elif not wanted and not args.raw:
                print(line, flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        ws.close()
        if out:
            out.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
