"""The data home's backup, its restore and the brake on a run without state (spec 001 FR-035a, T093).

A fake Drive in memory; an invented student `s9` and invented records. No test reaches Google.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import itertools
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from alfabeta import backup
from alfabeta.google.drive import FOLDER, DriveError, DriveFile

STUDENT = "s9"
MADRID = dt.timezone(dt.timedelta(hours=1))
DAY = dt.datetime(2026, 11, 30, 18, 0, tzinfo=MADRID)


@dataclass
class FakeDrive:
    """Folders and files by id, under one root; uploads and trash counted."""

    files: dict[str, DriveFile] = field(default_factory=lambda: {})
    blobs: dict[str, bytes] = field(default_factory=lambda: {})
    uploads: list[str] = field(default_factory=lambda: [])
    trashed: list[str] = field(default_factory=lambda: [])
    refuse: set[str] = field(default_factory=lambda: set[str]())  # names whose upload Drive refuses
    cut: set[str] = field(default_factory=lambda: set[str]())  # ids whose download fails
    ids: itertools.count[int] = field(default_factory=itertools.count)

    def __post_init__(self) -> None:
        self.root = DriveFile("root", "alfabeta", FOLDER)
        self.files["root"] = self.root

    def _new(
        self, name: str, parent: str, mime: str, props: dict[str, str] | None = None, content: bytes | None = None
    ) -> DriveFile:
        md5 = hashlib.md5(content).hexdigest() if content is not None else None
        props_t = tuple(sorted((props or {}).items()))
        made = DriveFile(f"id{next(self.ids)}", name, mime, (parent,), md5=md5, properties=props_t)
        self.files[made.id] = made
        return made

    def _in(self, folder_id: str) -> list[DriveFile]:
        return sorted((f for f in self.files.values() if folder_id in f.parents), key=lambda f: (f.name, f.id))

    def lookup(self, folder_id: str, name: str) -> DriveFile | None:
        return next((f for f in self._in(folder_id) if f.name == name), None)

    def listing(self, folder_id: str) -> list[DriveFile]:
        return self._in(folder_id)

    def create_folder(self, parent_id: str, name: str) -> DriveFile:
        return self._new(name, parent_id, FOLDER)

    def upload(
        self, parent_id: str, name: str, content: bytes, mime_type: str, properties: dict[str, str] | None = None
    ) -> DriveFile:
        if name in self.refuse:
            raise DriveError("Drive did not confirm the upload with the same size and checksum")
        made = self._new(name, parent_id, mime_type, properties, content)
        self.blobs[made.id] = content
        self.uploads.append(name)
        return made

    def update(
        self,
        file_id: str,
        content: bytes,
        mime_type: str,
        properties: dict[str, str] | None = None,
        name: str | None = None,
    ) -> DriveFile:
        self.blobs[file_id] = content
        self.uploads.append(self.files[file_id].name)
        return self.files[file_id]

    def content(self, file_id: str) -> bytes:
        if file_id in self.cut:
            raise DriveError("Drive API returned 500", 500)
        return self.blobs[file_id]

    def trash_backup(self, file_id: str) -> None:
        assert self.files[file_id].prop("alfabeta") == "backup"
        self.trashed.append(self.files.pop(file_id).name)

    # --- what the tests read ------------------------------------------------------------------

    def folder(self, *path: str) -> DriveFile | None:
        here: DriveFile | None = self.root
        for name in path:
            here = self.lookup(here.id, name) if here is not None else None
        return here

    def names(self, *path: str) -> list[str]:
        where = self.folder(*path)
        return [f.name for f in self.listing(where.id)] if where is not None else []


STATE = {"items": {"it-1": {"title": "Ficha 1"}}, "replicas": {"classroom|it-1|a-1": {"path": "x"}}}
DECISIONS = {"decisions": [{"type": "class_link", "origin": "c-1", "state": "confirmed"}]}


def _home(tmp_path: Path, reference: dict[str, bytes] | None = None) -> Path:
    """An invented student's root with every record, its read profile and its working folders."""
    root = tmp_path / "home" / STUDENT
    data = root / "data"
    (data / "google").mkdir(parents=True)
    (root / "config.toml").write_text('[student]\nname = "changeme"\n')
    (data / "state.json").write_text(json.dumps(STATE))
    (data / "decisions.json").write_text(json.dumps(DECISIONS))
    (data / "log.jsonl").write_text('{"run": "r1", "result": "ok"}\n')
    (data / "study-pack.json").write_text('{"topics": {}}')
    (data / "google" / "accounts.json").write_text('{"alumno": {"linked_on": "2026-11-01"}}')
    (data / "google" / "delivery.json").write_text('{"observations": []}')
    (data / "calendar").mkdir()
    (data / "calendar" / "delivery.json").write_text('{"student": {}}')  # spec 003's place
    (data / "google" / "drive.json").write_text('{"root_id": "root"}')  # a cache: not copied
    (data / "notebook-refresh.json").write_text('{"session": "ok"}')  # spec 005 keeps it off Drive
    (data / "plan.json").write_text("{}")
    (data / "classroom-profile").mkdir()
    (data / "classroom-profile" / "Cookies").write_bytes(b"secret-session")
    for relative, content in (reference or {"data/reference/Mates/hoja.pdf": b"%PDF hoja"}).items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return root


def _snapshot(drive: FakeDrive, name: str) -> dict[str, Any]:
    records = drive.folder(".alfabeta", "backup", STUDENT, "records")
    assert records is not None
    found = drive.lookup(records.id, name)
    assert found is not None
    return json.loads(drive.content(found.id))


def test_a_push_carries_the_records_and_the_working_folders_and_nothing_secret(tmp_path: Path) -> None:
    root = _home(tmp_path, {"data/reference/Mates/hoja.pdf": b"%PDF hoja", "data/quarantine/x.png": b"png"})
    drive = FakeDrive()
    pushed = backup.push(drive, STUDENT, root, DAY)
    assert pushed == {
        "snapshot": "records-20261130.json",
        "records": 8,
        "files": {"uploaded": 2, "held": 0, "failed": 0},
        "dropped": 0,
    }
    body = _snapshot(drive, "records-20261130.json")
    assert set(body["records"]) == set(backup.RECORDS)
    assert json.loads(body["records"]["data/state.json"]) == STATE
    assert set(body["folders"]) == {"data/reference/Mates/hoja.pdf", "data/quarantine/x.png"}
    raw = json.dumps(body)
    assert "secret-session" not in raw and "notebook-refresh" not in raw and "drive.json" not in raw
    files = drive.names(".alfabeta", "backup", STUDENT, "files")
    assert sorted(files) == sorted(hashlib.md5(c).hexdigest() for c in (b"%PDF hoja", b"png"))
    assert all(f.prop("alfabeta") == "backup" for f in drive.files.values() if not f.is_folder)


@pytest.mark.parametrize("broken", ["missing_state", "unreadable_state", "missing_decisions", "list_state"])
def test_a_home_whose_state_or_decisions_do_not_read_is_never_pushed(tmp_path: Path, broken: str) -> None:
    root = _home(tmp_path)
    data = root / "data"
    if broken == "missing_state":
        (data / "state.json").unlink()
    elif broken == "unreadable_state":
        (data / "state.json").write_text('{"items": ')
    elif broken == "missing_decisions":
        (data / "decisions.json").unlink()
    else:
        (data / "state.json").write_text("[]")
    drive = FakeDrive()
    with pytest.raises(backup.BackupError) as raised:
        backup.push(drive, STUDENT, root, DAY)
    assert raised.value.reason == "no_state"
    assert drive.uploads == [] and drive.folder(".alfabeta") is None


def test_a_second_push_the_same_day_replaces_that_days_snapshot_and_uploads_no_file_twice(tmp_path: Path) -> None:
    root = _home(tmp_path)
    drive = FakeDrive()
    backup.push(drive, STUDENT, root, DAY)
    (root / "data" / "state.json").write_text(json.dumps({**STATE, "later": True}))
    (root / "data" / "reference" / "copia.pdf").write_bytes(b"%PDF hoja")  # same content, another name
    again = backup.push(drive, STUDENT, root, DAY.replace(hour=20))
    assert again["files"] == {"uploaded": 0, "held": 2, "failed": 0}
    assert drive.names(".alfabeta", "backup", STUDENT, "records") == ["records-20261130.json"]
    assert json.loads(_snapshot(drive, "records-20261130.json")["records"]["data/state.json"])["later"] is True


def test_the_newest_fourteen_snapshots_are_kept_and_no_file_is_ever_deleted(tmp_path: Path) -> None:
    root = _home(tmp_path)
    drive = FakeDrive()
    for day in range(16):
        if day == 3:
            (root / "data" / "reference" / "Mates" / "hoja.pdf").unlink()  # the family removes it
        backup.push(drive, STUDENT, root, DAY + dt.timedelta(days=day))
    kept = drive.names(".alfabeta", "backup", STUDENT, "records")
    assert len(kept) == backup.KEEP and kept[0] == "records-20261202.json" and kept[-1] == "records-20261215.json"
    assert drive.trashed == ["records-20261130.json", "records-20261201.json"]
    assert drive.names(".alfabeta", "backup", STUDENT, "files") == [hashlib.md5(b"%PDF hoja").hexdigest()]


def _lost(tmp_path: Path, name: str = "lost") -> Path:
    """A student's root after the home was lost: nothing at all."""
    return tmp_path / name / STUDENT


def test_a_restore_brings_back_the_records_and_the_folders_into_a_lost_home(tmp_path: Path) -> None:
    root = _home(tmp_path, {"data/reference/Mates/hoja.pdf": b"%PDF hoja", "data/quarantine/x.png": b"png"})
    drive = FakeDrive()
    backup.push(drive, STUDENT, root, DAY)
    target = _lost(tmp_path)
    restored = backup.restore(drive, STUDENT, target, DAY)
    assert restored == {
        "snapshot": "records-20261130.json",
        "records": 8,
        "moved_aside": 0,
        "files": {"restored": 2, "present": 0, "missing": 0},
    }
    for relative in (*backup.RECORDS, "data/reference/Mates/hoja.pdf", "data/quarantine/x.png"):
        assert (target / relative).read_bytes() == (root / relative).read_bytes(), relative
    assert (target / "data" / "state.json").stat().st_mode & 0o777 == 0o600
    assert not (target / "data" / "classroom-profile").exists()
    assert not (target / "data" / "notebook-refresh.json").exists()


def test_a_restore_refuses_a_home_that_holds_state(tmp_path: Path) -> None:
    root = _home(tmp_path)
    drive = FakeDrive()
    backup.push(drive, STUDENT, root, DAY)
    target = _lost(tmp_path)
    (target / "data").mkdir(parents=True)
    (target / "data" / "state.json").write_text("{}")
    with pytest.raises(backup.BackupError) as raised:
        backup.restore(drive, STUDENT, target, DAY)
    assert raised.value.reason == "home_not_empty"
    assert sorted(p.name for p in (target / "data").iterdir()) == ["state.json"]


def test_a_restore_moves_aside_what_is_there_and_keeps_working_files_there(tmp_path: Path) -> None:
    """The brake sends a home with decisions but no state here: it must not be refused (review of #309)."""
    root = _home(tmp_path)
    drive = FakeDrive()
    backup.push(drive, STUDENT, root, DAY)
    target = _lost(tmp_path)
    (target / "data" / "reference" / "Mates").mkdir(parents=True)
    (target / "config.toml").write_text("# a minimal one, to link the account\n")
    (target / "data" / "decisions.json").write_text('{"decisions": []}')
    (target / "data" / "log.jsonl").write_text(json.dumps({"result": "stopped", "reason": "no_state"}) + "\n")
    (target / "data" / "reference" / "Mates" / "hoja.pdf").write_bytes(b"the family's own")
    restored = backup.restore(drive, STUDENT, target, DAY)
    assert restored["moved_aside"] == 3 and restored["files"] == {"restored": 0, "present": 1, "missing": 0}
    for relative in ("config.toml", "data/decisions.json", "data/log.jsonl", "data/state.json"):
        assert (target / relative).read_bytes() == (root / relative).read_bytes(), relative
    stamp = "before-restore-20261130-180000"
    assert (target / f"config.toml.{stamp}").read_text() == "# a minimal one, to link the account\n"
    assert json.loads((target / "data" / f"decisions.json.{stamp}").read_text()) == {"decisions": []}
    assert "no_state" in (target / "data" / f"log.jsonl.{stamp}").read_text()
    assert (target / "data" / "reference" / "Mates" / "hoja.pdf").read_bytes() == b"the family's own"


def test_a_restore_cut_short_leaves_no_state_and_running_it_again_finishes_it(tmp_path: Path) -> None:
    root = _home(tmp_path, {"data/reference/a.pdf": b"a", "data/reference/b.pdf": b"b"})
    drive = FakeDrive()
    backup.push(drive, STUDENT, root, DAY)
    files = drive.folder(".alfabeta", "backup", STUDENT, "files")
    assert files is not None
    second = next(f for f in drive.listing(files.id) if f.name == hashlib.md5(b"b").hexdigest())
    drive.cut.add(second.id)
    target = _lost(tmp_path)
    with pytest.raises(DriveError):
        backup.restore(drive, STUDENT, target, DAY)
    assert not (target / "data" / "state.json").exists() and not (target / "data" / "decisions.json").exists()
    assert (target / "data" / "reference" / "a.pdf").read_bytes() == b"a"
    assert [p.name for p in (target / "data" / "reference").iterdir()] == ["a.pdf"]  # no temporary left
    drive.cut.clear()
    again = backup.restore(drive, STUDENT, target, DAY)
    assert again["files"] == {"restored": 1, "present": 1, "missing": 0}
    assert (target / "data" / "state.json").read_bytes() == (root / "data" / "state.json").read_bytes()


def test_a_working_file_drive_refuses_is_counted_and_the_state_still_goes_up(tmp_path: Path) -> None:
    root = _home(tmp_path, {"data/reference/a.pdf": b"a", "data/reference/b.pdf": b"b"})
    drive = FakeDrive(refuse={hashlib.md5(b"b").hexdigest()})
    pushed = backup.push(drive, STUDENT, root, DAY)
    assert pushed["files"] == {"uploaded": 1, "held": 0, "failed": 1}
    assert drive.names(".alfabeta", "backup", STUDENT, "records") == ["records-20261130.json"]
    drive.refuse.clear()
    assert backup.push(drive, STUDENT, root, DAY)["files"] == {"uploaded": 1, "held": 1, "failed": 0}


def test_a_file_in_drive_whose_checksum_is_not_its_name_is_uploaded_again(tmp_path: Path) -> None:
    root = _home(tmp_path)
    drive = FakeDrive()
    backup.push(drive, STUDENT, root, DAY)
    files = drive.folder(".alfabeta", "backup", STUDENT, "files")
    assert files is not None
    (blob,) = drive.listing(files.id)
    drive.files[blob.id] = DriveFile(blob.id, blob.name, blob.mime_type, blob.parents, md5="0" * 32)
    assert backup.push(drive, STUDENT, root, DAY)["files"] == {"uploaded": 1, "held": 0, "failed": 0}


def test_start_empty_writes_an_empty_state_only_where_there_is_none(tmp_path: Path) -> None:
    data = tmp_path / "data"
    backup.start_empty(data)
    assert json.loads((data / "state.json").read_text()) == {}
    with pytest.raises(backup.BackupError) as raised:
        backup.start_empty(data)
    assert raised.value.reason == "home_not_empty"


def test_a_restore_takes_the_newest_snapshot_that_reads_whole_or_the_one_asked_for(tmp_path: Path) -> None:
    root = _home(tmp_path)
    drive = FakeDrive()
    backup.push(drive, STUDENT, root, DAY)
    (root / "data" / "state.json").write_text(json.dumps({**STATE, "day": 2}))
    backup.push(drive, STUDENT, root, DAY + dt.timedelta(days=1))
    records = drive.folder(".alfabeta", "backup", STUDENT, "records")
    assert records is not None
    newest = drive.lookup(records.id, "records-20261201.json")
    assert newest is not None
    drive.blobs[newest.id] = b'{"format": 1, "records": '  # damaged in Drive
    first = backup.restore(drive, STUDENT, _lost(tmp_path, "a"), DAY)
    assert first["snapshot"] == "records-20261130.json"
    assert "day" not in json.loads((_lost(tmp_path, "a") / "data" / "state.json").read_text())
    drive.blobs[newest.id] = _snapshot_bytes(root)
    asked = backup.restore(drive, STUDENT, _lost(tmp_path, "b"), DAY, date="20261130")
    assert asked["snapshot"] == "records-20261130.json"
    with pytest.raises(backup.BackupError) as raised:
        backup.restore(drive, STUDENT, _lost(tmp_path, "c"), DAY, date="20250101")
    assert raised.value.reason == "no_backup"


def _snapshot_bytes(root: Path) -> bytes:
    return backup.snapshot(root).to_json(STUDENT, DAY)


@pytest.mark.parametrize(
    "bad",
    [
        {"records": {"../../escape.txt": "x"}},
        {"records": {"data/elsewhere.json": "{}"}},
        {"folders": {"data/reference/../../../escape": {"md5": "0" * 32, "size": 1}}},
        {"folders": {"/etc/passwd": {"md5": "0" * 32, "size": 1}}},
        {"folders": {"data/reference/a": {"md5": "not-an-md5", "size": 1}}},
        {"format": 2},
    ],
)
def test_a_snapshot_naming_a_path_out_of_the_home_is_not_restored(tmp_path: Path, bad: dict[str, Any]) -> None:
    root = _home(tmp_path)
    drive = FakeDrive()
    backup.push(drive, STUDENT, root, DAY)
    records = drive.folder(".alfabeta", "backup", STUDENT, "records")
    assert records is not None
    only = drive.lookup(records.id, "records-20261130.json")
    assert only is not None
    body = json.loads(drive.blobs[only.id])
    for key, value in bad.items():
        body[key] = {**body[key], **value} if isinstance(value, dict) else value
    drive.blobs[only.id] = json.dumps(body).encode()
    with pytest.raises(backup.BackupError) as raised:
        backup.restore(drive, STUDENT, _lost(tmp_path), DAY)
    assert raised.value.reason == "no_backup"
    assert not (tmp_path / "escape.txt").exists() and not _lost(tmp_path).exists()


def test_a_folder_file_whose_content_does_not_match_is_counted_missing(tmp_path: Path) -> None:
    root = _home(tmp_path)
    drive = FakeDrive()
    backup.push(drive, STUDENT, root, DAY)
    files = drive.folder(".alfabeta", "backup", STUDENT, "files")
    assert files is not None
    (blob,) = drive.listing(files.id)
    drive.blobs[blob.id] = b"altered"
    restored = backup.restore(drive, STUDENT, _lost(tmp_path), DAY)
    assert restored["files"] == {"restored": 0, "present": 0, "missing": 1}
    assert not (_lost(tmp_path) / "data" / "reference" / "Mates" / "hoja.pdf").exists()


def test_with_no_backup_in_drive_nothing_is_restored(tmp_path: Path) -> None:
    with pytest.raises(backup.BackupError) as raised:
        backup.restore(FakeDrive(), STUDENT, _lost(tmp_path), DAY)
    assert raised.value.reason == "no_backup"


def test_the_state_is_lost_only_when_the_base_folder_already_holds_copies(tmp_path: Path) -> None:
    data, base = tmp_path / "data", tmp_path / "base"
    data.mkdir()
    assert not backup.state_lost(data, base)  # no base folder: drive_not_mounted's case, not this one
    base.mkdir()
    assert not backup.state_lost(data, base)  # a first run
    (base / "2026-27" / "Mates" / "20261001 - Tema 01 - Números" / "notes").mkdir(parents=True)
    assert not backup.state_lost(data, base)  # the family's notes, no copy placed yet
    (base / "2026-27" / "Mates" / "20261001 - Tema 01 - Números" / "classroom").mkdir()
    assert backup.state_lost(data, base)
    (data / "state.json").write_text("{}")
    assert not backup.state_lost(data, base)


def test_a_restore_that_fails_writing_the_records_has_not_written_the_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The state goes last: a restore cut among the records leaves the home restorable again."""
    root = _home(tmp_path)
    drive = FakeDrive()
    backup.push(drive, STUDENT, root, DAY)
    written: list[str] = []
    real = backup.write_atomic

    def failing(path: Path, text: str) -> bool:
        if len(written) == len(backup.RECORDS) - 1:
            raise OSError("disk full")
        written.append(path.name)
        return real(path, text)

    monkeypatch.setattr(backup, "write_atomic", failing)
    with pytest.raises(OSError):
        backup.restore(drive, STUDENT, _lost(tmp_path), DAY)
    assert "state.json" not in written and not (_lost(tmp_path) / "data" / "state.json").exists()


def test_a_working_file_whose_write_fails_is_not_left_truncated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _home(tmp_path)
    drive = FakeDrive()
    backup.push(drive, STUDENT, root, DAY)
    real = Path.write_bytes

    def half(self: Path, data: bytes) -> int:
        if self.name.startswith("."):  # the temporary beside it
            real(self, data[: len(data) // 2])
            raise OSError("disk full")
        return real(self, data)

    monkeypatch.setattr(Path, "write_bytes", half)
    with pytest.raises(OSError):
        backup.restore(drive, STUDENT, _lost(tmp_path), DAY)
    assert not (_lost(tmp_path) / "data" / "reference" / "Mates" / "hoja.pdf").exists()
