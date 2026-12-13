import pytest

from grazioso.errors import InvalidInputError
from grazioso.guards import check_changes, check_new_document, check_query, check_write_filter

DOC = {"animal_id": "A006100", "animal_type": "Dog", "breed": "Spinone Italiano Mix"}


@pytest.mark.parametrize("bad", [
    None,
    [],
    "x",
    {"$where": "true"},
    {"$or": [{"a": 1}, {"$where": "true"}]},
    {"a": {"$function": {}}},
    {"$expr": {"$accumulator": {}}},
])
def test_check_query_rejects(bad):
    with pytest.raises(InvalidInputError):
        check_query(bad)


def test_check_query_accepts_operators_used_by_the_dashboard():
    query = {"breed": {"$in": ["Newfoundland"]}, "age_upon_outcome_in_weeks": {"$gte": 26, "$lte": 156}}
    assert check_query(query) == query


def test_check_query_allows_an_empty_filter_for_reads():
    assert check_query({}) == {}


def test_write_filter_refuses_empty():
    with pytest.raises(InvalidInputError):
        check_write_filter({})


def test_write_filter_refuses_script_operators():
    with pytest.raises(InvalidInputError):
        check_write_filter({"$where": "true"})


def test_write_filter_accepts_targeted():
    assert check_write_filter({"animal_id": "A006100"}) == {"animal_id": "A006100"}


def test_new_document_accepts_required_fields():
    assert check_new_document(DOC) == DOC


@pytest.mark.parametrize("bad", [
    None,
    {},
    {**DOC, "animal_id": ""},
    {**DOC, "breed": 5},
    {**DOC, "$set": 1},
    {**DOC, "a.b": 1},
])
def test_new_document_rejects(bad):
    with pytest.raises(InvalidInputError):
        check_new_document(bad)


def test_changes_accepts_plain_fields():
    assert check_changes({"outcome_subtype": "Partner"}) == {"outcome_subtype": "Partner"}


@pytest.mark.parametrize("bad", [None, {}, {"$unset": {"breed": ""}}, {"_id": 1}])
def test_changes_rejects(bad):
    with pytest.raises(InvalidInputError):
        check_changes(bad)


# Values that would break sorting, age filters or the stay-length pipeline if stored.
BAD_VALUES = [
    {"datetime": "2017-12-07"},
    {"date_of_birth": "2007-07-09"},
    {"time_is_date_only": "no"},
    {"age_upon_outcome_in_weeks": "108"},
    {"age_upon_outcome_in_weeks": -1},
    {"age_upon_outcome_in_weeks": True},
]


@pytest.mark.parametrize("bad", BAD_VALUES)
def test_new_document_rejects_wrong_types(bad):
    with pytest.raises(InvalidInputError, match=next(iter(bad))):
        check_new_document({**DOC, **bad})


@pytest.mark.parametrize("bad", BAD_VALUES + [{"breed": ""}, {"animal_id": 5}, {"animal_type": None}])
def test_changes_are_held_to_the_same_rules_as_new_records(bad):
    with pytest.raises(InvalidInputError, match=next(iter(bad))):
        check_changes(bad)


def test_typed_fields_may_be_empty():
    empty = {"datetime": None, "date_of_birth": None, "age_upon_outcome_in_weeks": None}
    assert check_changes(empty) == empty
