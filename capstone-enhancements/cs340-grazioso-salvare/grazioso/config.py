"""Connection settings, read from environment variables only."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

from grazioso.errors import ConfigError

ROLES = ("app", "reader", "admin")


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    database: str
    username: str
    # Left out of repr so the password cannot leak into a log or traceback.
    password: str = field(repr=False)


def load_settings(role: str, env: Mapping[str, str] = os.environ) -> Settings:
    """Return the settings for one database role, failing if anything is missing."""
    if role not in ROLES:
        raise ConfigError(f"Unknown role {role!r}; expected one of {', '.join(ROLES)}")

    def required(name: str) -> str:
        value = env.get(name)
        if not value:
            raise ConfigError(f"Environment variable {name} is not set")
        return value

    port_text = required("AAC_DB_PORT")
    if not port_text.isdigit():
        raise ConfigError(f"AAC_DB_PORT must be a number, got {port_text!r}")

    prefix = f"AAC_{role.upper()}"
    return Settings(
        host=required("AAC_DB_HOST"),
        port=int(port_text),
        database=required("AAC_DB_NAME"),
        username=required(f"{prefix}_USER"),
        password=required(f"{prefix}_PASSWORD"),
    )
