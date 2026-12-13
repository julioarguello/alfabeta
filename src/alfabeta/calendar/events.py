"""Each agenda entry's events and their words, in Spanish, for the family (spec 003 FR-003, FR-018, FR-024).

contracts/events.md is the contract: titles and description lines restate facts only, never advice,
a priority alfabeta made up or an estimated effort. Exams own their event from slice 3.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from alfabeta.agenda import shown
from alfabeta.calendar.model import Kind, Label, OwnedEvent
from alfabeta.calendar.timetable import place
from alfabeta.google.calendar import EventSpec, event_id
from alfabeta.model import AgendaCategory, ItemStatus

if TYPE_CHECKING:
    import datetime as dt
    from collections.abc import Mapping

    from alfabeta.calendar.model import Timetable
    from alfabeta.model import AgendaEntry

SEPARATOR = " · "
POSTED_WORD = "Publicado"
DUE_WORD = "Entrega"
HANDED_IN_WORD = "Entregado"
RETIRED_WORD = "Retirado"
RETIRED_LINE = "Ya no figura en la agenda"
LABELS = {
    Label.CLASS_HOUR: "Hora de la clase, no la de publicación",
    Label.NO_TIME_GIVEN: "Classroom no indica hora",
    Label.TIMETABLE_HOUR: "Hora según horario",
    Label.HOUR_UNKNOWN: "Hora no conocida",
    Label.CLASSROOM_HOUR: "Hora según Classroom",
}
CITED = "Comentario del profesor del"  # spec 011 FR-011: the role and the day, never a name
_LINKS = ("Classroom: ", "Carpeta: ")
# «Entregado», «Calificado» and «Entregado con retraso» (FR-010, FR-024).
_HANDED_IN = frozenset({ItemStatus.TURNED_IN, ItemStatus.TURNED_IN_LATE, ItemStatus.RETURNED})
_DATED = frozenset({AgendaCategory.ASSIGNMENT, AgendaCategory.QUIZ})
_POSTINGS = frozenset({AgendaCategory.ASSIGNMENT, AgendaCategory.QUIZ, AgendaCategory.MATERIAL})


def owned_kinds(entry: AgendaEntry) -> tuple[Kind, ...]:
    """The events an entry owns (data-model.md, «Which entries own which events»), exams aside until slice 3."""
    if entry.detected or entry.category not in _POSTINGS:
        return ()
    if entry.category in _DATED and entry.date is not None:
        return (Kind.POSTED, Kind.DUE)
    return (Kind.POSTED,)


def _title(entry: AgendaEntry) -> str:
    return " ".join(entry.title.split())


def _summary(kind: Kind, entry: AgendaEntry) -> str:
    handed_in = entry.status in _HANDED_IN
    word = POSTED_WORD if kind == Kind.POSTED else (HANDED_IN_WORD if handed_in else DUE_WORD)
    return SEPARATOR.join((word, entry.subject, _title(entry)))


def _description(kind: Kind, entry: AgendaEntry, label: Label | None) -> str:
    lines = [f"{POSTED_WORD}: {shown(entry.posted)}" if kind == Kind.POSTED else f"{DUE_WORD}: {shown(entry.date)}"]
    if label is not None:
        lines.append(LABELS[label])
    if kind == Kind.DUE:
        lines += [f"{CITED} {shown(day)}" for day in entry.cited]
    lines.append(f"Classroom: {entry.classroom_link}")
    if entry.folder:
        lines.append(f"Carpeta: {entry.folder}")  # relative to the base folder, as in the Drive (research R11)
    return "\n".join(lines)


def _local(moment: dt.datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%S")


def events_for(entry: AgendaEntry, table: Timetable, student: str) -> list[OwnedEvent]:
    """The events `entry` owns, with no reminder in this slice (FR-004)."""
    found: list[OwnedEvent] = []
    for kind in owned_kinds(entry):
        where = place(kind, entry, table)
        spec = EventSpec(
            summary=_summary(kind, entry),
            start=_local(where.start),
            end=_local(where.end),
            description=_description(kind, entry, where.label),
            private=(("alfabeta", student), ("kind", str(kind)), ("item", entry.item)),
        )
        found.append(OwnedEvent(kind, entry.item, event_id(f"alfabeta|{student}|{entry.item}|{kind}"), spec))
    return found


def is_retired(event: Mapping[str, Any]) -> bool:
    """Whether an event already carries the «Retirado ·» title."""
    return str(event.get("summary", "")).startswith(RETIRED_WORD + SEPARATOR)


def retired(event: Mapping[str, Any]) -> EventSpec:
    """The «Retirado ·» form of one of alfabeta's events whose fact left the agenda (research R7).

    It keeps its place and its facts, says «Ya no figura en la agenda» before its links, and loses its
    reminders. Marking it twice gives the same event.
    """
    summary = str(event.get("summary", ""))
    lines = str(event.get("description", "")).split("\n") if event.get("description") else []
    if not is_retired(event):
        summary = RETIRED_WORD + SEPARATOR + summary
    if RETIRED_LINE not in lines:
        at = next((i for i, line in enumerate(lines) if line.startswith(_LINKS)), len(lines))
        lines.insert(at, RETIRED_LINE)
    start = cast("dict[str, Any]", event.get("start", {}))
    end = cast("dict[str, Any]", event.get("end", {}))
    private = cast("dict[str, str]", cast("dict[str, Any]", event.get("extendedProperties", {})).get("private", {}))
    return EventSpec(
        summary=summary,
        start=str(start.get("dateTime", ""))[:19],
        end=str(end.get("dateTime", ""))[:19],
        description="\n".join(lines),
        private=tuple(private.items()),
    )
