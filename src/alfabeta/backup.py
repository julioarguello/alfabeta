"""The data home's backup in the student's Drive, its restore, and the brake on a run without state.

Spec 001 FR-035a (constitution II, julioarguello/alfabeta#309). A push writes one dated snapshot of
the records — the configuration, the state, the decisions, the log and the family's small records —
to `.alfabeta/backup/<student>/records/` in the alfabeta folder of the student's Drive, and the files
of the family's working folders to `files/`, named by their MD5, uploaded only when no file of that
content is there and never deleted. The state and the decisions are in the same snapshot, so they
always come back from the same moment. A home whose state or decisions are missing or unreadable is
never pushed.

A restore writes the newest snapshot that reads whole into a home with neither state nor decisions,
and refuses any other: the backup is a copy, never a second home that runs write (FR-035).

Nothing here touches a secret: the read profile (the school session), the keychain and spec 005's
`notebook-refresh.json` are not in `RECORDS` or `FOLDERS`, the only paths a snapshot carries.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Protocol, cast

from alfabeta.google.drive import DriveError
from alfabeta.sources import CLASSROOM
from alfabeta.state import write_atomic

if TYPE_CHECKING:
    import datetime as dt

    from alfabeta.google.drive import DriveFile

# Relative to the student's root (`~/.alfabeta/<student>/`); the first two are the ones a push needs.
REQUIRED = ("data/state.json", "data/decisions.json")
RECORDS = (
    *REQUIRED,
    "config.toml",
    "data/log.jsonl",
    "data/study-pack.json",
    "data/google/accounts.json",
    "data/google/delivery.json",  # where the family keeps it today, by hand
    "data/calendar/delivery.json",  # where spec 003 puts it
)
# The family's working folders (asked for on 2026-11-30): every file, by content.
FOLDERS = ("data/reference", "data/quarantine")
STATE_FOLDER = ".alfabeta"  # spec 005's state folder at the root of the alfabeta folder
BACKUP = "backup"
RECORDS_DIR = "records"
FILES_DIR = "files"
KEEP = 14  # snapshots kept, one a day
FORMAT = 1
# Every file a push writes carries it; `ScopedDrive.trash_backup` trashes nothing else.
PROPERTY = {"alfabeta": "backup"}
SNAPSHOT = re.compile(r"^records-(\d{8})\.json$")
MD5 = re.compile(r"^[0-9a-f]{32}$")


class BackupError(Exception):
    """A push or restore that cannot go on; `reason` is the stop code."""

    def __init__(self, reason: str, message: str = "") -> None:
        super().__init__(message or reason)
        self.reason = reason


class BackupDrive(Protocol):
    """What the backup needs of spec 004's `ScopedDrive`."""

    root: DriveFile

    def lookup(self, folder_id: str, name: str) -> DriveFile | None:
        """The item with that name in the folder."""
        ...

    def listing(self, folder_id: str) -> list[DriveFile]:
        """What is directly inside a folder."""
        ...

    def create_folder(self, parent_id: str, name: str) -> DriveFile:
        """A new folder."""
        ...

    def upload(
        self, parent_id: str, name: str, content: bytes, mime_type: str, properties: dict[str, str] | None = None
    ) -> DriveFile:
        """A new file, confirmed by size and checksum."""
        ...

    def update(
        self,
        file_id: str,
        content: bytes,
        mime_type: str,
        properties: dict[str, str] | None = None,
        name: str | None = None,
    ) -> DriveFile:
        """New content on the same id."""
        ...

    def content(self, file_id: str) -> bytes:
        """The file's bytes."""
        ...

    def trash_backup(self, file_id: str) -> None:
        """Put one of the backup's own files in the trash."""
        ...


@dataclass(frozen=True)
class Snapshot:
    """One snapshot as a push builds it or a restore reads it."""

    records: dict[str, str]  # relative path → text
    folders: dict[str, dict[str, Any]]  # relative path → {"md5", "size"}

    def to_json(self, student: str, made_at: dt.datetime) -> bytes:
        """The snapshot file."""
        body = {
            "format": FORMAT,
            "student": student,
            "made_at": made_at.isoformat(),
            "records": self.records,
            "folders": self.folders,
        }
        return (json.dumps(body, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode()


def state_lost(data_dir: Path, base: Path) -> bool:
    """Whether a run would place copies without its state: no state file, copies already in the base.

    A topic's `classroom/` folder (`<school-year>/<subject>/<topic>/classroom`, placement.py) is a copy
    a run placed; a first run, over a base folder with none, is not stopped.
    """
    if (data_dir / "state.json").is_file() or not base.is_dir():
        return False
    return any(path.is_dir() for path in base.glob(f"*/*/*/{CLASSROOM}"))


def _readable(text: str) -> bool:
    try:
        return isinstance(json.loads(text), dict)
    except ValueError:
        return False


def snapshot(student_root: Path) -> Snapshot:
    """The home as a push takes it; BackupError(`no_state`) when the state or the decisions do not read."""
    records: dict[str, str] = {}
    for relative in RECORDS:
        path = student_root / relative
        if path.is_file():
            records[relative] = path.read_text()
    for relative in REQUIRED:
        if relative not in records or not _readable(records[relative]):
            raise BackupError("no_state", f"{relative} is missing or unreadable: nothing is pushed")
    folders: dict[str, dict[str, Any]] = {}
    for top in FOLDERS:
        for path in sorted((student_root / top).rglob("*")):
            if path.is_file() and not path.is_symlink():
                data = path.read_bytes()
                folders[path.relative_to(student_root).as_posix()] = {
                    "md5": hashlib.md5(data).hexdigest(),
                    "size": len(data),
                }
    return Snapshot(records, folders)


def _folder(drive: BackupDrive, parent: DriveFile, name: str, create: bool) -> DriveFile | None:
    found = drive.lookup(parent.id, name)
    if found is not None or not create:
        return found
    return drive.create_folder(parent.id, name)


def _student_folder(drive: BackupDrive, student: str, create: bool) -> DriveFile | None:
    here: DriveFile | None = drive.root
    for name in (STATE_FOLDER, BACKUP, student):
        if here is None:
            return None
        here = _folder(drive, here, name, create)
    return here


def push(drive: BackupDrive, student: str, student_root: Path, now: dt.datetime) -> dict[str, Any]:
    """Upload today's snapshot and the folders' new files; drop snapshots past the newest `KEEP`.

    The files go first. A file is held when Drive's own checksum matches its name, so one whose upload
    failed half-way is uploaded again. A file Drive refuses is counted `failed` and the snapshot still
    goes up: the state's backup never waits on one working file.
    """
    taken = snapshot(student_root)
    home = _student_folder(drive, student, create=True)
    assert home is not None  # made when missing
    records = _folder(drive, home, RECORDS_DIR, create=True)
    files = _folder(drive, home, FILES_DIR, create=True)
    assert records is not None and files is not None
    held = {f.name for f in drive.listing(files.id) if f.md5 == f.name}
    uploaded = failed = 0
    for relative, meta in taken.folders.items():
        if meta["md5"] in held:
            continue
        data = (student_root / relative).read_bytes()
        meta.update(md5=hashlib.md5(data).hexdigest(), size=len(data))  # what goes up, if it changed since
        if meta["md5"] in held:
            continue
        try:
            drive.upload(files.id, meta["md5"], data, "application/octet-stream", PROPERTY)
        except DriveError:
            failed += 1
            continue
        held.add(meta["md5"])
        uploaded += 1
    name = f"records-{now:%Y%m%d}.json"
    body = taken.to_json(student, now)
    listed = [f for f in drive.listing(records.id) if SNAPSHOT.match(f.name)]
    same = next((f for f in listed if f.name == name), None)
    if same is not None:
        drive.update(same.id, body, "application/json", PROPERTY)
    else:
        listed.append(drive.upload(records.id, name, body, "application/json", PROPERTY))
    old = sorted(listed, key=lambda f: f.name)[:-KEEP]
    for each in old:
        drive.trash_backup(each.id)
    return {
        "snapshot": name,
        "records": len(taken.records),
        "files": {"uploaded": uploaded, "held": len(taken.folders) - uploaded - failed, "failed": failed},
        "dropped": len(old),
    }


def _safe(relative: str) -> bool:
    """A path a snapshot may name: one of `RECORDS`, or inside one of `FOLDERS`, never out of the home."""
    if relative in RECORDS:
        return True
    parts = PurePosixPath(relative).parts
    if ".." in parts or relative.startswith("/") or "\\" in relative:
        return False
    return any(relative.startswith(f"{top}/") for top in FOLDERS)


def _parse(raw: bytes) -> Snapshot | None:
    """The snapshot, or None when it does not read whole (a damaged or foreign file is skipped)."""
    try:
        body = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(body, dict) or cast("dict[str, Any]", body).get("format") != FORMAT:
        return None
    data = cast("dict[str, Any]", body)
    records, folders = data.get("records"), data.get("folders")
    if not isinstance(records, dict) or not isinstance(folders, dict):
        return None
    texts = cast("dict[str, Any]", records)
    metas = cast("dict[str, Any]", folders)
    if not all(isinstance(t, str) and _safe(k) for k, t in texts.items()):
        return None
    if not all(r in texts and _readable(texts[r]) for r in REQUIRED):
        return None
    for key, meta in metas.items():
        if not (_safe(key) and isinstance(meta, dict) and MD5.match(str(cast("dict[str, Any]", meta).get("md5")))):
            return None
    return Snapshot(cast("dict[str, str]", texts), cast("dict[str, dict[str, Any]]", metas))


def _aside(path: Path, stamp: str) -> str | None:
    """Move a file the restore would overwrite to `<name>.before-restore-<stamp>`; its new name, or None."""
    if not path.exists():
        return None
    moved = path.with_name(f"{path.name}.before-restore-{stamp}")
    path.replace(moved)
    return moved.name


def _write_bytes(path: Path, data: bytes) -> None:
    """Through a temporary file and a rename: an interrupted restore never leaves a truncated file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def restore(
    drive: BackupDrive, student: str, student_root: Path, now: dt.datetime, date: str | None = None
) -> dict[str, Any]:
    """Write the newest snapshot that reads whole (or `date`'s, `YYYYMMDD`) into a home with no state.

    Only a state file stops it (`home_not_empty`): it is what the run's brake looks for. The working
    folders' files come first, each atomically and only where missing; then the records, every file
    already there moved aside rather than overwritten; the state last. A restore cut short leaves no
    state, so running it again finishes it.
    """
    state_file = student_root / REQUIRED[0]
    if state_file.exists():
        raise BackupError("home_not_empty", f"{REQUIRED[0]} already there: nothing is restored")
    home = _student_folder(drive, student, create=False)
    records = _folder(drive, home, RECORDS_DIR, create=False) if home is not None else None
    if home is None or records is None:
        raise BackupError("no_backup", "no backup of this student in Drive")
    listed = sorted(
        (f for f in drive.listing(records.id) if SNAPSHOT.match(f.name)), key=lambda f: f.name, reverse=True
    )
    if date is not None:
        listed = [f for f in listed if f.name == f"records-{date}.json"]
    chosen: tuple[str, Snapshot] | None = None
    for each in listed:
        parsed = _parse(drive.content(each.id))
        if parsed is not None:
            chosen = (each.name, parsed)
            break
    if chosen is None:
        raise BackupError("no_backup", "no snapshot of the backup reads whole")
    name, taken = chosen
    files = _folder(drive, home, FILES_DIR, create=False)
    blobs = {f.name: f for f in drive.listing(files.id)} if files is not None else {}
    counts = {"restored": 0, "present": 0, "missing": 0}
    for relative, meta in sorted(taken.folders.items()):
        path = student_root / relative
        if path.exists():
            counts["present"] += 1
            continue
        blob = blobs.get(str(meta["md5"]))
        data = drive.content(blob.id) if blob is not None else None
        if data is None or hashlib.md5(data).hexdigest() != meta["md5"]:
            counts["missing"] += 1
            continue
        _write_bytes(path, data)
        counts["restored"] += 1
    stamp = f"{now:%Y%m%d-%H%M%S}"
    moved: list[str] = []
    for relative in sorted(taken.records, key=lambda r: r == REQUIRED[0]):  # the state last
        path = student_root / relative
        if path.exists() and path.read_text() == taken.records[relative]:
            continue
        aside = _aside(path, stamp)
        if aside is not None:
            moved.append(aside)
        write_atomic(path, taken.records[relative])
        os.chmod(path, 0o600)
    return {"snapshot": name, "records": len(taken.records), "moved_aside": len(moved), "files": counts}


def start_empty(data_dir: Path) -> None:
    """An empty state, written on purpose: the way on when the state is lost and no backup holds it.

    The next run takes every file as new and renames the copies already in the base folder
    «… (anterior <date>)» beside the new ones. Refused when a state is there.
    """
    path = data_dir / "state.json"
    if path.exists():
        raise BackupError("home_not_empty", "the state file is there: nothing is written")
    write_atomic(path, "{}\n")
