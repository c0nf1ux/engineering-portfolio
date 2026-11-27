"""Checks that run before anything is sent to the database."""

from datetime import datetime

from grazioso.errors import InvalidInputError

# Operators that run JavaScript on the database server.
SCRIPT_OPERATORS = frozenset({"$where", "$function", "$accumulator"})
REQUIRED_TEXT_FIELDS = ("animal_id", "animal_type", "breed")
DATE_FIELDS = ("datetime", "date_of_birth")


def _reject_script_operators(value: object) -> None:
    if isinstance(value, dict):
        for key, inner in value.items():
            if key in SCRIPT_OPERATORS:
                raise InvalidInputError(f"Operator {key} is not allowed")
            _reject_script_operators(inner)
    elif isinstance(value, (list, tuple)):
        for inner in value:
            _reject_script_operators(inner)


def check_query(query: object) -> dict:
    """Return the filter if it is a dictionary with no server-side script operator."""
    if not isinstance(query, dict):
        raise InvalidInputError("A query must be a dictionary")
    _reject_script_operators(query)
    return query


def check_write_filter(query: object) -> dict:
    """Like check_query, but also refuse the empty filter, which matches every document.

    This does not judge how many documents a non-empty filter matches.
    """
    checked = check_query(query)
    if not checked:
        raise InvalidInputError("An update or delete needs a filter; an empty one matches every record")
    return checked


def _check_values(values: dict) -> None:
    """Check the fields that searches, sorting and analytics depend on.

    New records and updates share these rules, so an update cannot undo them.
    """
    for name in REQUIRED_TEXT_FIELDS:
        if name in values and not (isinstance(values[name], str) and values[name]):
            raise InvalidInputError(f"{name} must be non-empty text")
    for name in DATE_FIELDS:
        if values.get(name) is not None and not isinstance(values[name], datetime):
            raise InvalidInputError(f"{name} must be a datetime")
    if values.get("time_is_date_only") is not None and not isinstance(values["time_is_date_only"], bool):
        raise InvalidInputError("time_is_date_only must be True or False")
    age = values.get("age_upon_outcome_in_weeks")
    if age is not None and (isinstance(age, bool) or not isinstance(age, (int, float)) or not age >= 0):
        raise InvalidInputError("age_upon_outcome_in_weeks must be a number that is not negative")


def check_new_document(doc: object) -> dict:
    """Return the document if it has the required text fields and safe field names."""
    if not isinstance(doc, dict) or not doc:
        raise InvalidInputError("A new record must be a non-empty dictionary")
    for key in doc:
        if not isinstance(key, str) or key.startswith("$") or "." in key:
            raise InvalidInputError(f"Field name {key!r} is not allowed")
    for name in REQUIRED_TEXT_FIELDS:
        if name not in doc:
            raise InvalidInputError(f"A new record needs a value for {name}")
    _check_values(doc)
    return doc


def check_changes(changes: object) -> dict:
    """Return the new field values for an update if they are plain, valid fields."""
    if not isinstance(changes, dict) or not changes:
        raise InvalidInputError("An update needs at least one field to change")
    for key in changes:
        if not isinstance(key, str) or key.startswith("$") or key == "_id":
            raise InvalidInputError(f"Field {key!r} cannot be changed by an update")
    _check_values(changes)
    return changes
