"""Create the database logins, each with only the access it needs."""

from pymongo import MongoClient

from grazioso.config import Settings


def create_admin(client: MongoClient, admin: Settings) -> None:
    """Create the user that manages other users. Works without a login only on a new local server."""
    client["admin"].command(
        "createUser", admin.username, pwd=admin.password,
        roles=[{"role": "userAdminAnyDatabase", "db": "admin"}])


def create_users(admin_client: MongoClient, app: Settings, reader: Settings) -> list[str]:
    """Create a read and write user for loading and CRUD, and a read-only user for the dashboard.

    Existing users are left unchanged, and their names are returned.
    """
    existing = []
    for user, role in ((app, "readWrite"), (reader, "read")):
        database = admin_client[user.database]
        if database.command("usersInfo", user.username)["users"]:
            existing.append(user.username)
            continue
        database.command("createUser", user.username, pwd=user.password,
                         roles=[{"role": role, "db": user.database}])
    return existing
