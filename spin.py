#!/usr/bin/env python3
"""Spin Worlds: reads the bike and shows the ride.

  python3 spin.py          on the Raspberry Pi, with the reed switch and heart rate strap
  python  spin.py --fake   on any computer, with a pretend rider

Then open http://localhost:8080  (setup page: http://localhost:8080/setup)
"""
import argparse, asyncio, collections, json, math, random, re, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from store import Problem, Store

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config.json"
DEFAULTS = {
    "reed_gpio": 17,         # GPIO 17 is physical pin 11
    "flywheel_ratio": 4.0,   # flywheel turns for one turn of the pedals (measure it on the setup page)
    "magnets": 1,            # magnets on the flywheel, evenly spaced
    "heart_strap": "",       # Bluetooth address of your strap; blank means use the first one found
}


def load_config():
    c = dict(DEFAULTS)
    try:
        c.update(json.loads(CONFIG.read_text()))
    except FileNotFoundError:
        pass
    except ValueError:
        print("config.json is not readable, using the standard settings")
    return c


class Wheel:
    """Turns magnet pulses into rpm, ignoring the double clicks a reed switch can make."""
    MIN_GAP = 0.045   # nobody spins a flywheel faster than this between pulses
    STOPPED = 2.5     # seconds without a pulse that count as stopped

    def __init__(self, magnets=1):
        self.lock = threading.Lock()
        self.magnets = max(1, int(magnets))
        self.gaps = collections.deque(maxlen=8)
        self.last = None
        self.total = 0
        self.ignored = 0
        self.skipped = 0

    def pulse(self, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            if self.last is None or now - self.last > self.STOPPED:
                self.gaps.clear(); self.last = now; self.total += 1; self.skipped = 0
                return
            gap = now - self.last
            # a heavy flywheel can't triple its speed in one turn, so a very short gap is a double click
            too_soon = gap < (self.MIN_GAP if self.gaps else 0.15) or (self.gaps and gap < 0.35 * self.gaps[-1] and self.skipped < 1)
            if too_soon:
                self.ignored += 1; self.skipped += 1
                return
            self.skipped = 0
            self.gaps.append(gap); self.last = now; self.total += 1

    def rpm(self, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            if self.last is None or not self.gaps:
                return 0.0
            idle = now - self.last
            if idle > self.STOPPED:
                return 0.0
            used, span = 0, 0.0
            for g in reversed(self.gaps):       # average about the last second
                used += 1; span += g
                if span >= 0.9:
                    break
            per = span / used
            return 60.0 / max(per, idle) / self.magnets   # slows down smoothly between late pulses


class State:
    def __init__(self, cfg):
        self.cfg = cfg
        self.wheel = Wheel(cfg["magnets"])
        self.bpm = 0
        self.bpm_at = 0.0
        self.heart = "Not started"
        self.straps = []
        self.sensor = "Not started"
        self.sensor_ok = False
        self.closed = False
        self.fake = False
        self.target = (80, 92)

    def snapshot(self):
        fly = self.wheel.rpm()
        fresh = time.monotonic() - self.bpm_at < 6
        return {"rpm": round(fly / float(self.cfg["flywheel_ratio"]), 1), "flywheel": round(fly, 1),
                "pulses": self.wheel.total, "ignored": self.wheel.ignored, "closed": self.closed,
                "bpm": self.bpm if fresh else 0, "heart": self.heart, "straps": self.straps,
                "sensor": self.sensor, "sensor_ok": self.sensor_ok, "fake": self.fake,
                "magnets": self.wheel.magnets, "ratio": self.cfg["flywheel_ratio"], "strap": self.cfg["heart_strap"]}


# ---------------------------------------------------------------- reed switch
def start_reed(state):
    try:
        from gpiozero import DigitalInputDevice
        dev = DigitalInputDevice(int(state.cfg["reed_gpio"]), pull_up=True)
    except Exception as e:
        state.sensor = f"Speed sensor problem: {e}"
        print(state.sensor)
        return None

    def on():
        state.closed = True
        state.wheel.pulse()

    def off():
        state.closed = False
    dev.when_activated = on
    dev.when_deactivated = off
    state.sensor, state.sensor_ok = "Speed sensor ready", True
    return dev


# ---------------------------------------------------------------- heart rate strap
HR_SERVICE = "0000180d-0000-1000-8000-00805f9b34fb"
HR_VALUE = "00002a37-0000-1000-8000-00805f9b34fb"


def parse_heart(data):
    """Standard Bluetooth heart rate message: first bit says if the number is one byte or two."""
    if len(data) < 2:
        return 0
    if data[0] & 1:
        return int.from_bytes(data[1:3], "little") if len(data) >= 3 else 0
    return data[1]


async def heart_loop(state):
    from bleak import BleakClient, BleakScanner
    while True:
        try:
            state.heart = "Looking for a heart rate strap"
            found = await BleakScanner.discover(timeout=6, return_adv=True, service_uuids=[HR_SERVICE])
            hits = [(a.rssi or -999, d.address, d.name or a.local_name or "Heart rate strap")
                    for d, a in found.values() if HR_SERVICE in [u.lower() for u in a.service_uuids]]
            hits.sort(reverse=True)
            state.straps = [{"address": h[1], "name": h[2]} for h in hits]
            want = state.cfg["heart_strap"].upper()
            pick = next((h for h in hits if not want or h[1].upper() == want), None)
            if not pick:
                await asyncio.sleep(3)
                continue
            gone = asyncio.Event()
            state.heart = f"Connecting to {pick[2]}"
            async with BleakClient(pick[1], disconnected_callback=lambda _: gone.set()) as client:
                def got(_, data):
                    v = parse_heart(data)
                    if 25 <= v <= 240:
                        state.bpm, state.bpm_at = v, time.monotonic()
                await client.start_notify(HR_VALUE, got)
                state.heart = f"Connected to {pick[2]}"
                while not gone.is_set():
                    try:
                        await asyncio.wait_for(gone.wait(), 1)
                    except asyncio.TimeoutError:
                        pass
                    now = state.cfg["heart_strap"].upper()
                    if now and now != pick[1].upper():
                        break          # a different strap was chosen on the setup page
        except Exception as e:
            state.heart = f"Heart rate problem: {e or type(e).__name__}"
            print(state.heart)
            await asyncio.sleep(5)


def start_heart(state):
    try:
        import bleak  # noqa: F401
    except ImportError:
        state.heart = "Heart rate is off (run setup.sh to install it)"
        return
    threading.Thread(target=lambda: asyncio.run(heart_loop(state)), daemon=True).start()


# ---------------------------------------------------------------- pretend rider
def fake_rider(state):
    state.fake = True
    state.sensor, state.sensor_ok, state.heart = "Pretend speed sensor", True, "Pretend heart rate strap"
    cad, hr, t0, turn, prev = 0.0, 88.0, time.monotonic(), 0.0, time.monotonic()
    while True:
        time.sleep(0.004)
        now = time.monotonic(); d = now - prev; prev = now; t = now - t0
        lo, hi = state.target
        want = (lo + hi) / 2 + 3 * math.sin(t * .35) + (-14 if 40 < t % 60 < 46 else 0)
        cad += (want - cad) * min(1, d * .8)
        turn += cad * float(state.cfg["flywheel_ratio"]) / 60 * d * state.wheel.magnets
        if turn >= 1:
            turn -= 1
            state.wheel.pulse()
            if random.random() < .15:         # copy the double click of a real reed switch
                time.sleep(.012); state.wheel.pulse()
        hr += (70 + cad * .85 - hr) * d * .04
        state.bpm, state.bpm_at = round(hr), now


# ---------------------------------------------------------------- web pages
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript"}


def handler(state, store):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def reply(self, body, kind="application/json", code=200):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)

        def ours(self):
            """Only answer pages opened on this computer."""
            if (self.headers.get("Host") or "").split(":")[0] in ("localhost", "127.0.0.1"):
                return True
            self.reply({"error": "not allowed"}, code=403)
            return False

        def do_GET(self):
            if not self.ours():
                return
            link = urlsplit(self.path)
            path, q = link.path, {k: v[0] for k, v in parse_qs(link.query).items()}
            try:
                data = {"/api/riders": lambda: store.riders(),
                        "/api/workouts": lambda: store.workouts(),
                        "/api/rides": lambda: store.rides(q.get("rider")),
                        "/api/ride": lambda: store.ride(q.get("rider"), q.get("id"))}.get(path)
                if data:
                    return self.reply(data())
            except Problem as e:
                return self.reply({"error": str(e)}, code=404)
            if path == "/api/live":
                self.close_connection = True
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                try:
                    while True:
                        self.wfile.write(b"data: " + json.dumps(state.snapshot()).encode() + b"\n\n")
                        self.wfile.flush()
                        time.sleep(.1)
                except OSError:
                    return
            name = {"/": "home.html", "/ride": "index.html", "/setup": "setup.html"}.get(path, path.lstrip("/"))
            if not re.fullmatch(r"[\w.-]+", name) or not (HERE / "app" / name).is_file():
                return self.reply({"error": "not found"}, code=404)
            f = HERE / "app" / name
            self.reply(f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"))

        def do_POST(self):
            # only our own pages may change settings
            if not self.ours():
                return
            if self.headers.get("Content-Type") != "application/json":
                return self.reply({"error": "json only"}, code=415)
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 <= size <= 2_000_000:
                    self.close_connection = True
                    return self.reply({"error": "too big"}, code=413)
                d = json.loads(self.rfile.read(size) or b"{}")
                save = {"/api/riders": store.save_rider, "/api/rides": store.save_ride, "/api/workouts": store.save_workout,
                        "/api/riders/remove": lambda d: store.remove_rider(d["id"]),
                        "/api/rides/remove": lambda d: store.remove_ride(d["rider"], d["id"]),
                        "/api/workouts/remove": lambda d: store.remove_workout(d["id"])}.get(self.path)
                if save:
                    return self.reply(save(d) or {"ok": True})
                if self.path == "/api/target":
                    state.target = (float(d["lo"]), float(d["hi"]))
                elif self.path == "/api/config":
                    if "flywheel_ratio" in d:
                        r = float(d["flywheel_ratio"])
                        if not .5 <= r <= 15:
                            return self.reply({"error": "That ratio looks wrong. Try counting again."}, code=400)
                        state.cfg["flywheel_ratio"] = round(r, 3)
                    if "heart_strap" in d:
                        state.cfg["heart_strap"] = str(d["heart_strap"])[:64]
                    if not state.fake:      # practice runs never change your real settings
                        CONFIG.write_text(json.dumps(state.cfg, indent=2) + "\n")
                else:
                    return self.reply({"error": "not found"}, code=404)
            except Problem as e:
                return self.reply({"error": str(e)}, code=400)
            except OSError as e:
                print(f"Could not save: {e}")
                return self.reply({"error": "The Pi couldn't save that. Its memory card may be full."}, code=500)
            except (ValueError, KeyError, TypeError, AttributeError):
                return self.reply({"error": "bad request"}, code=400)
            self.reply({"ok": True, "config": state.cfg})
    return H


class Server(ThreadingHTTPServer):
    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], OSError):   # a page closing early is normal
            super().handle_error(request, address)


def main():
    ap = argparse.ArgumentParser(description="Spin Worlds")
    ap.add_argument("--fake", action="store_true", help="use a pretend rider instead of the sensors")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--open", action="store_true", help="open the ride in your browser")
    a = ap.parse_args()
    state = State(load_config())
    try:
        srv = Server(("127.0.0.1", a.port), handler(state, Store(HERE / ("practice" if a.fake else "data"))))
    except OSError:
        sys.exit(f"Port {a.port} is busy. Spin Worlds may already be running.")
    srv.daemon_threads = True
    keep = None
    if a.fake:
        threading.Thread(target=fake_rider, args=(state,), daemon=True).start()
    else:
        keep = start_reed(state)
        start_heart(state)
    url = f"http://localhost:{a.port}"
    print(f"Spin Worlds is running.\n  Ride:  {url}\n  Setup: {url}/setup\nPress Ctrl+C to stop.")
    if a.open:
        import webbrowser
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if keep:
            keep.close()


if __name__ == "__main__":
    main()
