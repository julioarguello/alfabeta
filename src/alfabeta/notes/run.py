"""One pass of the notes: new photos become pages, changed living files are rebuilt (spec 005 R2, R4 to R6).

The pass reads the records and the run log, reads the change feed from the cursor, records what
arrived, transcribes the pending photos, writes each page's Markdown and PDF next to its photo, checks
every recorded Classroom item against this run's listing, and rebuilds the living files of every
topic that changed. It never creates a living file: only `notebook prepare` does (research R6). It
writes `state.json` only when a record changed, and the run log always. A run that changed
something leaves the family's report in `reports/` (report.py). Before the living files, it matches
each new page's solved problems to their statements (FR-016d, statements.py), so the file built in a
pass holds them. It calls no study-pack generation (FR-012).
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any, Protocol, cast

from alfabeta.google.drive import DriveError, OutsideFolderError
from alfabeta.notes import statements
from alfabeta.notes.changes import LIVING_FOLDERS, WRITTEN, Known, family_edit, own_write
from alfabeta.notes.model import (
    OFFICE_TYPES,
    Arrival,
    ClassroomEntry,
    ClassroomItem,
    ItemState,
    Kind,
    LivingFile,
    LivingKind,
    NotesPage,
    PageSource,
    Part,
    PartKind,
    Photo,
    PhotoState,
    RanOn,
    Review,
    RunLog,
    RunResult,
    SpendLedger,
    Topic,
    Usage,
    addresses,
    corrected_base,
    is_announcement,
    is_clarifications,
    is_part,
    mark_of,
    page_base,
    part_kind,
    posted_title,
    unmarked,
)
from alfabeta.notes.pdf import RenderedPart
from alfabeta.notes.report import answer_json, baseline, book_sources, charge, read_pdf, write_report
from alfabeta.placement import NO_TOPIC, is_reading_book

if TYPE_CHECKING:
    from collections.abc import Callable

    from alfabeta.decisions import Subtopic
    from alfabeta.google.drive import DriveFile
    from alfabeta.notes.changes import ChangeFeed
    from alfabeta.notes.model import Clock
    from alfabeta.notes.pdf import PdfBuilder
    from alfabeta.notes.state import NotesStateStore
    from alfabeta.notes.transcribe import Answerer, Transcriber

FOR = "alfabeta_for"
ROLE = "alfabeta_role"
VERSION = "alfabeta_version"
PDF = "application/pdf"
MARKDOWN = "text/markdown"
_DATED = re.compile(r"^\d{8} - (.+)$")
CONVERSIONS = "conversions"  # in `.alfabeta/`: an Office file's Google copy while it is exported
# What spec 001 writes in an item's folder for its cover: a material's description, an assignment's
# statement (placement.py), and the links it did not download.
_DESCRIPTIONS = frozenset({"descripcion.md", "enunciado.md"})
_LINKS = "enlaces.md"
# An item whose entry is in its living file or due to be; `failed_final` waits until it changes.
_FILED = frozenset({ItemState.SEEN, ItemState.IN_LIVING_FILE, ItemState.FAILED})
_DUE = frozenset({ItemState.SEEN, ItemState.FAILED})
_HEADING = re.compile(r"^#{1,6} ", re.MULTILINE)
# On a page's record: its text or heading changed and the living file does not hold it yet, whatever
# stopped the rebuild (a missing living file, Drive failing); the first pass that builds the file clears it.
UNBUILT = "unbuilt"
# On a page's record: its living file was last built without its photo, gone from Drive (#242); the first
# pass whose listing holds the photo again rebuilds the file, since a return with the same bytes is no arrival.
WITHOUT_PHOTO = "without_photo"
# What a report counts per topic (contracts/cli.md); a topic is an opaque index, never a name or id.
COUNTS = (
    "pages_added",
    "items_added",
    "duplicates",
    "unsupported",
    "unreadable",
    "gone",
    "marks",
    "corrections",
    "unexpected",
    "waiting_setup",
    "missing_living_files",
    "over_page_count",
    "links_only",
    "failed",
)


def topic_name(folder_name: str) -> str:
    """The topic folder's name after its date: what living files and notebooks are named by."""
    dated = _DATED.match(folder_name)
    return dated.group(1) if dated else folder_name


def adopted_section(markdown: str, photo_name: str) -> str | None:
    """The section of a Markdown that embeds the photo by name, Tema 01's form (FR-004)."""
    starts = [m.start() for m in _HEADING.finditer(markdown)]
    for begin, end in zip(starts, [*starts[1:], len(markdown)], strict=True):
        section = markdown[begin:end]
        if f"]({photo_name})" in section or f"]({photo_name.replace(' ', '%20')})" in section:
            return section.strip() + "\n"
    return None


class Listing(Protocol):
    """What looking up an item in this run's listing needs of spec 004's `ScopedDrive`."""

    def listed(self, item_id: str) -> DriveFile:
        """The item as the run's listing holds it."""
        ...

    def contains(self, item_id: str) -> bool:
        """Whether the item is under the root, as listed this run."""
        ...


class NotesDrive(Protocol):
    """What the pass needs of spec 004's `ScopedDrive`."""

    def listed(self, item_id: str) -> DriveFile:
        """The item as the run's listing holds it."""
        ...

    def contains(self, item_id: str) -> bool:
        """Whether the item is under the root, as listed this run."""
        ...

    def get(self, file_id: str) -> DriveFile:
        """The file as Drive holds it now."""
        ...

    def content(self, file_id: str) -> bytes:
        """The file's bytes."""
        ...

    def made_for(self, folder_id: str, properties: dict[str, str]) -> DriveFile | None:
        """The file carrying these public properties, asked of Drive now."""
        ...

    @property
    def root(self) -> DriveFile:
        """The alfabeta folder, where `reports/` sits."""
        ...

    def lookup(self, folder_id: str, name: str) -> DriveFile | None:
        """The item with that name in the folder, asked of Drive now."""
        ...

    def create_folder(self, parent_id: str, name: str) -> DriveFile:
        """A new folder."""
        ...

    def upload(
        self, parent_id: str, name: str, content: bytes, mime_type: str, properties: dict[str, str] | None = None
    ) -> DriveFile:
        """A new file, confirmed."""
        ...

    def update(
        self,
        file_id: str,
        content: bytes,
        mime_type: str,
        properties: dict[str, str] | None = None,
        name: str | None = None,
    ) -> DriveFile:
        """New content on the same id, confirmed; renamed in the same request when `name` is given."""
        ...

    def children(self, folder_id: str) -> list[DriveFile]:
        """What this run's listing found directly inside the folder, sorted by name."""
        ...

    def export(self, file_id: str, mime_type: str = PDF) -> bytes:
        """A Google-native file converted by Drive."""
        ...

    def convert(self, file_id: str, folder_id: str, google_type: str, properties: dict[str, str]) -> bytes:
        """An Office file as PDF, through a Google copy in `folder_id` that goes to the trash at once."""
        ...


@dataclass
class NotesDeps:
    """The ports and settings of one pass."""

    drive: NotesDrive
    store: NotesStateStore
    feed: ChangeFeed
    pdf: PdfBuilder
    transcriber: Transcriber | None  # None: this place holds no Claude key
    clock: Clock
    model: str
    prices: tuple[float, float]
    warn_pages: int
    ran_on: RanOn
    answerer: Answerer | None = None  # the report's "what it adds" (research R8); None: no key here
    # The confirmed subtopics of `Tema NN` in a subject (spec 002 FR-043), for the report's lessons.
    subtopics: Callable[[str, str], list[Subtopic]] = field(default=lambda _subject, _number: [])


@dataclass
class Pass:
    """The working state of one pass."""

    state: dict[str, Any]
    today: str
    counts: dict[str, Counter[str]] = field(default_factory=lambda: {})
    dirty: set[str] = field(default_factory=lambda: set())
    classroom_dirty: set[str] = field(default_factory=lambda: set())  # topics whose Classroom file changes
    budget_wait: int = 0
    budget_refused: bool = False  # once refused, this pass makes no other call (research R5)
    no_key: bool = False
    write_failed: bool = False
    claude_answered: bool = False  # a Claude call answered this pass: the budget is not spent
    spent_before: dict[str, Any] = field(default_factory=lambda: {})  # the ledger as the run found it

    def count(self, topic: str, what: str, n: int = 1) -> None:
        """Add to one of the topic's report counts."""
        self.counts.setdefault(topic, Counter())[what] += n

    @property
    def files(self) -> dict[str, dict[str, Any]]:
        """Every recorded file, by Drive id."""
        return cast("dict[str, dict[str, Any]]", self.state.setdefault("files", {}))

    @property
    def pages(self) -> dict[str, dict[str, Any]]:
        """Every page, by its photo's Drive id."""
        return cast("dict[str, dict[str, Any]]", self.state.setdefault("pages", {}))

    @property
    def topics(self) -> dict[str, dict[str, Any]]:
        """Every topic seen, by folder id: its name and living files."""
        return cast("dict[str, dict[str, Any]]", self.state.setdefault("topics", {}))


# --- records ----------------------------------------------------------------------------------------


def page_of(photo_id: str, record: dict[str, Any]) -> NotesPage:
    """A page from its record."""
    usage = Usage(record["in"], record["out"]) if "in" in record else None
    return NotesPage(
        photo_id=photo_id,
        photo_version=record["photo_version"],
        markdown=record["markdown"],
        order=record["order"],
        review=Review(record.get("review", Review.AUTOMATIC)),
        source=PageSource(record.get("source", PageSource.CLAUDE)),
        pdf_id=record.get("pdf_id"),
        markdown_id=record.get("markdown_id"),
        markdown_version=record.get("markdown_version"),
        model=record.get("model"),
        usage=usage,
    )


def page_record(page: NotesPage) -> dict[str, Any]:
    """A page's record."""
    record: dict[str, Any] = {
        "photo_version": page.photo_version,
        "markdown": page.markdown,
        "order": page.order,
        "review": str(page.review),
        "source": str(page.source),
        "pdf_id": page.pdf_id,
        "markdown_id": page.markdown_id,
        "markdown_version": page.markdown_version,
        "model": page.model,
    }
    if page.usage:
        record |= {"in": page.usage.tokens_in, "out": page.usage.tokens_out}
    return record


def living_of(topic: str, kind: LivingKind, record: dict[str, Any] | None) -> LivingFile:
    """A living file from its record."""
    record = record or {}
    return LivingFile(
        topic,
        kind,
        record.get("file_id"),
        record.get("source_id"),
        record.get("built_md5"),
        record.get("pages", 0),
    )


def in_place(drive: Listing, file: DriveFile, topic: str, kind: LivingKind) -> bool:
    """Whether a living file sits where setup put it: its topic's `notes/` or `classroom/` (FR-011)."""
    folder = LIVING_FOLDERS[kind]
    return not file.trashed and any(
        drive.contains(p) and drive.listed(p).name == folder and topic in drive.listed(p).parents for p in file.parents
    )


def living_record(living: LivingFile) -> dict[str, Any]:
    """A living file's record."""
    return {
        "file_id": living.file_id,
        "source_id": living.source_id,
        "built_md5": living.built_md5,
        "pages": living.pages,
        "health": str(living.health),
    }


def known(state: dict[str, Any]) -> dict[str, Known]:
    """What the feed needs of the records."""
    files = cast("dict[str, dict[str, Any]]", state.get("files", {}))
    return {
        fid: Known(Kind(r["kind"]), r.get("version", ""), r.get("own", False), r.get("name"), r.get("topic"))
        for fid, r in files.items()
    }


def spend(state: dict[str, Any]) -> SpendLedger:
    """The month-by-month ledger of every Claude call."""
    months = cast("dict[str, dict[str, int]]", state.get("spend", {}))
    return SpendLedger({m: Usage(u["in"], u["out"]) for m, u in months.items()})


# --- the pass -----------------------------------------------------------------------------------------


def run_notes(deps: NotesDeps) -> dict[str, Any]:
    """One pass; the report of contracts/cli.md, without the exit code."""
    started = deps.clock.now()
    state = deps.store.load()
    previous = deps.store.load_run_log()
    work = Pass(state, started.date().isoformat(), spent_before=copy.deepcopy(state.get("spend", {})))
    baseline(state, Pass(state, work.today), deps.warn_pages)  # once, for records older than the report
    result = deps.feed.read(previous.page_token if previous else None, known(state))
    for gone in result.gone:
        _gone(work, gone)
    for arrival in result.arrivals:
        _record(deps, work, arrival)
    # Before any write of this pass, since the listing is older than those writes; the marks first, so a
    # correction seen in the same pass is the latest event (research R7).
    _marks(deps, work)
    _corrections(deps, work)
    for photo_id in _pending(work):
        try:
            _photo(deps, work, photo_id)
        except DriveError:
            work.write_failed = True
            work.count(work.files[photo_id]["topic"], "failed")
    _items(deps, work)
    _statements(deps, work)
    for topic in sorted(work.topics):
        for rebuild in (_rebuild, _rebuild_classroom):
            try:
                rebuild(deps, work, topic)
            except DriveError:
                work.write_failed = True
            except OutsideFolderError:
                # An id this run's listing no longer holds, read anyway: the file waits, what it owes is
                # kept, and every other topic is still built.
                work.count(topic, "failed")
    try:
        write_report(deps, work, started)  # before the save: its calls' usage and its snapshot go with it
    except DriveError:
        work.write_failed = True
    deps.store.save(state)
    failed = work.write_failed or any(c["failed"] for c in work.counts.values())
    run_result = RunResult.PARTIAL if failed else RunResult.OK
    ended = deps.clock.now()
    log = (
        previous.next(started, ended, run_result, deps.ran_on, result.cursor, writes_ok=not work.write_failed)
        if previous
        else RunLog(
            started,
            ended,
            run_result,
            deps.ran_on,
            ended if deps.ran_on == RanOn.CLOUD else None,
            None if work.write_failed else result.cursor,
        )
    )
    deps.store.save_run_log(log)
    month = started.strftime("%Y-%m")
    return {
        "ok": not failed,
        "topics": [
            {"topic": i, **{k: work.counts.get(t, Counter())[k] for k in COUNTS}}
            for i, t in enumerate(sorted(work.counts))
        ],
        "budget_wait": work.budget_wait,
        "no_key": work.no_key,
        "spend": round(spend(state).cost(month, deps.prices), 4),
    }


def _gone(work: Pass, file_id: str) -> None:
    record = work.files.get(file_id)
    if record is None or record.get("state") == str(PhotoState.GONE):
        return
    if record["kind"] == Kind.NOTES_PHOTO:
        record["state"] = str(PhotoState.GONE)  # its page stays (constitution V)
        if not record.get("replaced_by"):  # a photo a « (corregida)» replaced has no page to keep
            work.count(record["topic"], "gone")
    elif record["kind"] == Kind.CLASSROOM_ITEM:
        _item_gone(work, file_id, record)


def _record(deps: NotesDeps, work: Pass, arrival: Arrival) -> None:
    """FR-003: Drive id, version, kind, topic folder, state."""
    if arrival.topic not in work.topics:
        work.topics[arrival.topic] = {"name": topic_name(deps.drive.listed(arrival.topic).name)}
    record = work.files.setdefault(arrival.file_id, {})
    before, was = record.get("topic"), record.get("kind")
    if was == Kind.CLASSROOM_ITEM and arrival.kind != Kind.CLASSROOM_ITEM and record.get("state") != ItemState.GONE:
        _item_gone(work, arrival.file_id, record)  # out of `classroom/`, into another part of a topic
    record |= {"kind": str(arrival.kind), "topic": arrival.topic, "version": arrival.version, "own": False}
    if arrival.kind == Kind.NOTES_PHOTO and record.get("replaced_by"):
        record["name"] = deps.drive.listed(arrival.file_id).name  # its page is the correction's now (research R7)
    elif arrival.kind == Kind.NOTES_PHOTO:
        record |= {"name": deps.drive.listed(arrival.file_id).name, "state": str(PhotoState.SEEN), "retries": 0}
        record.setdefault("seq", _next(work.state, "seq"))
    elif arrival.kind == Kind.NOTES_TEXT:
        record["name"] = deps.drive.listed(arrival.file_id).name
    elif arrival.kind == Kind.CLASSROOM_ITEM:
        if before not in (None, arrival.topic):
            _touch(work, record)  # moved: it leaves the first file, and `_item` files it in the second
            record.pop("living", None)
        if was != Kind.CLASSROOM_ITEM or record.get("state") == ItemState.GONE:
            # New, back, or a file of `notes/` moved here: its entry is built again, from `seen`.
            record |= {"state": str(ItemState.SEEN), "retries": 0}
            record.pop("item_version", None)
    elif arrival.kind == Kind.UNEXPECTED:
        work.count(arrival.topic, "unexpected")


def _next(state: dict[str, Any], key: str) -> int:
    state[key] = int(state.get(key, 0)) + 1
    return int(state[key])


def _pending(work: Pass) -> list[str]:
    """Photos to transcribe now: new, failed under the cap, or waiting for the budget since another day."""
    due: list[tuple[int, str]] = []
    for fid, r in work.files.items():
        if r["kind"] != Kind.NOTES_PHOTO or r.get("replaced_by"):
            continue  # a photo a « (corregida)» replaced, whatever state it was left in, has no page to make
        waiting = r["state"] == PhotoState.BUDGET_WAIT and r.get("tried_on") != work.today
        if r["state"] in (PhotoState.SEEN, PhotoState.FAILED) or waiting:
            due.append((int(r.get("seq", 0)), fid))
    return [fid for _, fid in sorted(due)]


def _photo(deps: NotesDeps, work: Pass, photo_id: str) -> None:
    record = work.files[photo_id]
    topic = record["topic"]
    try:
        item = deps.drive.listed(photo_id)
    except OutsideFolderError:
        return  # not in this run's listing: its change will arrive
    folder = item.parents[0]
    photo = Photo(
        Arrival(photo_id, topic, Kind.NOTES_PHOTO, record["version"]),
        PhotoState(record["state"]),
        int(record.get("retries", 0)),
    )
    same = [
        f
        for f, r in work.files.items()
        if f != photo_id and r["kind"] == Kind.NOTES_PHOTO and r.get("version") == record["version"] and f in work.pages
    ]
    if same:
        record["state"] = str(photo.moved_to(PhotoState.DUPLICATE).state)
        work.count(topic, "duplicates")
        return
    markdown, source, usage = _adopted(deps, work, topic, folder, item.name), PageSource.ADOPTED, None
    if markdown is None:
        source = PageSource.CLAUDE
        recovered = deps.drive.made_for(folder, {FOR: photo_id, ROLE: "markdown"})
        if recovered is not None and recovered.prop(VERSION) == record["version"]:
            # A crashed pass already paid for it; what it searched is searched again.
            markdown = statements.strip_statements(deps.drive.content(recovered.id).decode())
        elif deps.transcriber is None:
            work.no_key = True  # nothing downloaded: the photo waits for a key
            return
        elif work.budget_refused:
            moved = photo.moved_to(PhotoState.BUDGET_WAIT)
            record |= {"state": str(moved.state), "tried_on": work.today}
            work.budget_wait += 1
            return
        else:
            record["tried_on"] = work.today
            done = deps.transcriber.transcribe(deps.drive.content(photo_id), item.mime_type)
            work.claude_answered = work.claude_answered or done.usage is not None
            if done.usage is not None:
                charge(work, done.usage)
            if done.state != PhotoState.TRANSCRIBED:
                moved = photo.moved_to(done.state)
                record |= {"state": str(moved.state), "retries": moved.retries}
                if moved.state == PhotoState.BUDGET_WAIT:
                    work.budget_wait += 1
                    work.budget_refused = True
                else:
                    work.count(
                        topic, {"unsupported": "unsupported", "unreadable": "unreadable"}.get(moved.state, "failed")
                    )
                return
            markdown, usage = done.markdown, done.usage
    image = deps.drive.content(photo_id)
    replaced = None if photo_id in work.pages else _replaced(work, topic, photo_id, item.name)
    old = work.pages[replaced] if replaced is not None else {}
    if photo_id in work.pages:
        order = int(work.pages[photo_id]["order"])  # a new version keeps the page's place (research R7)
    elif replaced is not None:
        order = int(old["order"])  # a « (corregida)» takes the place of the page it corrects
    else:
        order = max((p["order"] for f, p in work.pages.items() if work.files[f]["topic"] == topic), default=0) + 1
    page = NotesPage(
        photo_id, record["version"], markdown, order, source=source, model=deps.model if usage else None, usage=usage
    )
    # A correction is written over the page's own files, which keep the first photo's name.
    named = str(work.files[replaced].get("name") or item.name) if replaced is not None else item.name
    md_file = _write(
        deps,
        folder,
        f"{named} · transcripción.md",
        markdown.encode(),
        MARKDOWN,
        photo_id,
        record["version"],
        "markdown",
        into=_listed_id(deps, old.get("markdown_id")),
    )
    pdf_file = _write(
        deps,
        folder,
        f"{named} · transcripción.pdf",
        deps.pdf.page(page, image),
        PDF,
        photo_id,
        record["version"],
        "pdf",
        into=_listed_id(deps, old.get("pdf_id")),
        unmark=True,
    )
    page = replace(page, pdf_id=pdf_file.id, markdown_id=md_file.id, markdown_version=md_file.version)
    if replaced is not None:
        del work.pages[replaced]
        work.files[replaced]["replaced_by"] = photo_id
        record["replaces"] = replaced
    work.pages[photo_id] = {**page_record(page), "statements": statements.new_block()}
    work.files[md_file.id] = {
        "kind": str(Kind.NOTES_TEXT),
        "topic": topic,
        "version": md_file.version,
        "own": True,
        "for": photo_id,
    }
    work.files[pdf_file.id] = {
        "kind": str(Kind.NOTES_TRANSCRIPT),
        "topic": topic,
        "version": pdf_file.version,
        "own": True,
        "name": pdf_file.name,
        "for": photo_id,
    }
    record |= {"state": str(photo.moved_to(PhotoState.TRANSCRIBED).state), "retries": 0}
    work.dirty.add(topic)
    work.count(topic, "pages_added" if replaced is None else "corrections")


def _replaced(work: Pass, topic: str, photo_id: str, photo_name: str) -> str | None:
    """The page a photo named `<photo> (corregida).<ext>` corrects in its topic, by its photo's name (research R7).

    The photo it corrects may be gone from Drive: its page stays until a correction replaces it. A page
    already corrected is matched as well, by the first photo's name, so a second correction finds it.
    """
    base = corrected_base(photo_name)
    if base is None:
        return None
    found = [
        (int(page["order"]), fid)
        for fid, page in work.pages.items()
        if fid != photo_id
        and work.files[fid]["topic"] == topic
        and page_base(str(work.files[fid].get("name", ""))) == base
    ]
    return min(found)[1] if found else None


def _listed_id(deps: NotesDeps, file_id: object) -> str | None:
    """A recorded file's id while this run's listing holds it."""
    return file_id if isinstance(file_id, str) and deps.drive.contains(file_id) else None


def _adopted(deps: NotesDeps, work: Pass, topic: str, folder: str, photo_name: str) -> str | None:
    """A transcription the family already wrote, in a Markdown of the same `notes/`: no Claude call."""
    for fid, r in sorted(work.files.items()):
        if r["kind"] != Kind.NOTES_TEXT or r.get("own") or r.get("topic") != topic or not deps.drive.contains(fid):
            continue
        if folder not in deps.drive.listed(fid).parents:
            continue
        section = adopted_section(deps.drive.content(fid).decode(), photo_name)
        if section is not None:
            return section
    return None


def _write(
    deps: NotesDeps,
    folder: str,
    name: str,
    content: bytes,
    mime: str,
    made_for: str,
    version: str,
    role: str,
    *,
    into: str | None = None,
    unmark: bool = False,
) -> DriveFile:
    """Look up before create (research R4): a crashed or overlapping pass leaves one file, updated.

    `into` is a page's file that another photo made, written over and tagged with `made_for`: a
    « (corregida)» takes the page's files. `unmark` drops the student's mark from a PDF's name in the
    same request, because the text it shows is new (FR-008); a write that adds only statement lines
    keeps it. The name is Drive's now, not the listing's.
    """
    found = deps.drive.get(into) if into is not None else deps.drive.made_for(folder, {FOR: made_for, ROLE: role})
    properties = {FOR: made_for, ROLE: role, VERSION: version}
    if role == "markdown":
        properties[WRITTEN] = hashlib.md5(content).hexdigest()
    if found is not None:
        renamed = unmarked(found.name) if unmark else found.name
        return deps.drive.update(found.id, content, mime, properties, name=renamed if renamed != found.name else None)
    return deps.drive.upload(folder, name, content, mime, properties)


def _marks(deps: NotesDeps, work: Pass) -> None:
    """FR-008: a page whose PDF the student renamed takes the review its name says, and its heading follows.

    Read from this run's listing, as the corrections are: the feed's cursor may already have passed the
    rename, so `FeedResult.marks` is not what is read. The event is a name that is not the recorded one:
    alfabeta records each name it writes, so its own rename is no mark, and a name the student takes the
    mark off again makes the page automatic again. The page owes its living file the new heading until a
    build holds it.
    """
    for photo_id, page in sorted(work.pages.items()):
        pdf_id = page.get("pdf_id")
        record = work.files.get(pdf_id) if isinstance(pdf_id, str) else None
        if record is None or not deps.drive.contains(str(pdf_id)) or not deps.drive.contains(photo_id):
            continue  # a page whose photo is gone is not marked (research R7): its mark waits, unread, for it
        name = deps.drive.listed(str(pdf_id)).name
        if name == record.get("name"):
            continue
        record["name"] = name
        review = mark_of(name)
        if review == Review(page.get("review", Review.AUTOMATIC)):
            continue
        topic = str(work.files[photo_id]["topic"])
        page |= {"review": str(review), UNBUILT: True}
        work.dirty.add(topic)
        work.count(topic, "marks")


def _corrections(deps: NotesDeps, work: Pass) -> None:
    """User Story 2: a page whose Markdown the family edited is rendered again from the edit (research R7).

    Read from this run's listing, which `ScopedDrive.open` makes afresh, not from the feed: an edit whose
    change the cursor already passed is still found, and the next pass reads an echo. A page whose photo
    waits to be transcribed again is left to `_photo`, which writes both files from the new photo; one
    whose new photo could not be transcribed (`unsupported`, `unreadable`) takes no correction either.
    """
    for photo_id, page in sorted(work.pages.items()):
        md_id = cast("str | None", page.get("markdown_id"))
        if not md_id or not deps.drive.contains(md_id) or not deps.drive.contains(photo_id):
            continue  # a page whose photo is gone keeps its text: the PDF needs the photo
        if work.files[photo_id]["state"] not in (PhotoState.TRANSCRIBED, PhotoState.IN_LIVING_FILE):
            continue
        if not family_edit(deps.drive.listed(md_id), page.get("markdown_version")):
            continue
        topic = str(work.files[photo_id]["topic"])
        try:
            _correct(deps, work, topic, photo_id, md_id)
        except DriveError:
            work.write_failed = True
            work.count(topic, "failed")


def _correct(deps: NotesDeps, work: Pass, topic: str, photo_id: str, md_id: str) -> None:
    """The edited text becomes the page, with no Claude call; its statement lines are kept (FR-016d).

    Nothing is recorded until both files are written, and the Markdown goes last: its write is what hides
    the edit from the next pass, so a pass Drive stops halfway finds the edit again. The Markdown is
    written back by its id, wherever the family keeps it, and always, so `alfabeta_written` names the
    corrected text: the page's `markdown_version`, the file's record and Drive end on one version, and a
    restore from Drive's history is the next correction. A save the family makes between the download
    and the write-back is written over: the window is the PDF's write. The page is automatic again and
    its PDF loses the student's mark: the edit is the latest event (research R7).
    """
    page = work.pages[photo_id]
    edited = deps.drive.content(md_id).decode()
    block = cast("dict[str, Any] | None", page.get("statements"))
    markdown = statements.with_statements(edited, block["problems"], block["searched"]) if block else edited
    corrected = page | {"markdown": markdown, "review": str(Review.AUTOMATIC)}
    item = deps.drive.listed(photo_id)
    image = deps.drive.content(photo_id)
    folder, version = item.parents[0], str(page["photo_version"])
    pdf = deps.pdf.page(page_of(photo_id, corrected), image)
    pdf_file = _write(
        deps,
        folder,
        f"{item.name} · transcripción.pdf",
        pdf,
        PDF,
        photo_id,
        version,
        "pdf",
        into=_listed_id(deps, page.get("pdf_id")),
        unmark=True,
    )
    content = markdown.encode()
    properties = {FOR: photo_id, ROLE: "markdown", VERSION: version, WRITTEN: hashlib.md5(content).hexdigest()}
    md_file = deps.drive.update(md_id, content, MARKDOWN, properties)
    page |= corrected | {"markdown_version": md_file.version, "pdf_id": pdf_file.id, UNBUILT: True}
    work.files.setdefault(md_id, {"kind": str(Kind.NOTES_TEXT), "topic": topic, "own": True, "for": photo_id})
    work.files[md_id]["version"] = md_file.version
    named = {"kind": str(Kind.NOTES_TRANSCRIPT), "topic": topic, "own": True, "for": photo_id}
    # The name without the mark is recorded, so the next pass does not read alfabeta's rename as a mark.
    work.files.setdefault(pdf_file.id, named).update(version=pdf_file.version, name=pdf_file.name)
    if block is not None:
        block.pop("edited", None)
        block.pop(statements.UNWRITTEN, None)  # the lines are in the Markdown now
        block[statements.UNBUILT] = True  # until the living file holds the corrected page
    work.dirty.add(topic)
    work.count(topic, "corrections")


def _rebuild(deps: NotesDeps, work: Pass, topic: str) -> None:
    """The topic's notes living file: checked where it was set up, rebuilt when its pages changed."""
    pages = sorted(
        (page_of(f, p) for f, p in work.pages.items() if work.files[f]["topic"] == topic), key=lambda p: p.order
    )
    living_records = cast("dict[str, Any]", work.topics[topic].setdefault("living", {}))
    living = living_of(topic, LivingKind.NOTES, living_records.get(LivingKind.NOTES))
    if living.waiting_setup:
        if pages:
            work.count(topic, "waiting_setup")
        return
    assert living.file_id is not None
    found = deps.drive.listed(living.file_id) if deps.drive.contains(living.file_id) else None
    if found is None or not in_place(deps.drive, found, topic, LivingKind.NOTES):
        living_records[LivingKind.NOTES] = {**living_record(living), "health": "missing"}
        work.count(topic, "missing_living_files")  # reported, never recreated (FR-014)
        return
    living_records[LivingKind.NOTES] = living_record(living)  # in place again after a move: healthy
    # A page transcribed while the file was missing reaches it on the first pass that finds it again.
    # So do the statement lines of a page: a page's own write and the file's are not one step.
    waiting = any(
        work.files[p.photo_id]["state"] == PhotoState.TRANSCRIBED
        or work.pages[p.photo_id].get(UNBUILT)
        or work.pages[p.photo_id].get("statements", {}).get(statements.UNBUILT)
        or (work.pages[p.photo_id].get(WITHOUT_PHOTO) and deps.drive.contains(p.photo_id))
        for p in pages
    )
    if topic not in work.dirty and not waiting:
        return
    # A photo gone from Drive is not in this run's listing: its page is drawn without it (#242). A listed
    # photo Drive fails to read stops the build, so an outage never writes a file stripped of its photos.
    drawn = [(p, deps.drive.content(p.photo_id) if deps.drive.contains(p.photo_id) else None) for p in pages]
    data, count = deps.pdf.notes(Topic(topic, work.topics[topic]["name"]), drawn)
    built, upload = living.built(hashlib.md5(data).hexdigest(), count)
    if upload:
        deps.drive.update(living.file_id, data, PDF)
    for p, image in drawn:
        work.pages[p.photo_id].pop(UNBUILT, None)
        if image is None:
            work.pages[p.photo_id][WITHOUT_PHOTO] = True
        else:
            work.pages[p.photo_id].pop(WITHOUT_PHOTO, None)
        work.pages[p.photo_id].get("statements", {}).pop(statements.UNBUILT, None)
        if work.files[p.photo_id]["state"] == PhotoState.TRANSCRIBED:
            work.files[p.photo_id]["state"] = str(PhotoState.IN_LIVING_FILE)
    living_records[LivingKind.NOTES] = living_record(built)
    if built.over(deps.warn_pages):
        work.count(topic, "over_page_count")


# --- the statements of the notes' problems (FR-016d, research R15) -------------------------------------


@dataclass(frozen=True)
class _Source:
    """A source of a topic as this run's listing shows it: nothing downloaded yet."""

    file: DriveFile
    label: str
    date: str | None = None
    kind: PartKind = PartKind.TEXT


def _statements(deps: NotesDeps, work: Pass) -> None:
    """Each topic's pages with something to do; a failure of Drive leaves them for the next run.

    The pages of a book read for the subject are the book, not class notes: no problem is solved in them.
    """
    by_topic: dict[str, list[str]] = {}
    for photo_id, page in sorted(work.pages.items(), key=lambda p: int(p[1]["order"])):
        block = cast("dict[str, Any] | None", page.get("statements"))
        record = work.files.get(photo_id, {})
        if block is None or not statements.is_active(block):
            continue
        if is_reading_book(str(work.topics.get(str(record.get("topic")), {}).get("name", ""))):
            block["state"] = statements.SETTLED
            continue
        if record.get("state") != PhotoState.GONE and deps.drive.contains(photo_id):
            by_topic.setdefault(str(record["topic"]), []).append(photo_id)
    for topic, pages in sorted(by_topic.items()):
        try:
            _statements_of(deps, work, topic, pages)
        except OutsideFolderError:
            continue  # the topic left the alfabeta folder: its pages stay, and nothing is searched
        except DriveError:
            work.count(topic, "failed")  # an outage is not a missing statement


def _statements_of(deps: NotesDeps, work: Pass, topic: str, pages: list[str]) -> None:
    """Write what an earlier run could not, list the problems of new pages, search, and write what was found.

    The questions need a key and the budget; once refused, this pass makes no other call (research R5),
    and a page refused today waits for tomorrow. Writing lines already found needs neither.
    """
    _write_pending(deps, work, topic, pages)
    if deps.answerer is None:
        return
    title = str(work.topics[topic]["name"])
    asking = [p for p in pages if work.pages[p]["statements"].get("refused_on") != work.today]
    for photo_id in asking:
        if work.budget_refused:
            return
        if work.pages[photo_id]["statements"]["state"] == statements.PENDING:
            _list_problems(deps, work, title, photo_id)
    if not work.budget_refused:
        _search(deps, work, topic, title, asking)
    _write_pending(deps, work, topic, pages)


def _write_pending(deps: NotesDeps, work: Pass, topic: str, pages: list[str]) -> None:
    for photo_id in pages:
        if work.pages[photo_id]["statements"].get(statements.UNWRITTEN):
            _write_lines(deps, work, topic, photo_id)


def _list_problems(deps: NotesDeps, work: Pass, title: str, photo_id: str) -> None:
    """One call with the page and no source: most pages hold no problem, and the sources are what costs."""
    page = work.pages[photo_id]
    block = page["statements"]
    literal = statements.strip_statements(str(page["markdown"]))
    answer = _ask(deps, work, statements.list_prompt(title, literal), statements.LIST_TOKENS, [photo_id])
    if answer is None:
        if block["tries"] >= statements.MAX_TRIES:
            block["state"] = statements.GIVEN_UP
        return
    problems = statements.problems_of(answer, literal)
    block |= {"problems": problems, "tries": 0, "state": statements.LISTED if problems else statements.SETTLED}


def _search(deps: NotesDeps, work: Pass, topic: str, title: str, pages: list[str]) -> None:
    """One call per topic and run: the open problems of the pages due, in the sources one has not seen."""
    sources = _sources_of(deps, work, topic)
    due = [p for p in pages if _due(work.pages[p]["statements"], sources)]
    if not due:
        return
    asked, by_ref = _asked(deps, work, due)
    asking = sorted(set(by_ref.values()))
    # A source's text once, however many pages have not searched it, and the textbook first.
    wanted = [s for s in sources if any(_new(work.pages[p]["statements"], s) for p in asking)]
    read, searched = _read_sources(deps, wanted)
    answer: dict[str, Any] = {"problems": []}  # with nothing to read, nothing is paid: each is simply missing
    settling = asking
    if read:
        said = _ask(deps, work, statements.search_prompt(title, asked, read), statements.SEARCH_TOKENS, asking)
        if said is not None:
            answer = said
        else:
            # Each page's tries are its own: a new page sharing the call does not buy an older one more.
            settling = [p for p in asking if work.pages[p]["statements"]["tries"] >= statements.MAX_TRIES]
            if not settling:
                return  # the budget, the key or an answer to ask for again: nothing is settled
            searched = {i: {**s, "unread": statements.NO_ANSWER} for i, s in searched.items()}
    entries = statements.entries_of(answer)
    by_label = {r.ref: r for r in read}
    for one in asked:
        if by_ref[one.ref] in settling:
            candidates = statements.candidates_of(entries.get(one.ref), by_label)
            one.problem.update(status=statements.status_of(candidates), candidates=candidates)
    for photo_id in settling:
        page = work.pages[photo_id]
        block = page["statements"]
        block |= {"state": statements.SETTLED, "tries": 0}
        block["searched"].update(searched)
        markdown = statements.with_statements(str(page["markdown"]), block["problems"], block["searched"])
        if markdown != page["markdown"]:
            page["markdown"] = markdown
            block |= {statements.UNWRITTEN: True, statements.UNBUILT: True}


def _ask(deps: NotesDeps, work: Pass, prompt: str, tokens: int, pages: list[str]) -> dict[str, Any] | None:
    """The JSON of one answer, or None: waiting for the budget, not answered, or unusable (counted when paid)."""
    assert deps.answerer is not None  # `_statements` asks nothing without a key
    blocks = [work.pages[p]["statements"] for p in pages]
    try:
        done = deps.answerer.answer(prompt, tokens)
    except ValueError:
        return None  # an answer that is not the JSON of the Messages API
    if done.usage is not None:
        charge(work, done.usage)
    if done.state == PhotoState.BUDGET_WAIT:
        work.budget_refused = True
        for block in blocks:
            block["refused_on"] = work.today
        return None
    work.claude_answered = work.claude_answered or done.usage is not None
    answer = answer_json(done.markdown) if done.state == PhotoState.TRANSCRIBED else None
    if answer is not None and isinstance(answer.get("problems"), list):
        return answer
    if done.usage is not None:
        for block in blocks:
            block["tries"] = int(block.get("tries", 0)) + 1
    return None


def _new(block: dict[str, Any], source: _Source) -> bool:
    """Whether the page has not searched this source as it is now; one with no room waits for a later call."""
    seen = block["searched"].get(source.file.id, {})
    return seen.get("version") != source.file.version or seen.get("unread") == statements.NO_ROOM


def _due(block: dict[str, Any], sources: list[_Source]) -> bool:
    """Listed and not searched yet; or a problem still missing, and a source it has not seen."""
    if block["state"] == statements.LISTED:
        return True
    if block["state"] != statements.SETTLED or not any(statements.is_open(p) for p in block["problems"]):
        return False
    return any(_new(block, s) for s in sources)


def _asked(deps: NotesDeps, work: Pass, due: list[str]) -> tuple[list[statements.Asked], dict[str, str]]:
    """The open problems of the due pages, up to what one answer holds, and the page of each ref."""
    asked: list[statements.Asked] = []
    by_ref: dict[str, str] = {}
    for photo_id in due:
        open_problems = [p for p in work.pages[photo_id]["statements"]["problems"] if statements.is_open(p)]
        if asked and len(asked) + len(open_problems) > statements.MAX_PROBLEMS:
            break  # the rest in the next run: an answer cut short would be paid for and lost
        photo = deps.drive.listed(photo_id)
        for problem in open_problems:
            ref = f"P{len(asked) + 1}"
            asked.append(statements.Asked(ref, photo.name, (photo.modified or "desconocida")[:10], problem))
            by_ref[ref] = photo_id
    return asked, by_ref


def _sources_of(deps: NotesDeps, work: Pass, topic: str) -> list[_Source]:
    """The topic's textbook, in every language captured, then its Classroom material (FR-016d).

    From this run's listing, with no download, so an idle run reads nothing. `_kept` never returns the
    student's work or its grading. The clarifications are not searched: they hold no problem, and some
    are not the teacher's word (spec 011 plan D12).
    """
    found = [_Source(f, f.name) for f in book_sources(deps.drive, topic)]
    for item_id in _filed(work.files, topic):
        item = deps.drive.listed(item_id)
        named = posted_title(item.name, folder=item.is_folder)
        if named is None:
            continue
        posted, title = named
        for path, f in _kept(deps.drive, item):
            if not (item.is_folder and path == _LINKS) and not is_clarifications(path):
                label = f"Classroom «{title}» · {path}" if item.is_folder else f"Classroom «{path}»"
                found.append(_Source(f, label, posted.isoformat(), part_kind(f.name, f.mime_type)))
    return found


def _read_sources(deps: NotesDeps, sources: list[_Source]) -> tuple[list[statements.Read], dict[str, dict[str, str]]]:
    """Each source's text for the call, and what each page records of it: read, cut, or why not.

    A file Drive cannot read raises: the search waits for the next run, since an outage is not a statement
    that is missing. One that has no text, or no room in the call, is named, so the report claims nothing.
    """
    read: list[statements.Read] = []
    searched: dict[str, dict[str, str]] = {}
    room = statements.MAX_SEARCH_CHARS
    for source in sources:
        record = {"version": source.file.version, "label": source.label}
        searched[source.file.id] = record
        text, why = _source_text(deps, source)
        if why:
            record["unread"] = why
            continue
        kept = text[: statements.MAX_SOURCE_CHARS]
        if len(kept) > room:
            record["unread"] = statements.NO_ROOM  # read whole by a later call: the first always has room
            continue
        if len(kept) < len(text):
            record["unread"] = statements.CUT
        room -= len(kept)
        read.append(statements.Read(f"S{len(read) + 1}", source.label, source.date, kept))
    return read, searched


def _source_text(deps: NotesDeps, source: _Source) -> tuple[str, str | None]:
    """A source's text, or why it has none."""
    if source.kind == PartKind.IMAGE:
        return "", statements.IMAGE
    if source.kind == PartKind.NAMED:
        return "", statements.NAMED_ONLY
    data = _render(deps, source.file, source.kind)
    text = data.decode("utf-8", errors="replace") if source.kind == PartKind.TEXT else read_pdf(data)
    return (text, None) if text.strip() else ("", statements.NO_TEXT)


def _write_lines(deps: NotesDeps, work: Pass, topic: str, photo_id: str) -> None:
    """The record's lines, into the page's Markdown and its PDF.

    The page's own files are written by id and nothing is renamed, and `review` is not touched: a mark
    says the handwriting was read well, and it was (research R15). The recorded versions become what was
    written, so the feed reads an echo; the recorded PDF name stays, since the pass read the marks first.
    A Markdown the family edited is not written over: the living file and the report still hold the
    match. One a « (corregida)» already took, which a stopped pass left tagged with its photo, waits:
    the correction replaces the page. Drive is asked now, since this run's listing is older than the
    calls to Claude this pass made.
    """
    page = work.pages[photo_id]
    block = page["statements"]
    md_id = cast("str | None", page.get("markdown_id"))
    current = deps.drive.get(md_id) if md_id and deps.drive.contains(md_id) else None
    if current is not None and current.prop(FOR) not in (None, photo_id):
        return  # still unwritten: the page is about to be replaced
    if current is not None and current.version != page.get("markdown_version") and not own_write(current):
        block["edited"] = True
        del block[statements.UNWRITTEN]
        return
    item = deps.drive.listed(photo_id)
    image = deps.drive.content(photo_id)  # before the first write: a page half written is never left
    folder, version = item.parents[0], str(page["photo_version"])
    markdown = str(page["markdown"]).encode()
    md_file = _write(
        deps,
        folder,
        f"{item.name} · transcripción.md",
        markdown,
        MARKDOWN,
        photo_id,
        version,
        "markdown",
        into=current.id if current is not None else None,
    )
    page |= {"markdown_id": md_file.id, "markdown_version": md_file.version}
    work.files.setdefault(md_file.id, {"kind": str(Kind.NOTES_TEXT), "topic": topic, "own": True, "for": photo_id})
    work.files[md_file.id]["version"] = md_file.version
    pdf = deps.pdf.page(page_of(photo_id, page), image)
    pdf_file = _write(
        deps,
        folder,
        f"{item.name} · transcripción.pdf",
        pdf,
        PDF,
        photo_id,
        version,
        "pdf",
        into=_listed_id(deps, page.get("pdf_id")),
    )
    page["pdf_id"] = pdf_file.id
    named = {"kind": str(Kind.NOTES_TRANSCRIPT), "topic": topic, "own": True, "for": photo_id, "name": pdf_file.name}
    work.files.setdefault(pdf_file.id, named)["version"] = pdf_file.version
    del block[statements.UNWRITTEN]


# --- Classroom items (research R6; data-model.md, ClassroomEntry) -------------------------------------


@dataclass(frozen=True)
class ClassroomBuild:
    """A Classroom living file built from its entries, and the items it held or could not read."""

    data: bytes
    pages: int
    built: tuple[str, ...]
    failed: tuple[str, ...]
    links_only: frozenset[str] = frozenset()  # built entries that are only their cover


def _touch(work: Pass, record: dict[str, Any]) -> None:
    """The item's living Classroom file is rebuilt this run."""
    living = record.get("living")
    if living is not None:
        work.classroom_dirty.add(living)


def _settle(item_id: str, record: dict[str, Any], state: ItemState) -> None:
    """Move an item's record to `state` through the model's transitions; staying where it is is no move."""
    current = ItemState(record.get("state", ItemState.SEEN))
    if current == state and state != ItemState.FAILED:
        return
    item = ClassroomItem(
        Arrival(item_id, record["topic"], Kind.CLASSROOM_ITEM, record.get("version", "")),
        current,
        int(record.get("retries", 0)),
    ).moved_to(state)
    record |= {"state": str(item.state), "retries": item.retries}


def _item_gone(work: Pass, item_id: str, record: dict[str, Any]) -> None:
    """Removed, trashed or moved out of its topic: its entry leaves the file, which cannot read it again."""
    _settle(item_id, record, ItemState.GONE)
    work.count(record.get("living") or record["topic"], "gone")
    _touch(work, record)


def _items(deps: NotesDeps, work: Pass) -> None:
    """Every recorded Classroom item against this run's listing, which `ScopedDrive.open` makes afresh.

    The feed only says which item changed; the listing says what it is now, so a renamed item, a file
    removed from an item's folder or an item moved out of the topics is seen with no change of its own.
    """
    for item_id, record in sorted(work.files.items()):
        if record["kind"] == Kind.CLASSROOM_ITEM and record.get("state") != ItemState.GONE:
            _item(deps, work, item_id, record)


def _item(deps: NotesDeps, work: Pass, item_id: str, record: dict[str, Any]) -> None:
    """What the item is now (T028): left out, waiting for a topic, unchanged, or a new version of its entry."""
    found = deps.drive.listed(item_id) if deps.drive.contains(item_id) else None
    if found is None or not in_place(deps.drive, found, record["topic"], LivingKind.CLASSROOM):
        _item_gone(work, item_id, record)
        return
    named = posted_title(found.name, folder=found.is_folder)
    if named is None or is_announcement(found.name) or not is_part(found.name):
        # Not material: an announcement, a previous version, or a name spec 001 never writes.
        if record.get("state") != ItemState.LEFT_OUT:
            if named is None:
                work.count(record.get("living") or record["topic"], "unexpected")
            _touch(work, record)  # an entry it had leaves the file
        _settle(item_id, record, ItemState.LEFT_OUT)
        record.pop("item_version", None)
        return
    if "living" not in record:
        living = _route(deps, work, record["topic"])
        if living is None:
            return  # a `No topic` material of a subject with no topic yet: routed once one exists
        record["living"] = living
        work.classroom_dirty.add(living)
    kept = _kept(deps.drive, found)
    version = _version(found.name, kept)
    if version == record.get("item_version"):
        return
    record["item_version"] = version
    _settle(item_id, record, ItemState.SEEN)
    work.classroom_dirty.add(record["living"])


def _route(deps: NotesDeps, work: Pass, topic: str) -> str | None:
    """The topic whose Classroom file an item of `topic` goes into; None while there is none.

    An item's own topic, or for `No topic` the subject's topic folder with the latest date now, never a
    book read for the subject (spec 002 FR-023, FR-048).
    """
    folder = deps.drive.listed(topic)
    if topic_name(folder.name) != NO_TOPIC:
        return topic
    dated = [
        (sibling.name[:8], sibling.name, sibling.id)
        for subject in folder.parents
        if deps.drive.contains(subject)
        for sibling in deps.drive.children(subject)
        if sibling.is_folder
        and _DATED.match(sibling.name)
        and topic_name(sibling.name) != NO_TOPIC
        and not is_reading_book(sibling.name)
    ]
    if not dated:
        return None
    latest = max(dated)[2]
    work.topics.setdefault(latest, {"name": topic_name(deps.drive.listed(latest).name)})
    return latest


def _kept(drive: NotesDrive, item: DriveFile) -> list[tuple[str, DriveFile]]:
    """Each file of the item a living file may show, by its path inside the item, in name order.

    Never the student's work, its grading or a previous version (constitution III, spec 001 FR-015b).
    """
    if not item.is_folder:
        return [(item.name, item)]
    kept: list[tuple[str, DriveFile]] = []
    below = [("", item.id)]
    while below:
        prefix, folder = below.pop()
        for child in drive.children(folder):
            path = prefix + child.name
            if child.is_folder:
                below.append((f"{path}/", child.id))
            elif is_part(path):
                kept.append((path, child))
    return sorted(kept, key=lambda k: (k[0], k[1].id))


def _version(name: str, kept: list[tuple[str, DriveFile]]) -> str:
    """The entry's `item_version`: what it shows, the item's name and each kept file's path and version."""
    shown = json.dumps([name, [[path, f.version] for path, f in kept]], ensure_ascii=False)
    return hashlib.sha256(shown.encode()).hexdigest()[:16]


def _filed(files: dict[str, dict[str, Any]], topic: str) -> list[str]:
    """The items whose entries the topic's Classroom file holds or is due to."""
    return sorted(
        f
        for f, r in files.items()
        if r["kind"] == Kind.CLASSROOM_ITEM and r.get("living") == topic and r.get("state") in _FILED
    )


def _rebuild_classroom(deps: NotesDeps, work: Pass, topic: str) -> None:
    """The topic's Classroom living file: checked where it was set up, rebuilt when an entry changed."""
    filed = _filed(work.files, topic)
    living_records = cast("dict[str, Any]", work.topics[topic].setdefault("living", {}))
    living = living_of(topic, LivingKind.CLASSROOM, living_records.get(LivingKind.CLASSROOM))
    if living.waiting_setup:
        if filed:
            work.count(topic, "waiting_setup")
        return
    assert living.file_id is not None
    found = deps.drive.listed(living.file_id) if deps.drive.contains(living.file_id) else None
    if found is None or not in_place(deps.drive, found, topic, LivingKind.CLASSROOM):
        living_records[LivingKind.CLASSROOM] = {**living_record(living), "health": "missing"}
        work.count(topic, "missing_living_files")  # reported, never recreated (FR-011)
        return
    living_records[LivingKind.CLASSROOM] = living_record(living)
    waiting = any(work.files[i]["state"] in _DUE for i in filed)
    if topic not in work.classroom_dirty and not waiting:
        return
    build = build_classroom(deps, work.files, topic, work.topics[topic]["name"])
    built, upload = living.built(hashlib.md5(build.data).hexdigest(), build.pages)
    if upload:
        deps.drive.update(living.file_id, build.data, PDF)
    reached = [i for i in build.built if work.files[i]["state"] in _DUE]  # new or changed, now in the file
    settle_classroom(work.files, build)
    for item_id in reached:
        work.count(topic, "items_added")  # FR-013: items that reached the living file
        if item_id in build.links_only:
            work.count(topic, "links_only")
    for _ in build.failed:
        work.count(topic, "failed")
    living_records[LivingKind.CLASSROOM] = living_record(built)
    if built.over(deps.warn_pages):
        work.count(topic, "over_page_count")


def build_classroom(deps: NotesDeps, files: dict[str, dict[str, Any]], topic: str, name: str) -> ClassroomBuild:
    """The topic's Classroom living file from its entries, each read from Drive now (research R6).

    A new or changed entry Drive fails to read is left out and retried on the next runs, up to the
    cap; one already in the file stops the build instead, so the file never loses it to a Drive error.
    """
    entries: list[tuple[ClassroomEntry, list[RenderedPart]]] = []
    failed: list[str] = []
    # HACK(tech-debt): every rebuild reads, exports and converts each entry of the topic again.
    # Research R6 rebuilds a living file whole from its records, and state.json keeps no part's bytes;
    # a cache of rendered parts by (file id, version) in `.alfabeta/` would spare the Office copies
    # (origin: #68)
    for item_id in _filed(files, topic):
        try:
            entries.append(_entry(deps, item_id, files[item_id]))
        except DriveError:
            if files[item_id]["state"] == ItemState.IN_LIVING_FILE:
                raise
            # FIXME(tech-debt): a new version Drive fails to read drops the item's old entry too.
            # The old version's files are no longer read (renamed `(anterior …)` or overwritten), so the
            # build cannot keep the entry it replaces; it is back once a retry reads the new one
            # (origin: #68)
            failed.append(item_id)
    data, pages = deps.pdf.classroom(Topic(topic, name), entries)
    links_only = frozenset(e.item_id for e, _ in entries if e.links_only)
    return ClassroomBuild(data, pages, tuple(e.item_id for e, _ in entries), tuple(failed), links_only)


def settle_classroom(files: dict[str, dict[str, Any]], build: ClassroomBuild) -> None:
    """Once the file is written: its entries are in it, and the ones Drive failed to read count a failure."""
    for item_id in build.built:
        _settle(item_id, files[item_id], ItemState.IN_LIVING_FILE)
    for item_id in build.failed:
        _settle(item_id, files[item_id], ItemState.FAILED)


def _entry(deps: NotesDeps, item_id: str, record: dict[str, Any]) -> tuple[ClassroomEntry, list[RenderedPart]]:
    """One entry and its parts' bytes; the student's work and its grading are never downloaded.

    Its cover comes from the item's name, `descripcion.md` or `enunciado.md`, and `enlaces.md`; each
    other kept file is a part.
    """
    item = deps.drive.listed(item_id)
    named = posted_title(item.name, folder=item.is_folder)
    assert named is not None  # `_item` left every other name out
    posted, title = named
    description: list[str] = []
    links: tuple[str, ...] = ()
    rendered: list[RenderedPart] = []
    for path, f in _kept(deps.drive, item):
        if item.is_folder and path in _DESCRIPTIONS:
            description.append(deps.drive.content(f.id).decode(errors="replace").strip())
        elif item.is_folder and path == _LINKS:
            links = addresses(deps.drive.content(f.id).decode(errors="replace"))
        else:
            part = Part(f.id, path, part_kind(f.name, f.mime_type))
            rendered.append(RenderedPart(part, _render(deps, f, part.kind)))
    entry = ClassroomEntry(
        item_id,
        record.get("item_version", ""),
        title,
        posted,
        "\n\n".join(d for d in description if d),
        links,
        tuple(r.part for r in rendered),
    )
    return entry, rendered


def _render(deps: NotesDeps, file: DriveFile, kind: PartKind) -> bytes:
    """A part's bytes as the builder takes them (research R6); a part only named needs none."""
    if kind in (PartKind.PDF, PartKind.TEXT, PartKind.IMAGE):
        return deps.drive.content(file.id)
    if kind == PartKind.EXPORT:
        return deps.drive.export(file.id, PDF)
    if kind == PartKind.OFFICE:
        google = OFFICE_TYPES[PurePosixPath(file.name).suffix.lower()]
        folder = deps.store.work_folder(CONVERSIONS)
        return deps.drive.convert(file.id, folder, google, {FOR: file.id, ROLE: "conversion"})
    return b""
