"""Checks that run before anything is sent to the database."""

from grazioso.errors import InvalidInputError

# Operators that run JavaScript on the database server.
SCRIPT_OPERATORS = frozenset({"$where", "$function", "$accumulator"})
REQUIRED_TEXT_FIELDS = ("animal_id", "animal_type", "breed")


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


def check_new_document(doc: object) -> dict:
    """Return the document if it has the required text fields and safe field names."""
    if not isinstance(doc, dict) or not doc:
        raise InvalidInputError("A new record must be a non-empty dictionary")
    for key in doc:
        if not isinstance(key, str) or key.startswith("$") or "." in key:
            raise InvalidInputError(f"Field name {key!r} is not allowed")
    for name in REQUIRED_TEXT_FIELDS:
        value = doc.get(name)
        if not isinstance(value, str) or not value:
            raise InvalidInputError(f"A new record needs a text value for {name}")
    return doc


def check_changes(changes: object) -> dict:
    """Return the new field values for an update if they are plain fields."""
    if not isinstance(changes, dict) or not changes:
        raise InvalidInputError("An update needs at least one field to change")
    for key in changes:
        if not isinstance(key, str) or key.startswith("$") or key == "_id":
            raise InvalidInputError(f"Field {key!r} cannot be changed by an update")
    return changes
