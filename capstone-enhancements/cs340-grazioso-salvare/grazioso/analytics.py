"""Summaries that help Grazioso Salvare decide where and when to look for dogs.

Every function runs its heavy work inside the database with an aggregation pipeline.
"""

from grazioso.animal_shelter import AnimalShelter
from grazioso.rescue_profiles import NAMES, rescue_query

UNKNOWN = "Unknown"
OTHER = "Other"
# Upper edge in days and label for each stay-length bucket. Longer stays are "366+".
_BUCKET_EDGES = ((0, "0"), (3, "1-3"), (7, "4-7"), (14, "8-14"), (30, "15-30"), (90, "31-90"), (365, "91-365"))
_LONGEST = "366+"
BUCKETS = tuple(label for _, label in _BUCKET_EDGES) + (_LONGEST,)
_OUTCOME_TYPE = {"$ifNull": ["$outcome_type", UNKNOWN]}


def _with_shares(counts: dict[str, int]) -> dict:
    """Turn outcome counts into a total and a list ordered by count, then name."""
    total = sum(counts.values())
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return {
        "total": total,
        "outcomes": [{"outcome_type": name, "count": count, "share": count / total} for name, count in ordered],
    }


def outcome_rates_by_breed(shelter: AnimalShelter, min_count: int = 30,
                           animal_type: str | None = None) -> list[dict]:
    """How each breed's visits end, for breeds with enough outcomes to compare."""
    pipeline = [{"$match": {"animal_type": animal_type}}] if animal_type else []
    pipeline += [
        {"$group": {"_id": {"breed": "$breed", "outcome_type": _OUTCOME_TYPE}, "count": {"$sum": 1}}},
        {"$group": {"_id": "$_id.breed", "total": {"$sum": "$count"},
                    "outcomes": {"$push": {"outcome_type": "$_id.outcome_type", "count": "$count"}}}},
        {"$match": {"total": {"$gte": min_count}}},
        {"$sort": {"total": -1, "_id": 1}},
    ]
    return [
        {"breed": row["_id"],
         **_with_shares({item["outcome_type"]: item["count"] for item in row["outcomes"]})}
        for row in shelter.aggregate(pipeline)
    ]


def outcome_rates_by_rescue_type(shelter: AnimalShelter) -> list[dict]:
    """How the candidates for each rescue type left the shelter."""
    results = []
    for name in NAMES:
        rows = shelter.aggregate([
            {"$match": rescue_query(name)},
            {"$group": {"_id": _OUTCOME_TYPE, "count": {"$sum": 1}}},
        ])
        results.append({"rescue_type": name, **_with_shares({row["_id"]: row["count"] for row in rows})})
    return results


def breed_counts(shelter: AnimalShelter, query: dict, top: int = 10) -> list[dict]:
    """The most common breeds among matching records, with the rest combined as "Other"."""
    rows = shelter.aggregate([
        {"$match": query},
        {"$group": {"_id": "$breed", "count": {"$sum": 1}}},
        {"$sort": {"count": -1, "_id": 1}},
    ])
    counts = [{"breed": row["_id"], "count": row["count"]} for row in rows[:top]]
    remainder = sum(row["count"] for row in rows[top:])
    if remainder:
        counts.append({"breed": OTHER, "count": remainder})
    return counts


def _stay_pipeline() -> list[dict]:
    """Pair each outcome with the intake immediately before it for the same animal."""
    end_of_day = {"$dateAdd": {"startDate": "$datetime", "unit": "second", "amount": 24 * 60 * 60 - 1}}
    return [
        {"$project": {
            "animal_id": 1, "animal_type": 1, "outcome_type": 1, "at": "$datetime",
            "order": {"$literal": 1},
            # A date-only outcome sorts at the end of its day, after any intake that day.
            "sort_at": {"$cond": ["$time_is_date_only", end_of_day, "$datetime"]}}},
        {"$unionWith": {"coll": "intakes", "pipeline": [
            # An intake with no time cannot be placed before or after anything.
            {"$match": {"datetime": {"$type": "date"}}},
            {"$project": {"animal_id": 1, "at": "$datetime", "sort_at": "$datetime",
                          "order": {"$literal": 0}}}]}},
        # One sorted pass per animal, instead of searching the intakes once for every outcome.
        {"$setWindowFields": {
            "partitionBy": "$animal_id",
            "sortBy": {"sort_at": 1, "order": 1},
            "output": {"previous": {"$shift": {"output": {"order": "$order", "at": "$at"}, "by": -1}}}}},
        {"$match": {"order": 1}},
        {"$set": {"paired": {"$eq": ["$previous.order", 0]}}},
        {"$facet": {
            "buckets": [
                {"$match": {"paired": True}},
                {"$set": {"days": {"$dateDiff": {"startDate": "$previous.at", "endDate": "$at", "unit": "day"}}}},
                {"$group": {
                    "_id": {
                        "animal_type": "$animal_type",
                        "outcome_type": _OUTCOME_TYPE,
                        "bucket": {"$switch": {
                            "branches": [{"case": {"$lte": ["$days", upper]}, "then": label}
                                         for upper, label in _BUCKET_EDGES],
                            "default": _LONGEST}}},
                    "count": {"$sum": 1}}},
            ],
            "outcomes": [{"$group": {"_id": "$paired", "count": {"$sum": 1}}}],
        }},
    ]


def stay_length_distribution(shelter: AnimalShelter) -> dict:
    """Days from intake to outcome, by animal type and outcome, with unpaired records counted."""
    result = shelter.aggregate(_stay_pipeline())
    facets = result[0] if result else {"buckets": [], "outcomes": []}
    outcomes = {row["_id"]: row["count"] for row in facets["outcomes"]}
    paired = outcomes.get(True, 0)
    with shelter.operation("count", collection="intakes") as record:
        record.affected = shelter.database.intakes.count_documents({})
    buckets = [{**row["_id"], "count": row["count"]} for row in facets["buckets"]]
    buckets.sort(key=lambda row: (str(row["animal_type"]), row["outcome_type"], BUCKETS.index(row["bucket"])))
    return {
        "buckets": buckets,
        "paired": paired,
        "unpaired_outcomes": outcomes.get(False, 0),
        "unpaired_intakes": record.affected - paired,
    }
