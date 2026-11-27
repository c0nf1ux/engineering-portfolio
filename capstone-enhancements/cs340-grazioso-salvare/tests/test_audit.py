import json
import logging

import pytest

from grazioso.audit import audit, configure_audit_log, field_names
from grazioso.errors import DatabaseOperationError


def test_field_names_at_any_depth_without_operators():
    query = {"$or": [{"breed": "x"}, {"age": {"$gte": 1}}], "sex": "y"}
    assert field_names(query) == ["age", "breed", "sex"]


@pytest.mark.parametrize("not_a_filter", [None, "x", 5])
def test_field_names_tolerates_rejected_input(not_a_filter):
    assert field_names(not_a_filter) == []


def test_failure_is_logged_and_raised(caplog):
    caplog.set_level("INFO", logger="grazioso.audit")
    with pytest.raises(DatabaseOperationError):
        with audit("read", "someone", "animals", ["breed"]):
            raise DatabaseOperationError("unreachable")
    line = json.loads(caplog.records[-1].message)
    assert (line["status"], line["user"], line["collection"]) == ("error", "someone", "animals")
    assert set(line) == {"time", "user", "operation", "collection", "filter_fields",
                         "affected", "duration_ms", "status"}


def test_configured_log_file_receives_entries(tmp_path):
    target = tmp_path / "audit.log"
    handler = configure_audit_log(target)
    try:
        with audit("count", "someone", "animals", []) as record:
            record.affected = 3
    finally:
        logging.getLogger("grazioso.audit").removeHandler(handler)
        handler.close()
    assert json.loads(target.read_text(encoding="utf-8").strip())["affected"] == 3


def test_configuring_the_same_file_twice_does_not_duplicate_entries(tmp_path):
    target = tmp_path / "audit.log"
    first = configure_audit_log(target)
    second = configure_audit_log(target)
    try:
        with audit("count", "someone", "animals", []):
            pass
    finally:
        logging.getLogger("grazioso.audit").removeHandler(first)
        first.close()
    assert second is first
    assert len(target.read_text(encoding="utf-8").splitlines()) == 1
