from datetime import date, datetime

import pytest

from grazioso.errors import InvalidInputError
from grazioso.loader import LoadReport, parse_intake_time, parse_outcome_time, read_documents
from tests.paths import INTAKES, OUTCOMES


def test_outcome_time_forms():
    assert parse_outcome_time("2017-12-07T00:00:00-05:00") == (datetime(2017, 12, 7), True)
    assert parse_outcome_time("2013-10-07T13:14:00") == (datetime(2013, 10, 7, 13, 14), False)


def test_intake_time():
    assert parse_intake_time("03/07/2014 02:26:00 PM") == datetime(2014, 3, 7, 14, 26)


def test_sample_outcomes_report():
    report = LoadReport()
    docs = list(read_documents(OUTCOMES, "outcomes", report))
    assert (report.rows_read, len(docs), report.duplicates_dropped,
            report.born_after_outcome, report.date_only) == (15, 14, 1, 1, 1)
    assert report.rows_loaded == 14


def test_sample_intakes_report():
    report = LoadReport()
    docs = list(read_documents(INTAKES, "intakes", report))
    assert (report.rows_read, len(docs), report.duplicates_dropped) == (12, 11, 1)


def test_age_in_weeks_derived_or_empty():
    docs = read_documents(OUTCOMES, "outcomes", LoadReport())
    by_visit = {(d["animal_id"], d["datetime"].date()): d for d in docs}
    assert by_visit["A662991", date(2013, 10, 7)]["age_upon_outcome_in_weeks"] == pytest.approx(108.2216, abs=1e-3)
    assert by_visit["A660928", date(2013, 12, 1)]["age_upon_outcome_in_weeks"] is None


def test_empty_text_becomes_none():
    docs = list(read_documents(OUTCOMES, "outcomes", LoadReport()))
    unnamed = next(d for d in docs if d["animal_id"] == "A664776")
    assert unnamed["name"] is None


def test_bad_date_names_line(tmp_path):
    lines = OUTCOMES.read_text(encoding="utf-8").splitlines()
    bad = tmp_path / "bad.csv"
    broken = lines[1].replace("2017-12-07T00:00:00-05:00", "not a date")
    bad.write_text("\n".join([lines[0], broken]), encoding="utf-8")
    with pytest.raises(InvalidInputError, match="line 2"):
        list(read_documents(bad, "outcomes", LoadReport()))


def test_wrong_header_rejected():
    with pytest.raises(InvalidInputError, match="columns"):
        list(read_documents(INTAKES, "outcomes", LoadReport()))


def test_unknown_kind_rejected():
    with pytest.raises(InvalidInputError, match="adoptions"):
        list(read_documents(OUTCOMES, "adoptions", LoadReport()))


@pytest.mark.parametrize("damage", [lambda line: line + ",extra", lambda line: line.rsplit(",", 1)[0]])
def test_row_with_wrong_number_of_fields_names_line(tmp_path, damage):
    lines = OUTCOMES.read_text(encoding="utf-8").splitlines()
    bad = tmp_path / "bad.csv"
    bad.write_text("\n".join([lines[0], damage(lines[1])]), encoding="utf-8")
    with pytest.raises(InvalidInputError, match="line 2"):
        list(read_documents(bad, "outcomes", LoadReport()))


def test_file_that_is_not_text_is_rejected(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_bytes(OUTCOMES.read_bytes().splitlines()[0] + b"\n\xff\xfe\x00")
    with pytest.raises(InvalidInputError, match="bad.csv"):
        list(read_documents(bad, "outcomes", LoadReport()))
