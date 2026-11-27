import json
import logging
import re

import dash
import pytest

from grazioso.dashboard_data import COLUMNS, PAGE_SIZE, map_points, table_page
from tests.paths import DATA

PROJECT = DATA.parent.parent
NOTEBOOK = PROJECT / "dashboard" / "ProjectTwoDashboard.ipynb"
# password = "..." or PASS = '...', including the escaped quote a notebook file stores.
PASSWORD_LITERAL = re.compile(r"""\bpass(word)?\s*=\s*\\?["']""", re.IGNORECASE)


def test_page_size_matches_the_original_table():
    assert PAGE_SIZE == 10


def test_first_and_second_page(loaded):
    first, pages = table_page(loaded, "Reset", 0, [])
    second, _ = table_page(loaded, "Reset", 1, [])
    assert (len(first), len(second), pages) == (10, 4, 2)


def test_rows_are_ready_for_the_browser(loaded):
    rows, _ = table_page(loaded, "Reset", 0, [{"column_id": "datetime", "direction": "desc"}])
    assert list(rows[0]) == list(COLUMNS)
    assert rows[0]["datetime"] == "2017-12-07T00:00:00"
    json.dumps(rows)


def test_filter_limits_rows(loaded):
    rows, pages = table_page(loaded, "Water Rescue", 0, [])
    assert (len(rows), pages) == (2, 1)


def test_page_past_the_end_is_empty(loaded):
    assert table_page(loaded, "Reset", 5, []) == ([], 2)


def test_unknown_sort_column_is_ignored(loaded):
    unsorted, _ = table_page(loaded, "Reset", 0, [])
    odd, _ = table_page(loaded, "Reset", 0, [{"column_id": "nope", "direction": "asc"}])
    assert odd == unsorted


def test_no_matches_still_has_one_page(shelter):
    assert table_page(shelter, "Water Rescue", 0, []) == ([], 1)


def test_map_points_empty_for_austin_rows(loaded):
    rows, _ = table_page(loaded, "Reset", 0, [])
    assert map_points(rows) == []


def test_map_points_uses_coordinates_when_a_record_has_them():
    # Coordinates of the Austin city center, used only to exercise the plotting path.
    rows = [{"name": None, "location_lat": "30.2672", "location_long": "-97.7431"},
            {"name": "x", "location_lat": "not a number", "location_long": "0"}]
    assert map_points(rows) == [(30.2672, -97.7431, "Unknown")]


@pytest.fixture
def notebook(mongo_settings, loaded, monkeypatch, tmp_path):
    """Run the notebook's code against the test server without starting a web server."""
    reader = mongo_settings["reader"]
    for name, value in {
        "AAC_DB_HOST": reader.host, "AAC_DB_PORT": str(reader.port), "AAC_DB_NAME": reader.database,
        "AAC_READER_USER": reader.username, "AAC_READER_PASSWORD": reader.password,
        "AAC_AUDIT_LOG": str(tmp_path / "audit.log"),
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(dash.Dash, "run", lambda self, *args, **kwargs: None)
    monkeypatch.chdir(NOTEBOOK.parent)
    namespace: dict = {"__name__": "notebook"}
    for cell in json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]:
        if cell["cell_type"] == "code":
            exec(compile("".join(cell["source"]), str(NOTEBOOK), "exec"), namespace)
    yield namespace
    namespace["shelter"].close()
    audit_logger = logging.getLogger("grazioso.audit")
    for handler in list(audit_logger.handlers):
        if isinstance(handler, logging.FileHandler):
            audit_logger.removeHandler(handler)
            handler.close()


def component_ids(node, found=None):
    found = set() if found is None else found
    if isinstance(node, dict):
        if "id" in node.get("props", {}):
            found.add(node["props"]["id"])
        for value in node.values():
            component_ids(value, found)
    elif isinstance(node, list):
        for value in node:
            component_ids(value, found)
    return found


def test_notebook_uses_the_read_only_login(notebook):
    assert notebook["shelter"].username == "test_reader"


def test_dashboard_pages_load_and_callbacks_point_at_real_components(notebook):
    client = notebook["app"].server.test_client()
    assert client.get("/").status_code == 200
    ids = component_ids(client.get("/_dash-layout").get_json())
    dependencies = client.get("/_dash-dependencies").get_json()
    assert len(dependencies) == 4
    for callback in dependencies:
        assert {item["id"] for item in callback["inputs"]} <= ids
    assert {"datatable-id", "graph-id", "map-id", "filter-type", "message-id"} <= ids


@pytest.mark.parametrize("filter_type, expected", [
    ("Reset", 10), ("Water Rescue", 2), ("Mountain or Wilderness Rescue", 2),
    ("Disaster or Individual Tracking", 3)])
def test_table_callback(notebook, filter_type, expected):
    data, pages, message = notebook["update_datatable"](filter_type, 0, [])
    assert (len(data), message) == (expected, "")
    assert pages >= 1


def test_changing_filter_returns_to_the_first_page(notebook):
    assert notebook["reset_page"]("Water Rescue") == 0


def test_chart_callback(notebook):
    assert type(notebook["update_graph"]("Reset")).__name__ == "Graph"


def test_map_callback_explains_missing_coordinates(notebook):
    data, _, _ = notebook["update_datatable"]("Reset", 0, [])
    assert "no coordinates" in str(notebook["update_map"](data))
    assert "No records" in str(notebook["update_map"]([]))


def test_callbacks_show_a_message_instead_of_crashing(notebook):
    data, pages, message = notebook["update_datatable"]("Cave Rescue", 0, [])
    assert (data, pages) == ([], 1)
    assert "Cave Rescue" in message
    assert "Cave Rescue" in str(notebook["update_graph"]("Cave Rescue"))


def test_notebook_holds_no_credentials_or_old_paths():
    text = NOTEBOOK.read_text(encoding="utf-8")
    # A password written into the code, such as password = "..." or PASS = '...'.
    assert not PASSWORD_LITERAL.search(text)
    for forbidden in ("aacuser", "/home/codio"):
        assert forbidden not in text
