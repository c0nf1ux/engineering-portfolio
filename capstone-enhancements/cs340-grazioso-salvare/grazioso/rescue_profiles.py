"""The dog profiles Grazioso Salvare looks for, defined once for the dashboard and analytics."""

from grazioso.errors import InvalidInputError

RESET = "Reset"

# The City of Austin data abbreviates some breed names. Both spellings are matched exactly.
_CHESAPEAKE = ("Chesapeake Bay Retriever", "Chesa Bay Retr")
_DOBERMAN = ("Doberman Pinscher", "Doberman Pinsch")

# Name: (breeds, sex, youngest age in weeks, oldest age in weeks)
_PROFILES: dict[str, tuple[tuple[str, ...], str, int, int]] = {
    "Water Rescue": (
        ("Labrador Retriever Mix", *_CHESAPEAKE, "Newfoundland"),
        "Intact Female", 26, 156),
    "Mountain or Wilderness Rescue": (
        ("German Shepherd", "Alaskan Malamute", "Old English Sheepdog", "Siberian Husky", "Rottweiler"),
        "Intact Male", 26, 156),
    "Disaster or Individual Tracking": (
        (*_DOBERMAN, "German Shepherd", "Golden Retriever", "Bloodhound", "Rottweiler"),
        "Intact Male", 20, 300),
}
NAMES: tuple[str, ...] = tuple(_PROFILES)


def rescue_query(name: str) -> dict:
    """Return a new database filter for a rescue type. "Reset" matches every record."""
    if name == RESET:
        return {}
    if name not in _PROFILES:
        raise InvalidInputError(f"Unknown rescue type {name!r}")
    breeds, sex, youngest, oldest = _PROFILES[name]
    return {
        "sex_upon_outcome": sex,
        "breed": {"$in": list(breeds)},
        "age_upon_outcome_in_weeks": {"$gte": youngest, "$lte": oldest},
    }
