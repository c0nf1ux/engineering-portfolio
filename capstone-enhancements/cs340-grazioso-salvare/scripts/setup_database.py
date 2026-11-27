"""Create the admin, application and read-only database users from environment settings.

Run once against a new local server started with --auth. Safe to run again.
"""

from _common import run
from pymongo import MongoClient
from pymongo.errors import OperationFailure, PyMongoError

from grazioso.config import load_settings
from grazioso.errors import DatabaseOperationError
from grazioso.users import create_admin, create_users

UNAUTHORIZED = 13


def main() -> None:
    admin, app, reader = (load_settings(role) for role in ("admin", "app", "reader"))
    try:
        with MongoClient(admin.host, admin.port, serverSelectionTimeoutMS=10000) as first:
            try:
                create_admin(first, admin)
                print(f"Created {admin.username}")
            except OperationFailure as error:
                if error.code != UNAUTHORIZED:
                    raise
                # A server that already has a user refuses anonymous changes.
                print(f"{admin.username} already exists")
        with MongoClient(admin.host, admin.port, username=admin.username, password=admin.password,
                         authSource="admin", serverSelectionTimeoutMS=10000) as client:
            existing = create_users(client, app, reader)
    except PyMongoError as error:
        raise DatabaseOperationError(f"Setting up users failed: {error}") from error
    for user in (app, reader):
        print(f"{user.username} already exists" if user.username in existing else f"Created {user.username}")


if __name__ == "__main__":
    run(main)
