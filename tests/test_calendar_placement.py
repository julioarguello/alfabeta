"""Spec 003 T009, research R3: where each event is drawn. Never all-day, never across midnight.

Every value is invented. The timetable is `tests.calendar_fakes`: Mates on Monday 09:00 and Wednesday
12:00, Ciencias on Tuesday 10:30, Euskera on Thursday 08:30; break 10:00-10:25.
"""

from __future__ import annotations

import datetime as dt

import pytest

from alfabeta.calendar.model import Kind, Label, Placement
from alfabeta.calendar.timetable import place, read
from alfabeta.dates import MADRID
from alfabeta.model import AgendaCategory
from tests.calendar_fakes import entry
from tests.test_calendar_timetable import cfg

TABLE = read(cfg())


def at(day: dt.date, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=MADRID)


MONDAY, TUESDAY, WEDNESDAY, SATURDAY = (dt.date(2026, 11, d) for d in (2, 3, 4, 7))


def span(found: Placement) -> tuple[dt.datetime, dt.datetime, Label | None]:
    return found.start, found.end, found.label


def test_a_posting_sits_in_its_subject_s_session_on_the_posting_date():
    found = place(Kind.POSTED, entry(posted=MONDAY), TABLE)
    assert span(found) == (at(MONDAY, 9), at(MONDAY, 9, 55), Label.CLASS_HOUR)


def test_a_posting_on_a_day_without_its_subject_sits_at_break_time():
    for day in (TUESDAY, SATURDAY):
        found = place(Kind.POSTED, entry(posted=day, category=AgendaCategory.MATERIAL), TABLE)
        assert span(found) == (at(day, 10), at(day, 10, 25), Label.CLASS_HOUR)


def test_a_date_only_due_sits_in_its_session_else_at_break_time():
    assert span(place(Kind.DUE, entry(date=WEDNESDAY), TABLE)) == (
        at(WEDNESDAY, 12),
        at(WEDNESDAY, 12, 55),
        Label.NO_TIME_GIVEN,
    )
    assert span(place(Kind.DUE, entry(date=SATURDAY), TABLE)) == (
        at(SATURDAY, 10),
        at(SATURDAY, 10, 25),
        Label.NO_TIME_GIVEN,
    )


@pytest.mark.parametrize(
    ("due", "start"),
    [
        (at(TUESDAY, 8), at(TUESDAY, 7, 30)),
        (at(TUESDAY, 23, 59), at(TUESDAY, 23, 29)),
        (at(TUESDAY, 0, 15), at(TUESDAY, 0, 0)),  # never before 00:00 of its day
    ],
)
def test_a_timed_due_is_thirty_minutes_ending_at_the_due_instant(due: dt.datetime, start: dt.datetime):
    assert span(place(Kind.DUE, entry(date=due), TABLE)) == (start, due, None)


def test_a_due_in_the_repeated_autumn_hour_never_ends_before_it_starts():
    # 2026-10-25 02:20 happens twice; the second time (+01:00) would start at 02:50 on the clock.
    due = dt.datetime.fromisoformat("2026-10-25T02:20:00+01:00")
    found = place(Kind.DUE, entry(date=due), TABLE)
    start, end = (t.strftime("%H:%M") for t in (found.start, found.end))
    assert start < end and end == "02:20"


def test_a_due_at_midnight_is_the_last_half_hour_of_the_day_before():
    found = place(Kind.DUE, entry(date=at(WEDNESDAY, 0)), TABLE)
    assert span(found) == (at(TUESDAY, 23, 30), at(WEDNESDAY, 0), None)


def test_a_due_given_in_another_zone_is_placed_in_madrid():
    utc = dt.datetime(2026, 11, 3, 7, 0, tzinfo=dt.UTC)  # 08:00 in Madrid
    assert span(place(Kind.DUE, entry(date=utc), TABLE))[:2] == (at(TUESDAY, 7, 30), at(TUESDAY, 8))


def ends_within_its_day(found: Placement) -> bool:
    start, end = found.start.astimezone(MADRID), found.end.astimezone(MADRID)
    next_midnight = dt.datetime.combine(start.date() + dt.timedelta(days=1), dt.time(), MADRID)
    return start < end <= next_midnight or start == end


def test_no_placement_crosses_midnight_or_is_all_day():
    cases = [
        entry(date=at(MONDAY, 0, 1)),
        entry(date=at(MONDAY, 23, 59)),
        entry(date=at(MONDAY, 0)),
        entry(date=SATURDAY),
        entry(date=MONDAY, posted=SATURDAY),
    ]
    for case in cases:
        for kind in (Kind.POSTED, Kind.DUE):
            found = place(kind, case, TABLE)
            assert isinstance(found.start, dt.datetime) and found.start.tzinfo is not None
            assert ends_within_its_day(found), (kind, case.date)


@pytest.mark.parametrize("day", [dt.date(2026, 10, 25), dt.date(2027, 3, 28)])
def test_placements_keep_their_wall_clock_times_on_both_daylight_saving_changes(day: dt.date):
    # Both are Sundays: no Mates session, so the posting sits at break time, 10:00 local either side.
    found = place(Kind.POSTED, entry(posted=day), TABLE)
    assert (found.start.hour, found.start.minute, found.end.hour, found.end.minute) == (10, 0, 10, 25)
    timed = place(Kind.DUE, entry(date=at(day, 8)), TABLE)
    assert (timed.start.hour, timed.start.minute) == (7, 30)
    assert timed.end - timed.start == dt.timedelta(minutes=30)
