import json

import pytest

from grazioso.errors import DatabaseOperationError, InvalidInputError
from grazioso.loader import load_collection
from tests.paths import INTAKES, OUTCOMES


def stored(shelter, name="animals"):
    return shelter.database[name].count_documents({})


def test_loads_outcomes_into_animals(shelter):
    report = load_collection(shelter, OUTCOMES, "outcomes")
    assert report.rows_loaded == 14
    assert stored(shelter) == 14


def test_loads_intakes_into_intakes(shelter):
    report = load_collection(shelter, INTAKES, "intakes", batch_size=4)
    assert report.rows_loaded == 11
    assert stored(shelter, "intakes") == 11
    assert stored(shelter) == 0


def test_second_load_is_refused(shelter):
    load_collection(shelter, OUTCOMES, "outcomes")
    with pytest.raises(InvalidInputError, match="replace"):
        load_collection(shelter, OUTCOMES, "outcomes")
    assert stored(shelter) == 14


def test_replace_does_not_double(shelter):
    load_collection(shelter, OUTCOMES, "outcomes")
    load_collection(shelter, OUTCOMES, "outcomes", replace=True)
    assert stored(shelter) == 14


def test_wrong_header_drops_nothing(shelter, tmp_path):
    load_collection(shelter, OUTCOMES, "outcomes")
    wrong = tmp_path / "wrong.csv"
    wrong.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(InvalidInputError, match="columns"):
        load_collection(shelter, wrong, "outcomes", replace=True)
    assert stored(shelter) == 14


def test_bad_row_anywhere_drops_nothing(shelter, tmp_path):
    load_collection(shelter, OUTCOMES, "outcomes")
    lines = OUTCOMES.read_text(encoding="utf-8").splitlines()
    lines[-1] = lines[-1].replace("2017-06-05T18:09:00", "not a date").replace("2017-06-05T15:31:00", "not a date")
    broken = tmp_path / "broken.csv"
    broken.write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(InvalidInputError, match="line"):
        load_collection(shelter, broken, "outcomes", replace=True, batch_size=4)
    assert stored(shelter) == 14


def test_reader_cannot_load(mongo_settings, shelter):
    from grazioso.animal_shelter import AnimalShelter

    reader = AnimalShelter(mongo_settings["reader"])
    try:
        with pytest.raises(DatabaseOperationError):
            load_collection(reader, OUTCOMES, "outcomes")
    finally:
        reader.close()
    assert stored(shelter) == 0


def test_load_is_audited(shelter, caplog):
    caplog.set_level("INFO", logger="grazioso.audit")
    load_collection(shelter, OUTCOMES, "outcomes")
    line = json.loads(caplog.records[-1].message)
    assert (line["operation"], line["collection"], line["affected"], line["status"]) == (
        "load", "animals", 14, "ok")


def test_file_with_no_rows_drops_nothing(shelter, tmp_path):
    load_collection(shelter, OUTCOMES, "outcomes")
    empty = tmp_path / "empty.csv"
    empty.write_text(OUTCOMES.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
    with pytest.raises(InvalidInputError, match="no rows"):
        load_collection(shelter, empty, "outcomes", replace=True)
    assert stored(shelter) == 14


def test_no_staging_collection_is_left_behind(shelter):
    load_collection(shelter, OUTCOMES, "outcomes")
    assert sorted(shelter.database.list_collection_names()) == ["animals"]


def test_missing_file_is_named(shelter, tmp_path):
    with pytest.raises(InvalidInputError, match="absent.csv"):
        load_collection(shelter, tmp_path / "absent.csv", "outcomes")
