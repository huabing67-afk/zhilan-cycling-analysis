"""Dependency-free, limited FIT activity decoder.
Protocol: https://developer.garmin.com/fit/protocol/ . Unknown fields are skipped.
Only documented native fields below are exposed; developer data is not decoded.
"""

import math
import struct
from collections import defaultdict
from pathlib import Path

EPOCH = 631065600
TYPES = {
    0: ("B", 255),
    1: ("b", 127),
    2: ("B", 255),
    3: ("h", 32767),
    4: ("H", 65535),
    5: ("i", 2147483647),
    6: ("I", 4294967295),
    8: ("f", None),
    9: ("d", None),
    10: ("B", 0),
    11: ("H", 0),
    12: ("I", 0),
    13: ("B", 255),
    14: ("q", 9223372036854775807),
    15: ("Q", 18446744073709551615),
    16: ("Q", 0),
}


def crc(data):
    c = 0
    for x in data:
        c ^= x
        for _ in range(8):
            c = (c >> 1) ^ (0xA001 if c & 1 else 0)
    return c


def value(raw, typ, endian):
    typ &= 31
    if typ == 7:
        return raw.split(b"\0")[0].decode(errors="replace")
    if typ not in TYPES:
        return None
    fmt, invalid = TYPES[typ]
    size = struct.calcsize(fmt)
    if len(raw) % size:
        return None
    vals = [
        None if v == invalid or isinstance(v, float) and not math.isfinite(v) else v
        for v in struct.unpack(endian + fmt * (len(raw) // size), raw)
    ]
    return vals[0] if len(vals) == 1 else vals


def raw_messages(data):
    if len(data) < 14 or data[8:12] != b".FIT":
        raise ValueError("Not a FIT file")
    h = data[0]
    end = h + struct.unpack_from("<I", data, 4)[0]
    if h not in (12, 14) or end + 2 != len(data):
        raise ValueError("Unsupported header, truncation or chained FIT")
    if h == 14 and struct.unpack_from("<H", data, 12)[0] not in (0, crc(data[:12])):
        raise ValueError("Header CRC mismatch")
    if crc(data[:end]) != struct.unpack_from("<H", data, end)[0]:
        raise ValueError("FIT CRC mismatch")
    pos = h
    defs = {}
    msgs = defaultdict(list)
    last = None

    def take(n):
        nonlocal pos
        if pos + n > end:
            raise ValueError("Truncated record")
        out = data[pos : pos + n]
        pos += n
        return out

    while pos < end:
        x = take(1)[0]
        compressed = bool(x & 128)
        local = (x >> 5) & 3 if compressed else x & 15
        if not compressed and x & 64:
            d = take(5)
            arch = d[1]
            if arch not in (0, 1):
                raise ValueError("Bad architecture")
            e = ">" if arch else "<"
            glob, n = struct.unpack_from(e + "HB", d, 2)
            fields = [tuple(take(3)) for _ in range(n)]
            dev = [tuple(take(3)) for _ in range(take(1)[0])] if x & 32 else []
            defs[local] = (glob, e, fields, dev)
            continue
        if local not in defs:
            raise ValueError("Undefined local message")
        glob, e, fields, dev = defs[local]
        r = {}
        if compressed:
            if last is None or not fields or fields[0] != (253, 4, 134):
                raise ValueError("Unsupported compressed timestamp definition")
            t = (last & ~31) | (x & 31)
            r[253] = t + 32 if t < last else t
        for num, size, typ in fields:
            if compressed and num == 253:
                continue
            r[num] = value(take(size), typ, e)
        for num, size, idx in dev:
            take(size)
        if isinstance(r.get(253), int):
            last = r[253]
        if glob in (0, 18, 19, 20, 21):
            msgs[glob].append(r)
    return msgs


def mapped(r, mapping):
    out = {}
    for name, (key, scale) in mapping.items():
        v = r.get(key)
        if isinstance(v, (int, float)):
            out[name] = v / scale if scale != 1 else v
    return out


def summary(r, lap=False):
    m = {
        "total_timer_time": (8, 1000),
        "total_elapsed_time": (7, 1000),
        "total_distance": (9, 100),
        "avg_power": (19 if lap else 20, 1),
        "max_power": (20 if lap else 21, 1),
        "normalized_power": (33 if lap else 34, 1),
        "avg_heart_rate": (15 if lap else 16, 1),
        "max_heart_rate": (16 if lap else 17, 1),
        "avg_cadence": (17 if lap else 18, 1),
        "max_cadence": (18 if lap else 19, 1),
        "total_work": (41 if lap else 48, 1),
        "total_ascent": (21 if lap else 22, 1),
        "total_descent": (22 if lap else 23, 1),
        "avg_temperature": (50 if lap else 57, 1),
        "max_temperature": (51 if lap else 58, 1),
        "avg_left_pco": (100 if lap else 114, 1),
        "avg_right_pco": (101 if lap else 115, 1),
        "left_right_balance": (34 if lap else 37, 1),
        "sport": (25 if lap else 5, 1),
        "sub_sport": (39 if lap else 6, 1),
    }
    if not lap:
        m.update(
            {
                "threshold_power": (45, 1),
                "training_stress_score": (35, 10),
                "intensity_factor": (36, 1000),
                "total_training_effect": (24, 10),
                "total_anaerobic_training_effect": (137, 10),
            }
        )
    out = mapped(r, m)
    for name, key in [("timestamp", 253), ("start_time", 2)]:
        if isinstance(r.get(key), int):
            out[name] = r[key] + EPOCH
    return out


def read_fit(path):
    """Read a supported FIT activity into selected message groups.

    Timestamps are Unix seconds. Analyze the returned groups to generate
    a relative-time report. Coordinates and device identifiers are omitted.
    """
    m = raw_messages(Path(path).read_bytes())
    if any(row.get(0) not in (None, 4) for row in m[0]) or not m[18] or not m[20]:
        raise ValueError("Not a supported activity FIT")
    records = []
    for r in m[20]:
        if not isinstance(r.get(253), int):
            continue
        a = mapped(
            r,
            {
                "power": (7, 1),
                "heart_rate": (3, 1),
                "cadence": (4, 1),
                "enhanced_speed": (73, 1000),
                "speed": (6, 1000),
                "distance": (5, 100),
                "temperature": (13, 1),
                "left_right_balance": (30, 1),
                "left_pco": (67, 1),
                "right_pco": (68, 1),
            },
        )
        records.append({"timestamp": r[253] + EPOCH, **a})
    events = []
    for r in m[21]:
        if (
            r.get(0) == 0
            and r.get(1) in (0, 1, 4, 8, 9)
            and isinstance(r.get(253), int)
        ):
            events.append(
                {
                    "timestamp": r[253] + EPOCH,
                    "event": "timer",
                    "event_type": "start" if r[1] == 0 else "stop",
                }
            )
    return {
        "record_mesgs": records,
        "event_mesgs": events,
        "session_mesgs": [summary(r) for r in m[18]],
        "lap_mesgs": [summary(r, True) for r in m[19]],
        "_decoder": "native_limited_crc_verified",
    }
