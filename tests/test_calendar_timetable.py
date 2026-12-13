"""Spec 003 T005: the timetable and the calendar's times in the configuration. Every value is invented.

Each problem is named by its key, never by its value (research R2); two sessions of one subject on
one weekday are a warning, and placement uses the first.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import pytest

from alfabeta import config
from alfabeta.calendar import timetable
from tests.calendar_fakes import BREAK, HOME_SLOT, SUBJECTS, TIMETABLE_ROWS

SECRET = "valor-secreto"


def cfg(
    rows: tuple[dict[str, str], ...] = TIMETABLE_ROWS,
    *,
    home_slot: str = HOME_SLOT,
    breaks: tuple[str, str] = BREAK,
    enabled: bool = True,
) -> config.StudentConfig:
    data: dict[str, Any] = {
        "calendar": {
            "id": "familia@calendar.example.org",
            "shared_with": [],
            "enabled": enabled,
            "home_slot": home_slot,
            "break_start": breaks[0],
            "break_end": breaks[1],
            "warnings": False,
        },
        "timetable": [dict(r) for r in rows],
        "subjects": [{"folder": s} for s in SUBJECTS],
    }
    return config.StudentConfig("s9", Path("/nonexistent"), data)


def keys(found: list[config.Problem]) -> list[tuple[str, str]]:
    return [(p.key, p.reason) for p in found]


def test_the_invented_timetable_is_valid_and_answers_by_subject_and_day():
    assert timetable.check(cfg()) == ([], [])
    table = timetable.read(cfg())
    monday, tuesday = dt.date(2026, 11, 2), dt.date(2026, 11, 3)
    session = table.session("Mates", monday)
    assert session is not None and (session.start, session.end) == (dt.time(9), dt.time(9, 55))
    assert table.session("Mates", tuesday) is None
    assert table.session("Ingles", monday) is None  # not a subject of the timetable
    assert (table.break_start, table.break_end) == (dt.time(10), dt.time(10, 25))
    assert table.subjects == frozenset({"Mates", "Ciencias", "Euskera"})


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("weekday", "lunes", ("timetable[1].weekday", "not_a_weekday")),
        ("start", "9:00", ("timetable[1].start", "not_a_time")),
        ("end", "25:00", ("timetable[1].end", "not_a_time")),
        ("end", "10:30", ("timetable[1].end", "not_after_start")),
        ("subject", "Historia", ("timetable[1].subject", "not_a_subject")),
    ],
)
def test_each_problem_of_a_session_is_named_by_its_key(field: str, value: str, expected: tuple[str, str]):
    rows = list(TIMETABLE_ROWS)
    rows[1] = {**rows[1], field: value}
    problems, warnings = timetable.check(cfg(tuple(rows)))
    assert keys(problems) == [expected] and warnings == []
    with pytest.raises(config.ConfigError, match=expected[0].replace("[", r"\[").replace("]", r"\]")):
        timetable.read(cfg(tuple(rows)))


def test_a_problem_never_shows_the_value():
    rows = ({**TIMETABLE_ROWS[0], "subject": SECRET, "start": SECRET},)
    problems, _ = timetable.check(cfg(rows, home_slot=SECRET))
    assert SECRET not in " ".join(f"{p.key} {p.reason}" for p in problems)
    assert keys(problems) == [
        ("calendar.home_slot", "not_a_time"),
        ("timetable[0].start", "not_a_time"),
        ("timetable[0].subject", "not_a_subject"),
    ]


@pytest.mark.parametrize(
    ("breaks", "expected"),
    [
        (("10:25", "10:00"), [("calendar.break_end", "not_after_start")]),
        (("10:00", "10:00"), [("calendar.break_end", "not_after_start")]),
        (("diez", "10:25"), [("calendar.break_start", "not_a_time")]),
    ],
)
def test_a_break_whose_end_is_not_after_its_start_is_a_problem(breaks: tuple[str, str], expected: list[Any]):
    assert keys(timetable.check(cfg(breaks=breaks))[0]) == expected


def test_two_sessions_of_one_subject_on_one_weekday_are_a_warning_and_the_first_places():
    later = {"weekday": "monday", "start": "13:00", "end": "13:55", "subject": "Mates"}
    rows = (later, *TIMETABLE_ROWS)
    problems, warnings = timetable.check(cfg(rows))
    assert problems == [] and keys(warnings) == [("timetable[1].subject", "two_sessions_one_day")]
    session = timetable.read(cfg(rows)).session("Mates", dt.date(2026, 11, 2))
    assert session is not None and session.start == dt.time(13)


def test_an_empty_timetable_is_valid_and_every_subject_has_no_session():
    assert timetable.check(cfg(())) == ([], [])
    assert timetable.read(cfg(())).session("Mates", dt.date(2026, 11, 2)) is None


def test_config_check_reports_the_timetable(tmp_path: Path):
    from tests.test_config import _full  # pyright: ignore[reportPrivateUsage]

    home = tmp_path / "home"
    (home / "s9").mkdir(parents=True)
    (tmp_path / "base").mkdir()
    text = _full(tmp_path / "base", tmp_path / "tools").replace('start = "09:00"', 'start = "09:60"')
    (home / "s9" / "config.toml").write_text(text)
    problems, _ = config.check(home, "s9")
    assert keys(problems) == [("timetable[0].start", "not_a_time")]


def test_the_readers_of_the_calendar_switches():
    on = cfg()
    assert (on.calendar_enabled, on.warnings_on, on.home_slot, on.break_span) == (
        True,
        False,
        "16:00",
        ("10:00", "10:25"),
    )
    assert cfg(enabled=False).calendar_enabled is False
