"""The timetable and the calendar's times, and where each event is drawn (spec 003 FR-013, FR-023, research R2, R3).

A problem is named by its key, never by its value, as spec 001's loader names them. Every placement
is timed in `Europe/Madrid`, never all-day, and ends no later than 24:00 of its day.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from typing import TYPE_CHECKING

from alfabeta.calendar.model import WEEKDAYS, Kind, Label, Placement, Session, Timetable
from alfabeta.config import ConfigError, Problem
from alfabeta.dates import MADRID

if TYPE_CHECKING:
    from alfabeta.config import StudentConfig
    from alfabeta.model import AgendaEntry

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
TIMED_DUE = dt.timedelta(minutes=30)  # a due with a time: 30 minutes ending at it (FR-023)


def _time(text: str) -> dt.time | None:
    return dt.time.fromisoformat(text) if _HHMM.match(text) else None


def check(cfg: StudentConfig) -> tuple[list[Problem], list[Problem]]:
    """The problems and the warnings of `[calendar]`'s times and of `[[timetable]]` (`config check`)."""
    problems: list[Problem] = []
    warnings: list[Problem] = []
    if _time(cfg.home_slot) is None:
        problems.append(Problem("calendar.home_slot", "not_a_time"))
    start, end = (_time(t) for t in cfg.break_span)
    if start is None:
        problems.append(Problem("calendar.break_start", "not_a_time"))
    if end is None:
        problems.append(Problem("calendar.break_end", "not_a_time"))
    elif start is not None and end <= start:
        problems.append(Problem("calendar.break_end", "not_after_start"))
    folders = set(cfg.subject_folders)
    seen: Counter[tuple[str, str]] = Counter()
    for index, row in enumerate(cfg.timetable_rows):
        key = f"timetable[{index}]"
        if row["weekday"] not in WEEKDAYS:
            problems.append(Problem(f"{key}.weekday", "not_a_weekday"))
        first, last = _time(row["start"]), _time(row["end"])
        if first is None:
            problems.append(Problem(f"{key}.start", "not_a_time"))
        if last is None:
            problems.append(Problem(f"{key}.end", "not_a_time"))
        elif first is not None and last <= first:
            problems.append(Problem(f"{key}.end", "not_after_start"))
        if row["subject"] not in folders:
            problems.append(Problem(f"{key}.subject", "not_a_subject"))
        seen[(row["subject"], row["weekday"])] += 1
        if seen[(row["subject"], row["weekday"])] == 2:
            warnings.append(Problem(f"{key}.subject", "two_sessions_one_day"))
    return problems, warnings


def read(cfg: StudentConfig) -> Timetable:
    """The timetable, or ConfigError naming every problem's key."""
    problems, _ = check(cfg)
    if problems:
        raise ConfigError("invalid configuration: " + ", ".join(f"{p.key} ({p.reason})" for p in problems))
    sessions = tuple(
        Session(
            WEEKDAYS.index(r["weekday"]),
            dt.time.fromisoformat(r["start"]),
            dt.time.fromisoformat(r["end"]),
            r["subject"],
        )
        for r in cfg.timetable_rows
    )
    start, end = (dt.time.fromisoformat(t) for t in cfg.break_span)
    return Timetable(sessions, start, end)


def _at(day: dt.date, time: dt.time) -> dt.datetime:
    return dt.datetime.combine(day, time, MADRID)


def _in_class(subject: str, day: dt.date, table: Timetable, label: Label) -> Placement:
    """The subject's session that day, else the break (FR-023)."""
    session = table.session(subject, day)
    first, last = (session.start, session.end) if session else (table.break_start, table.break_end)
    return Placement(_at(day, first), _at(day, last), label)


def _timed(due: dt.datetime) -> Placement:
    """30 minutes ending at the due instant, never before 00:00 of its day; a due at 00:00 is 23:30-24:00 before."""
    end = due.astimezone(MADRID)
    start = (end.astimezone(dt.UTC) - TIMED_DUE).astimezone(MADRID)  # real minutes, across a clock change too
    if start.replace(tzinfo=None) >= end.replace(tzinfo=None):  # the repeated autumn hour, read on the clock
        start = (end.replace(tzinfo=None) - TIMED_DUE).replace(tzinfo=MADRID)
    midnight = dt.datetime.combine(end.date(), dt.time(), MADRID)
    if end != midnight:
        start = max(start, midnight)
    return Placement(start, end, None)


def place(kind: Kind, entry: AgendaEntry, table: Timetable) -> Placement:
    """Where `kind` of `entry` is drawn (research R3). Exams come with slice 3."""
    if kind == Kind.POSTED:
        return _in_class(entry.subject, entry.posted, table, Label.CLASS_HOUR)
    if kind == Kind.DUE:
        if entry.date is None:
            raise ValueError("an entry with no date has no due-date event")
        if isinstance(entry.date, dt.datetime):
            return _timed(entry.date)
        return _in_class(entry.subject, entry.date, table, Label.NO_TIME_GIVEN)
    raise ValueError(f"no placement for {kind} in this slice")
