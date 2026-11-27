"""Run the command-line scripts against the test server with the real sample rows."""

import os
import subprocess
import sys

import pytest

from tests.paths import DATA

PROJECT = DATA.parent.parent


@pytest.fixture
def run_script(mongo_settings, shelter, tmp_path):
    env = dict(os.environ, AAC_AUDIT_LOG=str(tmp_path / "audit.log"))
    for role, settings in mongo_settings.items():
        env |= {f"AAC_{role.upper()}_USER": settings.username, f"AAC_{role.upper()}_PASSWORD": settings.password}
    app = mongo_settings["app"]
    env |= {"AAC_DB_HOST": app.host, "AAC_DB_PORT": str(app.port), "AAC_DB_NAME": app.database}

    def run(name, *args):
        return subprocess.run(
            [sys.executable, str(PROJECT / "scripts" / name), *args],
            env=env, capture_output=True, text=True, timeout=120)

    run.env = env
    return run


def load_sample(run_script, results):
    return run_script("load_data.py", "--outcomes", str(DATA / "outcomes_sample.csv"),
                      "--intakes", str(DATA / "intakes_sample.csv"), "--results", str(results))


def test_setup_can_run_again(run_script):
    done = run_script("setup_database.py")
    assert done.returncode == 0, done.stderr
    assert done.stdout.count("already exists") == 3


def test_load_writes_a_report_and_refuses_to_overwrite(run_script, tmp_path, shelter):
    done = load_sample(run_script, tmp_path)
    assert done.returncode == 0, done.stderr
    report = (tmp_path / "load_report.md").read_text(encoding="utf-8")
    assert "| outcomes | 15 | 14 | 1 | 1 | 1 |" in report
    assert "| intakes | 12 | 11 | 1 | 0 | 0 |" in report
    assert "rescue_filter" in shelter.database.animals.index_information()
    again = load_sample(run_script, tmp_path)
    assert again.returncode == 1
    assert "replace" in again.stderr
    assert "Traceback" not in again.stderr


def test_benchmark_and_analytics_write_results(run_script, tmp_path):
    assert load_sample(run_script, tmp_path).returncode == 0
    bench = run_script("benchmark_indexes.py", "--runs", "1", "--results", str(tmp_path))
    assert bench.returncode == 0, bench.stderr
    assert "| none | Water Rescue | 2 | 14 | 0 |" in (tmp_path / "benchmark.md").read_text(encoding="utf-8")
    analytics = run_script("run_analytics.py", "--min-count", "4", "--results", str(tmp_path))
    assert analytics.returncode == 0, analytics.stderr
    text = (tmp_path / "analytics.md").read_text(encoding="utf-8")
    assert "Paired visits: 10" in text
    assert "Plain Python pairing matches the pipeline: yes" in text


def test_missing_setting_is_explained(run_script):
    del run_script.env["AAC_APP_PASSWORD"]
    done = run_script("load_data.py")
    assert done.returncode == 1
    assert "AAC_APP_PASSWORD" in done.stderr
    assert "Traceback" not in done.stderr
