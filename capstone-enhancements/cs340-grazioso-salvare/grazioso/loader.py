"""Turn the City of Austin shelter CSV files into database documents."""

import csv
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, time
from itertools import batched
from pathlib import Path

from pymongo.errors import PyMongoError

from grazioso.animal_shelter import AnimalShelter
from grazioso.errors import InvalidInputError

OUTCOME_COLUMNS = (
    "Animal ID", "Date of Birth", "Name", "DateTime", "MonthYear", "Outcome Type", "Outcome Subtype",
    "Animal Type", "Sex upon Outcome", "Age upon Outcome", "Breed", "Color",
)
INTAKE_COLUMNS = (
    "Animal ID", "Name", "DateTime", "MonthYear", "Found Location", "Intake Type", "Intake Condition",
    "Animal Type", "Sex upon Intake", "Age upon Intake", "Breed", "Color",
)
SECONDS_PER_WEEK = 7 * 24 * 60 * 60
# Which collection each kind of file fills. The dashboard has always read "animals".
TARGETS = {"outcomes": "animals", "intakes": "intakes"}


@dataclass
class LoadReport:
    """Counts from reading one file."""

    rows_read: int = 0
    rows_loaded: int = 0
    duplicates_dropped: int = 0
    born_after_outcome: int = 0
    date_only: int = 0


def parse_outcome_time(text: str) -> tuple[datetime, bool]:
    """Return the local shelter time and whether the source gave only a date.

    The source mixes two forms, with and without a "-05:00" suffix. Both are local
    time, so the suffix is dropped. A time of exactly midnight means date only.
    """
    moment = datetime.fromisoformat(text).replace(tzinfo=None)
    return moment, moment.time() == time(0)


def parse_intake_time(text: str) -> datetime:
    return datetime.strptime(text, "%m/%d/%Y %I:%M:%S %p")


def outcome_document(row: dict) -> dict:
    moment, date_only = parse_outcome_time(row["DateTime"] or "")
    born = datetime.fromisoformat(row["Date of Birth"]) if row["Date of Birth"] else None
    age_in_weeks = None
    if born is not None and born.date() <= moment.date():
        age_in_weeks = (moment - born).total_seconds() / SECONDS_PER_WEEK
    return {
        "animal_id": row["Animal ID"],
        "date_of_birth": born,
        "name": row["Name"],
        "datetime": moment,
        "time_is_date_only": date_only,
        "monthyear": row["MonthYear"],
        "outcome_type": row["Outcome Type"],
        "outcome_subtype": row["Outcome Subtype"],
        "animal_type": row["Animal Type"],
        "sex_upon_outcome": row["Sex upon Outcome"],
        "age_upon_outcome": row["Age upon Outcome"],
        "breed": row["Breed"],
        "color": row["Color"],
        "age_upon_outcome_in_weeks": age_in_weeks,
    }


def intake_document(row: dict) -> dict:
    return {
        "animal_id": row["Animal ID"],
        "name": row["Name"],
        "datetime": parse_intake_time(row["DateTime"] or ""),
        "monthyear": row["MonthYear"],
        "found_location": row["Found Location"],
        "intake_type": row["Intake Type"],
        "intake_condition": row["Intake Condition"],
        "animal_type": row["Animal Type"],
        "sex_upon_intake": row["Sex upon Intake"],
        "age_upon_intake": row["Age upon Intake"],
        "breed": row["Breed"],
        "color": row["Color"],
    }


KINDS: dict[str, tuple[tuple[str, ...], Callable[[dict], dict]]] = {
    "outcomes": (OUTCOME_COLUMNS, outcome_document),
    "intakes": (INTAKE_COLUMNS, intake_document),
}


def _rows(path: Path, kind: str, columns: tuple[str, ...]) -> Iterator[tuple[int, dict]]:
    """Yield each row with its line number, rejecting files that are not well-formed."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if tuple(reader.fieldnames or ()) != columns:
                raise InvalidInputError(f"{path.name} does not have the expected {kind} columns")
            for row in reader:
                # A long row puts extra values under None; a short row leaves values as None.
                if None in row or None in row.values():
                    raise InvalidInputError(f"{path.name} line {reader.line_num}: wrong number of fields")
                yield reader.line_num, row
    except (UnicodeDecodeError, csv.Error) as error:
        raise InvalidInputError(f"{path.name} could not be read as a UTF-8 CSV file: {error}") from error


def read_documents(path: Path, kind: str, report: LoadReport) -> Iterator[dict]:
    """Yield one document per distinct row, counting what was dropped or flagged in report."""
    if kind not in KINDS:
        raise InvalidInputError(f"Unknown kind of file {kind!r}; expected {' or '.join(KINDS)}")
    columns, convert = KINDS[kind]
    if not path.is_file():
        raise InvalidInputError(f"{path.name} was not found")
    seen: set[tuple] = set()
    for line, row in _rows(path, kind, columns):
        report.rows_read += 1
        identity = tuple(row.values())
        if identity in seen:
            report.duplicates_dropped += 1
            continue
        seen.add(identity)
        try:
            document = convert({key: (value or None) for key, value in row.items()})
        except (ValueError, TypeError) as error:
            raise InvalidInputError(f"{path.name} line {line}: {error}") from error
        if kind == "outcomes":
            report.date_only += document["time_is_date_only"]
            report.born_after_outcome += (
                document["date_of_birth"] is not None and document["age_upon_outcome_in_weeks"] is None)
        report.rows_loaded += 1
        yield document


def load_collection(shelter: AnimalShelter, path: Path, kind: str, replace: bool = False,
                    batch_size: int = 5000) -> LoadReport:
    """Fill a collection from a file, changing nothing unless the whole file loads.

    Rows go into a staging collection first. Only after every row is stored does it
    take the place of the target, so a bad file cannot leave the data half replaced.
    """
    report = LoadReport()
    target = TARGETS.get(kind)
    with shelter.operation("load", collection=target or kind) as record:
        if target is None:
            raise InvalidInputError(f"Unknown kind of file {kind!r}; expected {' or '.join(TARGETS)}")
        if not replace and shelter.database[target].count_documents({}, limit=1):
            raise InvalidInputError(f"{target} already has records; pass replace=True to overwrite them")
        staging = shelter.database[f"{target}_loading"]
        staging.drop()
        try:
            for batch in batched(read_documents(path, kind, report), batch_size):
                staging.insert_many(batch, ordered=False)
            if not report.rows_loaded:
                raise InvalidInputError(f"{path.name} has no rows")
            staging.rename(target, dropTarget=True)
        except BaseException:
            # Clean up without hiding the error that stopped the load.
            with suppress(PyMongoError):
                staging.drop()
            raise
        record.affected = report.rows_loaded
    return report
