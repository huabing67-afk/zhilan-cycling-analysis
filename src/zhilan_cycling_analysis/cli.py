"""Command-line entry point for local FIT analysis."""

import argparse
import csv
import json
from pathlib import Path

from . import analyze, read_fit
from .analysis import FIELDS, rows_from_messages, segments, timer_events


def write_records(path, messages):
    rows = rows_from_messages(messages)
    origin = rows[0]["t"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["elapsed_s", *FIELDS])
        writer.writeheader()
        for segment in segments(rows, timer_events(messages)):
            for row in segment:
                writer.writerow(
                    {
                        "elapsed_s": row["t"] - origin,
                        **{key: row.get(key) for key in FIELDS},
                    }
                )


def check_distinct_paths(parser, args):
    paths = [path for path in (args.file, args.output, args.csv) if path is not None]
    for index, path in enumerate(paths):
        for other in paths[:index]:
            same_path = path.resolve() == other.resolve()
            same_file = path.exists() and other.exists() and path.samefile(other)
            if same_path or same_file:
                parser.error(
                    "input, JSON output and CSV output must use distinct files"
                )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="cycling activity FIT")
    parser.add_argument("--ftp", type=float, help="functional threshold power in watts")
    parser.add_argument("--weight", type=float, help="optional rider mass in kilograms")
    parser.add_argument("--window", nargs=2, type=float, metavar=("START_S", "END_S"))
    parser.add_argument(
        "--output", type=Path, help="write JSON to a file instead of stdout"
    )
    parser.add_argument(
        "--csv", type=Path, help="export observed per-record fields to CSV"
    )
    args = parser.parse_args(argv)

    try:
        check_distinct_paths(parser, args)
        messages = read_fit(args.file)
        result = analyze(messages, args.ftp, args.weight, args.window)
        report = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if args.output:
            args.output.write_text(report + "\n", encoding="utf-8")
        else:
            print(report)
        if args.csv:
            write_records(args.csv, messages)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    return 0
