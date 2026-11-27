from collections import Counter

import pytest

from grazioso.analytics import (
    BUCKETS, breed_counts, outcome_rates_by_breed, outcome_rates_by_rescue_type, stay_length_distribution)
from grazioso.rescue_profiles import NAMES
from tests.reference_pairing import bucket_for, pair


def bucket_totals(result):
    totals = Counter()
    for row in result["buckets"]:
        totals[row["bucket"]] += row["count"]
    return totals


def test_breed_rates(loaded):
    assert outcome_rates_by_breed(loaded, min_count=4) == [{
        "breed": "Labrador Retriever Mix", "total": 4, "outcomes": [
            {"outcome_type": "Transfer", "count": 3, "share": 0.75},
            {"outcome_type": "Return to Owner", "count": 1, "share": 0.25}]}]


def test_breed_rates_ordered_by_total_then_name(loaded):
    rows = outcome_rates_by_breed(loaded, min_count=3)
    assert [row["breed"] for row in rows] == [
        "Labrador Retriever Mix", "German Shepherd", "Spinone Italiano Mix"]


def test_breed_rates_by_animal_type(loaded):
    rows = outcome_rates_by_breed(loaded, min_count=1, animal_type="Cat")
    assert [(row["breed"], row["total"]) for row in rows] == [("Domestic Shorthair Mix", 1)]


def test_missing_outcome_type_reads_unknown(loaded):
    loaded.update({"animal_id": "A649802"}, {"outcome_type": None})
    rows = outcome_rates_by_breed(loaded, min_count=1)
    rottweiler = next(row for row in rows if row["breed"] == "Rottweiler")
    assert rottweiler["outcomes"] == [{"outcome_type": "Unknown", "count": 1, "share": 1.0}]


def test_rescue_rates(loaded):
    rows = outcome_rates_by_rescue_type(loaded)
    assert [(row["rescue_type"], row["total"]) for row in rows] == list(zip(NAMES, (2, 2, 3)))
    assert rows[0]["outcomes"] == [{"outcome_type": "Transfer", "count": 2, "share": 1.0}]


def test_breed_counts_with_other(loaded):
    assert breed_counts(loaded, {}, top=2) == [
        {"breed": "Labrador Retriever Mix", "count": 4},
        {"breed": "German Shepherd", "count": 3},
        {"breed": "Other", "count": 7}]


def test_breed_counts_without_remainder(loaded):
    assert breed_counts(loaded, {"animal_id": "A649802"}) == [{"breed": "Rottweiler", "count": 1}]


def test_breed_counts_with_no_matches(loaded):
    assert breed_counts(loaded, {"breed": "Nothing"}) == []


@pytest.mark.parametrize("days, label", [
    (0, "0"), (1, "1-3"), (3, "1-3"), (4, "4-7"), (7, "4-7"), (8, "8-14"), (14, "8-14"),
    (15, "15-30"), (30, "15-30"), (31, "31-90"), (90, "31-90"), (91, "91-365"), (365, "91-365"), (366, "366+")])
def test_reference_bucket_edges(days, label):
    assert bucket_for(days) == label
    assert label in BUCKETS


def test_stay_lengths(loaded):
    result = stay_length_distribution(loaded)
    assert (result["paired"], result["unpaired_outcomes"], result["unpaired_intakes"]) == (10, 4, 1)
    assert bucket_totals(result) == {"0": 2, "1-3": 5, "4-7": 2, "8-14": 1}


def test_same_day_date_only_outcome_pairs_with_its_intake(loaded):
    # A006100 on 2017-12-07 has an intake at 14:07 and an outcome stamped midnight.
    loaded.delete({"animal_id": {"$ne": "A006100"}})
    loaded.database.intakes.delete_many({"animal_id": {"$ne": "A006100"}})
    result = stay_length_distribution(loaded)
    assert (result["paired"], result["unpaired_outcomes"]) == (3, 0)
    assert bucket_totals(result) == {"0": 1, "1-3": 2}


def test_pipeline_matches_reference(loaded):
    counts, *summary = pair(list(loaded.database.animals.find()), list(loaded.database.intakes.find()))
    result = stay_length_distribution(loaded)
    assert Counter({(row["animal_type"], row["outcome_type"], row["bucket"]): row["count"]
                    for row in result["buckets"]}) == counts
    assert summary == [result["paired"], result["unpaired_outcomes"], result["unpaired_intakes"]]


def test_stay_lengths_on_empty_database(shelter):
    assert stay_length_distribution(shelter) == {
        "buckets": [], "paired": 0, "unpaired_outcomes": 0, "unpaired_intakes": 0}


def test_records_without_a_visit_time_are_never_paired(loaded):
    # A record added by hand may have no time. It must not count as a zero-day stay.
    record = {"animal_id": "A649802", "animal_type": "Dog", "breed": "Rottweiler"}
    loaded.database.intakes.delete_many({"animal_id": "A649802"})
    loaded.database.intakes.insert_one(dict(record))
    result = stay_length_distribution(loaded)
    assert (result["paired"], result["unpaired_outcomes"], result["unpaired_intakes"]) == (9, 5, 2)
