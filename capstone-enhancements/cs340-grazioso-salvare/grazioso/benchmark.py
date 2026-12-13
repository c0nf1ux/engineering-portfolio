"""Measure the rescue filters with no index, the chosen index and a range-first index."""

import statistics
import time

from grazioso.animal_shelter import AnimalShelter
from grazioso.audit import field_names
from grazioso.guards import check_query
from grazioso.indexes import (
    HISTORY_KEYS, RANGE_FIRST_KEYS, RESCUE_KEYS, create_index, create_indexes, drop_index)
from grazioso.rescue_profiles import NAMES, rescue_query

COLLECTION = "animals"
BENCHMARK_INDEXES = ("rescue_filter", "rescue_range_first", "animal_history")
CONFIGURATIONS = (
    ("none", None, None),
    ("rescue_filter", "rescue_filter", RESCUE_KEYS),
    ("range_first", "rescue_range_first", RANGE_FIRST_KEYS),
)


def _stages(node: object) -> list[str]:
    """Return the stage names in a query plan, outermost first."""
    found: list[str] = []
    if isinstance(node, dict):
        if isinstance(node.get("stage"), str):
            found.append(node["stage"])
        for value in node.values():
            found.extend(_stages(value))
    elif isinstance(node, list):
        for value in node:
            found.extend(_stages(value))
    return found


def measure(shelter: AnimalShelter, query: dict, runs: int = 15) -> dict:
    """Return how much work a filter takes and its median time over several runs."""
    collection = shelter.database[COLLECTION]
    with shelter.operation("benchmark", field_names(query), COLLECTION) as record:
        check_query(query)
        explained = shelter.database.command(
            "explain", {"find": COLLECTION, "filter": query}, verbosity="executionStats")
        stats = explained["executionStats"]
        list(collection.find(query))  # One unmeasured run so every timed run starts with a warm cache.
        timings = []
        for _ in range(runs):
            started = time.perf_counter()
            list(collection.find(query))
            timings.append((time.perf_counter() - started) * 1000)
        record.affected = stats["nReturned"]
    return {
        "returned": stats["nReturned"],
        "docs_examined": stats["totalDocsExamined"],
        "keys_examined": stats["totalKeysExamined"],
        "plan": " > ".join(_stages(explained["queryPlanner"]["winningPlan"])),
        "median_ms": statistics.median(timings),
    }


def _busiest_animal(shelter: AnimalShelter) -> str:
    rows = shelter.aggregate([
        {"$group": {"_id": "$animal_id", "visits": {"$sum": 1}}},
        {"$sort": {"visits": -1, "_id": 1}},
        {"$limit": 1},
    ])
    return rows[0]["_id"]


def _only(shelter: AnimalShelter, name: str | None, keys: list | None) -> None:
    """Leave exactly one of the compared indexes in place, or none."""
    for other in BENCHMARK_INDEXES:
        drop_index(shelter, COLLECTION, other)
    if name:
        create_index(shelter, COLLECTION, name, keys)


def run_benchmark(shelter: AnimalShelter, runs: int = 15) -> list[dict]:
    """Measure every filter under each index choice, then restore the final indexes."""
    rows = []
    for configuration, name, keys in CONFIGURATIONS:
        _only(shelter, name, keys)
        for rescue_type in NAMES:
            rows.append({"configuration": configuration, "query": rescue_type,
                         **measure(shelter, rescue_query(rescue_type), runs)})
    animal = _busiest_animal(shelter)
    for configuration, name, keys in (("none", None, None), ("animal_history", "animal_history", HISTORY_KEYS)):
        _only(shelter, name, keys)
        rows.append({"configuration": configuration, "query": f"history of {animal}",
                     **measure(shelter, {"animal_id": animal}, runs)})
    drop_index(shelter, COLLECTION, "rescue_range_first")
    create_indexes(shelter)
    return rows
