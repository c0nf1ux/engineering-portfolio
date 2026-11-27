"""Validated and audited Create, Read, Update and Delete for the shelter database."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager

from bson.errors import BSONError
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from grazioso.audit import AuditRecord, audit, field_names
from grazioso.config import Settings
from grazioso.errors import DatabaseOperationError, InvalidInputError
from grazioso.guards import check_changes, check_new_document, check_query, check_write_filter

# Pipeline stages that write to the database, which an aggregation here must never do.
WRITING_STAGES = frozenset({"$out", "$merge"})


class AnimalShelter:
    """CRUD operations for one collection of the shelter database."""

    def __init__(self, settings: Settings, collection: str = "animals"):
        self.username = settings.username
        # Passing the login as arguments keeps it out of a connection string, so
        # characters such as @ or : in a password cannot break or redirect it.
        self.client = MongoClient(
            host=settings.host,
            port=settings.port,
            username=settings.username,
            password=settings.password,
            authSource=settings.database,
            serverSelectionTimeoutMS=5000,
        )
        self.database = self.client[settings.database]
        self.collection = self.database[collection]

    @contextmanager
    def operation(self, name: str, fields: Iterable[str] = (), collection: str | None = None
                  ) -> Iterator[AuditRecord]:
        """Audit a database operation and turn driver errors into package errors."""
        with audit(name, self.username, collection or self.collection.name, fields) as record:
            try:
                yield record
            except BSONError as error:
                raise InvalidInputError(f"{name} was given a value the database cannot store: {error}") from error
            except PyMongoError as error:
                raise DatabaseOperationError(f"{name} failed: {error}") from error

    def create(self, data: dict) -> bool:
        """Insert one record. The caller's dictionary is not modified."""
        with self.operation("create", field_names(data)) as record:
            self.collection.insert_one(dict(check_new_document(data)))
            record.affected = 1
        return True

    def read(self, query: dict, projection: dict | None = None,
             sort: list[tuple[str, int]] | None = None, skip: int = 0, limit: int = 0) -> list[dict]:
        """Return matching records. A limit of 0 means no limit."""
        with self.operation("read", field_names(query)) as record:
            check_query(query)
            if skip < 0 or limit < 0:
                raise InvalidInputError("skip and limit cannot be negative")
            cursor = self.collection.find(query, projection, skip=skip, limit=limit)
            if sort:
                cursor = cursor.sort(sort)
            results = list(cursor)
            record.affected = len(results)
        return results

    def count(self, query: dict) -> int:
        with self.operation("count", field_names(query)) as record:
            record.affected = self.collection.count_documents(check_query(query))
        return record.affected

    def update(self, query: dict, data: dict) -> int:
        """Set new field values on every matching record and return how many changed."""
        with self.operation("update", field_names(query)) as record:
            check_write_filter(query)
            result = self.collection.update_many(query, {"$set": check_changes(data)})
            record.affected = result.modified_count
        return record.affected

    def delete(self, query: dict) -> int:
        """Delete every matching record and return how many were removed."""
        with self.operation("delete", field_names(query)) as record:
            record.affected = self.collection.delete_many(check_write_filter(query)).deleted_count
        return record.affected

    def aggregate(self, pipeline: list[dict]) -> list[dict]:
        """Run a read-only aggregation pipeline."""
        stages = pipeline if isinstance(pipeline, list) else []
        matched = [stage["$match"] for stage in stages if isinstance(stage, dict) and "$match" in stage]
        with self.operation("aggregate", field_names(matched)) as record:
            if not isinstance(pipeline, list):
                raise InvalidInputError("A pipeline must be a list of stages")
            for stage in pipeline:
                if WRITING_STAGES & check_query(stage).keys():
                    raise InvalidInputError("A pipeline here cannot write to the database")
            results = list(self.collection.aggregate(pipeline, allowDiskUse=True))
            record.affected = len(results)
        return results

    def close(self) -> None:
        self.client.close()
