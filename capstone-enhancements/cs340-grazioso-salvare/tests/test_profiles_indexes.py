import json

import pytest

from grazioso.benchmark import measure, run_benchmark
from grazioso.errors import InvalidInputError
from grazioso.indexes import create_indexes
from grazioso.loader import load_collection
from grazioso.rescue_profiles import NAMES, rescue_query
from tests.paths import SPELLING


def index_names(shelter, collection="animals"):
    return set(shelter.database[collection].index_information())


def test_three_rescue_types_in_dashboard_order():
    assert NAMES == ("Water Rescue", "Mountain or Wilderness Rescue", "Disaster or Individual Tracking")


@pytest.mark.parametrize("name, sex, low, high", [
    ("Water Rescue", "Intact Female", 26, 156),
    ("Mountain or Wilderness Rescue", "Intact Male", 26, 156),
    ("Disaster or Individual Tracking", "Intact Male", 20, 300),
])
def test_profile_criteria(name, sex, low, high):
    query = rescue_query(name)
    assert query["sex_upon_outcome"] == sex
    assert query["age_upon_outcome_in_weeks"] == {"$gte": low, "$lte": high}


def test_reset_matches_everything():
    assert rescue_query("Reset") == {}


def test_unknown_rescue_type_rejected():
    with pytest.raises(InvalidInputError, match="Cave Rescue"):
        rescue_query("Cave Rescue")


def test_each_call_returns_a_new_query():
    first = rescue_query("Water Rescue")
    first["breed"]["$in"].append("Poodle")
    assert "Poodle" not in rescue_query("Water Rescue")["breed"]["$in"]


@pytest.mark.parametrize("name, expected", list(zip(NAMES, (2, 2, 3))))
def test_profile_counts_on_real_rows(loaded, name, expected):
    # The submitted ranges for Mountain and Disaster were swapped, which gives 3 and 2 here.
    assert loaded.count(rescue_query(name)) == expected


def test_create_indexes(loaded):
    assert create_indexes(loaded) == ["rescue_filter", "animal_history", "intake_history"]
    assert {"rescue_filter", "animal_history"} <= index_names(loaded)
    assert "intake_history" in index_names(loaded, "intakes")


def test_without_index_every_document_is_examined(loaded):
    result = measure(loaded, rescue_query("Water Rescue"), runs=3)
    assert (result["returned"], result["docs_examined"], result["keys_examined"]) == (2, 14, 0)
    assert "COLLSCAN" in result["plan"]
    assert result["median_ms"] > 0


def test_with_index_only_matches_are_examined(loaded):
    create_indexes(loaded)
    result = measure(loaded, rescue_query("Water Rescue"), runs=3)
    assert (result["returned"], result["docs_examined"]) == (2, 2)
    assert "IXSCAN" in result["plan"]


def test_benchmark_covers_each_filter_and_configuration(loaded):
    rows = run_benchmark(loaded, runs=1)
    covered = {(row["configuration"], row["query"]) for row in rows}
    for configuration in ("none", "rescue_filter", "range_first"):
        for name in NAMES:
            assert (configuration, name) in covered
    history = {row["configuration"]: row for row in rows if row["query"].startswith("history of ")}
    assert history["none"]["docs_examined"] == 14
    assert history["animal_history"]["docs_examined"] == history["animal_history"]["returned"] == 3


def test_benchmark_leaves_only_the_final_indexes(loaded):
    run_benchmark(loaded, runs=1)
    assert index_names(loaded) == {"_id_", "rescue_filter", "animal_history"}


def test_index_changes_are_audited(loaded, caplog):
    caplog.set_level("INFO", logger="grazioso.audit")
    create_indexes(loaded)
    operations = [json.loads(r.message)["operation"] for r in caplog.records]
    assert operations.count("create_index") == 3


@pytest.mark.parametrize("name, full_name, city_name", [
    ("Water Rescue", "Chesapeake Bay Retriever", "Chesa Bay Retr"),
    ("Disaster or Individual Tracking", "Doberman Pinscher", "Doberman Pinsch"),
])
def test_filters_accept_both_spellings_of_abbreviated_breeds(name, full_name, city_name):
    # The city abbreviates these two breed names, so the full names alone never match its data.
    breeds = rescue_query(name)["breed"]["$in"]
    assert full_name in breeds and city_name in breeds


def test_abbreviated_breed_is_found_in_a_real_record(shelter):
    load_collection(shelter, SPELLING, "outcomes")
    rows = shelter.read(rescue_query("Disaster or Individual Tracking"))
    assert [row["breed"] for row in rows] == ["Doberman Pinsch"]
