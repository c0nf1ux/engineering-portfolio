"""Run the analytics pipelines, check the visit pairing a second way and record the results."""

import argparse
import time
from collections import Counter
from datetime import date
from pathlib import Path

from _common import RESULTS, connect, run, table, write

from grazioso.analytics import (
    BUCKETS, outcome_rates_by_breed, outcome_rates_by_rescue_type, stay_length_distribution)
from tests.reference_pairing import pair

BREEDS_SHOWN = 15
OUTCOMES_SHOWN = ("Adoption", "Transfer", "Return to Owner", "Euthanasia")


def percent(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "none"


def rate_table(label: str, key: str, rows: list[dict]) -> str:
    body = []
    for row in rows:
        counts = {item["outcome_type"]: item["count"] for item in row["outcomes"]}
        other = row["total"] - sum(counts.get(name, 0) for name in OUTCOMES_SHOWN)
        body.append((row[key], row["total"],
                     *(percent(counts.get(name, 0), row["total"]) for name in OUTCOMES_SHOWN),
                     percent(other, row["total"])))
    return table((label, "Outcomes", *OUTCOMES_SHOWN, "All others"), body)


def stay_table(buckets: list[dict], key: str, label: str) -> str:
    counts: Counter = Counter()
    for row in buckets:
        counts[row[key], row["bucket"]] += row["count"]
    totals = Counter({name: sum(counts[name, b] for b in BUCKETS) for name in {name for name, _ in counts}})
    body = [(name, total, *(percent(counts[name, bucket], total) for bucket in BUCKETS))
            for name, total in sorted(totals.items(), key=lambda item: (-item[1], str(item[0])))]
    return table((label, "Visits", *(f"{bucket} days" for bucket in BUCKETS)), body)


def matches_reference(shelter, result: dict) -> bool:
    fields = {"_id": 0, "animal_id": 1, "datetime": 1, "time_is_date_only": 1, "animal_type": 1, "outcome_type": 1}
    with shelter.operation("reference_check", collection="animals and intakes") as record:
        outcomes = list(shelter.database.animals.find({}, fields))
        intakes = list(shelter.database.intakes.find({}, {"_id": 0, "animal_id": 1, "datetime": 1}))
        record.affected = len(outcomes) + len(intakes)
    counts, *summary = pair(outcomes, intakes)
    pipeline = Counter({(row["animal_type"], row["outcome_type"], row["bucket"]): row["count"]
                        for row in result["buckets"]})
    return pipeline == counts and summary == [
        result["paired"], result["unpaired_outcomes"], result["unpaired_intakes"]]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-count", type=int, default=30)
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args()

    shelter = connect("reader")
    rescue = outcome_rates_by_rescue_type(shelter)
    breeds = outcome_rates_by_breed(shelter, min_count=args.min_count, animal_type="Dog")
    started = time.perf_counter()
    stays = stay_length_distribution(shelter)
    seconds = time.perf_counter() - started
    agrees = matches_reference(shelter, stays)
    shelter.close()

    write(args.results, "analytics.md", "\n\n".join([
        "# Analytics results",
        f"Run on {date.today().isoformat()}.",
        "## Outcomes of rescue candidates",
        rate_table("Rescue type", "rescue_type", rescue),
        f"## Dog breeds with at least {args.min_count} outcomes",
        f"{len(breeds)} breeds qualify. The {min(BREEDS_SHOWN, len(breeds))} with the most outcomes:",
        rate_table("Breed", "breed", breeds[:BREEDS_SHOWN]),
        "## Time from intake to outcome",
        f"Paired visits: {stays['paired']}. Outcomes with no intake: {stays['unpaired_outcomes']}. "
        f"Intakes with no outcome: {stays['unpaired_intakes']}. Pipeline time: {seconds:.1f} seconds.",
        f"Plain Python pairing matches the pipeline: {'yes' if agrees else 'NO'}",
        "### By animal type",
        stay_table(stays["buckets"], "animal_type", "Animal type"),
        "### By outcome",
        stay_table(stays["buckets"], "outcome_type", "Outcome"),
    ]))
    if not agrees:
        raise SystemExit("The two pairing methods disagree")


if __name__ == "__main__":
    run(main)
