"""Shared setup for the command-line scripts."""

import os
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from grazioso.animal_shelter import AnimalShelter  # noqa: E402
from grazioso.audit import configure_audit_log  # noqa: E402
from grazioso.config import load_settings  # noqa: E402
from grazioso.errors import ShelterError  # noqa: E402

DATA = ROOT / "data"
RESULTS = ROOT / "results"


def connect(role: str = "app") -> AnimalShelter:
    """Open the database for one role, with the audit log switched on."""
    configure_audit_log(Path(os.environ.get("AAC_AUDIT_LOG") or ROOT / "logs" / "audit.log"))
    return AnimalShelter(load_settings(role))


def table(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """Format rows as a Markdown table."""
    lines = [headers, ["---"] * len(headers), *rows]
    return "\n".join("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines)


def write(folder: Path, name: str, text: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text.rstrip() + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {folder / name}")


def run(main: Callable[[], None]) -> None:
    """Run a script, showing expected failures as one line instead of a traceback."""
    try:
        main()
    except ShelterError as error:
        sys.exit(f"Error: {error}")
