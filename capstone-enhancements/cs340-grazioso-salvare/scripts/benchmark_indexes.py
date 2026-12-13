"""Measure the rescue filters with and without indexes and record the results."""

import argparse
from datetime import date
from pathlib import Path

from _common import RESULTS, connect, run, table, write

from grazioso.benchmark import run_benchmark


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=15)
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args()

    shelter = connect("app")
    rows = run_benchmark(shelter, args.runs)
    total = shelter.count({})
    version = shelter.client.server_info()["version"]
    shelter.close()

    headers = ("Index", "Query", "Returned", "Documents examined", "Keys examined", "Plan", "Median ms")
    body = [(row["configuration"], row["query"], row["returned"], row["docs_examined"], row["keys_examined"],
             row["plan"].replace(">", "then"), f"{row['median_ms']:.2f}") for row in rows]
    write(args.results, "benchmark.md", "\n\n".join([
        "# Index benchmark",
        f"Run on {date.today().isoformat()} against MongoDB {version} with {total} outcome records. "
        f"Times are the median of {args.runs} runs after one warm-up run, measured from Python.",
        table(headers, body),
    ]))


if __name__ == "__main__":
    run(main)
