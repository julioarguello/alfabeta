"""`backup push` and `backup restore` (spec 001 FR-035a, contracts/cli.md; julioarguello/alfabeta#309).

Both run under the student's lock, inside the run that holds it (the push at the end of
`classroom refresh`) or taking it. Drive is reached through spec 004's connection with the account
whose role is `student`. Every printed line is English with its local time (constitution 2.12.0);
the log carries counts and the snapshot's name, never a path of the working folders.
"""

from __future__ import annotations

import datetime as dt
import json
from typing import TYPE_CHECKING, Any, Protocol

from alfabeta import backup, config, state
from alfabeta.classroom.cli import locked
from alfabeta.dates import MADRID
from alfabeta.google import accounts
from alfabeta.google.drive import DriveError, OutsideFolderError, ScopedDrive
from alfabeta.google.keychain import KeychainError
from alfabeta.google.transport import TransportError, UrllibTransport
from alfabeta.output import say

if TYPE_CHECKING:
    from pathlib import Path

    from alfabeta.google.keychain import TokenStore

EXIT_OK, EXIT_INVALID, EXIT_LINK = 0, 1, 2  # as `__main__`: a link or Drive problem is 2
TABLES = ("drive", "google")
OK, FAIL = "✓", "✗"
# What a restore cannot bring back: it lives in the keychain, the read profile or nlm's own profile.
LEFT = (
    "left to do by hand: link the Google accounts again if the keychain lost them (`google account link`)",
    "left to do by hand: store the school password (`classroom password set`)",
    "left to do by hand: the first read signs in to Classroom again; sign in to the notebooks if asked",
)


class Opener(Protocol):
    """Opens the student's Drive for the backup: `(student, alias, drive root, cache) → drive`."""

    def __call__(self, student: str, alias: str, root_path: str, cache: Path) -> backup.BackupDrive:
        """The drive, rooted at the alfabeta folder."""
        ...


def keychain_opener(store: TokenStore) -> Opener:
    """Spec 004's connection: the linked account's token from the keychain, the root by its path."""

    def open_drive(student: str, alias: str, root_path: str, cache: Path) -> backup.BackupDrive:
        transport = UrllibTransport()
        token = accounts.student_access_token(student, alias, store, transport)
        return ScopedDrive.open_root(transport, token, root_path, cache)

    return open_drive


def _student_alias(cfg: config.StudentConfig) -> str:
    for alias, account in sorted(cfg.accounts.items()):
        if account.role == "student":
            return alias
    raise accounts.LinkError("no_student_account")


def emit(payload: dict[str, Any]) -> None:
    """The command's JSON result, last on stdout."""
    print(json.dumps(payload, ensure_ascii=False))


def _fail(reason: str, message: str, code: int = EXIT_INVALID) -> int:
    say(message)
    emit({"ok": False, "reason": reason})
    return code


DRIVE_ERRORS = (accounts.LinkError, DriveError, OutsideFolderError, TransportError, KeychainError)


def _reason(err: Exception) -> str:
    if isinstance(err, accounts.LinkError):
        return str(err.reason)
    return "drive_failed"


def cmd_push(home: Path, student: str, opener: Opener, now: dt.datetime | None = None) -> int:
    """`backup push`: today's snapshot and the working folders' new files, in the student's Drive."""
    try:
        cfg = config.load(home, student, TABLES)
    except config.ConfigError as err:
        return _fail("invalid_config", str(err))
    lock = state.Lock(home, cfg.data_dir)

    def body() -> int:
        moment = now or dt.datetime.now(MADRID)
        line: dict[str, Any] = {"type": "backup", "at": moment.isoformat(), "action": "push"}
        try:
            drive = opener(student, _student_alias(cfg), cfg.drive_root, cfg.data_dir / "google" / "drive.json")
            pushed = backup.push(drive, student, cfg.root, moment)
        except backup.BackupError as err:
            state.StateStore(cfg.data_dir).log(line | {"result": "stopped", "reason": err.reason})
            return _fail(err.reason, f"{FAIL} backup not made: {err}")
        except DRIVE_ERRORS as err:
            state.StateStore(cfg.data_dir).log(line | {"result": "stopped", "reason": _reason(err)})
            return _fail(
                _reason(err), f"{FAIL} backup not made: Drive could not be reached ({_reason(err)})", EXIT_LINK
            )
        state.StateStore(cfg.data_dir).log(line | {"result": "ok"} | pushed)
        files = pushed["files"]
        say(
            f"{OK} backup in Drive: {pushed['snapshot']}, {pushed['records']} records, "
            f"{files['uploaded']} new files ({files['held']} already there), {pushed['dropped']} old snapshots dropped"
        )
        emit({"ok": True} | pushed)
        return EXIT_OK

    return locked(lock, body)


def cmd_restore(
    home: Path,
    student: str,
    opener: Opener,
    date: str | None = None,
    drive_root: str | None = None,
    alias: str | None = None,
) -> int:
    """`backup restore`: the newest snapshot that reads whole into a home with no state and no decisions."""
    if not config.valid_student(student):
        return _fail("invalid_config", "the student id must be lowercase ASCII")
    if date is not None and not (len(date) == 8 and date.isdigit()):
        return _fail("invalid_config", "--date is YYYYMMDD")
    root = home / student
    if (root / backup.CONFIG).is_file():
        try:
            cfg = config.load(home, student, TABLES)
        except config.ConfigError as err:
            return _fail("invalid_config", str(err))
        drive_root = drive_root or cfg.drive_root
        try:
            alias = alias or _student_alias(cfg)
        except accounts.LinkError as err:
            return _fail(str(err.reason), "no account with role student in the configuration")
    if not drive_root or not alias:
        return _fail("no_config", "no config.toml: pass --drive-root and --alias to reach the backup")
    data_dir = root / "data"
    lock = state.Lock(home, data_dir)
    root_path, account = drive_root, alias

    def body() -> int:
        line: dict[str, Any] = {"type": "backup", "at": dt.datetime.now(MADRID).isoformat(), "action": "restore"}
        try:
            drive = opener(student, account, root_path, data_dir / "google" / "drive.json")
            restored = backup.restore(drive, student, root, date)
        except backup.BackupError as err:
            return _fail(err.reason, f"{FAIL} nothing restored: {err}")
        except DRIVE_ERRORS as err:
            return _fail(
                _reason(err), f"{FAIL} nothing restored: Drive could not be reached ({_reason(err)})", EXIT_LINK
            )
        state.StateStore(data_dir).log(line | {"result": "ok"} | restored)
        files = restored["files"]
        say(
            f"{OK} restored {restored['snapshot']}: {restored['records']} records (config.toml {restored['config']}), "
            f"{files['restored']} files back, {files['present']} already there, {files['missing']} missing"
        )
        for left in LEFT:
            say(left)
        emit({"ok": True} | restored)
        return EXIT_OK

    root.mkdir(parents=True, exist_ok=True)
    return locked(lock, body)
