"""`calendar sync` and `calendar delete-legacy` (spec 003 contracts/cli.md).

JSON on stdout; lines for people on stderr, in English with the Madrid time. No message shows an
address, a token, the calendar id, an event title or an absolute path: subjects by their folder,
counts otherwise. Exit codes: 0 ok (also `disabled`) · 1 `no_agenda`, `old_agenda`,
`no_student_account`, `no_applied_run`, `no_report`, a configuration or lock problem · 2 the student's
link is not `ok` · 3 some writes failed, the others done, or `list_failed`: the listing itself failed and
nothing was written.

`--apply` under `ALFABETA_RUN` renews that run's lock and logs under its `run`; called alone it takes
the lock as `lock take --mode interactive` does and releases it at the end (plan, «Re-checked before
slice 1»). A dry run takes no lock and writes nothing.
"""

from __future__ import annotations

import contextlib
import json
from typing import TYPE_CHECKING, Any, cast

from alfabeta import state
from alfabeta.calendar import legacy, timetable
from alfabeta.calendar.records import JsonRecordStore, write_private
from alfabeta.calendar.sync import AgendaError, CalendarSync, read_agenda, window
from alfabeta.config import ConfigError
from alfabeta.google.accounts import LinkError
from alfabeta.google.calendar import CalendarError
from alfabeta.google.transport import TransportError
from alfabeta.model import RunMode
from alfabeta.output import say as _say

if TYPE_CHECKING:
    import datetime as dt
    from collections.abc import Callable, Generator
    from contextlib import AbstractContextManager
    from pathlib import Path

    from alfabeta.calendar.model import Timetable
    from alfabeta.config import StudentConfig
    from alfabeta.google.calendar import CalendarClient

    ClientFactory = Callable[[StudentConfig], CalendarClient]
    Hold = Callable[[], AbstractContextManager[str | None]]

# Every table the calendar's verbs read (spec 003 T001); `sync` for the lock's idle time.
TABLES = ("student", "classroom", "storage", "calendar", "timetable", "subjects", "schedule", "sync", "google")
EXIT_OK = 0
EXIT_INVALID = 1
EXIT_LINK = 2
EXIT_PARTIAL = 3
CALENDAR_FOLDER = "calendar"


def _emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False))


def _fail(reason: str, code: int, message: str) -> int:
    _say(message)
    _emit({"ok": False, "reason": reason})
    return code


@contextlib.contextmanager
def run_lock(lock: state.Lock, run: str | None, *, idle_minutes: int) -> Generator[str]:
    """The run the writes belong to: the one in `ALFABETA_RUN`, renewed, or one of its own, taken and released."""
    if run:
        lock.renew(run)
        yield run
        return
    own = lock.take(RunMode.INTERACTIVE, idle_minutes)
    try:
        yield own
    finally:
        lock.release(own)


def _report(cfg: StudentConfig, given: Path) -> Path | None:
    """The reviewed report: as given, from the student's folder, or by its name in `data/calendar/`."""
    path = given.expanduser()
    for candidate in (path, cfg.root / path, cfg.data_dir / CALENDAR_FOLDER / path.name):
        if candidate.is_file():
            return candidate
    return None


def _has_student_account(cfg: StudentConfig) -> bool:
    return any(account.role == "student" for account in cfg.accounts.values())


def _log(cfg: StudentConfig, line: dict[str, Any]) -> None:
    state.StateStore(cfg.data_dir).log(line)


def cmd_sync(
    cfg: StudentConfig, *, apply: bool, client: ClientFactory, hold: Hold, now: Callable[[], dt.datetime]
) -> int:
    """`calendar sync [--apply]`: the agenda's facts on the timetable, written as the student."""
    if not cfg.calendar_enabled:
        _say("calendar disabled: nothing written ([calendar] enabled is false)")
        _emit({"ok": True, "disabled": True})
        return EXIT_OK
    try:
        table = timetable.read(cfg)
    except ConfigError as err:
        return _fail("invalid_config", EXIT_INVALID, str(err))
    if not apply:
        return _sync(cfg, table, None, apply=False, client=client, now=now)
    try:
        with hold() as run:
            return _sync(cfg, table, run, apply=True, client=client, now=now)
    except state.LockError as err:
        return _fail(str(err.reason), EXIT_INVALID, str(err))


def _sync(
    cfg: StudentConfig,
    table: Timetable,
    run: str | None,
    *,
    apply: bool,
    client: ClientFactory,
    now: Callable[[], dt.datetime],
) -> int:
    line: dict[str, Any] = {"type": "calendar", "at": now().isoformat(), "run": run, "warnings_on": cfg.warnings_on}

    def stop(reason: str, code: int, message: str) -> int:
        if apply:
            _log(cfg, line | {"result": "stopped", "reason": reason})
        return _fail(reason, code, message)

    try:
        entries = read_agenda(cfg.base / cfg.school_year / "agenda.json")
    except AgendaError as err:
        return stop(err.reason, EXIT_INVALID, str(err))
    if not _has_student_account(cfg):
        return stop("no_student_account", EXIT_INVALID, "no linked account has role 'student'; link one first")
    try:
        calendar = client(cfg)
    except LinkError as err:
        return stop(f"link_{err.reason}", EXIT_LINK, f"the student's link is not usable: {err.reason}")
    store = JsonRecordStore(cfg.data_dir / CALENDAR_FOLDER)
    try:
        result = CalendarSync(cfg.student, cfg.school_year, table, store, calendar, now()).run(entries, apply=apply)
    except (CalendarError, TransportError) as err:  # the listing itself: nothing was written
        name = (
            f"calendar API returned {err.status}" if isinstance(err, CalendarError) else "the calendar was not reached"
        )
        return stop("list_failed", EXIT_PARTIAL, f"{name}; nothing was written, run it again")
    if result.no_session:
        _say(f"no class in the timetable: {', '.join(result.no_session)}")
    if apply:
        _say(
            f"calendar: {result.created} created, {result.updated} updated, "
            f"{result.marked} marked «Retirado», {result.unchanged} unchanged"
        )
    else:
        _say(
            f"calendar dry run: {result.created} to create, {result.updated} to update, "
            f"{result.marked} to mark «Retirado», {result.unchanged} unchanged; nothing written"
        )
    if result.failed:
        _say(f"{result.failed} events could not be written; the others are done, run it again")
    if apply:
        counts = {
            k: v for k, v in result.as_json().items() if k in ("created", "updated", "marked", "unchanged", "failed")
        }
        outcome = {"result": "partial", "reason": "write_failed"} if result.failed else {"result": "ok"}
        _log(cfg, line | outcome | counts)
    _emit(result.as_json())
    return EXIT_PARTIAL if result.failed else EXIT_OK


def cmd_delete_legacy(
    cfg: StudentConfig,
    *,
    apply: bool,
    report: Path | None,
    client: ClientFactory,
    hold: Hold,
    now: Callable[[], dt.datetime],
) -> int:
    """`calendar delete-legacy [--apply --report <file>]` (research R7): report, then delete what the family reviewed."""
    store = JsonRecordStore(cfg.data_dir / CALENDAR_FOLDER)
    records = store.load()
    if records.first_apply_at is None:
        return _fail("no_applied_run", EXIT_INVALID, "no calendar sync --apply has run yet; nothing can be selected")
    if apply and report is None:
        return _fail("no_report", EXIT_INVALID, "--apply deletes only what a reviewed report lists: pass --report")
    if not _has_student_account(cfg):
        return _fail("no_student_account", EXIT_INVALID, "no linked account has role 'student'; link one first")
    try:
        calendar = client(cfg)
    except LinkError as err:
        return _fail(f"link_{err.reason}", EXIT_LINK, f"the student's link is not usable: {err.reason}")
    low, high = window(cfg.school_year, [])
    first_apply_at = records.first_apply_at

    def current() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        selected = legacy.select(calendar.list_events(low, high), first_apply_at)
        return legacy.match(selected, calendar.list_owned(cfg.student, low, high))

    if not apply:
        try:
            matched, unmatched = current()
        except (CalendarError, TransportError):
            return _fail(
                "list_failed", EXIT_PARTIAL, "the calendar could not be listed; nothing was written, run it again"
            )
        stamp = now().strftime("%Y%m%dT%H%M%S")
        relative = f"data/{CALENDAR_FOLDER}/legacy-{stamp}.json"
        document = {"created_at": now().isoformat(), "matched": matched, "unmatched": unmatched}
        write_private(cfg.root / relative, json.dumps(document, ensure_ascii=False, indent=1) + "\n")
        _say(f"legacy events: {len(matched)} matched, {len(unmatched)} unmatched; review the report, nothing deleted")
        _emit({"ok": True, "matched": len(matched), "unmatched": len(unmatched), "deleted": 0, "report": relative})
        return EXIT_OK
    found = _report(cfg, cast("Path", report))
    if found is None:
        return _fail("no_report", EXIT_INVALID, "the report is not there: pass the name a dry run printed")
    try:
        reviewed = cast("dict[str, Any]", json.loads(found.read_text()))
        listed = [str(m["id"]) for m in cast("list[dict[str, Any]]", reviewed["matched"])]
        unmatched = len(cast("list[Any]", reviewed["unmatched"]))
    except (ValueError, KeyError, TypeError):
        return _fail("bad_report", EXIT_INVALID, "the report cannot be read: run a dry run again and review it")
    try:
        with hold() as run:
            try:
                still = {str(m["id"]) for m in current()[0]}
            except (CalendarError, TransportError):
                return _fail("list_failed", EXIT_PARTIAL, "the calendar could not be listed; nothing was deleted")
            deleted = failed = 0
            for eid in listed:
                if eid not in still:
                    continue
                try:
                    calendar.delete(eid)
                    deleted += 1
                except (CalendarError, TransportError):
                    failed += 1
            counts = {"matched": len(listed), "unmatched": unmatched, "deleted": deleted}
            outcome = {"result": "partial", "reason": "write_failed"} if failed else {"result": "ok"}
            _log(
                cfg,
                {"type": "calendar_legacy", "at": now().isoformat(), "run": run, **outcome, **counts, "failed": failed},
            )
    except state.LockError as err:
        return _fail(str(err.reason), EXIT_INVALID, str(err))
    _say(
        f"legacy events: {deleted} deleted of {len(listed)} reviewed; {len(listed) - deleted - failed} no longer matched"
    )
    if failed:
        _say(f"{failed} deletions failed; run it again with the same report")
    _emit({"ok": failed == 0, **counts})
    return EXIT_PARTIAL if failed else EXIT_OK
