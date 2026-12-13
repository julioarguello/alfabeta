"""Values of spec 003's calendar (data-model.md): no I/O and no clock.

`Step` comes with slice 2, the warnings (T024), and `DueDate` with it: slice 1 reads the agenda's
date as it is.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import datetime as dt

    from alfabeta.google.calendar import EventSpec

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


class Kind(StrEnum):
    """Which event of an item: its posting, its due date, or the exam (data-model.md, OwnedEvent)."""

    POSTED = "posted"
    DUE = "due"
    EXAM = "exam"


class Label(StrEnum):
    """Why an event sits where it does (data-model.md, Placement); `events` gives the Spanish line."""

    CLASS_HOUR = "class_hour"
    NO_TIME_GIVEN = "no_time_given"
    INFERRED = "inferred"
    TIMETABLE_HOUR = "timetable_hour"
    HOUR_UNKNOWN = "hour_unknown"
    CLASSROOM_HOUR = "classroom_hour"


@dataclass(frozen=True)
class Session:
    """One slot of the timetable; times are approximate and never a due hour."""

    weekday: int  # 0 = monday, as `date.weekday()`
    start: dt.time
    end: dt.time
    subject: str


@dataclass(frozen=True)
class Timetable:
    """The sessions and the break, the same every day of the school year (spec 003 assumptions)."""

    sessions: tuple[Session, ...]
    break_start: dt.time
    break_end: dt.time

    def session(self, subject: str, day: dt.date) -> Session | None:
        """That subject's session on that day's weekday, the first one if there are two, or none."""
        return next((s for s in self.sessions if s.subject == subject and s.weekday == day.weekday()), None)

    @property
    def subjects(self) -> frozenset[str]:
        """The subjects with at least one session."""
        return frozenset(s.subject for s in self.sessions)


@dataclass(frozen=True)
class Placement:
    """A timed span within one day, zone-aware; never all-day (FR-023)."""

    start: dt.datetime
    end: dt.datetime
    label: Label | None


@dataclass(frozen=True)
class OwnedEvent:
    """One event alfabeta owns: its kind, its item, its deterministic id and its owned fields."""

    kind: Kind
    item: str
    id: str
    spec: EventSpec


@dataclass(frozen=True)
class ItemRecord:
    """What the runs learned about one item (data-model.md, ItemRecord); ISO texts, or None."""

    due: str | None = None
    due_source: str | None = None
    undated_seen_on: str | None = None
    start_on: str | None = None
    basis_at: str | None = None  # set from slice 2 (T025)
    marked: str | None = None
