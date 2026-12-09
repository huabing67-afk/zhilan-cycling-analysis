"""v0.2 enhancements: conservative lap repair, dynamics and explicit short-gap sensitivity."""

import math


def balance(raw, summary=True):
    if not isinstance(raw, int):
        return None
    mask, flag, scale = (0x3FFF, 0x8000, 100) if summary else (0x7F, 0x80, 1)
    v = (raw & mask) / scale
    if not 0 <= v <= 100:
        return None
    right = v if raw & flag else 100 - v
    return {"left_pct": round(100 - right, 2), "right_pct": round(right, 2)}


def dynamics(r):
    out = {
        k: r[k]
        for k in (
            "avg_left_pco",
            "avg_right_pco",
            "avg_temperature",
            "max_temperature",
            "total_training_effect",
            "total_anaerobic_training_effect",
        )
        if isinstance(r.get(k), (int, float)) and math.isfinite(r[k])
    }
    b = balance(r.get("left_right_balance"))
    if b:
        out["power_balance"] = b
    return out


def repair_laps(messages, timestamp):
    result = []
    notes = []
    laps = messages.get("lap_mesgs", [])
    for i, lap in enumerate(laps):
        a = dict(lap)
        start = a.get("start_time")
        end = a.get("timestamp")
        elapsed = a.get("total_elapsed_time")
        if (
            start is not None
            and isinstance(elapsed, (int, float))
            and math.isfinite(elapsed)
            and elapsed > 0
        ):
            s = timestamp(start)
            expected = s + elapsed
            nxt = laps[i + 1].get("start_time") if i + 1 < len(laps) else None
            if nxt is not None and expected > timestamp(nxt) + 2:
                notes.append(
                    {"lap": i + 1, "status": "conflicting_elapsed_and_next_start"}
                )
                a.pop("timestamp", None)
            elif end is None or abs(timestamp(end) - expected) > 2:
                a["timestamp"] = expected
                notes.append(
                    {"lap": i + 1, "status": "reconstructed_from_start_plus_elapsed"}
                )
        result.append(a)
    return {**messages, "lap_mesgs": result}, notes


def interpolate_short(rows, events, max_gap=3):
    """Only fill absent timestamps between observed samples, never missing fields or pauses."""
    if not 1 <= max_gap <= 5:
        raise ValueError("max_gap must be 1..5 seconds")
    out = []
    count = 0
    j = 0
    active = True
    for i, a in enumerate(rows):
        out.append(a)
        while j < len(events) and events[j][0] <= a["t"]:
            active = events[j][1]
            j += 1
        if i + 1 == len(rows):
            break
        b = rows[i + 1]
        dt = b["t"] - a["t"]
        if (
            not active
            or (j < len(events) and events[j][0] <= b["t"])
            or not 1 < dt <= max_gap
            or not float(dt).is_integer()
        ):
            continue
        for k in range(1, int(dt)):
            r = {"t": a["t"] + k}
            for f in ("power", "heart_rate", "cadence", "speed"):
                if f in a and f in b:
                    r[f] = a[f] + (b[f] - a[f]) * k / dt
            out.append(r)
            count += 1
    return out, count
