"""Runs every benchmark and saves the results.

    python benchmarks/run.py --label baseline       # full run
    python benchmarks/run.py --label check --quick  # smaller sizes, for a fast check

Each benchmark runs inside its own service folder (the services all call
their package `app`). Results go to benchmarks/results/<label>.csv; the
machine and Python version are recorded with them, because timings only
compare fairly on the same machine.
"""
import argparse
import csv
import json
import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCHMARKS = [("matching-service", "bench_matching.py"),
              ("routing-service", "bench_routing.py"),
              ("forecast-service", "bench_forecast.py")]


def cpu_name() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="latest")
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()

    rows = []
    for service, script in BENCHMARKS:
        print(f"== {service}", flush=True)
        command = [sys.executable, str(ROOT / "benchmarks" / script)] + (["--quick"] if args.quick else [])
        output = subprocess.run(command, cwd=ROOT / "services" / service, capture_output=True, text=True)
        if output.returncode != 0:
            print(output.stderr)
            sys.exit(f"{script} failed")
        for line in output.stdout.splitlines():
            if line.startswith("{"):
                row = json.loads(line)
                rows.append(row)
                extra = {k: v for k, v in row.items() if k not in ("benchmark", "size", "median_s", "max_s", "runs")}
                print(f"  {row['benchmark']:<28} {row['size']:<14} median {row['median_s']:>8.4f} s"
                      f"  max {row['max_s']:>8.4f} s  {extra if extra else ''}")

    out_dir = ROOT / "benchmarks" / "results"
    out_dir.mkdir(exist_ok=True)
    machine = f"{platform.system()}, {cpu_name()}, Python {platform.python_version()}"
    columns = ["benchmark", "size", "median_s", "max_s", "runs", "details"]
    path = out_dir / f"{args.label}.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        f.write(f"# {args.label}, {datetime.now():%Y-%m-%d %H:%M}, {machine}\n")
        writer = csv.writer(f)
        writer.writerow(columns)
        for row in rows:
            details = {k: v for k, v in row.items() if k not in columns}
            writer.writerow([row["benchmark"], row["size"], row["median_s"], row["max_s"], row["runs"],
                             json.dumps(details) if details else ""])
    print(f"saved {path.relative_to(ROOT)}  ({machine})")


if __name__ == "__main__":
    main()
