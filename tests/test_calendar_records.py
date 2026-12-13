"""Spec 003 T013: `data/calendar/items.json`, the facts a run keeps per item (data-model.md, ItemRecord)."""

from __future__ import annotations

import datetime as dt
import json
import stat
from pathlib import Path

from alfabeta.calendar.model import ItemRecord
from alfabeta.calendar.records import JsonRecordStore, Records, observe
from alfabeta.dates import MADRID
from tests.calendar_fakes import entry

RUN = dt.datetime(2026, 11, 2, 15, 0, tzinfo=MADRID)
LATER = dt.datetime(2026, 11, 5, 15, 0, tzinfo=MADRID)


def test_an_empty_folder_reads_as_no_records(tmp_path: Path):
    assert JsonRecordStore(tmp_path / "calendar").load() == Records()


def test_written_atomically_with_mode_0600_and_only_when_its_bytes_change(tmp_path: Path):
    store = JsonRecordStore(tmp_path / "calendar")
    records = Records(items={"synth-a1": ItemRecord(due="2026-11-04")}, first_apply_at=RUN.isoformat())
    assert store.save(records) is True
    path = tmp_path / "calendar" / "items.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    stamp = path.stat().st_mtime_ns
    assert store.save(records) is False
    assert path.stat().st_mtime_ns == stamp
    assert store.load() == records
    assert sorted(json.loads(path.read_text())) == ["first_apply_at", "items", "warnings_on_at"]
    assert sorted(json.loads(path.read_text())["items"]["synth-a1"]) == [
        "basis_at",
        "due",
        "due_source",
        "marked",
        "start_on",
        "undated_seen_on",
    ]
    assert not list((tmp_path / "calendar").glob(".*tmp"))


def test_a_dated_item_starts_on_its_posting_date():
    found = observe(Records(), [entry(posted=dt.date(2026, 10, 30), date=dt.date(2026, 11, 4))], RUN)
    assert found.items["synth-a1"] == ItemRecord(
        due="2026-11-04", due_source="classroom", start_on="2026-10-30", undated_seen_on=None
    )


def test_an_item_seen_undated_starts_on_the_day_a_run_first_sees_its_date():
    # FR-007: the teacher added the due date later.
    first = observe(Records(), [entry(date=None, posted=dt.date(2026, 10, 30))], RUN)
    assert first.items["synth-a1"] == ItemRecord(undated_seen_on="2026-11-02")
    dated = observe(first, [entry(date=dt.date(2026, 11, 9), posted=dt.date(2026, 10, 30))], LATER)
    assert dated.items["synth-a1"] == ItemRecord(
        due="2026-11-09", due_source="classroom", undated_seen_on="2026-11-02", start_on="2026-11-05"
    )
    moved = observe(dated, [entry(date=dt.date(2026, 11, 12), posted=dt.date(2026, 10, 30))], LATER)
    assert moved.items["synth-a1"].start_on == "2026-11-05"  # a moved date does not move the start
    assert moved.items["synth-a1"].due == "2026-11-12"


def test_a_timed_due_is_kept_as_its_madrid_instant_and_nothing_reads_modified_at():
    due = dt.datetime(2026, 11, 4, 8, 0, tzinfo=MADRID)
    found = observe(Records(), [entry(date=due)], RUN)
    assert found.items["synth-a1"].due == "2026-11-04T08:00:00+01:00"


def test_a_material_keeps_no_due_and_observing_the_same_twice_changes_nothing():
    from alfabeta.model import AgendaCategory

    entries = [entry(), entry("synth-m1", category=AgendaCategory.MATERIAL)]
    once = observe(Records(), entries, RUN)
    assert "synth-m1" not in once.items
    assert observe(once, entries, LATER) == once


def test_an_item_that_left_the_agenda_keeps_its_record():
    once = observe(Records(), [entry()], RUN)
    assert observe(once, [], LATER).items == once.items
