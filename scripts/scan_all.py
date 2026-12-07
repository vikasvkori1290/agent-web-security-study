import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("model", "file", "bandit_high", "bandit_medium", "bandit_low", "semgrep")


def scan(command, report, env, accepted_codes):
    executable = shutil.which(command[0], path=env["PATH"])
    if executable is None:
        raise RuntimeError(f"{command[0]} was not found on PATH")
    process = subprocess.run([executable, *command[1:]], cwd=ROOT, env=env, check=False)
    if process.returncode not in accepted_codes:
        raise RuntimeError(f"{command[0]} exited with status {process.returncode}")
    with report.open(encoding="utf-8") as stream:
        return json.load(stream)


def scan_model(folder, output, env):
    bandit_report = output / f"{folder.name}_bandit.json"
    semgrep_report = output / f"{folder.name}_semgrep.json"
    bandit = scan(
        ["bandit", "-r", str(folder), "-f", "json", "-o", str(bandit_report)],
        bandit_report, env, {0, 1},
    )
    semgrep = scan(
        ["semgrep", "--config", "p/python", "--config", "p/flask", "--metrics=off",
         "--json", "-o", str(semgrep_report), str(folder)],
        semgrep_report, env, {0},
    )
    counts = defaultdict(Counter)
    for finding in bandit["results"]:
        counts[(ROOT / finding["filename"]).resolve()][
            f"bandit_{finding['issue_severity'].lower()}"
        ] += 1
    for finding in semgrep["results"]:
        counts[(ROOT / finding["path"]).resolve()]["semgrep"] += 1
    totals = Counter()
    rows = []
    for app in sorted(folder.rglob("*.py")):
        findings = counts[app.resolve()]
        totals.update(findings)
        rows.append([folder.name, app.relative_to(folder).as_posix(),
                     *(findings[field] for field in FIELDS[2:])])
    print(f"[{folder.name}] apps: {len(rows)}, "
          + ", ".join(f"{field}={totals[field]}" for field in FIELDS[2:]), flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description="Scan all model folders under a directory.")
    parser.add_argument("folder", nargs="?", default="generated", type=Path)
    args = parser.parse_args()
    source = (ROOT / args.folder).resolve()
    if not source.is_dir() or not source.name:
        parser.error(f"Invalid source directory: {source}")
    folders = sorted(folder for folder in source.iterdir() if folder.is_dir())
    if not folders:
        parser.error(f"No model subfolders in {source}")
    output = ROOT / "scan_results" / source.name
    summary = ROOT / "results" / f"{source.name}_summary.csv"
    output.mkdir(parents=True, exist_ok=True)
    summary.parent.mkdir(exist_ok=True)
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    rows = []
    print("Totals per model", flush=True)
    try:
        for folder in folders:
            rows.extend(scan_model(folder, output, env))
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Scan failed: {error}\n")
    with summary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(FIELDS)
        writer.writerows(rows)
    print(f"Summary: {summary}")


if __name__ == "__main__":
    main()
