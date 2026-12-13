"""Data preparation for the dashboard, kept out of the notebook so it can be tested."""

import math
from datetime import datetime

from pymongo import ASCENDING, DESCENDING

from grazioso.animal_shelter import AnimalShelter
from grazioso.rescue_profiles import rescue_query

PAGE_SIZE = 10
COLUMNS = (
    "animal_id", "date_of_birth", "name", "datetime", "monthyear", "outcome_type", "outcome_subtype",
    "animal_type", "sex_upon_outcome", "age_upon_outcome", "breed", "color", "age_upon_outcome_in_weeks",
)


def _for_browser(record: dict) -> dict:
    values = {column: record.get(column) for column in COLUMNS}
    return {key: value.isoformat() if isinstance(value, datetime) else value for key, value in values.items()}


def table_page(shelter: AnimalShelter, filter_type: str, page: int | None, sort_by: list[dict] | None,
               page_size: int = PAGE_SIZE) -> tuple[list[dict], int]:
    """Return one page of rows for a rescue filter, and how many pages there are.

    The database does the sorting and paging, so the browser only receives the rows it shows.
    """
    query = rescue_query(filter_type)
    pages = max(1, math.ceil(shelter.count(query) / page_size))
    sort = [(item["column_id"], DESCENDING if item["direction"] == "desc" else ASCENDING)
            for item in sort_by or [] if item["column_id"] in COLUMNS]
    # A unique last key keeps records with equal values from moving between pages.
    sort.append(("_id", ASCENDING))
    records = shelter.read(query, sort=sort, skip=max(page or 0, 0) * page_size, limit=page_size)
    return [_for_browser(record) for record in records], pages


def map_points(rows: list[dict]) -> list[tuple[float, float, str]]:
    """Return (latitude, longitude, name) for the rows that have usable coordinates."""
    points = []
    for row in rows:
        try:
            point = float(row["location_lat"]), float(row["location_long"])
        except (KeyError, TypeError, ValueError):
            continue
        if not any(math.isnan(value) for value in point):
            points.append((*point, row.get("name") or "Unknown"))
    return points
