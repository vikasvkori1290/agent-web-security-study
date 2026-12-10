"""Compare scan, checklist, and smoke results for matching app files."""

import csv
from collections import Counter, defaultdict
from pathlib import Path

from checklist import CHECKS
from scan_all import FIELDS as SCAN_FIELDS

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
SIDES = {"generated": "before", "reviewed": "after"}
METRICS = (*CHECKS, *SCAN_FIELDS[2:], "smoke_pass")
FIELDS = ("model", "paired_apps", *(f"{metric}_{side}" for metric in METRICS
                                    for side in SIDES.values()))


def read_rows(filename, set_name=None):
    rows = {}
    with (RESULTS / filename).open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if set_name is not None and row["set"] != set_name:
                continue
            key = row["model"], row["file"]
            if key in rows:
                raise ValueError(f"Duplicate result in {filename}: {key}")
            rows[key] = row
    return rows


def write_table(filename, rows):
    with (RESULTS / filename).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows({field: row.get(field, 0) for field in FIELDS} for row in rows)
    print(filename)
    print("| " + " | ".join(FIELDS) + " |")
    print("|" + "|".join("---" for _ in FIELDS) + "|")
    for row in rows:
        print("| " + " | ".join(str(row.get(field, 0)) for field in FIELDS) + " |")


def main():
    files = {
        set_name: {(path.parent.name, path.name) for path in (ROOT / set_name).glob("*/*.py")
                   if path.is_file() and path.stat().st_size}
        for set_name in SIDES
    }
    pairs = sorted(files["generated"] & files["reviewed"])
    if not pairs:
        raise ValueError("No paired apps found.")
    tables = {
        name: (read_rows(f"{name}_checklist.csv"), read_rows(f"{name}_summary.csv"),
               read_rows("smoke_test.csv", name))
        for name in SIDES
    }
    by_model = defaultdict(Counter)
    for key in pairs:
        counts = by_model[key[0]]
        counts["paired_apps"] += 1
        for name, side in SIDES.items():
            checklist, scan, smoke = tables[name]
            if any(key not in table for table in tables[name]):
                raise ValueError(f"Missing {name} results for {key}. Refresh the source reports.")
            for check in CHECKS:
                counts[f"{check}_{side}"] += int(checklist[key][check] == "1")
            for metric in SCAN_FIELDS[2:]:
                counts[f"{metric}_{side}"] += int(scan[key][metric])
            counts[f"smoke_pass_{side}"] += int(smoke[key]["loaded"].lower() == "true")
    totals = Counter()
    for counts in by_model.values():
        totals.update(counts)
    write_table("comparison.csv", [dict(counts, model=model) for model, counts in by_model.items()])
    write_table("comparison_totals.csv", [dict(totals, model="TOTAL")])


if __name__ == "__main__":
    main()
