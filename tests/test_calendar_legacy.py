"""Spec 003 T018, research R7: the connector's old all-day events, reported, then deleted on the family's word.

Selected: no alfabeta property, all-day, created before alfabeta's first applied run. Matched: one of
alfabeta's own events on the same Madrid date whose Classroom title the old event's title contains.
`--apply` deletes only what the reviewed report lists as matched and still matches. Invented data.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
import stat
from pathlib import Path
from typing import Any

import pytest

from alfabeta import config
from alfabeta.calendar import cli as calendar_cli
from alfabeta.calendar.legacy import select
from alfabeta.calendar.records import JsonRecordStore, Records
from tests.calendar_fakes import NOW, STUDENT, FakeCalendar
from tests.test_calendar_sync import Command
from tests.test_calendar_sync import command as command  # the fixture

FIRST_APPLY = "2026-11-02T14:30:00+00:00"
BEFORE, AFTER = "2026-10-20T10:00:00Z", "2026-11-03T10:00:00Z"


def all_day(summary: str, day: str, created: str = BEFORE, **extra: Any) -> dict[str, Any]:
    end = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()
    return {"summary": summary, "start": {"date": day}, "end": {"date": end}, "created": created, **extra}


def seed(calendar: FakeCalendar) -> None:
    """The connector's events, the family's own, and alfabeta's after its first applied run."""
    calendar.put("old-due", all_day("Entrega: Ficha inventada (Mates)", "2026-11-04"))
    calendar.put("old-posted", all_day("Publicado: Ficha inventada", "2026-11-02"))
    calendar.put("old-other", all_day("Excursión inventada", "2026-11-06"))  # matches nothing
    calendar.put("old-wrong-day", all_day("Ficha inventada", "2026-11-07"))  # no owned event that day
    calendar.put("family-later", all_day("Ficha inventada", "2026-11-04", created=AFTER))
    calendar.put(
        "family-timed",
        {
            "summary": "Ficha inventada",
            "start": {"dateTime": "2026-11-04T18:00:00+01:00"},
            "end": {"dateTime": "2026-11-04T19:00:00+01:00"},
            "created": BEFORE,
        },
    )


@dataclasses.dataclass
class Legacy:
    command: Command

    @property
    def calendar(self) -> FakeCalendar:
        return self.command.calendar

    def run(self, capsys: pytest.CaptureFixture[str], *, apply: bool = False, report: Path | None = None):
        cfg = config.load(self.command.home, STUDENT, calendar_cli.TABLES)
        code = calendar_cli.cmd_delete_legacy(
            cfg, apply=apply, report=report, client=self.command.client, hold=self.command.hold, now=lambda: NOW
        )
        out, err = capsys.readouterr()
        return code, json.loads(out), err


@pytest.fixture
def legacy(command: Command, capsys: pytest.CaptureFixture[str]) -> Legacy:
    assert command.run(apply=True, capsys=capsys)[0] == 0  # alfabeta's own events, first applied run
    store = JsonRecordStore(command.data / "calendar")
    store.save(dataclasses.replace(store.load(), first_apply_at=FIRST_APPLY))
    seed(command.calendar)
    return Legacy(command)


def test_selection_takes_only_old_all_day_events_without_the_property():
    owned = [{"id": "o", "extendedProperties": {"private": {"alfabeta": "s9"}}, **all_day("x", "2026-11-04")}]
    events = [
        {"id": "old", **all_day("x", "2026-11-04")},
        {"id": "later", **all_day("x", "2026-11-04", created=AFTER)},
        {"id": "timed", "summary": "x", "start": {"dateTime": "2026-11-04T10:00:00+01:00"}, "created": BEFORE},
        *owned,
    ]
    assert [e["id"] for e in select(events, FIRST_APPLY)] == ["old"]


def test_a_dry_run_writes_a_private_report_and_prints_counts_only(legacy: Legacy, capsys: pytest.CaptureFixture[str]):
    code, out, err = legacy.run(capsys)
    assert code == 0
    assert {k: out[k] for k in ("ok", "matched", "unmatched", "deleted")} == {
        "ok": True,
        "matched": 2,
        "unmatched": 2,
        "deleted": 0,
    }
    assert legacy.calendar.writes() and not [w for w in legacy.calendar.writes() if w[0] == "DELETE"]
    path = legacy.command.home / STUDENT / out["report"]
    assert out["report"].startswith("data/calendar/legacy-") and stat.S_IMODE(path.stat().st_mode) == 0o600
    report = json.loads(path.read_text())
    assert sorted(r["id"] for r in report["matched"]) == ["old-due", "old-posted"]
    assert sorted(r["id"] for r in report["unmatched"]) == ["old-other", "old-wrong-day"]
    assert report["matched"][0]["owned"] and "title" in report["matched"][0] and "date" in report["matched"][0]
    assert "Ficha" not in json.dumps(out) + err


def test_apply_deletes_only_the_reviewed_matches_that_still_match(legacy: Legacy, capsys: pytest.CaptureFixture[str]):
    _, out, _ = legacy.run(capsys)
    report = Path(Path(out["report"]).name)  # by its name, as the quickstart writes it
    legacy.calendar.events["old-posted"]["summary"] = "Cambiado por la familia"  # no longer the same fact
    code, out, _ = legacy.run(capsys, apply=True, report=report)
    assert (code, out["deleted"]) == (0, 1)
    assert legacy.calendar.events["old-due"]["status"] == "cancelled"
    for kept in ("old-posted", "old-other", "old-wrong-day", "family-later", "family-timed"):
        assert legacy.calendar.events[kept]["status"] == "confirmed"
    owned = [e for e in legacy.calendar.events.values() if "extendedProperties" in e]
    assert len(owned) == 6 and all(e["status"] == "confirmed" for e in owned)
    line = [json.loads(x) for x in (legacy.command.data / "log.jsonl").read_text().splitlines()][-1]
    assert (line["type"], line["deleted"], line["matched"], line["result"]) == ("calendar_legacy", 1, 2, "ok")
    assert "Ficha" not in json.dumps(line)


def test_apply_needs_a_report(legacy: Legacy, capsys: pytest.CaptureFixture[str]):
    code, out, _ = legacy.run(capsys, apply=True, report=None)
    assert (code, out) == (1, {"ok": False, "reason": "no_report"})
    code, out, _ = legacy.run(capsys, apply=True, report=Path("legacy-inexistente.json"))
    assert (code, out) == (1, {"ok": False, "reason": "no_report"})
    damaged = legacy.command.data / "calendar" / "legacy-roto.json"
    damaged.write_text('{"matched": [')
    code, out, _ = legacy.run(capsys, apply=True, report=damaged)
    assert (code, out) == (1, {"ok": False, "reason": "bad_report"})
    assert not [w for w in legacy.calendar.writes() if w[0] == "DELETE"]


def test_a_failed_deletion_exits_3(legacy: Legacy, capsys: pytest.CaptureFixture[str]):
    _, out, _ = legacy.run(capsys)
    legacy.calendar.fail.add("old-due")
    code, out, _ = legacy.run(capsys, apply=True, report=legacy.command.home / STUDENT / out["report"])
    assert (code, out["ok"], out["deleted"]) == (3, False, 1)


def test_before_any_applied_run_nothing_is_selected(command: Command, capsys: pytest.CaptureFixture[str]):
    seed(command.calendar)
    assert JsonRecordStore(command.data / "calendar").load() == Records()
    code, out, _ = Legacy(command).run(capsys)
    assert (code, out) == (1, {"ok": False, "reason": "no_applied_run"})
    assert command.calendar.requests == []


def test_a_link_that_is_not_ok_exits_2(legacy: Legacy, capsys: pytest.CaptureFixture[str]):
    legacy.command.link = "no_token"
    legacy.calendar.requests.clear()
    assert legacy.run(capsys)[:2] == (2, {"ok": False, "reason": "link_no_token"})
    assert legacy.calendar.requests == []
