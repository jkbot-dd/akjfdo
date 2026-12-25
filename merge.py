#!/usr/bin/env python3
import json
import math
import os
import re
from datetime import datetime, timezone

STATE_FILE = "ip_state.json"
OUTPUT_FILE = "汇总-优选ip.txt"
SOURCES = [
    ("B.txt", 1.0),
    ("J.txt", 1.0),
    ("C.txt", 1.0),
]
HALF_LIFE_HOURS = 24.0
LAMBDA = math.log(2) / HALF_LIFE_HOURS

SPEED_RE = re.compile(
    r"([0-9]+(?:\.[0-9]+)?)\s*(TB/s|GB/s|MB/s|KB/s|Gbps|Mbps|Kbps|B/s)",
    re.IGNORECASE,
)
TIME_RE = re.compile(r"@(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?Z?)")

UNIT_TO_MBS = {
    "tb/s": 1024 * 1024,
    "gb/s": 1024.0,
    "mb/s": 1.0,
    "kb/s": 1.0 / 1024,
    "b/s": 1.0 / (1024 * 1024),
    "gbps": 1000.0 / 8,
    "mbps": 1.0 / 8,
    "kbps": 1.0 / 8000,
}


def parse_speed(note: str) -> float:
    m = SPEED_RE.search(note or "")
    if not m:
        return 0.0
    val = float(m.group(1))
    unit = m.group(2).lower()
    return val * UNIT_TO_MBS.get(unit, 1.0)


def parse_time(note: str):
    m = TIME_RE.search(note or "")
    if not m:
        return None
    s = m.group(1).replace(" ", "T")
    if not s.endswith("Z"):
        s += "Z"
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2, sort_keys=True)


def main():
    now = datetime.now(timezone.utc)
    state = load_state()
    candidates = {}

    for fname, weight in SOURCES:
        if not os.path.exists(fname):
            continue
        with open(fname, encoding="utf-8", errors="ignore") as f:
            for raw in f:
                line = raw.rstrip("\r\n").rstrip()
                if not line or line.startswith("#"):
                    continue
                if "#" in line:
                    addr, note = line.split("#", 1)
                else:
                    addr, note = line, ""
                addr = addr.strip()
                if not addr:
                    continue

                speed = parse_speed(note)
                t = parse_time(note)

                if t is None:
                    hist = state.get(addr)
                    if hist and abs(hist.get("speed", -1) - speed) < 1e-9:
                        t = datetime.fromisoformat(hist["ts"])
                    else:
                        t = now

                rec = {
                    "addr": addr,
                    "note": note,
                    "speed": speed,
                    "ts": t,
                    "source": fname,
                    "weight": weight,
                }

                prev = candidates.get(addr)
                if prev is None or (rec["ts"], rec["speed"], rec["weight"]) > (
                    prev["ts"],
                    prev["speed"],
                    prev["weight"],
                ):
                    candidates[addr] = rec

    for addr, rec in candidates.items():
        old = state.get(addr, {})
        state[addr] = {
            "speed": rec["speed"],
            "ts": rec["ts"].isoformat(),
            "note": rec["note"],
            "source": rec["source"],
            "count": old.get("count", 0) + 1,
        }
    save_state(state)

    max_speed = max((r["speed"] for r in candidates.values()), default=1.0) or 1.0
    scored = []
    for r in candidates.values():
        age_h = max(0.0, (now - r["ts"]).total_seconds() / 3600.0)
        freshness = math.exp(-LAMBDA * age_h)
        speed_score = math.log1p(r["speed"]) / math.log1p(max_speed)
        score = speed_score * freshness * r["weight"]
        scored.append((score, r["speed"], -age_h, r))

    scored.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        for _, _, _, r in scored:
            if r["note"]:
                f.write(f'{r["addr"]}#{r["note"]}\n')
            else:
                f.write(f'{r["addr"]}\n')

    print(f"total={len(scored)}, max_speed={max_speed:.2f} MB/s")
    for s, sp, neg_age, r in scored[:10]:
        print(f"{s:.4f}  {sp:8.2f}MB/s  age={-neg_age:6.2f}h  {r['addr']}#{r['note']}")


if __name__ == "__main__":
    main()
