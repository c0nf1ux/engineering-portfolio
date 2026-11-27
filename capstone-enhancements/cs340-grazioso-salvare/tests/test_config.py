import pytest

from grazioso.config import load_settings
from grazioso.errors import ConfigError

ENV = {
    "AAC_DB_HOST": "127.0.0.1",
    "AAC_DB_PORT": "27017",
    "AAC_DB_NAME": "aac",
    "AAC_APP_USER": "u",
    "AAC_APP_PASSWORD": "p@ss:word",
}


def test_loads_role_settings():
    s = load_settings("app", ENV)
    assert (s.host, s.port, s.database, s.username, s.password) == (
        "127.0.0.1", 27017, "aac", "u", "p@ss:word")


@pytest.mark.parametrize("missing", list(ENV))
def test_missing_variable_names_it(missing):
    with pytest.raises(ConfigError, match=missing):
        load_settings("app", {k: v for k, v in ENV.items() if k != missing})


def test_password_not_in_repr():
    assert "p@ss:word" not in repr(load_settings("app", ENV))


def test_non_numeric_port_rejected():
    with pytest.raises(ConfigError, match="AAC_DB_PORT"):
        load_settings("app", {**ENV, "AAC_DB_PORT": "abc"})


def test_unknown_role_rejected():
    with pytest.raises(ConfigError, match="owner"):
        load_settings("owner", ENV)
