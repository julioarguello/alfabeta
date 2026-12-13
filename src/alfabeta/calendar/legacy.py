"""The chat connector's old all-day events: selected, matched to alfabeta's own, deleted on command (spec 003 research R7).

Selected: an event with no alfabeta property, all-day, created before alfabeta's first applied run. A
timed event, or one created later, is never selected, so whatever the family adds by hand after that
run is out of reach. Matched: at least one of alfabeta's own events on the same `Europe/Madrid` date
whose Classroom title the old event's title contains. No run calls this; the family reviews the
report, then `--apply` deletes only what it lists as matched and still matches.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any, cast

from alfabeta.calendar.events import SEPARATOR, is_retired
from alfabeta.google.calendar import local_time

if TYPE_CHECKING:
    from collections.abc import Iterable


def _private(event: dict[str, Any]) -> dict[str, str]:
    return cast("dict[str, str]", cast("dict[str, Any]", event.get("extendedProperties", {})).get("private", {}))


def _instant(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(text)


def select(events: Iterable[dict[str, Any]], first_apply_at: str) -> list[dict[str, Any]]:
    """The old events: no alfabeta property, all-day, created before the first applied run."""
    limit = _instant(first_apply_at)
    found: list[dict[str, Any]] = []
    for event in events:
        start = cast("dict[str, Any]", event.get("start", {}))
        created = event.get("created")
        if "alfabeta" in _private(event) or "date" not in start or "dateTime" in start or not created:
            continue
        if _instant(str(created)) < limit:
            found.append(event)
    return found


def _words(text: str) -> str:
    return " ".join(text.split()).casefold()


def _title(owned: dict[str, Any]) -> str:
    """The Classroom title inside an owned event's «<Palabra> · <Asignatura> · <título>»."""
    summary = str(owned.get("summary", ""))
    if is_retired(owned):
        summary = summary.split(SEPARATOR, 1)[1]
    return summary.split(SEPARATOR, 2)[-1]


def match(
    selected: Iterable[dict[str, Any]], owned: Iterable[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The report's `matched` (each with the ids of the owned events of its fact) and `unmatched` rows."""
    facts: dict[str, list[tuple[str, str]]] = {}
    for event in owned:
        start = cast("dict[str, Any]", event.get("start", {}))
        day = local_time(start)[:10]
        facts.setdefault(day, []).append((_words(_title(event)), str(event["id"])))
    matched: list[dict[str, Any]] = []
    unmatched: list[dict[str, Any]] = []
    for event in selected:
        day = str(cast("dict[str, Any]", event["start"])["date"])
        title = str(event.get("summary", ""))
        row: dict[str, Any] = {"id": str(event["id"]), "date": day, "title": title}
        ids = [eid for words, eid in facts.get(day, []) if words and words in _words(title)]
        if ids:
            matched.append({**row, "owned": ids})
        else:
            unmatched.append(row)
    return matched, unmatched
