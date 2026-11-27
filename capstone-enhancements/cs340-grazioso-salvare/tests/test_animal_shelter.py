import json
from dataclasses import replace

import pytest

from grazioso.animal_shelter import AnimalShelter
from grazioso.errors import DatabaseOperationError, InvalidInputError
from grazioso.loader import LoadReport, read_documents
from tests.conftest import free_port
from tests.paths import OUTCOMES

DOC = {"animal_id": "A006100", "animal_type": "Dog", "breed": "Spinone Italiano Mix"}


def real_record(animal_id):
    return next(d for d in read_documents(OUTCOMES, "outcomes", LoadReport()) if d["animal_id"] == animal_id)


def test_crud_round_trip(shelter):
    assert shelter.create(real_record("A649802")) is True
    assert shelter.read({"animal_id": "A649802"})[0]["breed"] == "Rottweiler"
    assert shelter.update({"animal_id": "A649802"}, {"outcome_subtype": "Partner"}) == 1
    assert shelter.delete({"animal_id": "A649802"}) == 1
    assert shelter.read({"animal_id": "A649802"}) == []


def test_create_does_not_mutate_caller(shelter):
    doc = dict(DOC)
    shelter.create(doc)
    assert "_id" not in doc


def test_create_uses_chosen_collection(shelter, mongo_settings):
    intakes = AnimalShelter(mongo_settings["app"], "intakes")
    try:
        intakes.create(DOC)
        assert intakes.count({}) == 1
        assert shelter.count({}) == 0
    finally:
        intakes.close()


def test_create_rejects_a_value_the_database_cannot_store(shelter):
    with pytest.raises(InvalidInputError):
        shelter.create({**DOC, "color": {"a set is not storable"}})
    assert shelter.count({}) == 0


@pytest.mark.parametrize("call", [
    lambda s: s.delete({}),
    lambda s: s.update({}, {"breed": "x"}),
])
def test_empty_write_filter_changes_nothing(loaded, call):
    with pytest.raises(InvalidInputError):
        call(loaded)
    assert loaded.count({}) == 14
    assert loaded.count({"breed": "x"}) == 0


def test_reader_can_read(mongo_settings, loaded):
    reader = AnimalShelter(mongo_settings["reader"])
    try:
        assert reader.count({"animal_id": "A006100"}) == 3
    finally:
        reader.close()


def test_reader_cannot_write(mongo_settings, loaded):
    reader = AnimalShelter(mongo_settings["reader"])
    try:
        with pytest.raises(DatabaseOperationError):
            reader.delete({"animal_id": "A006100"})
    finally:
        reader.close()
    assert loaded.count({"animal_id": "A006100"}) == 3


def test_wrong_password_raises(mongo_settings):
    wrong = AnimalShelter(replace(mongo_settings["app"], password="wrong"))
    try:
        with pytest.raises(DatabaseOperationError):
            wrong.read({})
    finally:
        wrong.close()


def test_server_down_raises(mongo_settings):
    nowhere = AnimalShelter(replace(mongo_settings["app"], port=free_port()))
    try:
        with pytest.raises(DatabaseOperationError):
            nowhere.read({})
    finally:
        nowhere.close()


def test_read_sort_skip_limit(loaded):
    rows = loaded.read({"animal_id": "A646776"}, sort=[("datetime", 1)], skip=1, limit=1)
    assert [r["datetime"].month for r in rows] == [7]


def test_read_projection(loaded):
    rows = loaded.read({"animal_id": "A649802"}, projection={"_id": 0, "breed": 1})
    assert rows == [{"breed": "Rottweiler"}]


def test_negative_skip_rejected(loaded):
    with pytest.raises(InvalidInputError):
        loaded.read({}, skip=-1)


def test_aggregate_returns_rows(loaded):
    rows = loaded.aggregate([{"$match": {"animal_id": "A646776"}}, {"$count": "n"}])
    assert rows == [{"n": 3}]


@pytest.mark.parametrize("pipeline", [
    [{"$out": "copy"}],
    [{"$merge": {"into": "copy"}}],
    [{"$match": {"$where": "true"}}],
    "not a list",
])
def test_aggregate_rejects(loaded, pipeline):
    with pytest.raises(InvalidInputError):
        loaded.aggregate(pipeline)


def test_audit_line_has_names_not_values(loaded, caplog):
    caplog.set_level("INFO", logger="grazioso.audit")
    loaded.read({"animal_id": "A006100"})
    line = json.loads(caplog.records[-1].message)
    assert (line["operation"], line["filter_fields"], line["affected"], line["status"]) == (
        "read", ["animal_id"], 3, "ok")
    assert line["user"] == "test_app"
    assert "A006100" not in caplog.records[-1].message


def test_audit_records_rejection(loaded, caplog):
    caplog.set_level("INFO", logger="grazioso.audit")
    with pytest.raises(InvalidInputError):
        loaded.delete({})
    line = json.loads(caplog.records[-1].message)
    assert (line["operation"], line["status"], line["affected"]) == ("delete", "rejected", 0)
