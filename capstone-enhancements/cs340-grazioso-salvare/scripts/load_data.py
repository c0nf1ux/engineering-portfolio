"""Load the shelter files, build the indexes and record what was loaded."""

import argparse
import time
from pathlib import Path

from _common import DATA, RESULTS, connect, run, table, write

from grazioso.indexes import create_indexes
from grazioso.loader import load_collection


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outcomes", type=Path, default=DATA / "outcomes.csv")
    parser.add_argument("--intakes", type=Path, default=DATA / "intakes.csv")
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--replace", action="store_true", help="overwrite records already loaded")
    args = parser.parse_args()

    shelter = connect("app")
    rows = []
    started = time.perf_counter()
    for kind, path in (("outcomes", args.outcomes), ("intakes", args.intakes)):
        report = load_collection(shelter, path, kind, replace=args.replace)
        rows.append((kind, report.rows_read, report.rows_loaded, report.duplicates_dropped,
                     report.born_after_outcome, report.date_only))
    create_indexes(shelter)
    seconds = time.perf_counter() - started
    shelter.close()

    headers = ("File", "Rows read", "Rows loaded", "Identical duplicates dropped",
               "Born after outcome", "Date-only times")
    write(args.results, "load_report.md",
          f"# Load report\n\n{table(headers, rows)}\n\nLoaded and indexed in {seconds:.1f} seconds.")


if __name__ == "__main__":
    run(main)
