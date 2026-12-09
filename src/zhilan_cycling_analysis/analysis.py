"""Local FIT analysis. No network access or upload of activity data."""

from __future__ import annotations

import math
import statistics
from datetime import datetime, timezone

from .diagnostics import dynamics, interpolate_short, repair_laps

SCHEMA_VERSION = 1
FIELDS = ("power", "heart_rate", "cadence", "speed", "distance")
DURATIONS = (1, 5, 10, 30, 60, 180, 300, 480, 720, 1200, 1800, 3600, 7200)
SESSION_FIELDS = (
    "sport",
    "sub_sport",
    "total_timer_time",
    "total_elapsed_time",
    "total_distance",
    "avg_power",
    "max_power",
    "normalized_power",
    "training_stress_score",
    "intensity_factor",
    "avg_heart_rate",
    "max_heart_rate",
    "avg_cadence",
    "max_cadence",
    "total_work",
    "total_ascent",
    "total_descent",
    "threshold_power",
)


def number(v):
    try:
        v = float(v)
        return v if math.isfinite(v) and v >= 0 else None
    except (ValueError, TypeError):
        return None


def device_fields(message):
    # Numeric FIT fields only. Never copy arbitrary text from message dictionaries.
    output = {
        key: message[key]
        for key in SESSION_FIELDS
        if type(message.get(key)) in (int, float) and math.isfinite(message[key])
    }
    if message.get("sport") == "cycling":
        output["sport"] = "cycling"
    return output


def timestamp(v):
    if isinstance(v, datetime):
        return (
            v.replace(tzinfo=timezone.utc).timestamp()
            if v.tzinfo is None
            else v.timestamp()
        )
    if isinstance(v, (int, float)):
        return float(v)  # Numeric timestamps use Unix seconds.
    try:
        return float(v)
    except (TypeError, ValueError):
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return timestamp(d)


def rows_from_messages(messages):
    records = {}
    for r in messages.get("record_mesgs", []):
        if r.get("timestamp") is None:
            continue
        t = timestamp(r["timestamp"])
        if not math.isfinite(t):
            continue
        row = records.setdefault(t, {"t": t})
        for k in FIELDS:
            v = number(r.get(k))
            if k == "speed":
                enhanced = number(r.get("enhanced_speed"))
                if enhanced is not None:
                    v = enhanced
            if v is not None:
                row[k] = v
    return sorted(records.values(), key=lambda r: r["t"])


def timer_events(messages):
    out = []
    for e in messages.get("event_mesgs", []):
        if e.get("event") != "timer" or e.get("timestamp") is None:
            continue
        typ = str(e.get("event_type", ""))
        if typ == "start" or typ.startswith("stop"):
            out.append((timestamp(e["timestamp"]), typ == "start"))
    return sorted(out, key=lambda x: x[0])


def segments(rows, events=()):
    """Split at pauses and non-1s sampling. Never zero-fill or interpolate gaps."""
    out, cur, j, active, last = [], [], 0, True, None
    for r in rows:
        t = r["t"]
        boundary = False
        while j < len(events) and events[j][0] <= t:
            active = events[j][1]
            j += 1
            boundary = True
        if boundary or (last is not None and abs(t - last - 1) > 1e-6) or not active:
            if cur:
                out.append(cur)
                cur = []
        if active:
            cur.append(r)
        last = t
    if cur:
        out.append(cur)
    return out


def valid_runs(segs, key):
    for seg in segs:
        run = []
        for row in seg:
            v = row.get(key)
            if v is None:
                if run:
                    yield run
                    run = []
            else:
                run.append(v)
        if run:
            yield run


def mean(xs):
    return statistics.fmean(xs) if xs else None


def roll_windows(run, n):
    if len(run) < n:
        return
    s = sum(run[:n])
    yield s / n
    for i in range(n, len(run)):
        s += run[i] - run[i - n]
        yield s / n


def power_metrics(segs, ftp=None, timer_seconds=None):
    runs = list(valid_runs(segs, "power"))
    p = [v for run in runs for v in run]
    n = len(p)
    active = sum(map(len, segs))
    coverage = n / active if active else None
    timer_coverage = n / timer_seconds if timer_seconds and timer_seconds > 0 else None
    # The rolling windows are complete, contiguous, trailing 30-s windows only.
    np_count = 0
    fourth = 0.0
    for run in runs:
        for w in roll_windows(run, 30):
            fourth += w**4
            np_count += 1
    np_w = (fourth / np_count) ** 0.25 if np_count else None
    curve = {}
    for d in DURATIONS:
        candidates = [max(roll_windows(run, d)) for run in runs if len(run) >= d]
        curve[str(d)] = max(candidates) if candidates else None
    # Duration-based stress is only estimated if official timer time and power coverage agree.
    reliable = (
        timer_coverage is not None and 0.95 <= timer_coverage <= 1.05 and np_count >= 30
    )
    intensity = np_w / ftp if ftp and np_w is not None and reliable else None
    tss = timer_seconds / 3600 * intensity**2 * 100 if intensity is not None else None
    return {
        "power_samples": n,
        "power_sample_fraction": coverage,
        "power_samples_per_timer_second": timer_coverage,
        "avg_power_sample_w": mean(p),
        "max_power_w": max(p) if p else None,
        "np_contiguous_estimate_w": np_w,
        "np_windows": np_count,
        "if_estimate": intensity,
        "tss_estimate": tss,
        "work_1s_samples_kj": sum(p) / 1000 if p else None,
        "mmp_contiguous_w": curve,
    }


def summarize(segs, ftp=None, timer_seconds=None):
    rows = [r for s in segs for r in s]
    out = {
        "active_record_count": len(rows),
        "contiguous_segments": len(segs),
        **power_metrics(segs, ftp, timer_seconds),
    }
    for field in ("heart_rate", "cadence", "speed"):
        vals = [r[field] for r in rows if field in r]
        out["avg_" + field + "_sample"] = mean(vals)
        out["max_" + field + "_sample"] = max(vals) if vals else None
        out[field + "_samples"] = len(vals)
    return out


def pick(segs, start, end):
    return [x for s in segs if (x := [r for r in s if start <= r["t"] < end])]


def decoupling(segs):
    """Pa:Hr = (first efficiency - second efficiency)/first efficiency, signed %."""
    if len(segs) != 1 or len(segs[0]) < 1200:
        return {
            "value_pct": None,
            "reason": "requires >=20 min contiguous samples in selected steady window",
        }
    rows = segs[0]
    half = len(rows) // 2

    def efficiency(rs):
        valid = [r for r in rs if "power" in r and r.get("heart_rate", 0) > 0]
        if len(valid) / len(rs) < 0.95:
            return None
        p = mean([r["power"] for r in valid])
        hr = mean([r["heart_rate"] for r in valid])
        return p / hr

    a, b = efficiency(rows[:half]), efficiency(rows[half:])
    return {
        "value_pct": 100 * (a - b) / a if a and b is not None else None,
        "first_w_per_bpm": a,
        "second_w_per_bpm": b,
        "reason": (
            "requires at least 95% paired samples per half and positive first-half efficiency"
            if not a or b is None
            else None
        ),
        "caution": "interpret only for steady comparable effort",
    }


def analyze(messages, ftp=None, weight=None, window=None):
    """Analyze FIT message groups, using seconds and watts for inputs."""
    if ftp is not None and (not math.isfinite(ftp) or ftp <= 0):
        raise ValueError("FTP must be positive")
    if weight is not None and (not math.isfinite(weight) or weight <= 0):
        raise ValueError("weight must be positive")
    messages, lap_notes = repair_laps(messages, timestamp)
    rows = rows_from_messages(messages)
    events = timer_events(messages)
    segs = segments(rows, events)
    if not rows:
        raise ValueError("no timestamped records")
    sessions = messages.get("session_mesgs", [])
    if len(sessions) > 1:
        raise ValueError("multi-session activities are unsupported")
    session = sessions[0] if sessions else {}
    sport = session.get("sport")
    if sport is not None and sport not in (2, "cycling"):
        raise ValueError("activity sport is not cycling")
    official = device_fields(session)
    timer = number(session.get("total_timer_time"))
    # FIT summary values are kept separate and are not recomputed or overwritten.
    result = {
        "schema_version": SCHEMA_VERSION,
        "ftp_w": ftp,
        "weight_kg": weight,
        "device_session": official,
        "record_summary": summarize(segs, ftp, timer),
        "timer_events_count": len(events),
        "warnings": [
            "Record averages are sample averages; irregular smart recording may bias them.",
            "Missing power is not zero; gaps break rolling windows. NP/IF/TSS are estimates, not Garmin exact equivalents.",
            "No GPS coordinates or device IDs exported. Power source must be confirmed independently.",
        ],
    }
    if not events:
        result["warnings"].append(
            "No timer events; pauses inferred only from timestamp gaps."
        )
    if timer is None:
        result["warnings"].append("No official timer time: IF/TSS suppressed.")
    if weight:
        result["ftp_w_per_kg"] = ftp / weight if ftp else None
    result["laps"] = []
    for i, lap in enumerate(messages.get("lap_mesgs", []), 1):
        if lap.get("start_time") is None or lap.get("timestamp") is None:
            continue
        start, end = timestamp(lap["start_time"]), timestamp(lap["timestamp"])
        if not math.isfinite(start) or not math.isfinite(end) or end <= start:
            lap_notes.append({"lap": i, "status": "invalid_interval"})
            continue
        result["laps"].append(
            {
                "index": i,
                "start_elapsed_s": start - rows[0]["t"],
                "end_elapsed_s": end - rows[0]["t"],
                "device": device_fields(lap),
                "cycling_dynamics": dynamics(lap),
                "records": summarize(
                    pick(segs, start, end), ftp, number(lap.get("total_timer_time"))
                ),
            }
        )
    if window:
        start, end = window
        if not all(map(math.isfinite, (start, end))) or start < 0 or end <= start:
            raise ValueError("window must satisfy 0 <= start < end")
        selected = pick(segs, rows[0]["t"] + start, rows[0]["t"] + end)
        result["selected_window"] = {
            "elapsed_s": [start, end],
            "records": summarize(selected),
            "decoupling": decoupling(selected),
        }
    result["lap_time_notes"] = lap_notes
    result["decoder"] = (
        "native_limited_crc_verified"
        if messages.get("_decoder") == "native_limited_crc_verified"
        else "provided_messages"
    )
    result["cycling_dynamics"] = dynamics(session)
    device_if = number(session.get("intensity_factor"))
    device_tss = number(session.get("training_stress_score"))
    if timer and device_if is not None and device_tss is not None:
        calculated = timer / 3600 * device_if**2 * 100
        result["device_tss_check"] = {
            "reported": device_tss,
            "from_device_if_and_timer": calculated,
            "difference": calculated - device_tss,
        }
    filled_rows, inserted = interpolate_short(rows, events)
    if inserted:
        result["short_gap_sensitivity"] = {
            "method": "linear interpolation across 2–3 second timestamp intervals without timer boundaries",
            "inserted_rows": inserted,
            "estimated": power_metrics(segments(filled_rows, events)),
        }
    return result
