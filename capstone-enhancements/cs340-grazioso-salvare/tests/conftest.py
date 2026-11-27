"""A temporary MongoDB server with login enabled, loaded with real sample rows."""

import os
import secrets
import socket
import subprocess

import pytest
from pymongo import MongoClient

from grazioso.config import Settings
from grazioso.loader import LoadReport, read_documents
from tests.paths import INTAKES, OUTCOMES


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def mongo_settings(tmp_path_factory):
    binary = os.environ.get("MONGOD_PATH")
    if not binary:
        pytest.fail("Set MONGOD_PATH to the full path of a mongod 6.0 or newer program")

    from grazioso.users import create_admin, create_users

    folder = tmp_path_factory.mktemp("mongo")
    (folder / "data").mkdir()
    port = free_port()
    settings = {
        role: Settings("127.0.0.1", port, "aac", f"test_{role}", secrets.token_urlsafe(16))
        for role in ("admin", "app", "reader")
    }
    server = subprocess.Popen(
        [binary, "--dbpath", str(folder / "data"), "--port", str(port), "--bind_ip", "127.0.0.1",
         "--auth", "--wiredTigerCacheSizeGB", "0.25", "--logpath", str(folder / "mongod.log")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        # The first user can be created without a login, from this computer only.
        with MongoClient("127.0.0.1", port, serverSelectionTimeoutMS=30000) as first:
            create_admin(first, settings["admin"])
        admin = settings["admin"]
        with MongoClient("127.0.0.1", port, username=admin.username, password=admin.password,
                         authSource="admin") as admin_client:
            create_users(admin_client, settings["app"], settings["reader"])
        yield settings
    finally:
        server.terminate()
        server.wait(timeout=30)


@pytest.fixture
def shelter(mongo_settings):
    from grazioso.animal_shelter import AnimalShelter

    instance = AnimalShelter(mongo_settings["app"])
    for name in ("animals", "intakes"):
        instance.database[name].drop()
    yield instance
    instance.close()


@pytest.fixture
def loaded(shelter):
    """The shelter with both sample files inserted."""
    for name, path, kind in (("animals", OUTCOMES, "outcomes"), ("intakes", INTAKES, "intakes")):
        shelter.database[name].insert_many(list(read_documents(path, kind, LoadReport())))
    return shelter
