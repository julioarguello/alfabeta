"""`calendar sync`: the agenda's facts written to the family calendar as the student (spec 003 FR-012, research R5, R7).

One paged listing of alfabeta's own events, a local comparison of the owned fields, and only the
writes that differ. An event whose fact left the agenda is kept, loses its reminders and is titled
«Retirado ·»: nothing is deleted (constitution V). An event without alfabeta's property for this
student (the family's own, a stop notice of spec 006, the connector's old ones) is never listed, so
never touched.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from alfabeta.agenda import entry_from_json
from alfabeta.calendar.events import events_for, owned_kinds, retired
from alfabeta.calendar.model import ItemRecord, Kind
from alfabeta.calendar.records import observe
from alfabeta.dates import MADRID
from alfabeta.google.calendar import CalendarError, owned_fields
from alfabeta.google.transport import TransportError

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from alfabeta.calendar.model import OwnedEvent, Timetable
    from alfabeta.calendar.records import JsonRecordStore, Records
    from alfabeta.google.calendar import CalendarClient, EventSpec
    from alfabeta.model import AgendaEntry

VERSION = 2  # the agenda version that carries `posted` (research R1)
_KINDS = frozenset(str(k) for k in Kind)


class AgendaError(Exception):
    """The agenda cannot be read: `no_agenda` or `old_agenda`."""

    def __init__(self, reason: str, message: str) -> None:
        """Keep the reason the command reports."""
        super().__init__(message)
        self.reason = reason


def read_agenda(path: Path) -> list[AgendaEntry]:
    """The entries of `agenda.json`, or AgendaError if it is missing or older than version 2."""
    if not path.is_file():
        raise AgendaError("no_agenda", "there is no agenda yet; run the sync first")
    try:
        document = cast("dict[str, Any]", json.loads(path.read_text()))
        if int(document.get("version", 0)) < VERSION:
            raise AgendaError("old_agenda", "the agenda predates the calendar; run the sync to rewrite it")
        return [entry_from_json(cast("dict[str, Any]", e)) for e in document["entries"]]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise AgendaError("bad_agenda", "the agenda cannot be read; run the sync to rewrite it") from None


@dataclass(frozen=True)
class SyncResult:
    """What a run did, or would do without `--apply` (contracts/cli.md); counts and subjects only."""

    applied: bool
    created: int = 0
    updated: int = 0
    marked: int = 0
    unchanged: int = 0
    failed: int = 0
    no_session: tuple[str, ...] = ()

    def as_json(self) -> dict[str, Any]:
        """The JSON of `calendar sync`."""
        return {
            "ok": self.failed == 0,
            "applied": self.applied,
            "created": self.created,
            "updated": self.updated,
            "marked": self.marked,
            "unchanged": self.unchanged,
            "failed": self.failed,
            "no_session": list(self.no_session),
        }


def _midnight(day: dt.date) -> str:
    return dt.datetime.combine(day, dt.time(), MADRID).isoformat()


def window(school_year: str, entries: Sequence[AgendaEntry]) -> tuple[str, str]:
    """The listing's bounds: the school year from 1 August to 1 August, widened to every date of its agenda.

    Plan, «Re-checked before slice 1»: a withdrawn item's posting event, which nothing dates any more,
    stays inside; another school year's events stay out of the marking. The records are not read here:
    they hold every school year's items.
    """
    first, second = (int(y) for y in school_year.split("-"))
    known: list[dt.date] = [dt.date(first, 8, 1), dt.date(second, 8, 1)]
    for entry in entries:
        known.append(entry.posted)
        if entry.date is not None:
            known.append(entry.date.astimezone(MADRID).date() if isinstance(entry.date, dt.datetime) else entry.date)
    return _midnight(min(known)), _midnight(max(known) + dt.timedelta(days=1))


@dataclass
class _Tally:
    created: int = 0
    updated: int = 0
    marked: int = 0
    unchanged: int = 0
    failed: int = 0


@dataclass(frozen=True)
class CalendarSync:
    """One run over the agenda, for one student, against one calendar."""

    student: str
    school_year: str
    table: Timetable
    records: JsonRecordStore
    client: CalendarClient
    now: dt.datetime

    def _listed(self, low: str, high: str) -> dict[str, dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        for event in self.client.list_owned(self.student, low, high):
            private = cast("dict[str, Any]", event.get("extendedProperties", {})).get("private", {})
            mine = cast("dict[str, str]", private)
            if mine.get("alfabeta") == self.student and mine.get("kind") in _KINDS:
                found[str(event["id"])] = event
        return found

    def _write(self, tally: _Tally, counter: str, call: Any) -> bool:
        """Run one write; a Calendar or network error counts as failed and the run goes on (constitution VII)."""
        try:
            call()
        except (CalendarError, TransportError):
            tally.failed += 1
            return False
        setattr(tally, counter, getattr(tally, counter) + 1)
        return True

    def _insert(self, event: OwnedEvent, tally: _Tally) -> None:
        try:
            self.client.insert(event.id, event.spec)
            tally.created += 1
            return
        except CalendarError as err:
            if err.status != 409:
                tally.failed += 1
                return
        except TransportError:
            tally.failed += 1
            return
        # The id is taken by a cancelled copy, or by an event outside the window (research R5).
        try:
            current = self.client.get(event.id)
        except (CalendarError, TransportError):
            tally.failed += 1
            return
        alive = current is not None and current.get("status") != "cancelled"
        if alive and owned_fields(cast("dict[str, Any]", current)) == owned_fields(event.spec.body()):
            tally.unchanged += 1
            return
        self._write(tally, "updated", lambda: self.client.update(event.id, event.spec))

    def run(self, entries: Sequence[AgendaEntry], *, apply: bool) -> SyncResult:
        """Compare and, with `apply`, write the differences and the records (SC-005: no change, no write)."""
        records = self.records.load()
        wanted = {e.id: e for entry in entries for e in events_for(entry, self.table, self.student)}
        listed = self._listed(*window(self.school_year, entries))
        tally = _Tally()
        for eid, event in wanted.items():
            current = listed.get(eid)
            if current is not None and owned_fields(current) == owned_fields(event.spec.body()):
                tally.unchanged += 1
            elif not apply:
                tally.created += current is None
                tally.updated += current is not None
            elif current is None:
                self._insert(event, tally)
            else:
                self._write(tally, "updated", lambda e=event: self.client.update(e.id, e.spec))
        retired_items: set[str] = set()  # items with an event «Retirado» after this run
        for eid, current in listed.items():
            if eid in wanted:
                continue
            item = str(current["extendedProperties"]["private"].get("item", ""))
            spec: EventSpec = retired(current)
            if owned_fields(current) == owned_fields(spec.body()):
                tally.unchanged += 1
                retired_items.add(item)
            elif not apply:
                tally.marked += 1
            elif self._write(tally, "marked", lambda i=eid, s=spec: self.client.update(i, s)):
                retired_items.add(item)
        if apply:
            wrote = tally.created + tally.updated + tally.marked + tally.unchanged > 0 or tally.failed == 0
            current = {e.item for e in wanted.values()}
            self.records.save(self._recorded(records, entries, retired_items, current, first=wrote))
        subjects = {e.subject for e in entries if owned_kinds(e)}
        return SyncResult(
            applied=apply,
            created=tally.created,
            updated=tally.updated,
            marked=tally.marked,
            unchanged=tally.unchanged,
            failed=tally.failed,
            no_session=tuple(sorted(subjects - self.table.subjects)),
        )

    def _recorded(
        self,
        records: Records,
        entries: Sequence[AgendaEntry],
        retired_items: set[str],
        current: set[str],
        *,
        first: bool,
    ) -> Records:
        """The records after an applied run: what it saw, which items have an event «Retirado», its first instant.

        `first` is false when every write failed: such a run is not the first applied run of `delete-legacy`.
        """
        today = self.now.astimezone(MADRID).date().isoformat()
        seen = observe(records, entries, self.now)
        items = dict(seen.items)
        for item, record in items.items():
            if item in retired_items and record.marked is None:
                items[item] = dataclasses.replace(record, marked=today)
            elif item not in retired_items and item in current and record.marked is not None:
                items[item] = dataclasses.replace(record, marked=None)
        for item in retired_items - set(items):  # a posting whose item kept no record
            items[item] = ItemRecord(marked=today)
        started = seen.first_apply_at or (self.now.isoformat() if first else None)
        return dataclasses.replace(seen, items=items, first_apply_at=started)
