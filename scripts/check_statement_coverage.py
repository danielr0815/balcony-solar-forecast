"""Enforce statement coverage using counts from a branch-enabled coverage JSON report."""

import argparse
import json
from pathlib import Path


def check(report: dict) -> float:
    totals = report["totals"]
    covered = totals["covered_lines"]
    count = totals["num_statements"]
    if type(covered) is not int or type(count) is not int or not 0 <= covered <= count or not count:
        raise ValueError("Invalid statement counts in coverage report")
    percent = 100 * covered / count
    if 100 * covered < 95 * count:
        raise ValueError(f"Statement coverage {percent:.2f}% is below 95% ({covered}/{count})")
    return percent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        percent = check(json.loads(args.report.read_text(encoding="utf-8")))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Statement coverage {percent:.2f}% meets the 95% threshold")


if __name__ == "__main__":
    main()
