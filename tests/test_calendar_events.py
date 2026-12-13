"""Spec 003 T011: which events an agenda entry owns, and their words (contracts/events.md). Invented data."""

from __future__ import annotations

import datetime as dt
import re

import pytest

from alfabeta.calendar.events import RETIRED_LINE, events_for, retired
from alfabeta.calendar.model import Kind
from alfabeta.calendar.timetable import read
from alfabeta.dates import MADRID
from alfabeta.google.calendar import event_id
from alfabeta.model import AgendaCategory, ItemStatus
from tests.calendar_fakes import STUDENT, entry
from tests.test_calendar_timetable import cfg

TABLE = read(cfg())
MONDAY, WEDNESDAY = dt.date(2026, 11, 2), dt.date(2026, 11, 4)
LINK = "Classroom: https://classroom.google.com/c/synth-c1/a/synth-a1/details"
FOLDER = "Carpeta: 2026-2027/Mates/20261102 - Tema 03/classroom/20261102 - Ficha inventada"
ADVICE = re.compile(r"empieza|date prisa|deber[ií]as|recuerda|prioridad", re.IGNORECASE)


def kinds(found: list[object]) -> list[Kind]:
    return [e.kind for e in found]  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("made", "owned"),
    [
        (entry(), [Kind.POSTED, Kind.DUE]),
        (entry(category=AgendaCategory.QUIZ), [Kind.POSTED, Kind.DUE]),
        (entry(date=None), [Kind.POSTED]),
        (entry(category=AgendaCategory.MATERIAL), [Kind.POSTED]),
        (entry(category=AgendaCategory.ANNOUNCEMENT), []),
        (entry(category=AgendaCategory.EXAM), []),  # exams come with slice 3 (Phase 5)
        (entry(category=AgendaCategory.EXAM, detected=True), []),
        (
            entry(category=AgendaCategory.ASSIGNMENT, detected=True),
            [],
        ),  # a detected entry corrected into another category
    ],
)
def test_which_entries_own_which_events(made: object, owned: list[Kind]):
    assert kinds(events_for(made, TABLE, STUDENT)) == owned  # type: ignore[arg-type]


def test_a_dated_assignment_s_two_events_word_for_word():
    posted, due = events_for(entry(posted=MONDAY, date=WEDNESDAY, cited=(dt.date(2026, 10, 30),)), TABLE, STUDENT)
    assert posted.id == event_id("alfabeta|s9|synth-a1|posted")
    assert due.id == event_id("alfabeta|s9|synth-a1|due")
    body = posted.spec.body()
    assert body["summary"] == "Publicado · Mates · Ficha inventada"  # whitespace collapsed
    assert body["description"].split("\n") == [
        "Publicado: 2 nov",
        "Hora de la clase, no la de publicación",
        LINK,
        FOLDER,
    ]
    assert (body["start"]["dateTime"], body["end"]["dateTime"]) == ("2026-11-02T09:00:00", "2026-11-02T09:55:00")
    assert body["reminders"] == {"useDefault": False, "overrides": []}
    assert body["extendedProperties"] == {"private": {"alfabeta": "s9", "kind": "posted", "item": "synth-a1"}}
    body = due.spec.body()
    assert body["summary"] == "Entrega · Mates · Ficha inventada"
    assert body["description"].split("\n") == [
        "Entrega: 4 nov",
        "Classroom no indica hora",
        "Comentario del profesor del 30 oct",  # spec 011 FR-011: role and date, never a name
        LINK,
        FOLDER,
    ]
    assert (body["start"]["dateTime"], body["end"]["dateTime"]) == ("2026-11-04T12:00:00", "2026-11-04T12:55:00")
    assert body["reminders"] == {"useDefault": False, "overrides": []}
    assert body["extendedProperties"]["private"]["kind"] == "due"


def test_a_timed_due_says_its_hour_and_no_label():
    due = events_for(entry(date=dt.datetime(2026, 11, 3, 8, 0, tzinfo=MADRID)), TABLE, STUDENT)[1]
    body = due.spec.body()
    assert body["description"].split("\n")[:2] == ["Entrega: 3 nov, 8:00", LINK]
    assert (body["start"]["dateTime"], body["end"]["dateTime"]) == ("2026-11-03T07:30:00", "2026-11-03T08:00:00")


def test_a_posting_event_never_cites_a_comment_and_an_item_without_folder_has_no_folder_line():
    posted, _ = events_for(entry(folder="", cited=(dt.date(2026, 10, 30),)), TABLE, STUDENT)
    assert posted.spec.body()["description"].split("\n") == [
        "Publicado: 2 nov",
        "Hora de la clase, no la de publicación",
        LINK,
    ]


@pytest.mark.parametrize(
    ("status", "word"),
    [
        (ItemStatus.TURNED_IN, "Entregado"),
        (ItemStatus.TURNED_IN_LATE, "Entregado"),
        (ItemStatus.RETURNED, "Entregado"),
        (ItemStatus.PENDING, "Entrega"),
        (ItemStatus.OVERDUE, "Entrega"),
        (ItemStatus.MISSING_PER_TEACHER, "Entrega"),
        (None, "Entrega"),
    ],
)
def test_a_due_event_says_whether_classroom_reads_it_handed_in(status: ItemStatus | None, word: str):
    due = events_for(entry(status=status), TABLE, STUDENT)[1]
    assert due.spec.summary == f"{word} · Mates · Ficha inventada"


def test_no_event_holds_advice_words():
    cases = [entry(status=s) for s in (*ItemStatus, None)] + [entry(date=None), entry(category=AgendaCategory.MATERIAL)]
    for case in cases:
        for event in events_for(case, TABLE, STUDENT):
            assert not ADVICE.search(event.spec.summary + event.spec.description)


def test_another_student_s_events_have_other_ids():
    mine = events_for(entry(), TABLE, "s9")
    theirs = events_for(entry(), TABLE, "s8")
    assert {e.id for e in mine}.isdisjoint({e.id for e in theirs})


def test_the_retired_form_keeps_the_facts_and_drops_the_reminders():
    _, due = events_for(entry(), TABLE, STUDENT)
    listed = {**due.spec.body(), "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 60}]}}
    spec = retired(listed)
    assert spec.summary == "Retirado · Entrega · Mates · Ficha inventada"
    assert spec.description.split("\n") == ["Entrega: 4 nov", "Classroom no indica hora", RETIRED_LINE, LINK, FOLDER]
    assert spec.reminder_minutes == ()
    assert (spec.start, spec.end) == (due.spec.start, due.spec.end)
    assert retired(spec.body()) == spec  # marking twice changes nothing
