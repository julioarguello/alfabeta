"""Classroom comments kept in the student's state and the comments file (spec 011, plan D4 to D5).

A class capture read with the student's key carries, for each item and announcement, its threads
with every author already reduced to initials and a keyed hash (plan D1). This module keeps them in
`state.json` by Classroom's own comment id: each text seen is a version, a comment a whole thread in a
complete capture no longer shows is marked withdrawn (never deleted), and one shown again is not. The
role is set here, in code, from the page's flags and the thread's kind (FR-004), never from the
text. Each author gets a label, their initials with a number from the second person on who shares
them, kept for good (FR-001a). No name ever reaches this module, and nothing it returns for a log
holds a text, initials or a label: counts only (FR-007).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from alfabeta.dates import MADRID, DateError, DateResolver

if TYPE_CHECKING:
    from collections.abc import Mapping

CLASS = "class"
PRIVATE = "private"
KINDS = (CLASS, PRIVATE)
TEACHER = "teacher"
STUDENT = "student"
CLASSMATE = "classmate"
UNCLASSIFIED = "unclassified"
# What a fact read in a comment is (interpret.py).
EXAM = "exam"
NOTICE = "notice"

# What the comments file calls each kind and role (plan D5).
_KIND_HEADINGS = {CLASS: "Comentarios de la clase", PRIVATE: "Comentarios privados"}
_ROLE_WORDS = {TEACHER: "profesor", STUDENT: "alumno", CLASSMATE: "compañero", UNCLASSIFIED: "sin clasificar"}
WITHDRAWN = "retirado de Classroom"
_NO_TEXT = "(sin texto)"
# How a fact read in a comment is told to the family: whose word it is, never a name (plan D8).
_SAYS = {TEACHER: "El profesor dice", STUDENT: "El alumno dice"}
_A_CLASSMATE_SAYS = "Un compañero dice"
NOT_CONFIRMED = "Classroom no lo confirma."
_CLARIFICATIONS_HEADING = "# Aclaraciones en los comentarios de Classroom"
_MARKDOWN = re.compile(r"([\\`*_\[\]<>#|])")


@dataclass
class Counts:
    """What one merge did, as numbers only (plan D6)."""

    read: int = 0
    new: int = 0
    changed: int = 0
    withdrawn: int = 0
    unread: int = 0
    damaged_names: int = 0
    unfiled: int = 0

    def add(self, other: Counts) -> None:
        """Sum another merge's counts into these."""
        self.read += other.read
        self.new += other.new
        self.changed += other.changed
        self.withdrawn += other.withdrawn
        self.unread += other.unread
        self.damaged_names += other.damaged_names
        self.unfiled += other.unfiled

    def as_dict(self) -> dict[str, int]:
        """For the run's log line."""
        return {
            "read": self.read,
            "new": self.new,
            "changed": self.changed,
            "withdrawn": self.withdrawn,
            "unread": self.unread,
            "damaged_names": self.damaged_names,
            "unfiled": self.unfiled,
        }


def role(kind: str, row: dict[str, Any]) -> str:
    """FR-004 from the page's structure: the student by their own mark, else by the thread's kind.

    A private thread is seen only by the student and the item's teachers; in a class thread, a
    teacher is someone the page shows as the item's or an announcement's author.
    """
    is_student = row.get("is_student")
    if is_student is None:
        return UNCLASSIFIED
    if is_student:
        return STUDENT
    if kind == PRIVATE:
        return TEACHER
    return TEACHER if row.get("is_author") else CLASSMATE


# Between an item's id and the comment's in the origin of an exam a comment announces. Not `#exam-`, which is
# the item's own text's: such an exam settles no candidate of the item (classification.py).
_COMMENT_MARK = "#comment-"


def text_hash(record: Mapping[str, Any]) -> str:
    """The SHA-256 of a kept comment's latest text."""
    return hashlib.sha256(str(record["versions"][-1]["text"]).encode()).hexdigest()


def exam_origin(item: str, comment: str, k: int) -> str:
    """The origin of the `k`-th exam a comment announces: `<item>#comment-<comment>-<k>`."""
    return f"{item}{_COMMENT_MARK}{comment}-{k}"


def exam_comment(origin: str) -> tuple[str, str] | None:
    """The item and the comment an exam's origin names, or None when no comment announced it."""
    item, mark, rest = origin.partition(_COMMENT_MARK)
    return (item, rest.rpartition("-")[0]) if mark else None


def said_on(record: Mapping[str, Any]) -> dt.date | None:
    """The day a comment was written, or None when Classroom's words for it could not be read."""
    value = record.get("date")
    return dt.date.fromisoformat(str(value)[:10]) if value else None


def day_of(record: Mapping[str, Any]) -> dt.date:
    """The day a comment was written, else the day it was first seen."""
    return said_on(record) or dt.date.fromisoformat(str(record["versions"][0]["seen"]))


def told(record: Mapping[str, Any], fact: Mapping[str, Any]) -> str:
    """A fact as its author's word, by role alone; its Markdown escaped, for the comment is untrusted."""
    sentence = _MARKDOWN.sub(r"\\\1", str(fact["sentence"]))
    return f"{_SAYS.get(str(record['role']), _A_CLASSMATE_SAYS)}: {sentence}"


def facts_of(record: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The facts of the comment's text as it is now (interpret.py); none while it waits or after it changed."""
    done = cast("dict[str, Any] | None", record.get("interpreted"))
    if done is None or done.get("hash") != text_hash(record):
        return []
    return cast("list[dict[str, Any]]", done["facts"])


def is_exam(record: Mapping[str, Any], fact: Mapping[str, Any]) -> bool:
    """FR-009's gate: a teacher's comment, read with no one else's words beside it, that names an exam's day."""
    done = cast("dict[str, Any]", record.get("interpreted") or {})
    return (
        fact["kind"] == EXAM
        and fact["date"] is not None
        and record["role"] == TEACHER
        and done.get("by_teacher") is True
    )


def comment_date(resolver: DateResolver, text: str) -> str | None:
    """Research R1 D4: the day or instant a shown date stands for, in ISO; None when it says neither.

    «HH:MM» is the read's day at that time, «Ayer» the day before, «D mmm» the latest such day on or
    before the read's day: a comment is never in the future.
    """
    try:
        found = resolver.resolve(text)
    except (DateError, ValueError):
        return None
    today = resolver.captured_at.astimezone(MADRID).date()
    day = found.date() if isinstance(found, dt.datetime) else found
    if day > today:
        try:
            found = found.replace(year=found.year - 1)
        except ValueError:  # 29 Feb of a year that has none
            return None
    return found.isoformat()


def _holders(capture: dict[str, Any]) -> list[tuple[str, object]]:
    """Each item and announcement of a class capture with what its `comments` hold, when present."""
    holders: list[tuple[str, object]] = []
    for raw in cast("list[dict[str, Any]]", capture.get("items", [])):
        detail = cast("dict[str, Any] | None", raw.get("detail"))
        if detail is not None and "comments" in detail:
            holders.append((str(raw["id"]), detail["comments"]))
    for raw in cast("list[dict[str, Any]]", capture.get("stream", [])):
        if "comments" in raw:
            holders.append((str(raw["id"]), raw["comments"]))
    return holders


class Keeper:
    """The comments and their authors in one student's state."""

    def __init__(self, state: dict[str, Any]) -> None:
        """Work on `state` in place."""
        self._state = state

    @property
    def comments(self) -> dict[str, Any]:
        """`state.json` «comments»: Classroom's comment id → its record (plan D4)."""
        return cast("dict[str, Any]", self._state.setdefault("comments", {}))

    @property
    def authors(self) -> dict[str, Any]:
        """`state.json` «comment_authors»: the author's keyed hash → `{label}`."""
        return cast("dict[str, Any]", self._state.setdefault("comment_authors", {}))

    def label(self, person: str, initials: str) -> str:
        """The person's label, given once: their initials, numbered from the second who shares them."""
        known = cast("dict[str, Any] | None", self.authors.get(person))
        if known is not None and "label" in known:
            return str(known["label"])
        base = initials or "?"
        taken = {str(a["label"]) for a in self.authors.values() if "label" in a}
        label, number = base, 1
        while label in taken:
            number += 1
            label = f"{base}{number}"
        self.authors[person] = (known or {}) | {"label": label}
        return label

    def merge(self, capture: dict[str, Any], school_year: str, today: dt.date) -> Counts:
        """Keep a class capture's comments; withdraw only on a whole thread of a complete capture."""
        counts = Counts()
        resolver = DateResolver(school_year, dt.datetime.fromisoformat(str(capture["captured_at"])))
        complete = bool(capture.get("complete"))
        class_id = str(capture["class"]["id"])
        damaged = capture.get("damaged_names", 0)
        counts.damaged_names = damaged if isinstance(damaged, int) else 0
        for holder, found in _holders(capture):
            # A holder whose threads are not the contract's shape is unread; the others go on (FR-029).
            threads = _checked(found)
            if threads is None:
                counts.unread += 1
                continue
            for kind in KINDS:
                thread = threads.get(kind)
                if thread is None:
                    continue
                shown: set[str] = set()
                for position, row in enumerate(cast("list[dict[str, Any]]", thread["rows"])):
                    shown.add(str(row["id"]))
                    counts.read += 1
                    self._keep(row, holder, class_id, kind, position, resolver, today, counts)
                if complete and thread["whole"] is True:
                    counts.withdrawn += self._withdraw(holder, kind, shown, today)
        return counts

    def _keep(
        self,
        row: dict[str, Any],
        holder: str,
        class_id: str,
        kind: str,
        position: int,
        resolver: DateResolver,
        today: dt.date,
        counts: Counts,
    ) -> None:
        cid = str(row["id"])
        text = str(row["text"])
        person = str(row["person"])
        who = role(kind, row)
        # Once seen as the student, a person is the student: never initials, even on a read whose
        # flags disagree (FR-001a: «el alumno», with no initials).
        known = cast("dict[str, Any]", self.authors.get(person) or {})
        if who == STUDENT:
            self.authors[person] = known | {"student": True}
        elif who == UNCLASSIFIED and known.get("student"):
            who = STUDENT
        label = None if who == STUDENT else self.label(person, str(row["initials"]))
        record = cast("dict[str, Any] | None", self.comments.get(cid))
        if record is None:
            self.comments[cid] = {
                "item": holder,
                "class_id": class_id,
                "kind": kind,
                "position": position,
                "person": person,
                "role": who,
                "label": label,
                "date_text": str(row["date_text"]),
                "date": comment_date(resolver, str(row["date_text"])),
                "versions": [{"text": text, "seen": today.isoformat()}],
                "withdrawn": None,
                "interpreted": None,
            }
            counts.new += 1
            return
        done = cast("dict[str, Any] | None", record["interpreted"])
        if who == TEACHER and done is not None and not done.get("by_teacher"):
            record["interpreted"] = None  # read beside others' words, it can announce no exam (FR-009)
        record["role"], record["label"] = who, label
        record["withdrawn"] = None  # shown again
        versions = cast("list[dict[str, Any]]", record["versions"])
        if versions[-1]["text"] != text:
            versions.append({"text": text, "seen": today.isoformat()})
            record["interpreted"] = None  # only the new text is interpreted again (FR-010)
            counts.changed += 1

    def _withdraw(self, holder: str, kind: str, shown: set[str], today: dt.date) -> int:
        withdrawn = 0
        for cid, record in self.comments.items():
            if record["item"] == holder and record["kind"] == kind and cid not in shown and not record["withdrawn"]:
                record["withdrawn"] = today.isoformat()
                withdrawn += 1
        return withdrawn

    def holders(self) -> set[str]:
        """The items and announcements that have a comment kept."""
        return {str(r["item"]) for r in self.comments.values()}

    def unfiled(self, placed: set[str]) -> int:
        """Comments kept whose item or announcement was never placed (unreadable): no file holds them."""
        return sum(1 for r in self.comments.values() if str(r["item"]) not in placed)

    def clarifications(self, holder: str) -> str | None:
        """What an item's class comments say, for its topic's notebook (plan D12), or None when they say nothing.

        Never a private comment: it is about the student's own work, which no notebook holds.
        """
        said: list[tuple[dt.date, int, str, int, str]] = []
        for cid, record in self.comments.items():
            if record["item"] != holder or record["kind"] != CLASS or record["withdrawn"]:
                continue
            day = day_of(record)
            for k, fact in enumerate(facts_of(record)):
                line = f"- {day:%d/%m/%Y} · {told(record, fact)}"
                if record["role"] != TEACHER:
                    line += f" {NOT_CONFIRMED}"
                said.append((day, int(record["position"]), cid, k, line))
        if not said:
            return None
        return "\n".join([_CLARIFICATIONS_HEADING, "", *(line for *_, line in sorted(said))]) + "\n"

    def note(self, holder: str) -> str | None:
        """The comments file of one item or announcement (plan D5), or None when it has none.

        In Spanish, class and private comments apart, oldest first; each with its date, role, label
        (none for the student) and latest text; a withdrawn one says so.
        """
        mine = [(cid, r) for cid, r in self.comments.items() if r["item"] == holder]
        if not mine:
            return None
        lines = ["# Comentarios"]
        for kind in KINDS:
            rows = sorted(
                (r for _, r in mine if r["kind"] == kind),
                key=lambda r: (str(r["date"] or r["versions"][0]["seen"])[:10], int(r["position"])),
            )
            if not rows:
                continue
            lines += ["", f"## {_KIND_HEADINGS[kind]}"]
            for r in rows:
                who = _ROLE_WORDS[str(r["role"])]
                if r["label"]:
                    who += f" {r['label']}"
                head = f"### {_shown_date(r)} · {who}"
                if len(r["versions"]) > 1:
                    head += " · editado"
                if r["withdrawn"]:
                    head += f" · {WITHDRAWN}"
                # Quoted, so a comment's own lines can never read as another comment's heading.
                text = str(r["versions"][-1]["text"]).strip() or _NO_TEXT
                lines += ["", head, "", *(f"> {line}".rstrip() for line in text.splitlines())]
        return "\n".join(lines) + "\n"


def _checked(found: object) -> dict[str, dict[str, Any]] | None:
    """A holder's threads when they have the contract's shape, else None (not read)."""
    if not isinstance(found, dict):
        return None
    threads: dict[str, dict[str, Any]] = {}
    for kind, thread in cast("dict[str, object]", found).items():
        if kind not in KINDS or not isinstance(thread, dict):
            return None
        raw = cast("dict[str, Any]", thread)
        rows = raw.get("rows")
        if not isinstance(rows, list) or not isinstance(raw.get("whole"), bool):
            return None
        for row in cast("list[object]", rows):
            if not isinstance(row, dict) or not all(
                isinstance(cast("dict[str, object]", row).get(k), str)
                for k in ("id", "initials", "person", "date_text", "text")
            ):
                return None
        threads[kind] = raw
    return threads


def _shown_date(record: dict[str, Any]) -> str:
    """dd/mm/yyyy, with the time when Classroom gave one; else the words it showed."""
    value = record.get("date")
    if not value:
        return str(record["date_text"])
    if "T" in str(value):
        moment = dt.datetime.fromisoformat(str(value))
        return moment.strftime("%d/%m/%Y %H:%M")
    return dt.date.fromisoformat(str(value)).strftime("%d/%m/%Y")
