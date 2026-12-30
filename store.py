"""Riders, saved rides and custom workouts, kept as small files in the data folder on this computer."""
import json, os, re, threading, time
from pathlib import Path

ID = re.compile(r"[a-z0-9]{4,24}")
COLORS = ["#ffd36b", "#7cc4ff", "#a5ec8e", "#ff9d7a", "#d5b3ff", "#7fe3d4"]


class Problem(ValueError):
    """Something the person at the screen can fix."""


def new_id():
    return format(int(time.time() * 1000), "x") + os.urandom(2).hex()


def check_id(v):
    if not isinstance(v, str) or not ID.fullmatch(v):
        raise Problem("That link is out of date. Go back to the start screen.")
    return v


def number(v, lo, hi, what):
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise Problem(f"{what} needs to be a number.")
    if not lo <= v <= hi:                      # also turns away NaN
        raise Problem(f"{what} should be between {lo:g} and {hi:g}.")
    return v


def text(v, n, what):
    v = " ".join(str(v or "").split())[:n]
    if not v:
        raise Problem(f"{what} needs a name.")
    return v


class Store:
    def __init__(self, folder):
        self.dir = Path(folder)
        self.lock = threading.RLock()
        self.cache = {}

    # ---- files
    def read(self, path, default):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default
        except ValueError:
            # keep the damaged file for a look later instead of writing over it
            path.replace(path.with_name(f"{path.name}.damaged-{int(time.time())}"))
            print(f"{path} could not be read and was set aside")
            return default

    def write(self, path, data):
        """Write beside the old file and swap, so a power cut can't leave half a file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    def trash(self, path):
        if path.exists():
            bin_ = self.dir / "removed"
            bin_.mkdir(parents=True, exist_ok=True)
            path.replace(bin_ / f"{int(time.time())}-{path.name}")

    # ---- riders
    def riders(self):
        with self.lock:
            return self.read(self.dir / "riders.json", [])

    def rider(self, rid):
        r = next((r for r in self.riders() if r["id"] == rid), None)
        if not r:
            raise Problem("That rider isn't here any more.")
        return r

    def save_rider(self, d):
        with self.lock:
            all_ = self.riders()
            r = {"name": text(d.get("name"), 24, "The rider"),
                 "weight_lb": round(number(d["weight_lb"], 50, 500, "Weight"), 1) if d.get("weight_lb") else None,
                 "birth_year": int(number(d["birth_year"], 1900, time.localtime().tm_year - 5, "Birth year")) if d.get("birth_year") else None,
                 "formula": d.get("formula") if d.get("formula") in ("male", "female") else "average"}
            if d.get("id"):
                old = next((x for x in all_ if x["id"] == d["id"]), None)
                if not old:
                    raise Problem("That rider isn't here any more.")
                old.update(r)
                r = old
            else:
                if len(all_) >= 24:
                    raise Problem("There's room for 24 riders. Remove one first.")
                used = [x["color"] for x in all_]
                r = {"id": new_id(), "color": min(COLORS, key=used.count), **r}
                all_.append(r)
            self.write(self.dir / "riders.json", all_)
            return r

    def remove_rider(self, rid):
        with self.lock:
            self.rider(check_id(rid))
            self.write(self.dir / "riders.json", [r for r in self.riders() if r["id"] != rid])
            self.trash(self.dir / "rides" / rid)

    # ---- rides
    def save_ride(self, d):
        rider, rid = check_id(d.get("rider")), check_id(d.get("id"))
        n = lambda k, hi: round(number(d.get(k) or 0, 0, hi, "A ride number"), 2)
        samples = d.get("samples")
        if not isinstance(samples, list) or len(samples) > 20000:
            raise Problem("That ride couldn't be read.")
        clean = []
        for s in samples:
            if not isinstance(s, list) or len(s) != 5:
                raise Problem("That ride couldn't be read.")
            clean.append([round(number(v or 0, 0, 1e6, "A ride number"), 1) for v in s])
        ride = {"id": rid, "start": int(number(d.get("start"), 1e12, 1e14, "The start time")),
                "workout": text(d.get("workout") or "Ride", 40, "The workout"), "world": str(d.get("world") or "")[:12],
                "finished": bool(d.get("finished")), "seconds": n("seconds", 86400), "miles": n("miles", 1000),
                "calories": n("calories", 20000), "avg_mph": n("avg_mph", 100), "max_mph": n("max_mph", 100),
                "avg_rpm": n("avg_rpm", 300), "avg_bpm": n("avg_bpm", 250), "max_bpm": n("max_bpm", 250)}
        race = d.get("race")
        if isinstance(race, dict):
            ride["race"] = {"place": int(number(race.get("place"), 1, 99, "Place")), "of": int(number(race.get("of"), 1, 99, "Riders")),
                            "level": str(race.get("level") or "")[:8]}
        with self.lock:
            self.rider(rider)
            self.write(self.dir / "rides" / rider / f"{rid}.json", {**ride, "samples": clean})
        return ride

    def rides(self, rider):
        """Totals for each ride, oldest first, without the second-by-second detail."""
        out = []
        with self.lock:
            self.rider(check_id(rider))
            for p in sorted((self.dir / "rides" / rider).glob("*.json")):
                mark = p.stat().st_mtime_ns
                hit = self.cache.get(p)
                if not hit or hit[0] != mark:
                    r = self.read(p, None)
                    if not r:
                        continue
                    r.pop("samples", None)
                    hit = self.cache[p] = (mark, r)
                out.append(hit[1])
        return sorted(out, key=lambda r: r["start"])

    def ride(self, rider, rid):
        r = self.read(self.dir / "rides" / check_id(rider) / f"{check_id(rid)}.json", None)
        if not r:
            raise Problem("That ride isn't here any more.")
        return r

    def remove_ride(self, rider, rid):
        with self.lock:
            self.trash(self.dir / "rides" / check_id(rider) / f"{check_id(rid)}.json")

    # ---- workouts
    def workouts(self):
        with self.lock:
            return self.read(self.dir / "workouts.json", [])

    def save_workout(self, d):
        blocks, total, count = [], 0, 0
        for b in d.get("blocks") or []:
            times, steps = int(number(b.get("times", 1), 1, 30, "Repeats")), []
            for s in b.get("steps") or []:
                lo, hi = (int(number(s.get(k), 40, 130, "Pedal speed")) for k in ("lo", "hi"))
                steps.append({"name": text(s.get("name"), 22, "Every step"),
                              "sec": int(number(s.get("sec"), 5, 3600, "Step time in seconds")),
                              "ten": int(number(s.get("ten"), 1, 10, "Tension")),
                              "lo": min(lo, hi), "hi": max(lo, hi), "up": bool(s.get("up")),
                              "road": s.get("road") if s.get("road") in ("climb", "down") else "flat"})
            if steps:
                blocks.append({"times": times, "steps": steps})
                total += times * sum(s["sec"] for s in steps)
                count += times * len(steps)
        if count < 2 or total < 60:
            raise Problem("A workout needs at least two steps and one minute.")
        if total > 3 * 3600 or count > 300:
            raise Problem("That's too long. Keep it under 3 hours and 300 steps.")
        w = {"name": text(d.get("name"), 32, "The workout"), "blocks": blocks, "seconds": total}
        with self.lock:
            all_ = self.workouts()
            old = next((x for x in all_ if x["id"] == d.get("id")), None)
            if old:
                old.update(w)
                w = old
            else:
                w = {"id": new_id(), **w}
                all_.append(w)
            self.write(self.dir / "workouts.json", all_)
        return w

    def remove_workout(self, wid):
        with self.lock:
            all_ = self.workouts()
            gone = [w for w in all_ if w["id"] == check_id(wid)]
            if gone:
                self.write(self.dir / "removed" / f"{int(time.time())}-workout.json", gone[0])
                self.write(self.dir / "workouts.json", [w for w in all_ if w["id"] != wid])
