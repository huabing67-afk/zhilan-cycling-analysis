# Zhilan Cycling Analysis

[简体中文](README.zh-CN.md)

A Python library and command-line tool for analyzing cycling FIT activities locally. Riders can inspect power and training estimates from their own files. Developers can use the same decoder and analysis functions in scripts and notebooks.

## Install from source

Python 3.10 or later and Git are required for a source checkout. From the checkout directory, run:

```sh
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell instead: .venv\Scripts\Activate.ps1
python -m pip install .
zhilan-cycling --help
```

The runtime uses only the Python standard library. Installation may download the build backend.

## Reproduce a ride

Run these commands from the checkout directory. The generator uses fictional constants and creates a new file at the requested path.

```sh
mkdir demo-output
python examples/generate_synthetic_fit.py demo-output/synthetic.fit
zhilan-cycling demo-output/synthetic.fit --ftp 250 --window 0 1200 --output demo-output/report.json --csv demo-output/records.csv
```

Expect 1,484 observed power samples across three active segments, two laps, a peak 60-second mean of 240 W, and about 3.70% Pa:Hr in the selected window. The fixture includes one pause, one missing timestamp and an observed zero-power interval. Use a fresh output directory to regenerate the file. Omit `--output` to print JSON; `--csv` is optional. You can also invoke `python -m zhilan_cycling_analysis`.

Use your own local FIT path and the FTP applicable to that ride, in watts. FTP and body mass are optional and have no defaults. With both `--ftp` and `--weight` (kg), the report also includes FTP in W/kg.

```python
from zhilan_cycling_analysis import analyze, read_fit

messages = read_fit("demo-output/synthetic.fit")
report = analyze(messages, ftp=250, window=(0, 1200))
print(report["record_summary"]["mmp_contiguous_w"]["60"])
```

`read_fit` returns selected record, session, lap and timer-event fields. Its timestamps are Unix seconds. `analyze` accepts the same message groups and produces a report with schema version 1. Output times are seconds relative to the first observed record, with window bounds `[start, end)`. CSV columns are elapsed seconds, watts, bpm, rpm, m/s and metres of device-reported distance. Empty CSV cells represent missing fields.

## Metrics and limits

- Reported device summaries and calculated record summaries appear separately. Record averages are sample-weighted. Zero power counts and missing power is skipped.
- Observed rolling metrics split at timer boundaries, intervals other than one second, and missing power. Mean maximal power uses selected durations from one second to two hours. The NP estimate is the fourth root of the mean fourth power of complete 30-second rolling means.
- IF is estimated NP divided by FTP. Estimated TSS is `100 × IF² × device timer hours`. Both require a supplied FTP, at least 30 complete NP windows and 0.95–1.05 observed power samples per device timer second. This is a coverage heuristic. The observed work field assumes one second per sample, so use the device work figure where available for a ride total.
- Pa:Hr is the percentage fall in watts per bpm from the first half to the second half of the selected window. It requires at least 20 minutes in one continuous segment and at least 95% paired valid samples in each half. Select a comparable steady effort before interpreting it.
- The separate short-gap calculation interpolates between records 2–3 seconds apart if there is no recorded timer boundary. Its estimates are for sensitivity analysis. Missing timer events can hide pauses. Load estimates and CSV use observed samples.
- The native decoder verifies CRC and supports a subset of activity FIT fields, both byte orders, and supported compressed timestamp definitions. Only single-session activities are supported. Developer fields are skipped. Chained files and activities with an explicit non-cycling sport are rejected. Coverage across device models is unverified.

Analysis runs locally. JSON and CSV omit coordinates, device IDs and absolute timestamps. They still contain activity measurements and may include personal values such as FTP and body mass. Treat your own exports as private.

See [contribution instructions](CONTRIBUTING.md), [release notes](CHANGELOG.md), [third-party notices](THIRD_PARTY_NOTICES.md) and the [MIT license](LICENSE).
