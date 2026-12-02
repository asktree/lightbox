"""Domibox: KM16 knob -> web page -> Lovense Domi 2 (Web Bluetooth).

This process reads the KM16 and streams knob events to the page with
Server-Sent Events. The page connects to the Domi itself, because Web
Bluetooth runs in the browser. macOS lets this process read the KM16 over
ssh (shared HID open). It does not let a ssh process use Bluetooth.

  .venv/bin/python web.py      then open http://localhost:8766 on hearth

Web Bluetooth needs a secure context, so open the page as localhost on the
computer next to the Domi.

Knob 3 sends F19 (up) / F18 (down); VIA keymap set 2026-10-28. Volume
up/down (old keymap) also count. Keys 1-4 pick a pattern. Any other
key = stop.
"""
import ctypes
import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import hid

# hidapi seizes devices on macOS by default, and a keyboard cannot be
# seized. Open shared so the OS still sees the keys.
ctypes.CDLL(hid.__file__).hid_darwin_set_open_exclusive(0)

PORT = 8766
PAGE = Path(__file__).with_name("index.html")
# 2.4G dongle, then the pad on its own USB-C cable.
KM16_IDS = [(0x56D, 0xC077), (0x28E9, 0x3145)]
KEY_UP, KEY_DOWN = 0x6E, 0x6D  # F19, F18
VOL_UP, VOL_DOWN = 0xE9, 0xEA  # consumer page
# Top row keys 1-4 pick a pattern.
PATTERN_KEYS = {0x1E: 1, 0x1F: 2, 0x20: 3, 0x21: 4}

clients: list[queue.Queue] = []
clients_lock = threading.Lock()
km16_state = {"connected": False}


def broadcast(event: dict):
    with clients_lock:
        for q in clients:
            q.put(event)


def open_km16():
    devs, seen = [], set()
    for v, p in KM16_IDS:
        for d in hid.enumerate(v, p):
            if d["path"] in seen or d["usage_page"] >= 0xFF00:
                continue
            seen.add(d["path"])
            h = hid.device()
            h.open_path(d["path"])
            h.set_nonblocking(True)
            devs.append((v, h))
    return devs


def bits(data: bytes, base: int = 0) -> set[int]:
    return {base + i * 8 + b for i, byte in enumerate(data) for b in range(8) if byte >> b & 1}


def parse(vid: int, r: bytes):
    """("keys", usages) or ("consumer", usage) or None.

    Report layouts come from the two report descriptors:
    cable  (0x28E9): 06 = mods + NKRO bitmap, 04 = consumer, 02 = mouse
    dongle (0x056D): 02 = keyboard bitmap,   03 = consumer, 05 = mouse
    Both: interface 0 = boot keyboard (8 bytes, no report id)."""
    if len(r) == 8:
        return "keys", {k for k in r[2:] if k}
    rid = r[0]
    if vid == 0x28E9:
        if rid == 0x06:
            return "keys", bits(r[1:2], 0xE0) | bits(r[2:])
        if rid == 0x04:
            return "consumer", r[1] | r[2] << 8
    else:
        if rid == 0x02:
            return "keys", bits(r[1:])
        if rid == 0x03:
            return "consumer", r[1] | r[2] << 8
    return None


def key_event(k: int) -> dict:
    if k == KEY_UP:
        return {"type": "up"}
    if k == KEY_DOWN:
        return {"type": "down"}
    if k in PATTERN_KEYS:
        return {"type": "pattern", "n": PATTERN_KEYS[k]}
    return {"type": "stop", "key": k}


def hid_loop():
    devs, held = [], set()
    while True:
        if not devs:
            try:
                devs = open_km16()
            except OSError:
                devs = []
            if devs:
                km16_state["connected"] = True
                broadcast({"type": "km16", "connected": True})
            else:
                time.sleep(0.5)
                continue
        try:
            for vid, h in devs:
                while r := h.read(64):
                    got = parse(vid, bytes(r))
                    if got is None:
                        continue
                    kind, val = got
                    if kind == "consumer":
                        if val == VOL_UP:
                            broadcast({"type": "up"})
                        elif val == VOL_DOWN:
                            broadcast({"type": "down"})
                        continue
                    for k in val - held:
                        broadcast(key_event(k))
                    held = val
        except OSError:
            for _, h in devs:
                h.close()
            devs, held = [], set()
            km16_state["connected"] = False
            broadcast({"type": "km16", "connected": False})
            broadcast({"type": "stop", "reason": "km16 gone"})
        time.sleep(0.003)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            q: queue.Queue = queue.Queue()
            with clients_lock:
                clients.append(q)
            q.put({"type": "km16", "connected": km16_state["connected"]})
            try:
                while True:
                    try:
                        ev = q.get(timeout=10)
                        self.wfile.write(f"data: {json.dumps(ev)}\n\n".encode())
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
            except OSError:
                pass
            finally:
                with clients_lock:
                    clients.remove(q)
        elif self.path in ("/", "/index.html"):
            body = PAGE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)


if __name__ == "__main__":
    threading.Thread(target=hid_loop, daemon=True).start()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.daemon_threads = True
    print(f"domibox on http://localhost:{PORT}", flush=True)
    server.serve_forever()
