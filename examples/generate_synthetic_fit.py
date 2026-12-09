"""Generate a deterministic, GPS-free FIT cycling activity from constants."""

import argparse
import struct
from pathlib import Path

from zhilan_cycling_analysis.fit import crc

START = 100_000_000  # Arbitrary FIT clock value.
DURATION = 1500
PAUSE_START, RESUME = 1200, 1215


def definition(local, global_number, fields):
    header = struct.pack("<BBBHB", 0x40 | local, 0, 0, global_number, len(fields))
    return header + b"".join(bytes(field) for field in fields)


def make_activity():
    # Message layout: name (global number), with field number, size and FIT base type.
    payload = bytearray(definition(0, 0, [(0, 1, 0)]))  # file_id
    payload.extend(bytes([0, 4]))  # Activity file.
    payload.extend(
        definition(1, 20, [(253, 4, 134), (7, 2, 132), (3, 1, 2), (4, 1, 2)])
    )
    payload.extend(definition(2, 21, [(253, 4, 134), (0, 1, 0), (1, 1, 0)]))
    payload.extend(
        definition(3, 19, [(253, 4, 134), (2, 4, 134), (7, 4, 134), (8, 4, 134)])
    )
    payload.extend(
        definition(
            4, 18, [(253, 4, 134), (2, 4, 134), (5, 1, 0), (7, 4, 134), (8, 4, 134)]
        )
    )

    payload.extend(struct.pack("<BIBB", 2, START, 0, 0))
    for second in range(DURATION):
        if second == PAUSE_START:
            payload.extend(struct.pack("<BIBB", 2, START + second, 0, 4))
        if second == RESUME:
            payload.extend(struct.pack("<BIBB", 2, START + second, 0, 0))
        if PAUSE_START <= second < RESUME or second == 1300:
            continue
        watts = 180 if second < PAUSE_START else (0 if second < 1245 else 240)
        bpm = 130 if second < 600 else (135 if second < PAUSE_START else 145)
        payload.extend(
            struct.pack("<BIHBB", 1, START + second, watts, bpm, 90 if watts else 0)
        )

    end = START + DURATION
    payload.extend(struct.pack("<BIBB", 2, end, 0, 4))
    payload.extend(struct.pack("<BIIII", 3, START + 1200, START, 1200000, 1200000))
    payload.extend(struct.pack("<BIIII", 3, end, START + 1200, 300000, 285000))
    payload.extend(struct.pack("<BIIBII", 4, end, START, 2, 1500000, 1485000))
    header = struct.pack("<BBHI4s", 14, 0x20, 100, len(payload), b".FIT")
    body = header + struct.pack("<H", crc(header)) + payload
    return body + struct.pack("<H", crc(body))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    with args.path.open("xb") as handle:
        handle.write(make_activity())


if __name__ == "__main__":
    main()
