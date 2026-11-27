"""One log line for every database operation: who, what, how many, how long, and the result.

Only field names are recorded. Filter values, new values and passwords are never logged.
"""

import json
import logging
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from grazioso.errors import InvalidInputError

logger = logging.getLogger("grazioso.audit")


@dataclass
class AuditRecord:
    affected: int = 0


def field_names(query: object) -> list[str]:
    """Return the sorted field names used anywhere in a filter, leaving out operators."""
    names: set[str] = set()

    def collect(value: object) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                if isinstance(key, str) and not key.startswith("$"):
                    names.add(key)
                collect(inner)
        elif isinstance(value, (list, tuple)):
            for inner in value:
                collect(inner)

    collect(query)
    return sorted(names)


def configure_audit_log(path: Path) -> logging.FileHandler:
    """Append audit lines to a file. Without this, Python discards informational messages."""
    target = str(Path(path).resolve())
    for handler in logger.handlers:
        if isinstance(handler, logging.FileHandler) and handler.baseFilename == target:
            return handler
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(target, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return handler


@contextmanager
def audit(operation: str, user: str, collection: str, fields: Iterable[str]) -> Iterator[AuditRecord]:
    """Time the enclosed operation and log it, whether it succeeds, is rejected or fails."""
    record = AuditRecord()
    started = time.perf_counter()
    status = "error"
    try:
        yield record
        status = "ok"
    except InvalidInputError:
        status = "rejected"
        raise
    finally:
        logger.info(json.dumps({
            "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "user": user,
            "operation": operation,
            "collection": collection,
            "filter_fields": list(fields),
            "affected": record.affected,
            "duration_ms": round((time.perf_counter() - started) * 1000, 3),
            "status": status,
        }))
