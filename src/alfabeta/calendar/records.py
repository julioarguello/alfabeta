"""`data/calendar/items.json`: what the runs learned per item (spec 003 data-model.md ItemRecord, research R6).

The agenda carries no history, so the facts FR-007 needs (when a due date was first seen) live here,
in the data folder (constitution II). Written atomically, mode 0600, only when its bytes change.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import json
import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, cast

from alfabeta.calendar.model import ItemRecord
from alfabeta.dates import MADRID
from alfabeta.model import AgendaCategory

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from alfabeta.model import AgendaEntry

FILE = "items.json"
SOURCE_CLASSROOM = "classroom"
_DATED = frozenset({AgendaCategory.ASSIGNMENT, AgendaCategory.QUIZ})


@dataclass(frozen=True)
class Records:
    """Every item's record, and the instants the legacy selection and the warnings switch need."""

    items: dict[str, ItemRecord] = field(default_factory=lambda: {})
    first_apply_at: str | None = None
    warnings_on_at: str | None = None  # set from slice 2 (T025)

    def to_json(self) -> str:
        """The file's text: sorted, so the same records give the same bytes."""
        document = {
            "first_apply_at": self.first_apply_at,
            "warnings_on_at": self.warnings_on_at,
            "items": {k: dataclasses.asdict(v) for k, v in sorted(self.items.items())},
        }
        return json.dumps(document, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def write_private(path: Path, text: str) -> bool:
    """Replace `path` with `text` through a 0600 temporary file and a rename; False if it already holds it."""
    if path.is_file() and path.read_text() == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(descriptor, "w") as handle:
            handle.write(text)
        temporary.replace(path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            temporary.unlink()
    return True


@dataclass(frozen=True)
class JsonRecordStore:
    """The records in `<data>/calendar/`."""

    folder: Path

    @property
    def path(self) -> Path:
        """`data/calendar/items.json`."""
        return self.folder / FILE

    def load(self) -> Records:
        """The records, or none before the first applied run."""
        if not self.path.is_file():
            return Records()
        raw = cast("dict[str, Any]", json.loads(self.path.read_text()))
        items = {k: ItemRecord(**cast("dict[str, Any]", v)) for k, v in cast("dict[str, Any]", raw["items"]).items()}
        return Records(items, raw.get("first_apply_at"), raw.get("warnings_on_at"))

    def save(self, records: Records) -> bool:
        """Write the records if their bytes changed; True if written."""
        return write_private(self.path, records.to_json())


def _due(entry: AgendaEntry) -> str | None:
    if entry.date is None:
        return None
    return entry.date.astimezone(MADRID).isoformat() if isinstance(entry.date, dt.datetime) else entry.date.isoformat()


def observe(records: Records, entries: Iterable[AgendaEntry], now: dt.datetime) -> Records:
    """The records after a run at `now` saw `entries`: `due`, `undated_seen_on` and `start_on` (FR-007).

    `start_on` is the posting date, or the day of the first run that saw the due date when an earlier
    run saw the item with none; a moved date does not move it. An item that left the agenda keeps its
    record. «Última modificación» is never read.
    """
    today = now.astimezone(MADRID).date().isoformat()
    items = dict(records.items)
    for entry in entries:
        if entry.detected or entry.category not in _DATED:
            continue
        record = items.get(entry.item, ItemRecord())
        due = _due(entry)
        if due is None:
            record = dataclasses.replace(
                record, due=None, due_source=None, undated_seen_on=record.undated_seen_on or today
            )
        else:
            start = record.start_on or (today if record.undated_seen_on else entry.posted.isoformat())
            record = dataclasses.replace(record, due=due, due_source=SOURCE_CLASSROOM, start_on=start)
        items[entry.item] = record
    return dataclasses.replace(records, items=items)
