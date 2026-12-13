"""Indexes for the dashboard's rescue filters and for looking up one animal's visits."""

from pymongo import ASCENDING

from grazioso.animal_shelter import AnimalShelter

# Fields matched exactly come first and the age range comes last, so the database
# can jump to one sex and breed and then read only the ages it needs.
RESCUE_KEYS = [("sex_upon_outcome", ASCENDING), ("breed", ASCENDING), ("age_upon_outcome_in_weeks", ASCENDING)]
# The same fields with the range first, built only by the benchmark for comparison.
RANGE_FIRST_KEYS = [RESCUE_KEYS[2], RESCUE_KEYS[0], RESCUE_KEYS[1]]
HISTORY_KEYS = [("animal_id", ASCENDING), ("datetime", ASCENDING)]

FINAL_INDEXES = (
    ("animals", "rescue_filter", RESCUE_KEYS),
    ("animals", "animal_history", HISTORY_KEYS),
    ("intakes", "intake_history", HISTORY_KEYS),
)


def create_index(shelter: AnimalShelter, collection: str, name: str, keys: list[tuple[str, int]]) -> str:
    with shelter.operation("create_index", [field for field, _ in keys], collection):
        return shelter.database[collection].create_index(keys, name=name)


def drop_index(shelter: AnimalShelter, collection: str, name: str) -> None:
    """Drop an index if it is there."""
    if name not in shelter.database[collection].index_information():
        return
    with shelter.operation("drop_index", collection=collection):
        shelter.database[collection].drop_index(name)


def create_indexes(shelter: AnimalShelter) -> list[str]:
    return [create_index(shelter, *index) for index in FINAL_INDEXES]
