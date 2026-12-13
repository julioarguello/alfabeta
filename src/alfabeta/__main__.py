"""The `python -m alfabeta` command (spec 001 contracts/cli.md; spec 004 contracts/cli.md).

JSON for machines on stdout, messages for people on stderr. No output names an address, a token or
an absolute path; accounts are named by alias.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import getpass
import json
import os
import sys
import time
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from zoneinfo import ZoneInfo

from alfabeta import (
    __version__,
    agenda,
    anonymize,
    backup,
    backup_cli,
    book,
    config,
    decisions,
    downloads,
    guardrail,
    interpret,
    mail,
    plan,
    replicas,
    sandbox,
    share,
    sources,
    state,
)
from alfabeta.calendar import cli as calendar_cli
from alfabeta.classification import CANDIDATE, Classifier
from alfabeta.classroom import awake as classroom_awake
from alfabeta.classroom import cli as classroom_cli
from alfabeta.classroom import password as classroom_password
from alfabeta.classroom import refresh as classroom_refresh
from alfabeta.classroom import watchdog as classroom_watchdog
from alfabeta.classroom.agent import ClassroomAgentSpec
from alfabeta.classroom.container import DockerReadContainer
from alfabeta.exam import cli as exam_cli
from alfabeta.google import accounts, calendar, gmail
from alfabeta.google.drive import DriveError, OutsideFolderError, ScopedDrive, cache_path
from alfabeta.google.keychain import KeychainError, KeychainStore
from alfabeta.google.notify import MacNotifier, Notifier, signin_needed
from alfabeta.google.transport import TransportError, UrllibTransport
from alfabeta.model import AgendaCategory, AgendaList, DecisionType, RunMode, StopReason
from alfabeta.notes import cli as notes_cli
from alfabeta.notes import refresh, watch
from alfabeta.output import say as _say

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractContextManager

    from alfabeta.model import Subject

MADRID = ZoneInfo("Europe/Madrid")
PROBE_SUMMARY = "Prueba alfabeta · ignorar"

EXIT_OK = 0
EXIT_INVALID = 1
EXIT_LINK = 2


def _emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False))


def _fail(reason: str, code: int, message: str) -> int:
    _say(message)
    _emit({"ok": False, "reason": reason})
    return code


# The configuration tables each command group reads; the others are not validated for it.
TABLES = {
    "google": ("classroom", "google"),
    "calendar": ("classroom", "calendar", "google"),
    "note": ("google", "drive", "notes"),
    "notebook": ("student", "google", "drive", "notes", "notebook"),
    "mail": ("student", "classroom", "google", "notebook", "subjects"),
}
# `notebook agent` reads only the clone it runs and the refresh interval (spec 005 T046).
AGENT_TABLES = ("tools", "notebook")
# `notebook share` reads the topic folders on this Mac and the notebooks; no Google link (spec 001 FR-011b).
SHARE_TABLES = ("student", "storage", "notebook")


def _refresh_config(home: Path, student: str, started_by: str) -> classroom_refresh.RefreshConfig:
    """`classroom refresh`'s configuration; `[schedule]` is read only when the agent started it (FR-015)."""
    scheduled = started_by == "schedule"
    tables = ("classroom", "sync", *(("schedule",) if scheduled else ()))
    cfg = config.load(home, student, tables)
    return classroom_refresh.RefreshConfig(
        student=student,
        account=cfg.school_account,
        profile_read=cfg.profile_read,
        data_dir=cfg.data_dir,
        idle_minutes=cfg.lock_idle_minutes,
        times=cfg.schedule_times if scheduled else {},
        wait_minutes=cfg.schedule_wait_minutes if scheduled else 0,
    )


def _cmd_config_check(home: Path, student: str) -> int:
    problems, warnings = config.check(home, student)
    for warning in warnings:
        _say(f"warning: {warning.key}: {warning.reason}")
    for problem in problems:
        _say(f"{problem.key}: {problem.reason}")
    _emit(
        {
            "ok": not problems,
            "problems": [p.as_json() for p in problems],
            "warnings": [w.as_json() for w in warnings],
        }
    )
    return EXIT_INVALID if problems else EXIT_OK


# Reasons a skill may give `log write-stop`, exactly spec 001's contracts/cli.md list: `idle` is the
# watcher's own, and spec 006's container read writes its own log line (FR-020), not through this.
LOG_STOP_REASONS = (
    StopReason.SESSION_EXPIRED,
    StopReason.CHALLENGE,
    StopReason.UNEXPECTED_UI,
    StopReason.TIMEOUT,
    StopReason.DRIVE_NOT_MOUNTED,
    StopReason.LOCK_BUSY,
    StopReason.LOCK_NOT_HELD,
    StopReason.INVALID_CONFIG,
)


def _lock(home: Path, student: str) -> state.Lock:
    return state.Lock(home, config.student_root(home, student) / "data")


def _cmd_lock(args: argparse.Namespace, home: Path) -> int:
    lock = _lock(home, args.student)
    run = os.environ.get(state.RUN_ENV)
    try:
        if args.verb == "take":
            mode = RunMode(args.mode)
            try:
                idle = config.load(home, args.student, ("sync",)).lock_idle_minutes
            except config.ConfigError as err:
                line = state.stopped_line(None, StopReason.INVALID_CONFIG) | {"mode": str(mode)}
                state.StateStore(lock.data_dir).log(line)
                return _fail(str(StopReason.INVALID_CONFIG), EXIT_INVALID, str(err))
            _emit({"ok": True, "run": lock.take(mode, idle)})
        elif args.verb == "renew":
            if args.wait:
                # A scheduled run waiting for the family's sign-in (FR-021a): one call, under the
                # tool's two-minute limit, then the renewal.
                time.sleep(args.wait)
            lock.renew(run)
            _emit({"ok": True})
        else:
            lock.release(run)
            _emit({"ok": True})
    except state.LockError as err:
        return _fail(str(err.reason), EXIT_INVALID, str(err))
    return EXIT_OK


def _cmd_log_stop(args: argparse.Namespace, home: Path) -> int:
    if args.reason not in LOG_STOP_REASONS:
        return _fail("invalid_reason", EXIT_INVALID, f"--reason must be one of: {', '.join(LOG_STOP_REASONS)}")
    lock = _lock(home, args.student)
    run = os.environ.get(state.RUN_ENV)
    lease = lock.lease()
    state.StateStore(lock.data_dir).log(state.stopped_line(run, StopReason(args.reason), lease))
    if run and lease is not None and lease.get("run") == run:
        # The watcher may already have let go; the line is written either way.
        with contextlib.suppress(state.LockError):
            lock.release(run)
    _emit({"ok": True})
    return EXIT_OK


def cmd_notice_signin(home: Path, student: str, notifier: Notifier) -> int:
    """Ask the family on the Mac to sign in to Classroom, and say how long the run waits (FR-021a)."""
    minutes = config.load(home, student, ("schedule",)).schedule_wait_minutes
    notifier.notify(signin_needed(student, minutes))
    _emit({"ok": True, "wait_minutes": minutes})
    return EXIT_OK


def _cmd_log_notebook(args: argparse.Namespace, home: Path) -> int:
    lock = _lock(home, args.student)
    run = os.environ.get(state.RUN_ENV)
    try:
        line = book.notebook_line(
            run, dt.datetime.now(MADRID).isoformat(), args.topic, args.result, args.reason, args.shares
        )
        lock.renew(run)
    except book.BookError as err:
        return _fail(err.reason, EXIT_INVALID, str(err))
    except state.LockError as err:
        return _fail(str(err.reason), EXIT_INVALID, str(err))
    config.load_all(home, args.student)
    state.StateStore(lock.data_dir).log(line)
    _emit({"ok": True})
    return EXIT_OK


def _cmd_book_place(args: argparse.Namespace, home: Path) -> int:
    lock = _lock(home, args.student)
    run = os.environ.get(state.RUN_ENV)
    try:
        lock.renew(run)
    except state.LockError as err:
        return _fail(str(err.reason), EXIT_INVALID, str(err))
    cfg = config.load_all(home, args.student)
    if not cfg.base.is_dir():
        return _fail(
            str(StopReason.DRIVE_NOT_MOUNTED), EXIT_INVALID, "the base folder is not there; nothing was written"
        )
    store = state.StateStore(lock.data_dir)
    current = store.load()
    try:
        subject = book.book_subject(cfg.subjects, args.subject)
        topic, number = book.book_topic(args.topic)
        origin = Path(args.origin).expanduser()
        if not origin.is_dir():
            raise book.BookError("no_origin", "the origin folder is not there")
    except book.BookError as err:
        return _fail(err.reason, EXIT_INVALID, str(err))
    placer = book.BookPlacer(cfg.base, cfg.school_year, subject, json.loads(json.dumps(current)), decisions.today())
    line: dict[str, Any] = {
        "type": "book",
        "at": dt.datetime.now(MADRID).isoformat(),
        "run": run,
        "source": subject.book,
        "subject": subject.folder,
        "topic": topic,
    }
    try:
        folders = placer.place(sources.BookSource(subject.book, origin=origin), topic, number)
    except book.BookError as err:
        return _fail(err.reason, EXIT_INVALID, str(err))
    except OSError:
        # What was copied before the failure is recorded, so the next run finds it (constitution VII).
        if placer.state != current:
            store.save(placer.state)
        store.log(line | {"result": "failed", "reason": "write_failed", "placed": len(placer.placed)})
        return _fail("write_failed", EXIT_INVALID, "a file could not be written in the base folder; run it again")
    if placer.state != current:
        store.save(placer.state)
    result = "placed" if placer.placed else "unchanged"
    store.log(line | {"result": result})
    _say(f"book in {', '.join(folders)}: {len(placer.placed)} placed, {len(placer.unchanged)} unchanged")
    if placer.previous:
        _say(f"previous versions kept: {len(placer.previous)}")
    _emit(
        {
            "ok": True,
            "result": result,
            "folder": folders[0],
            "folders": folders,
            "topic_folder": folders[0].removesuffix(f"/{subject.book}"),
            "placed": placer.placed,
            "unchanged": placer.unchanged,
            "previous": placer.previous,
        }
    )
    return EXIT_OK


def _cmd_decisions(args: argparse.Namespace, home: Path) -> int:
    lock = _lock(home, args.student)
    on = decisions.today()
    try:
        lock.renew(os.environ.get(state.RUN_ENV))
        store = decisions.DecisionStore.open(lock.data_dir)
        if args.verb == "propose":
            try:
                raw = json.loads(Path(args.file).read_text())
            except (OSError, ValueError):
                return _fail("invalid_proposal", EXIT_INVALID, "the proposals file is not readable JSON")
            items: list[object] = cast("list[object]", raw) if isinstance(raw, list) else [raw]
            proposals = [decisions.Proposal.parse(p, on) for p in items]
            recorded, ignored = store.propose(proposals, on)
            store.save()
            _emit(
                {
                    "ok": True,
                    "recorded": [{"type": str(d.type), "origin": d.origin} for d in recorded],
                    "ignored": [{"type": str(d.type), "origin": d.origin} for d in ignored],
                }
            )
            return EXIT_OK
        kind = DecisionType(args.type) if getattr(args, "type", None) else DecisionType.DETECTED_EXAM
        if args.verb == "confirm":
            decision = store.confirm(kind, args.origin, on, reject=args.reject)
        elif args.verb == "update-exam":
            target = (
                {"date": args.date}
                if args.date
                else {"category": args.category}
                if args.category
                else {"discarded": "true"}
            )
            decision = store.correct(args.origin, target, on)
        else:
            key = "subject" if kind == DecisionType.CLASS_LINK else "topic"
            decision = store.change(kind, args.origin, {key: args.target}, on)
        store.save()
        _emit({"ok": True, "type": str(decision.type), "origin": decision.origin, "state": str(decision.state)})
    except state.LockError as err:
        return _fail(str(err.reason), EXIT_INVALID, str(err))
    except decisions.DecisionError as err:
        return _fail("invalid_decision", EXIT_INVALID, str(err))
    return EXIT_OK


def _no_state(lock: state.Lock, run: str | None, lease: dict[str, Any]) -> int:
    """The `no_state` stop of `classroom plan` and `apply` (FR-035a): nothing written, the lock released."""
    state.StateStore(lock.data_dir).log(state.stopped_line(run, StopReason.NO_STATE, lease))
    with contextlib.suppress(state.LockError):
        lock.release(run)
    return _fail(
        str(StopReason.NO_STATE),
        EXIT_INVALID,
        "the state file is missing and the base folder holds copies: restore it with `backup restore` "
        "(with no backup, `backup start-empty` goes on with duplicates); nothing was written",
    )


def _cmd_plan(args: argparse.Namespace, home: Path) -> int:
    lock = _lock(home, args.student)
    run = os.environ.get(state.RUN_ENV)
    try:
        lease = lock.renew(run)
    except state.LockError as err:
        return _fail(str(err.reason), EXIT_INVALID, str(err))
    cfg = config.load_all(home, args.student)
    if backup.state_lost(lock.data_dir, cfg.base):
        return _no_state(lock, run, lease)
    store = decisions.DecisionStore.open(lock.data_dir)
    planner = plan.Planner(
        school_year=cfg.school_year,
        subjects=cfg.subjects,
        base=cfg.base,
        decisions=store,
        state=state.StateStore(lock.data_dir).load(),
        full_review_days=cfg.full_review_days,
        today=decisions.today(),
        classifier=Classifier(cfg.languages),
        last_review=plan.last_full_review(lock.data_dir / "log.jsonl"),
        data_dir=lock.data_dir,
    )
    if args.subject:
        wanted = set(args.subject)
        scope = [c for c, s in planner.linked_classes().items() if s.folder in wanted]
    else:
        scope = list(lease.get("classes", []))
    try:
        result = planner.plan(plan.latest_captures(lock.data_dir / "captures"), scope, str(run))
    except plan.PlanError as err:
        state.StateStore(lock.data_dir).log(state.stopped_line(run, StopReason(err.reason), lease))
        with contextlib.suppress(state.LockError):
            lock.release(run)
        return _fail(err.reason, EXIT_INVALID, str(err))
    plan.write(result, lock.data_dir)
    _emit(result)
    return EXIT_OK


def _summary(
    applier: replicas.Applier, pending: list[dict[str, Any]], stopped: dict[str, str], agenda_written: list[str]
) -> list[str]:
    """The sync's summary, in English (T043, FR-008; constitution 2.12.0): Claude reports it to the family in Spanish.

    An agenda rewritten because an entry changed list is a change too (FR-025), never `no changes`.
    """
    if not (
        applier.added
        or applier.changed
        or applier.not_fetched
        or applier.withdrawn
        or pending
        or stopped
        or applier.unknown_statuses
        or agenda_written
    ):
        return ["no changes"]
    lines = [f"{applier.added} new, {applier.changed} changed, {len(applier.not_fetched)} not fetched"]
    lines += [f"withdrawn from Classroom: {title}" for title in applier.withdrawn]
    unlinked = [p for p in pending if p["type"] == "class_link" and p.get("visibility") == "visible"]
    hidden = [p for p in pending if p["type"] == "class_link" and p.get("visibility") != "visible"]
    matches = [p for p in pending if p["type"] == "topic_match"]
    exams = [p for p in pending if p["type"] == CANDIDATE]
    if unlinked:
        lines.append("classes not linked: " + ", ".join(str(p["title"]) for p in unlinked))
    if hidden:
        lines.append(f"classes hidden or archived: {len(hidden)}")
    if matches:
        lines.append(f"topics to confirm: {len(matches)}")
    if exams:
        lines.append(f"possible exams to review: {len(exams)}")
    if agenda_written:
        lines.append("agenda updated")
    if applier.unknown_statuses:
        lines.append(f"unknown statuses: {applier.unknown_statuses}")
    if applier.unreadable:
        lines.append(f"unreadable captures: {len(applier.unreadable)}")
    seen = applier.comment_counts
    if seen.new or seen.changed or seen.withdrawn:
        lines.append(f"comments: {seen.new} new, {seen.changed} changed, {seen.withdrawn} withdrawn")
    if seen.unfiled:
        lines.append(f"comments kept with no item to file them beside: {seen.unfiled}")
    lines += [f"class not applied: {reason}" for reason in stopped.values()]
    return lines


def _cmd_apply(args: argparse.Namespace, home: Path, keychain: KeychainStore) -> int:
    lock = _lock(home, args.student)
    run = os.environ.get(state.RUN_ENV)
    try:
        lease = lock.renew(run)
    except state.LockError as err:
        return _fail(str(err.reason), EXIT_INVALID, str(err))
    cfg = config.load_all(home, args.student)
    store_log = state.StateStore(lock.data_dir)
    if not cfg.base.is_dir():
        store_log.log(state.stopped_line(run, StopReason.DRIVE_NOT_MOUNTED, lease))
        with contextlib.suppress(state.LockError):
            lock.release(run)
        return _fail(
            str(StopReason.DRIVE_NOT_MOUNTED), EXIT_INVALID, "the base folder is not there; nothing was written"
        )
    if backup.state_lost(lock.data_dir, cfg.base):
        return _no_state(lock, run, lease)
    store = decisions.DecisionStore.open(lock.data_dir)
    links = plan.linked_classes(store, cfg.subjects)
    plan_path = lock.data_dir / "plan.json"
    planned: dict[str, Any] = json.loads(plan_path.read_text()) if plan_path.is_file() else {}
    if planned.get("applied_at"):  # applying again is not a new plan: no downloads, no full review
        planned = {"pending_decisions": planned.get("pending_decisions", [])}
    current = store_log.load()
    applier = replicas.Applier(
        base=cfg.base,
        data_dir=lock.data_dir,
        school_year=cfg.school_year,
        subjects=list(cfg.subjects),
        decisions=store,
        state=json.loads(json.dumps(current)),
        today=decisions.today(),
        downloads=[*planned.get("downloads", []), *planned.get("already_collected", [])],
    )
    if args.subject:
        scope = [c for c, s in links.items() if s.folder in set(args.subject)]
    else:
        scope = list(lease.get("classes", []))
    stopped = plan.run_stops(lock.data_dir / "captures", str(run))
    captures = plan.latest_captures(lock.data_dir / "captures")
    applied = applier.apply(captures, [c for c in scope if c not in stopped], links)
    if applier.state != current:
        store_log.save(applier.state)
    if "created_at" in planned and set(planned.get("classes", [])) <= set(applied) | set(stopped):
        # Every class it planned is placed: the next run's first collect must not wait for any of it.
        plan.write(planned | {"applied_at": dt.datetime.now(MADRID).isoformat()}, lock.data_dir)
    plan.prune_captures(lock.data_dir / "captures", cfg.kept_captures)
    # Whatever the scope, the school year's agenda from the state just saved (contracts/cli.md, apply),
    # with one line per report the cloud left in Drive (spec 005 T036).
    reports = _list_reports(cfg, lock.data_dir, keychain)
    interpreted = interpret.Outcome()
    if lease.get("mode") != "unattended":  # a cloud run holds no comment (spec 011, Out of this spec)
        interpreted = _interpret(cfg, applier.state, links, store, store_log, keychain, lambda: lock.renew(run))
    agenda_written = _agenda_builder(cfg, lock.data_dir, applier.state, reports).write(cfg.base)
    # The student's other accounts keep editing the school-year folder, even after a partial run (FR-011a).
    # An unattended run writes neither the master nor the shares (FR-036).
    shared = _share(cfg, keychain) if lease.get("mode") != "unattended" else share.not_reached(0)
    if args.stopped and not stopped:
        stopped = {"": args.stopped}  # the class it never finished left no capture to name it
    partial = bool(stopped)
    line = {
        "run": run,
        "started_at": lease.get("started_at"),
        "ended_at": dt.datetime.now(MADRID).isoformat(),
        "mode": lease.get("mode"),
        "result": "partial" if partial else "ok",
        "reason": next(iter(stopped.values())) if partial else None,
        "account_index": captures["classes"]["account_index"] if "classes" in captures else None,
        "classes": applied,
        "added": applier.added,
        "changed": applier.changed,
        "withdrawn": len(applier.withdrawn),
        "not_fetched": applier.not_fetched,
        "unknown_statuses": applier.unknown_statuses,
        "pending_decisions": len(planned.get("pending_decisions", [])),
        # A review whose downloads did not all get asked for has not been performed (FR-026, #290).
        "full_review": bool(planned.get("full_review")) and not args.review_incomplete,
        "shares": share.counts(shared),
        # Spec 011 plan D6: comments by count only, never a text, a name or initials.
        "comments": applier.comment_counts.as_dict(),
        "interpretation": interpreted.as_dict(),
    }
    store_log.log(line)
    for text in _summary(applier, list(planned.get("pending_decisions", [])), stopped, agenda_written):
        _say(text)
    if interpreted.interpreted:
        _say(
            f"comments interpreted: {interpreted.interpreted} "
            f"({interpreted.exams} exams, {interpreted.notices} notices)"
        )
    if interpreted.waiting:
        why = f" ({interpreted.ended})" if interpreted.ended else ""
        _say(f"comments waiting to be interpreted: {interpreted.waiting}{why}")
    if cfg.share_with:
        _say(share.summary(shared))
    _emit(
        {k: line[k] for k in ("result", "reason", "added", "changed", "withdrawn", "unknown_statuses", "shares")}
        | {"not_fetched": len(applier.not_fetched)}
    )
    return EXIT_OK


def _interpret(
    cfg: config.StudentConfig,
    current: dict[str, Any],
    links: dict[str, Subject],
    store: decisions.DecisionStore,
    store_log: state.StateStore,
    keychain: KeychainStore,
    renew: Callable[[], object],
) -> interpret.Outcome:
    """What the new comments say, kept in `current` and, for a teacher's exam, in the decisions (spec 011 plan D7).

    Whatever fails leaves the comments pending and the sync goes on (constitution VII); the log says
    only that it did.
    """
    outcome = interpret.Outcome()
    work = json.loads(json.dumps(current))  # `current` changes only with what reached the disk
    today = decisions.today()
    # Any failure at all, the key's and the network's included: a comment can wait, the material cannot.
    try:
        reading = interpret.Pass(work, links, cfg.school_year)
        try:
            if reading.pending():
                transport = UrllibTransport(timeout=interpret.TIMEOUT_SECONDS)
                claude = interpret.ClaudeInterpreter.from_store(transport, keychain, cfg.student, cfg.notes_model)
                reading.run(claude, today, time.monotonic, renew, outcome)
        finally:  # what was read before a failure is kept
            outcome.waiting = len(reading.pending())
            if store.propose(reading.proposals(today), today)[0]:
                store.save()
            if work != current:
                store_log.save(work)
                current.update(work)
    except Exception as err:
        outcome.ended = type(err).__name__
    return outcome


def _agenda_builder(
    cfg: config.StudentConfig, data_dir: Path, current: dict[str, Any], reports: list[str]
) -> agenda.AgendaBuilder:
    """The agenda of `current`: the decisions in force, the newest captures, notices and report lines."""
    store = decisions.DecisionStore.open(data_dir)
    return agenda.AgendaBuilder(
        school_year=cfg.school_year,
        links=plan.linked_classes(store, cfg.subjects),
        classifier=Classifier(cfg.languages),
        decisions=store.decisions(),
        state=current,
        captured=agenda.capture_instants(plan.latest_captures(data_dir / "captures")),
        # spec 005 FR-019 and FR-018a, and spec 006 FR-015b (#307), while each lasts
        notices=refresh.agenda_notices(data_dir) + classroom_watchdog.agenda_notices(data_dir, dt.datetime.now()),
        reports=reports,
    )


def _list_reports(cfg: config.StudentConfig, data_dir: Path, store: KeychainStore) -> list[str]:
    """List `reports/` in the student's Drive and record the new reports; the agenda's lines (spec 005 T036).

    A link that is not usable, a Drive that does not answer or a Mac without the keychain skips the
    listing and the sync goes on with what was recorded (constitution VII); the line says only why.
    """
    try:
        transport = UrllibTransport()
        token = accounts.access_token(cfg, _student_account(cfg), store, transport)
        drive = ScopedDrive.open_root(transport, token, cfg.drive_root, cache_path(cfg))
        new = watch.list_reports(drive, data_dir)
    except (
        config.ConfigError,
        accounts.LinkError,
        DriveError,
        OutsideFolderError,
        TransportError,
        KeychainError,
        OSError,
        ValueError,  # a cache or an answer that is not the JSON expected
    ) as err:
        _say(f"reports not listed this run ({type(err).__name__})")
    else:
        if new:
            _say(f"{len(new)} new report(s) of the notes in Drive")
    return watch.report_lines(data_dir)


def _share(cfg: config.StudentConfig, store: KeychainStore) -> dict[str, Any]:
    """Share the school-year folder with each account of `drive.share_with` (FR-011a, #220).

    A link that is not usable, a Drive that does not answer or a Mac without the keychain fails every
    account with `not_reached` and the run goes on (constitution VII); nothing names an account.
    """
    if not cfg.share_with:
        return {"shared": 0, "failed": []}
    try:
        transport = UrllibTransport()
        token = accounts.access_token(cfg, _student_account(cfg), store, transport)
        drive = ScopedDrive.open_root(transport, token, cfg.drive_root, cache_path(cfg))
        return share.share(drive, cfg.school_year, cfg.share_with)
    except (
        config.ConfigError,
        accounts.LinkError,
        DriveError,
        OutsideFolderError,
        TransportError,
        KeychainError,
        OSError,
        ValueError,  # a cache or an answer that is not the JSON expected
    ) as err:
        _say(f"the school-year folder was not shared this run ({type(err).__name__})")
        return share.not_reached(len(cfg.share_with))


def _cmd_drive_share(args: argparse.Namespace, home: Path, keychain: KeychainStore) -> int:
    """`drive share`: the school-year folder, editable by each account of `drive.share_with` (FR-011a)."""
    lock = _lock(home, args.student)
    run = os.environ.get(state.RUN_ENV)
    try:
        lock.renew(run)
    except state.LockError as err:
        return _fail(str(err.reason), EXIT_INVALID, str(err))
    cfg = config.load_all(home, args.student)
    result = _share(cfg, keychain)
    line = {"type": "shares", "at": dt.datetime.now(MADRID).isoformat(), "run": run}
    state.StateStore(lock.data_dir).log(
        line | {"result": "failed" if result["failed"] else "ok", "shares": share.counts(result)}
    )
    _say(share.summary(result))
    _emit(result)
    return EXIT_INVALID if result["failed"] else EXIT_OK


def _cmd_agenda(args: argparse.Namespace, home: Path) -> int:
    lock = _lock(home, args.student)
    try:
        lock.renew(os.environ.get(state.RUN_ENV))
    except state.LockError as err:
        return _fail(str(err.reason), EXIT_INVALID, str(err))
    cfg = config.load_all(home, args.student)
    if not cfg.base.is_dir():
        return _fail(
            str(StopReason.DRIVE_NOT_MOUNTED), EXIT_INVALID, "the base folder is not there; nothing was written"
        )
    builder = _agenda_builder(
        cfg, lock.data_dir, state.StateStore(lock.data_dir).load(), watch.report_lines(lock.data_dir)
    )
    written = builder.write(cfg.base)
    counts = builder.counts()
    _say(
        f"agenda: {counts[AgendaList.PENDING]} in «Pendiente», {counts[AgendaList.DONE]} in «Hecho», "
        f"{counts[AgendaList.POSTED]} in «Publicado»"
    )
    _say("written: " + ", ".join(written) if written else "no changes")
    _emit({"written": written})
    return EXIT_OK


def _cmd_collect(args: argparse.Namespace, home: Path) -> int:
    lock = _lock(home, args.student)
    run = os.environ.get(state.RUN_ENV)
    try:
        lock.renew(run)
        # The container read names its own hand-over folder; only the extension flow reads the browser's.
        folder = args.folder or config.load(home, args.student, ("downloads",)).downloads_folder
        inbox = downloads.DownloadsInbox(Path(folder).expanduser(), lock.data_dir)
        result = downloads.collect(inbox, str(run), args.wait)
        lock.record_classes(run, result["classes"])
    except state.LockError as err:
        return _fail(str(err.reason), EXIT_INVALID, str(err))
    _emit({"collected": result["collected"], "pending": result["pending"], "classes": result["classes"]})
    return EXIT_INVALID if result["pending"] else EXIT_OK


def _cmd_sandbox(args: argparse.Namespace) -> int:
    try:
        home = sandbox.require_explicit_home(args.home)
        if args.verb == "prepare":
            home.mkdir(parents=True, exist_ok=True)
            sandbox.prepare(home, args.student)
            _emit({"ok": True, "student": args.student})
        elif args.captures:
            _emit({"ok": True, "written": sandbox.download_captures(home, args.student, os.environ.get(state.RUN_ENV))})
        else:
            _emit({"ok": True, "written": sandbox.download_batch(home, args.student, args.batch)})
    except (sandbox.SandboxError, config.ConfigError) as err:
        return _fail("invalid_sandbox", EXIT_INVALID, str(err))
    return EXIT_OK


def _student_account(cfg: config.StudentConfig) -> str:
    for alias, account in sorted(cfg.accounts.items()):
        if account.role == "student":
            return alias
    raise config.ConfigError("no linked account with role 'student'")


def _cmd_client_set(args: argparse.Namespace, store: KeychainStore) -> int:
    try:
        accounts.set_client(store, args.student, Path(args.from_file).expanduser())
    except accounts.LinkError as err:
        return _fail(err.reason, EXIT_INVALID, "the file is not a Desktop client downloaded from Google")
    _say("client stored in the keychain; delete the downloaded file now.")
    _emit({"ok": True})
    return EXIT_OK


def _cmd_link(args: argparse.Namespace, cfg: config.StudentConfig, store: KeychainStore) -> int:
    _say(f"opening Google's sign-in for account '{args.account}'…")
    try:
        scopes = accounts.link_account(cfg, args.account, store, UrllibTransport(), webbrowser.open, dt.date.today())
    except accounts.LinkError as err:
        return _fail(err.reason, EXIT_INVALID, f"linking '{args.account}' failed: {err.reason}; nothing was stored")
    _emit({"ok": True, "alias": args.account, "scopes": list(scopes)})
    return EXIT_OK


def _cmd_check(cfg: config.StudentConfig, store: KeychainStore) -> int:
    statuses = accounts.check_accounts(cfg, store, UrllibTransport(), dt.date.today(), MacNotifier())
    for status in statuses:
        hint = " (the app may still be in Testing: publish it)" if status.testing_suspected else ""
        _say(f"{status.alias}: {status.status}{hint}")
    all_ok = all(s.status == "ok" for s in statuses)
    _emit({"ok": all_ok, "accounts": [{"alias": s.alias, "status": s.status} for s in statuses]})
    return EXIT_OK if all_ok else EXIT_LINK


def _cmd_unlink(args: argparse.Namespace, cfg: config.StudentConfig, store: KeychainStore) -> int:
    accounts.unlink_account(cfg, args.account, store, UrllibTransport())
    _emit({"ok": True})
    return EXIT_OK


def _mail_plan(cfg: config.StudentConfig) -> mail.MailPlan:
    return mail.plan(cfg.grade_level, tuple(s.folder for s in cfg.subjects), cfg.notebook_title_pattern)


def _mail_account(cfg: config.StudentConfig) -> config.AccountConfig:
    found = [a for a in cfg.accounts.values() if a.role == "mail"]
    if len(found) != 1:
        raise config.ConfigError(f"{len(found)} linked accounts with role 'mail'; spec 010 needs exactly one")
    return found[0]


def _cmd_mail(args: argparse.Namespace, cfg: config.StudentConfig, store: KeychainStore) -> int:
    """`mail plan|apply|build` (spec 010 contracts/cli.md)."""
    try:
        mail_plan = _mail_plan(cfg)
        if args.verb == "plan":
            for label in mail_plan.labels:
                _say(f"label {label}")
            for spec in mail_plan.filters:
                _say(f"filter {spec.subject} -> {spec.label}")
            filters = [{"subject": f.subject, "label": f.label, "query": f.query} for f in mail_plan.filters]
            _emit({"ok": True, "labels": list(mail_plan.labels), "filters": filters})
            return EXIT_OK
        if args.verb == "build":
            out = Path(args.out).expanduser()
            mail.write_import_file(mail_plan, out)
            _say(f"{len(mail_plan.filters)} filters written; labels, if the import leaves them out:")
            for label in mail_plan.labels:
                _say(f"  {label}")
            _emit({"ok": True, "filters": len(mail_plan.filters), "out": args.out})
            return EXIT_OK
    except mail.MailError as err:
        return _fail(err.reason, EXIT_INVALID, str(err))
    return _cmd_mail_apply(cfg, store, mail_plan)


def _cmd_mail_apply(cfg: config.StudentConfig, store: KeychainStore, mail_plan: mail.MailPlan) -> int:
    account = _mail_account(cfg)
    relink = f"link it again: google account link --student {cfg.student} --account {account.alias}"
    if not set(gmail.SCOPES) <= set(account.scopes):
        return _fail("missing_scope", EXIT_LINK, f"the mail link '{account.alias}' lacks a Gmail scope; {relink}")
    transport = UrllibTransport()
    try:
        token = accounts.access_token(cfg, account.alias, store, transport)
        client = gmail.GmailClient(transport, token, mail_plan)
        report = gmail.apply(client, mail_plan)
    except accounts.LinkError as err:
        if err.reason == "network":
            return _fail("network", EXIT_LINK, "Google could not be reached; run it again")
        if err.reason == "no_client":
            return _fail(
                "no_client",
                EXIT_LINK,
                f"alfabeta's Google client is not stored: google set-client --student {cfg.student}",
            )
        return _fail(err.reason, EXIT_LINK, f"the mail link '{account.alias}' is not usable ({err.reason}); {relink}")
    except gmail.GmailError as err:
        if err.status == 401:
            return _fail(
                "revoked",
                EXIT_LINK,
                f"Gmail no longer accepts the mail link '{account.alias}'; {relink}, then run it again",
            )
        if err.status == 403:
            return _fail(
                "missing_scope",
                EXIT_LINK,
                f"Gmail refused the mail link '{account.alias}' (a missing permission); {relink}, then run it again",
            )
        return _fail(
            "network", EXIT_LINK, f"Gmail answered {err.status}; labels or filters may be half done, run it again"
        )
    except TransportError:
        return _fail("network", EXIT_LINK, "Gmail could not be reached; run it again")
    for row in report.labels:
        _say(f"label {row['name']}: {row['status']}")
    for row in report.filters:
        _say(f"filter {row['subject']}: {row['status']}")
    for row in report.existing_mail:
        _say(f"{row['subject']}: {row['matched']} notices labelled, {row['in_inbox']} were in the inbox")
    _emit({"ok": True, **report.as_json()})
    return EXIT_OK


def _calendar_client(cfg: config.StudentConfig, store: KeychainStore) -> calendar.CalendarClient:
    transport = UrllibTransport()
    token = accounts.access_token(cfg, _student_account(cfg), store, transport)
    return calendar.CalendarClient(transport, token, cfg.calendar_id)


def _cmd_probe(args: argparse.Namespace, cfg: config.StudentConfig, store: KeychainStore) -> int:
    try:
        client = _calendar_client(cfg, store)
    except accounts.LinkError as err:
        return _fail(err.reason, EXIT_LINK, f"the student's link is not usable: {err.reason}")
    now = dt.datetime.now(MADRID).replace(second=0, microsecond=0)
    start = now + dt.timedelta(minutes=args.minutes)
    spec = calendar.EventSpec(
        summary=PROBE_SUMMARY,
        start=start.strftime("%Y-%m-%dT%H:%M:%S"),
        end=(start + dt.timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%S"),
        reminder_minutes=(0,),
        description="Prueba de notificaciones de alfabeta. Se borra después.",
    )
    eid = calendar.event_id(f"probe-{now.isoformat()}")
    client.insert(eid, spec)
    readback = client.get(eid) or {}
    _emit({"ok": True, "event": eid, "start": spec.start, "reminders": readback.get("reminders")})
    return EXIT_OK


def _cmd_probe_clean(args: argparse.Namespace, cfg: config.StudentConfig, store: KeychainStore) -> int:
    try:
        client = _calendar_client(cfg, store)
    except accounts.LinkError as err:
        return _fail(err.reason, EXIT_LINK, f"the student's link is not usable: {err.reason}")
    client.delete(args.event)
    _emit({"ok": True})
    return EXIT_OK


def _cmd_calendar(args: argparse.Namespace, home: Path, store: KeychainStore) -> int:
    """`calendar sync` and `calendar delete-legacy` (spec 003), with their own tables and the run's lock."""
    cfg = config.load(home, args.student, calendar_cli.TABLES)

    def hold() -> AbstractContextManager[str | None]:
        lock = _lock(home, args.student)
        return calendar_cli.run_lock(lock, os.environ.get(state.RUN_ENV), idle_minutes=cfg.lock_idle_minutes)

    def client(chosen: config.StudentConfig) -> calendar.CalendarClient:
        return _calendar_client(chosen, store)

    def now() -> dt.datetime:
        return dt.datetime.now(MADRID)

    if args.verb == "sync":
        return calendar_cli.cmd_sync(cfg, apply=args.apply, client=client, hold=hold, now=now)
    return calendar_cli.cmd_delete_legacy(cfg, apply=args.apply, report=args.report, client=client, hold=hold, now=now)


def build_parser() -> argparse.ArgumentParser:
    """The command's arguments."""
    parser = argparse.ArgumentParser(prog="alfabeta")
    parser.add_argument("--version", action="version", version=f"alfabeta {__version__}")
    parser.add_argument("--home", help="folder of student configurations (default ~/.alfabeta)")
    groups = parser.add_subparsers(dest="group", required=True)

    google = groups.add_parser("google", help="alfabeta's own Google connection").add_subparsers(
        dest="verb", required=True
    )
    setter = google.add_parser("set-client", help="store the Desktop client JSON in the keychain")
    setter.add_argument("--from", dest="from_file", required=True)
    account = google.add_parser("account", help="a linked Google account").add_subparsers(dest="action", required=True)
    link = account.add_parser("link", help="link an account through Google's sign-in")
    link.add_argument("--account", required=True)
    account_check = account.add_parser("check", help="refresh and report every linked account")
    unlink = account.add_parser("unlink", help="revoke an account's link")
    unlink.add_argument("--account", required=True)

    classroom = groups.add_parser("classroom", help="the Classroom sync (spec 001)").add_subparsers(
        dest="verb", required=True
    )
    plan_cmd = classroom.add_parser("plan", help="what this run downloads, places and asks")
    plan_cmd.add_argument("--subject", action="append", default=[])
    apply_cmd = classroom.add_parser("apply", help="place what this run collected in the student's base folder")
    apply_cmd.add_argument("--subject", action="append", default=[])
    apply_cmd.add_argument(
        "--stopped", choices=["timeout"], help="a scheduled run's wait ended midway with no stop capture (FR-021a)"
    )
    apply_cmd.add_argument(
        "--review-incomplete",
        action="store_true",
        help="the attachments pass did not get through the review's downloads: this run is no full review (FR-026)",
    )
    refresh_cmd = classroom.add_parser(
        "refresh", help="spec 006's container read: sign in if needed and allowed, capture, plan and apply"
    )
    password = classroom.add_parser(
        "password", help="the school account's password in the keychain, for the scripted sign-in (spec 006)"
    ).add_subparsers(dest="action", required=True)
    password_set = password.add_parser(
        "set", help="ask for the password at a prompt that does not echo it, and store it"
    )
    password_delete = password.add_parser("delete", help="remove the stored password and its wrong_password mark")
    classroom_agent = classroom.add_parser(
        "agent", help="the launchd agent that runs `classroom refresh` at the [schedule] times (spec 006)"
    ).add_subparsers(dest="action", required=True)
    classroom_agent_install = classroom_agent.add_parser(
        "install", help="write the agent in ~/Library/LaunchAgents and load it"
    )
    classroom_agent_remove = classroom_agent.add_parser("uninstall", help="unload the agent and delete it")
    agenda = groups.add_parser("agenda", help="the student's agenda").add_subparsers(dest="verb", required=True)
    agenda_cmd = agenda.add_parser("build", help="regenerate agenda.json and agenda.md, only if they change")
    drive = groups.add_parser("drive", help="the student's Drive folders").add_subparsers(dest="verb", required=True)
    drive_share = drive.add_parser(
        "share", help="let each account of drive.share_with edit the school-year folder; removes nothing"
    )
    dl = groups.add_parser("download", help="the browser's downloads folder").add_subparsers(dest="verb", required=True)
    collect = dl.add_parser("collect", help="move this run's captures and the planned attachments to data/")
    collect.add_argument("--wait", type=int, default=0)
    collect.add_argument(
        "--folder", type=Path, help="take the captures and attachments from this folder instead of [downloads] folder"
    )

    dec = groups.add_parser("decision", help="Claude's proposals and the family's decisions").add_subparsers(
        dest="verb", required=True
    )
    propose = dec.add_parser("propose", help="record Claude's proposals from a JSON file")
    propose.add_argument("--file", required=True)
    confirm = dec.add_parser("confirm", help="confirm or reject a proposal")
    confirm.add_argument("--type", required=True, choices=[str(t) for t in decisions.PROPOSABLE])
    confirm.add_argument("--origin", required=True)
    confirm.add_argument("--reject", action="store_true")
    correct = dec.add_parser("update-exam", help="correct a detected exam")
    correct.add_argument("--origin", required=True)
    fix = correct.add_mutually_exclusive_group(required=True)
    fix.add_argument("--date", type=lambda v: dt.date.fromisoformat(v).isoformat())
    fix.add_argument("--category", choices=[str(c) for c in AgendaCategory])
    fix.add_argument("--discard", action="store_true")
    change = dec.add_parser("update-target", help="change the target of a confirmed or rejected match")
    change.add_argument("--type", required=True, choices=[str(t) for t in decisions.PROPOSABLE])
    change.add_argument("--origin", required=True)
    change.add_argument("--target", required=True)

    box = groups.add_parser("sandbox", help="an invented student to try a run").add_subparsers(
        dest="verb", required=True
    )
    box_prepare = box.add_parser("prepare", help="create the invented student in an explicit --home")
    box_prepare.add_argument("--student", default=sandbox.DEFAULT_STUDENT)
    box_stage = box.add_parser("stage", help="copy the sandbox captures to the downloads folder")
    box_stage.add_argument("--student", required=True)
    what = box_stage.add_mutually_exclusive_group()
    what.add_argument("--captures", action="store_true")
    what.add_argument("--batch", type=int, default=0)

    page = groups.add_parser("page", help="a saved Classroom page").add_subparsers(dest="verb", required=True)
    anon = page.add_parser("anonymize", help="a synthetic page from a saved Classroom page")
    anon.add_argument("input")
    anon.add_argument("output")

    guardrail_group = groups.add_parser("guardrail", help="the personal-data guardrail").add_subparsers(
        dest="verb", required=True
    )
    guard = guardrail_group.add_parser("check", help="look for personal data before it is published")
    scope = guard.add_mutually_exclusive_group()
    scope.add_argument("--staged", dest="scope", action="store_const", const="staged", help="the staged change")
    scope.add_argument("--all", dest="scope", action="store_const", const="all", help="every tracked file")
    scope.add_argument("--history", dest="scope", action="store_const", const="history", help="every published commit")
    guard.set_defaults(scope="staged")

    lock = groups.add_parser("lock", help="the run's lock").add_subparsers(dest="verb", required=True)
    take = lock.add_parser("take", help="start a run and hold the student's and the browser's lock")
    take.add_argument("--mode", required=True, choices=[str(m) for m in RunMode])
    renew = lock.add_parser("renew", help="renew the lock of the run in ALFABETA_RUN")
    renew.add_argument("--wait", type=int, default=0, choices=range(101), metavar="0-100", help="seconds to wait first")
    release = lock.add_parser("release", help="release the lock of the run in ALFABETA_RUN")
    log = groups.add_parser("log", help="the run log").add_subparsers(dest="verb", required=True)
    stop = log.add_parser("write-stop", help="write the stopped line of a run halted before apply")
    stop.add_argument("--reason", required=True)
    log_notebook = log.add_parser("write-notebook", help="write the line of a book topic's notebook step")
    log_notebook.add_argument("--topic", required=True, help="Tema NN[X] - <title>")
    log_notebook.add_argument("--result", required=True, help=", ".join(book.NOTEBOOK_RESULTS))
    log_notebook.add_argument("--reason", help="short, without student data; required with failed")
    log_notebook.add_argument("--shares", help="<invited>,<already>,<failed>: counts over [notebook] share_with")
    book_group = groups.add_parser("book", help="a book provider's result (spec 001 US4)").add_subparsers(
        dest="verb", required=True
    )
    book_place = book_group.add_parser("place", help="place what a book provider built in its topic's folder")
    book_place.add_argument("--subject", required=True, help="the subject's [[subjects]] folder")
    book_place.add_argument("--topic", required=True, help="Tema NN - <title>, the whole textbook topic")
    book_place.add_argument("--origin", required=True, help="the folder where the provider left its files")

    cfg_group = groups.add_parser("config", help="the student's configuration").add_subparsers(
        dest="verb", required=True
    )
    cfg_check = cfg_group.add_parser("check", help="compare the configuration with the template")

    note = groups.add_parser("note", help="class notes into the topic's notebook (spec 005)").add_subparsers(
        dest="verb", required=True
    )
    notes_run = note.add_parser("transcribe", help="one pass: new photos become pages of the living file")
    notebook = groups.add_parser("notebook", help="the topic's notebook (spec 005)").add_subparsers(
        dest="verb", required=True
    )
    notebook_setup = notebook.add_parser("prepare", help="the topic's two living files, added as sources")
    notebook_setup.add_argument("--topic", required=True, help="<subject>/<topic folder>")
    notebook_share = notebook.add_parser(
        "share", help="let each account of notebook.share_with edit every topic's notebook; removes nothing"
    )
    notebook_share.add_argument("--topic", help="<subject>/<topic folder>: only that topic's notebook")
    notebook_share.add_argument("--dry-run", action="store_true", help="read and count; invite nobody")
    notebook_refresh = notebook.add_parser("refresh", help="the owner reads each changed living file's source")
    notebook_refresh.add_argument(
        "--browser",
        action="store_true",
        help="also renew the owner's session through nlm's own browser profile; only with someone at the Mac",
    )
    agent = notebook.add_parser("agent", help="the launchd agent that runs `notebook refresh`").add_subparsers(
        dest="action", required=True
    )
    agent_install = agent.add_parser("install", help="write the agent in ~/Library/LaunchAgents and load it")
    agent_remove = agent.add_parser("uninstall", help="unload the agent and delete it")
    exam = groups.add_parser("exam", help="the sheets for the day before an exam (spec 002)").add_subparsers(
        dest="verb", required=True
    )
    exam_prep = exam.add_parser("build", help="the topic's notebook writes a theory and a problems sheet; both print")
    exam_prep.add_argument("--subject", required=True, help="the subject's [[subjects]] folder")
    which = exam_prep.add_mutually_exclusive_group()
    which.add_argument("--exam", type=dt.date.fromisoformat, help="the exam's date (default: the next one)")
    which.add_argument(
        "--undated", action="store_true", help="an exam with no known date, whatever the agenda holds; needs --topic"
    )
    exam_prep.add_argument("--slot", help="the study slot, HH:MM-HH:MM (default: 90 minutes)")
    exam_prep.add_argument(
        "--topic",
        action="append",
        help="the exam's topic folder, once per subtopic it covers, or per topic with no announcement"
        " (default: the subject's most recent; with no announcement, required)",
    )
    claude = groups.add_parser("claude", help="this place's Claude API key").add_subparsers(dest="verb", required=True)
    claude_set = claude.add_parser(
        "set-key", help="store the key of the workspace alfabeta, read from standard input, in the keychain"
    )

    notice = groups.add_parser("notice", help="a notification on the family's Mac").add_subparsers(
        dest="verb", required=True
    )
    signin = notice.add_parser("send-sign-in", help="ask the family to sign in to Classroom; prints the wait")

    mail_group = groups.add_parser("mail", help="the student's mailbox: labels and filters (spec 010)").add_subparsers(
        dest="verb", required=True
    )
    mail_plan = mail_group.add_parser("plan", help="the labels and filters for the notices of shared notebooks")
    mail_apply = mail_group.add_parser("apply", help="create them in the mailbox of the account with role 'mail'")
    mail_build = mail_group.add_parser("build", help="write them as Gmail's filter import file")
    mail_build.add_argument("--out", required=True)

    cal = groups.add_parser("calendar", help="the family calendar").add_subparsers(dest="verb", required=True)
    probe_group = cal.add_parser("probe", help="a test event with one reminder at its start").add_subparsers(
        dest="action", required=True
    )
    probe = probe_group.add_parser("create", help="create a probe event")
    probe.add_argument("--minutes", type=int, default=10)
    clean = probe_group.add_parser("delete", help="delete a probe event")
    clean.add_argument("--event", required=True)
    cal_sync = cal.add_parser("sync", help="write the agenda's facts on the timetable (a dry run without --apply)")
    cal_sync.add_argument("--apply", action="store_true", help="write the differences and the records")
    cal_legacy = cal.add_parser(
        "delete-legacy", help="report the connector's old all-day events; with --apply, delete the reviewed matches"
    )
    cal_legacy.add_argument("--apply", action="store_true", help="delete what the reviewed report lists as matched")
    cal_legacy.add_argument("--report", type=Path, help="the reviewed report, data/calendar/legacy-<run>.json")

    backup_group = groups.add_parser(
        "backup", help="the data home's backup in the student's Drive (spec 001 FR-035a)"
    ).add_subparsers(dest="verb", required=True)
    backup_push = backup_group.add_parser("push", help="today's snapshot and the working folders' new files")
    backup_restore = backup_group.add_parser("restore", help="the newest snapshot into a home with no state")
    backup_restore.add_argument("--date", help="the snapshot of that day, YYYYMMDD")
    backup_restore.add_argument("--drive-root", help="the alfabeta folder in Drive, when config.toml is gone")
    backup_restore.add_argument("--alias", help="the linked student account, when config.toml is gone")
    backup_start = backup_group.add_parser(
        "start-empty", help="an empty state on purpose, when the state is lost and no backup holds it"
    )

    for sub in (
        backup_push,
        backup_restore,
        backup_start,
        setter,
        link,
        account_check,
        unlink,
        probe,
        clean,
        cal_sync,
        cal_legacy,
        cfg_check,
        take,
        renew,
        release,
        stop,
        log_notebook,
        book_place,
        propose,
        confirm,
        correct,
        change,
        plan_cmd,
        apply_cmd,
        agenda_cmd,
        drive_share,
        collect,
        notes_run,
        notebook_setup,
        notebook_share,
        notebook_refresh,
        agent_install,
        agent_remove,
        classroom_agent_install,
        classroom_agent_remove,
        password_set,
        password_delete,
        refresh_cmd,
        exam_prep,
        claude_set,
        signin,
        mail_plan,
        mail_apply,
        mail_build,
    ):
        sub.add_argument("--student", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the command."""
    args = build_parser().parse_args(argv)
    home = Path(args.home or "~/.alfabeta").expanduser()
    if args.group == "sandbox":
        return _cmd_sandbox(args)
    if args.group == "page":
        try:
            _emit({"ok": True, "written": anonymize.run(Path(args.input), Path(args.output), home)})
        except anonymize.AnonymizeError as err:
            return _fail("would_leak", EXIT_INVALID, str(err))
        return EXIT_OK
    if args.group == "guardrail":
        # No configuration folder (CI, another contributor) only means no named detectors.
        return guardrail.run(Path.cwd(), home, args.scope)
    if args.group == "backup" and args.verb == "restore":
        home.mkdir(parents=True, exist_ok=True)  # a home lost whole comes back from the backup (FR-035a)
    if not home.is_dir():
        return _fail("no_home", EXIT_INVALID, "the configuration folder does not exist")
    store = KeychainStore()
    try:
        if args.group == "google" and args.verb == "set-client":
            return _cmd_client_set(args, store)
        if args.group == "claude":
            return notes_cli.cmd_claude_key_set(args.student, store, sys.stdin.read())
        if args.group == "backup" and args.verb == "push":
            return backup_cli.cmd_push(home, args.student, backup_cli.keychain_opener(store))
        if args.group == "backup" and args.verb == "start-empty":
            return backup_cli.cmd_start_empty(home, args.student)
        if args.group == "backup":
            return backup_cli.cmd_restore(
                home, args.student, backup_cli.keychain_opener(store), args.date, args.drive_root, args.alias
            )
        if args.group == "lock":
            return _cmd_lock(args, home)
        if args.group == "log":
            return _cmd_log_stop(args, home) if args.verb == "write-stop" else _cmd_log_notebook(args, home)
        if args.group == "book":
            return _cmd_book_place(args, home)
        if args.group == "drive":
            return _cmd_drive_share(args, home, store)
        if args.group == "decision":
            return _cmd_decisions(args, home)
        if args.group == "classroom" and args.verb == "agent":
            if args.action == "uninstall":  # whatever the configuration says, or if the folder is gone
                gone = ClassroomAgentSpec(args.student, home.resolve(), Path(), home / args.student / "data", {})
                return classroom_cli.cmd_agent("uninstall", gone, profile_read=False)
            agent_cfg = config.load(home, args.student, ("tools", "classroom", "schedule"))
            spec = ClassroomAgentSpec(
                args.student,
                home.resolve(),
                agent_cfg.tools_repository,
                agent_cfg.data_dir.resolve(),
                agent_cfg.schedule_times,
                agent_cfg.schedule_wait_minutes,
            )
            return classroom_cli.cmd_agent("install", spec, profile_read=agent_cfg.profile_read)
        if args.group == "classroom" and args.verb == "refresh":
            started_by = os.environ.get("ALFABETA_STARTED_BY", "command")
            return classroom_cli.cmd_refresh(
                _refresh_config(home, args.student, started_by),
                _lock(home, args.student),
                classroom_refresh.Deps(
                    container=DockerReadContainer(),
                    store=KeychainStore(service=classroom_password.SERVICE),
                    notifier=MacNotifier(),
                    steps=classroom_cli.run_step(home, args.student),
                    today=dt.date.today(),
                    inside_claude=bool(os.environ.get("CLAUDECODE")),
                    started_by=started_by,
                    now=dt.datetime.now(),
                    say=classroom_cli.say,
                    keep_awake=classroom_awake.keep_awake,
                ),
            )
        if args.group == "classroom" and args.verb == "password":
            data_dir = config.student_root(home, args.student) / "data"
            return classroom_cli.cmd_password(
                args.action,
                args.student,
                data_dir,
                _lock(home, args.student),
                KeychainStore(service=classroom_password.SERVICE),
                getpass.getpass,
                sys.stdin.isatty(),
            )
        if args.group == "classroom" and args.verb == "plan":
            return _cmd_plan(args, home)
        if args.group == "classroom":
            return _cmd_apply(args, home, store)
        if args.group == "agenda":
            return _cmd_agenda(args, home)
        if args.group == "download":
            return _cmd_collect(args, home)
        if args.group == "config":
            return _cmd_config_check(home, args.student)
        if args.group == "exam":
            return exam_cli.cmd_exam_prep(home, args, store)
        if args.group == "notice":
            return cmd_notice_signin(home, args.student, MacNotifier())
        if args.group == "notebook" and args.verb == "agent":
            agent_cfg = config.load(home, args.student, AGENT_TABLES)
            return notes_cli.cmd_notebook_agent(agent_cfg, home, args.action)
        if args.group == "notebook" and args.verb == "share":
            share_cfg = config.load(home, args.student, SHARE_TABLES)
            return notes_cli.cmd_notebook_share(share_cfg, args.topic, dry_run=args.dry_run)
        if args.group == "calendar" and args.verb in ("sync", "delete-legacy"):
            return _cmd_calendar(args, home, store)
        cfg = config.load(home, args.student, TABLES[args.group])
        if args.group == "note":
            return notes_cli.cmd_notes_run(cfg, store)
        if args.group == "notebook" and args.verb == "refresh":
            return notes_cli.cmd_notebook_refresh(cfg, store, browser=args.browser)
        if args.group == "notebook":
            return notes_cli.cmd_notebook_setup(cfg, store, args.topic)
        if args.group == "mail":
            return _cmd_mail(args, cfg, store)
        if args.group == "google":
            if args.action == "link":
                return _cmd_link(args, cfg, store)
            if args.action == "check":
                return _cmd_check(cfg, store)
            return _cmd_unlink(args, cfg, store)
        if args.group == "calendar" and args.action == "create":
            return _cmd_probe(args, cfg, store)
        if args.group == "calendar" and args.action == "delete":
            return _cmd_probe_clean(args, cfg, store)
        raise AssertionError(f"no command for {args.group} {args.verb}")
    except config.ConfigError as err:
        return _fail("invalid_config", EXIT_INVALID, str(err))


if __name__ == "__main__":
    sys.exit(main())
