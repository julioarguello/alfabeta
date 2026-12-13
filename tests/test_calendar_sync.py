"""Spec 003 T015-T016: `calendar sync` against an in-memory calendar. Every value is invented.

The service runs the real `CalendarClient` over `FakeCalendar`, so `PATCH` against `PUT` is visible:
a colour the family set survives a run.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import json
import re
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest

from alfabeta import config, state
from alfabeta.calendar import cli as calendar_cli
from alfabeta.calendar.events import events_for
from alfabeta.calendar.records import JsonRecordStore
from alfabeta.calendar.sync import AgendaError, CalendarSync, read_agenda
from alfabeta.calendar.timetable import read
from alfabeta.dates import MADRID
from alfabeta.google.accounts import LinkError
from alfabeta.google.calendar import CalendarClient, event_id
from alfabeta.model import AgendaCategory, AgendaEntry, ItemStatus
from tests.calendar_fakes import CALENDAR_ID, NOW, SCHOOL_YEAR, STUDENT, FakeCalendar, agenda_document, entry
from tests.test_calendar_timetable import cfg

TABLE = read(cfg())


def eid(item: str, kind: str, student: str = STUDENT) -> str:
    return event_id(f"alfabeta|{student}|{item}|{kind}")


def agenda() -> list[AgendaEntry]:
    return [
        entry("synth-a1", date=dt.date(2026, 11, 4)),
        entry("synth-a2", subject="Ciencias", date=dt.datetime(2026, 11, 10, 8, 0, tzinfo=MADRID)),
        entry("synth-a3", date=None),
        entry("synth-m1", subject="Euskera", category=AgendaCategory.MATERIAL, posted=dt.date(2026, 11, 5)),
        entry("synth-n1", category=AgendaCategory.ANNOUNCEMENT),
    ]


@dataclasses.dataclass
class World:
    calendar: FakeCalendar
    records: JsonRecordStore

    def sync(self, entries: list[AgendaEntry], *, apply: bool = True, now: dt.datetime = NOW, page: int = 2500):
        self.calendar.page_size = page
        client = CalendarClient(self.calendar, "acceso-inventado", CALENDAR_ID)
        return CalendarSync(STUDENT, SCHOOL_YEAR, TABLE, self.records, client, now).run(entries, apply=apply)


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(FakeCalendar(), JsonRecordStore(tmp_path / "data" / "calendar"))


def counts(result: Any) -> tuple[int, int, int, int, int]:
    return result.created, result.updated, result.marked, result.unchanged, result.failed


def test_a_dry_run_writes_nothing_and_says_what_it_would_do(world: World):
    result = world.sync(agenda(), apply=False)
    assert counts(result) == (6, 0, 0, 0, 0) and result.applied is False
    assert world.calendar.writes() == [] and not world.records.path.exists()


def test_an_applied_run_creates_the_events_and_a_second_run_writes_nothing(world: World):
    # SC-005: a run with no change in Classroom creates, moves, deletes and edits nothing.
    first = world.sync(agenda())
    assert counts(first) == (6, 0, 0, 0, 0) and first.applied is True
    assert sorted(world.calendar.live()) == sorted(
        [eid(i, "posted") for i in ("synth-a1", "synth-a2", "synth-a3", "synth-m1")]
        + [eid(i, "due") for i in ("synth-a1", "synth-a2")]
    )
    assert all(e["reminders"] == {"useDefault": False, "overrides": []} for e in world.calendar.live().values())
    assert all("date" not in e["start"] for e in world.calendar.live().values())  # SC-010: never all-day
    before = len(world.calendar.writes())
    second = world.sync(agenda(), now=NOW + dt.timedelta(days=1))
    assert counts(second) == (0, 0, 0, 6, 0)
    assert len(world.calendar.writes()) == before


def test_the_listing_is_paged(world: World):
    world.sync(agenda())
    world.calendar.requests.clear()
    assert counts(world.sync(agenda(), page=4)) == (0, 0, 0, 6, 0)
    assert [r for r in world.calendar.requests if r == ("GET", "")] == [("GET", ""), ("GET", "")]


def test_the_window_is_the_school_year_widened_only_by_its_own_agenda(world: World):
    # Another school year's records never widen it, so last year's events are never marked (review, 2026-12-13).
    from alfabeta.calendar.model import ItemRecord
    from alfabeta.calendar.records import Records
    from alfabeta.calendar.sync import window

    assert window(SCHOOL_YEAR, []) == ("2026-08-01T00:00:00+02:00", "2027-08-02T00:00:00+02:00")
    late = [entry(date=dt.date(2027, 9, 3))]
    assert window(SCHOOL_YEAR, late)[1] == "2027-09-04T00:00:00+02:00"
    world.records.save(Records(items={"synth-old": ItemRecord(due="2026-06-10", start_on="2026-06-01")}))
    last_year = events_for(entry("synth-old", date=dt.date(2026, 6, 10), posted=dt.date(2026, 6, 1)), TABLE, STUDENT)
    for event in last_year:
        world.calendar.put(event.id, event.spec.body())
    world.sync(agenda())
    assert all(not world.calendar.events[e.id]["summary"].startswith("Retirado") for e in last_year)


def test_a_calendar_in_another_zone_is_written_once_and_marked_in_place(world: World):
    # SC-005 whatever the calendar's own zone: Google is asked for Madrid times.
    world.calendar.zone = "America/New_York"
    world.sync(agenda())
    assert counts(world.sync(agenda())) == (0, 0, 0, 6, 0)
    world.sync([e for e in agenda() if e.item != "synth-a1"])
    due = world.calendar.events[eid("synth-a1", "due")]
    assert due["summary"].startswith("Retirado") and due["start"]["dateTime"].startswith("2026-11-04T12:00:00")


def test_a_hand_edit_of_an_owned_field_is_put_back_and_a_colour_survives(world: World):
    world.sync(agenda())
    due = world.calendar.events[eid("synth-a1", "due")]
    due["summary"] = "Cambiado a mano"
    due["colorId"] = "5"
    assert counts(world.sync(agenda())) == (0, 1, 0, 5, 0)
    after = world.calendar.events[eid("synth-a1", "due")]
    assert after["summary"] == "Entrega · Mates · Ficha inventada"
    assert after.get("colorId") == "5"  # a PATCH keeps what alfabeta does not own; a PUT would clear it


def test_a_status_handed_in_retitles_the_due_event_and_keeps_it(world: World):
    world.sync(agenda())
    handed = [dataclasses.replace(e, status=ItemStatus.TURNED_IN) if e.item == "synth-a1" else e for e in agenda()]
    assert counts(world.sync(handed)) == (0, 1, 0, 5, 0)
    assert world.calendar.events[eid("synth-a1", "due")]["summary"] == "Entregado · Mates · Ficha inventada"


def test_what_leaves_the_agenda_is_marked_retired_and_never_deleted(world: World):
    world.sync(agenda())
    world.calendar.events[eid("synth-a1", "due")]["reminders"] = {
        "useDefault": False,
        "overrides": [{"method": "popup", "minutes": 30}],
    }
    gone_item = [e for e in agenda() if e.item != "synth-a2"]
    gone_due = [dataclasses.replace(e, date=None, date_only=True) if e.item == "synth-a1" else e for e in gone_item]
    result = world.sync(gone_due)
    assert counts(result) == (0, 0, 3, 3, 0)
    assert not [r for r in world.calendar.requests if r[0] == "DELETE"]
    for item, kind in (("synth-a1", "due"), ("synth-a2", "posted"), ("synth-a2", "due")):
        event = world.calendar.events[eid(item, kind)]
        assert event["status"] == "confirmed" and event["summary"].startswith("Retirado · ")
        assert "Ya no figura en la agenda" in event["description"].split("\n")
        assert event["reminders"] == {"useDefault": False, "overrides": []}
    assert world.records.load().items["synth-a2"].marked == "2026-11-02"
    assert counts(world.sync(gone_due)) == (0, 0, 0, 6, 0)  # marking twice changes nothing


def test_an_entry_that_comes_back_gets_its_event_back(world: World):
    world.sync(agenda())
    world.sync([e for e in agenda() if e.item != "synth-a2"])
    assert counts(world.sync(agenda())) == (0, 2, 0, 4, 0)
    assert world.calendar.events[eid("synth-a2", "due")]["summary"] == "Entrega · Ciencias · Ficha inventada"
    assert world.records.load().items["synth-a2"].marked is None


def test_a_moved_due_date_moves_the_same_event(world: World):
    world.sync(agenda())
    moved = [dataclasses.replace(e, date=dt.date(2026, 11, 9)) if e.item == "synth-a1" else e for e in agenda()]
    assert counts(world.sync(moved)) == (0, 1, 0, 5, 0)
    assert world.calendar.events[eid("synth-a1", "due")]["start"]["dateTime"].startswith("2026-11-09T09:00:00")


def test_an_event_deleted_by_hand_is_brought_back_confirmed(world: World):
    world.sync(agenda())
    world.calendar.events[eid("synth-a1", "due")]["status"] = "cancelled"
    assert counts(world.sync(agenda())) == (0, 1, 0, 5, 0)
    assert world.calendar.events[eid("synth-a1", "due")]["status"] == "confirmed"
    assert ("POST", eid("synth-a1", "due")) in world.calendar.requests  # the insert met a 409 first


def test_a_cancelled_copy_identical_to_the_wanted_event_is_still_confirmed(world: World):
    wanted = events_for(agenda()[0], TABLE, STUDENT)[1]
    world.calendar.put(wanted.id, {**wanted.spec.body(), "status": "cancelled"})
    world.sync(agenda())
    assert world.calendar.events[wanted.id]["status"] == "confirmed"


def test_the_records_say_only_what_happened(world: World):
    world.sync(agenda())
    world.calendar.fail |= {eid("synth-a2", "posted"), eid("synth-a2", "due")}
    without = [e for e in agenda() if e.item != "synth-a2"]
    world.sync(without)
    assert world.records.load().items["synth-a2"].marked is None  # neither marking happened
    world.calendar.fail.discard(eid("synth-a2", "posted"))
    world.sync(without)
    assert world.records.load().items["synth-a2"].marked == "2026-11-02"  # its posting event was marked


def test_a_run_where_every_write_failed_is_not_the_first_applied_run(world: World):
    world.calendar.fail |= {e.id for entry in agenda() for e in events_for(entry, TABLE, STUDENT)}
    world.sync(agenda())
    assert world.records.load().first_apply_at is None


def test_one_failing_event_leaves_the_others_written(world: World):
    world.calendar.fail.add(eid("synth-a2", "due"))
    result = world.sync(agenda())
    assert counts(result) == (5, 0, 0, 0, 1)
    assert eid("synth-a2", "due") not in world.calendar.events
    assert counts(world.sync(agenda())) == (0, 0, 0, 5, 1)


def test_an_event_without_alfabeta_s_property_is_never_touched(world: World):
    # The family's own event, a stop notice (spec 006 FR-036) and a legacy all-day event.
    world.calendar.put(
        "familia1",
        {
            "summary": "Dentista",
            "start": {"dateTime": "2026-11-04T12:00:00+01:00"},
            "end": {"dateTime": "2026-11-04T13:00:00+01:00"},
        },
    )
    world.calendar.put(
        "aviso1",
        {
            "summary": "Aviso · alfabeta · Lectura de Classroom parada",
            "start": {"dateTime": "2026-11-04T16:05:00+01:00"},
            "end": {"dateTime": "2026-11-04T16:20:00+01:00"},
        },
    )
    world.calendar.put(
        "antiguo1", {"summary": "Ficha inventada", "start": {"date": "2026-11-04"}, "end": {"date": "2026-11-05"}}
    )
    snapshot = json.dumps(world.calendar.events, sort_keys=True)
    world.sync(agenda())
    world.sync([])
    touched = {r[1] for r in world.calendar.requests}
    assert touched.isdisjoint({"familia1", "aviso1", "antiguo1"})
    kept = {k: world.calendar.events[k] for k in ("familia1", "aviso1", "antiguo1")}
    assert all(json.dumps(v, sort_keys=True) in snapshot for v in kept.values())


def test_another_student_s_events_in_the_same_calendar_are_never_marked(world: World):
    theirs = events_for(entry("synth-b1"), TABLE, "s8")
    for event in theirs:
        world.calendar.put(event.id, event.spec.body())
    world.sync([])
    assert all(not world.calendar.events[e.id]["summary"].startswith("Retirado") for e in theirs)


def test_a_subject_with_events_and_no_session_is_named_and_its_events_sit_at_break_time(world: World):
    entries = [*agenda(), entry("synth-h1", subject="Historia", date=dt.date(2026, 11, 3))]
    result = world.sync(entries)
    assert result.no_session == ("Historia",)
    assert world.calendar.events[eid("synth-h1", "due")]["start"]["dateTime"].startswith("2026-11-03T10:00:00")


def test_the_records_hold_the_first_applied_run(world: World):
    world.sync(agenda(), apply=False)
    assert not world.records.path.exists()
    world.sync(agenda())
    first = world.records.load().first_apply_at
    assert first == NOW.isoformat()
    world.sync(agenda(), now=NOW + dt.timedelta(days=2))
    assert world.records.load().first_apply_at == first


# --- the agenda file ---


def test_a_damaged_agenda_is_a_reason_not_a_traceback(tmp_path: Path):
    path = tmp_path / "agenda.json"
    for text in ("{", '{"version": 2}', '{"version": 2, "entries": [{"item": "x"}]}'):
        path.write_text(text)
        with pytest.raises(AgendaError) as bad:
            read_agenda(path)
        assert bad.value.reason == "bad_agenda"


def test_read_agenda_refuses_a_missing_or_old_agenda_and_reads_version_2(tmp_path: Path):
    path = tmp_path / "agenda.json"
    with pytest.raises(AgendaError, match="no agenda") as missing:
        read_agenda(path)
    assert missing.value.reason == "no_agenda"
    path.write_text(json.dumps(agenda_document(agenda(), version=1)))
    with pytest.raises(AgendaError) as old:
        read_agenda(path)
    assert old.value.reason == "old_agenda"
    entries = agenda()
    entries[0] = dataclasses.replace(entries[0], cited=(dt.date(2026, 10, 30),))
    path.write_text(json.dumps(agenda_document(entries)))
    assert read_agenda(path) == entries


# --- the command ---

TITLE = "Ficha inventada"


@dataclasses.dataclass
class Command:
    home: Path
    calendar: FakeCalendar
    runs: list[str]
    link: str | None = None  # a LinkError reason, or None for a usable link

    @property
    def data(self) -> Path:
        return self.home / STUDENT / "data"

    def client(self, cfg: config.StudentConfig) -> CalendarClient:
        if self.link:
            raise LinkError(self.link)
        return CalendarClient(self.calendar, "acceso-inventado", cfg.calendar_id)

    @contextlib.contextmanager
    def hold(self) -> Generator[str | None]:
        self.runs.append("held")
        yield "run-inventado"

    def run(self, *, apply: bool, capsys: pytest.CaptureFixture[str]) -> tuple[int, dict[str, Any], str]:
        cfg = config.load(self.home, STUDENT, calendar_cli.TABLES)
        code = calendar_cli.cmd_sync(cfg, apply=apply, client=self.client, hold=self.hold, now=lambda: NOW)
        out, err = capsys.readouterr()
        return code, json.loads(out), err


@pytest.fixture
def command(tmp_path: Path) -> Command:
    from tests.test_config import _full  # pyright: ignore[reportPrivateUsage]

    home = tmp_path / "home"
    (home / STUDENT).mkdir(parents=True)
    base = tmp_path / "base"
    (base / SCHOOL_YEAR).mkdir(parents=True)
    text = _full(base, tmp_path / "tools").replace("enabled = false\nhome_slot", "enabled = true\nhome_slot")
    text = text.replace('id = "familia@calendar.example.org"', f'id = "{CALENDAR_ID}"')
    (home / STUDENT / "config.toml").write_text(text)
    (base / SCHOOL_YEAR / "agenda.json").write_text(json.dumps(agenda_document(agenda()), ensure_ascii=False))
    return Command(home, FakeCalendar(), [])


def log_lines(command: Command) -> list[dict[str, Any]]:
    path = command.data / "log.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_the_command_s_json_and_its_log_line(command: Command, capsys: pytest.CaptureFixture[str]):
    code, out, err = command.run(apply=False, capsys=capsys)
    assert code == 0 and command.runs == []  # a dry run takes no lock
    assert out == {
        "ok": True,
        "applied": False,
        "created": 6,
        "updated": 0,
        "marked": 0,
        "unchanged": 0,
        "failed": 0,
        "no_session": ["Ciencias", "Euskera"],  # the invented configuration's timetable has only Mates
    }
    assert log_lines(command) == []
    assert re.search(r"no class in the timetable: Ciencias, Euskera$", err, re.MULTILINE)
    code, out, err = command.run(apply=True, capsys=capsys)
    assert code == 0 and out["applied"] is True and command.runs == ["held"]
    [line] = log_lines(command)
    assert {k: line[k] for k in ("type", "run", "result", "created", "updated", "marked", "unchanged", "failed")} == {
        "type": "calendar",
        "run": "run-inventado",
        "result": "ok",
        "created": 6,
        "updated": 0,
        "marked": 0,
        "unchanged": 0,
        "failed": 0,
    }
    assert TITLE not in json.dumps(line)
    assert re.search(r"^alfabeta: \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d calendar: 6 created", err, re.MULTILINE)


def test_the_command_never_prints_a_title_an_address_the_calendar_id_or_a_path(
    command: Command, capsys: pytest.CaptureFixture[str]
):
    command.calendar.fail.add(eid("synth-a2", "due"))
    printed: list[str] = []
    for apply in (False, True):
        _, out, err = command.run(apply=apply, capsys=capsys)
        printed.append(json.dumps(out) + err)
    shown = "\n".join(printed)
    for secret in (TITLE, CALENDAR_ID, "alumna@example.com", str(command.home), "Ficha"):
        assert secret not in shown


def test_a_failed_write_exits_3_and_logs_partial(command: Command, capsys: pytest.CaptureFixture[str]):
    command.calendar.fail.add(eid("synth-a2", "due"))
    code, out, _ = command.run(apply=True, capsys=capsys)
    assert (code, out["ok"], out["failed"]) == (3, False, 1)
    assert log_lines(command)[-1]["result"] == "partial"
    assert log_lines(command)[-1]["reason"] == "write_failed"


def test_a_link_that_is_not_ok_writes_nothing_and_exits_2(command: Command, capsys: pytest.CaptureFixture[str]):
    command.link = "revoked"
    code, out, _ = command.run(apply=True, capsys=capsys)
    assert (code, out) == (2, {"ok": False, "reason": "link_revoked"})
    assert command.calendar.requests == []
    assert log_lines(command)[-1]["result"] == "stopped" and log_lines(command)[-1]["reason"] == "link_revoked"


def test_a_missing_or_old_agenda_exits_1(command: Command, capsys: pytest.CaptureFixture[str]):
    agenda_path = next((command.home.parent / "base").rglob("agenda.json"))
    agenda_path.write_text(json.dumps(agenda_document(agenda(), version=1)))
    assert command.run(apply=False, capsys=capsys)[:2] == (1, {"ok": False, "reason": "old_agenda"})
    agenda_path.unlink()
    assert command.run(apply=True, capsys=capsys)[:2] == (1, {"ok": False, "reason": "no_agenda"})
    assert command.calendar.requests == []


def test_no_student_account_exits_1(command: Command, capsys: pytest.CaptureFixture[str]):
    path = command.home / STUDENT / "config.toml"
    path.write_text(path.read_text().replace('role = "student"', 'role = "family"'))
    assert command.run(apply=True, capsys=capsys)[:2] == (1, {"ok": False, "reason": "no_student_account"})
    assert command.calendar.requests == []


def test_a_disabled_calendar_writes_nothing_and_says_so(command: Command, capsys: pytest.CaptureFixture[str]):
    path = command.home / STUDENT / "config.toml"
    path.write_text(path.read_text().replace("enabled = true\nhome_slot", "enabled = false\nhome_slot"))
    code, out, err = command.run(apply=True, capsys=capsys)
    assert (code, out) == (0, {"ok": True, "disabled": True})
    assert "calendar disabled" in err and command.calendar.requests == [] and command.runs == []


# --- the lock (julioarguello/alfabeta#134) ---


def test_alone_it_takes_the_student_s_lock_and_releases_it(tmp_path: Path):
    lock = state.Lock(tmp_path, tmp_path / "s9" / "data")
    with calendar_cli.run_lock(lock, None, idle_minutes=5) as run:
        assert run and lock.held()
        lease = lock.lease()
        assert lease is not None and lease["mode"] == "interactive"
    assert not lock.held()


def test_under_a_run_it_renews_that_run_s_lock_and_refuses_one_it_does_not_hold(tmp_path: Path):
    lock = state.Lock(tmp_path, tmp_path / "s9" / "data")
    run = lock.take(state.RunMode.INTERACTIVE, 5)
    try:
        with calendar_cli.run_lock(lock, run, idle_minutes=5) as inside:
            assert inside == run
        assert lock.held()  # the run's own lock stays with the run
        with pytest.raises(state.LockError), calendar_cli.run_lock(lock, "another-run", idle_minutes=5):
            pass
    finally:
        lock.release(run)
