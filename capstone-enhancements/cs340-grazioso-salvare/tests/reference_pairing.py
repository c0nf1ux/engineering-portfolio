"""A second, plain Python way to pair visits, used to check the database pipeline.

It deliberately shares no code with grazioso.analytics.
"""

from collections import Counter, defaultdict
from datetime import time

BUCKET_LIMITS = ((0, "0"), (3, "1-3"), (7, "4-7"), (14, "8-14"), (30, "15-30"), (90, "31-90"), (365, "91-365"))


def bucket_for(days: int) -> str:
    for upper, label in BUCKET_LIMITS:
        if days <= upper:
            return label
    return "366+"


def pair(outcomes: list[dict], intakes: list[dict]) -> tuple[Counter, int, int, int]:
    """Return (counts by animal type, outcome and bucket), paired, unpaired outcomes, unpaired intakes."""
    events = defaultdict(list)
    for intake in intakes:
        events[intake["animal_id"]].append((intake["datetime"], 0, intake))
    for outcome in outcomes:
        moment = outcome["datetime"]
        if outcome["time_is_date_only"]:
            moment = moment.replace(hour=23, minute=59, second=59)
        events[outcome["animal_id"]].append((moment, 1, outcome))

    counts: Counter = Counter()
    paired = unpaired_outcomes = 0
    for visits in events.values():
        open_intake = None
        for _, is_outcome, record in sorted(visits, key=lambda event: (event[0], event[1])):
            if not is_outcome:
                open_intake = record  # A later intake replaces an earlier one with no outcome.
            elif open_intake is None:
                unpaired_outcomes += 1
            else:
                days = (record["datetime"].date() - open_intake["datetime"].date()).days
                counts[record["animal_type"], record["outcome_type"] or "Unknown", bucket_for(days)] += 1
                paired += 1
                open_intake = None
    return counts, paired, unpaired_outcomes, len(intakes) - paired
