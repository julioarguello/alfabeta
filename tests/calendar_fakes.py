"""Fakes for spec 003's calendar (T002). Every value is invented: subjects, titles, ids and the timetable.

`FakeCalendar` is an in-memory Google Calendar behind the `HttpTransport` port, so the tests run the
real `CalendarClient`: it replaces the whole event on `PUT` and merges on `PATCH` (a `PUT` clears a
colour, a `PATCH` keeps it), keeps a deleted event as `cancelled`, answers 409 to an insert of an id
it holds, and can fail one chosen id with a 500.
"""

from __future__ import annotations

import datetime as dt
import json
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, cast
from zoneinfo import ZoneInfo

from alfabeta.dates import MADRID
from alfabeta.google.transport import Response
from alfabeta.model import AgendaCategory, AgendaEntry, AgendaList, ItemStatus

STUDENT = "s9"
SCHOOL_YEAR = "2026-2027"
CALENDAR_ID = "familia-inventada@calendar.example.org"
SUBJECTS = ("Mates", "Ciencias", "Euskera")
NOW = dt.datetime(2026, 11, 2, 15, 0, tzinfo=MADRID)  # a Monday

# monday 09:00 Mates, tuesday 10:30 Ciencias, wednesday 12:00 Mates, thursday 08:30 Euskera.
TIMETABLE_ROWS: tuple[dict[str, str], ...] = (
    {"weekday": "monday", "start": "09:00", "end": "09:55", "subject": "Mates"},
    {"weekday": "tuesday", "start": "10:30", "end": "11:25", "subject": "Ciencias"},
    {"weekday": "wednesday", "start": "12:00", "end": "12:55", "subject": "Mates"},
    {"weekday": "thursday", "start": "08:30", "end": "09:25", "subject": "Euskera"},
)
HOME_SLOT = "16:00"
BREAK = ("10:00", "10:25")


def entry(
    item: str = "synth-a1",
    *,
    subject: str = "Mates",
    category: AgendaCategory = AgendaCategory.ASSIGNMENT,
    title: str = "Ficha  inventada",
    date: dt.datetime | dt.date | None = dt.date(2026, 11, 4),
    posted: dt.date = dt.date(2026, 11, 2),
    status: ItemStatus | None = ItemStatus.PENDING,
    listed: AgendaList | None = None,
    folder: str = "2026-2027/Mates/20261102 - Tema 03/classroom/20261102 - Ficha inventada",
    cited: tuple[dt.date, ...] = (),
    detected: bool = False,
) -> AgendaEntry:
    """An invented agenda entry; a material or announcement goes to «Publicado» with its posting date."""
    posted_only = category in (AgendaCategory.MATERIAL, AgendaCategory.ANNOUNCEMENT)
    return AgendaEntry(
        item=f"{item}#exam-1" if detected else item,
        subject=subject,
        list=listed or (AgendaList.POSTED if posted_only else AgendaList.PENDING),
        date_only=not isinstance(date, dt.datetime),
        category=category,
        title=title,
        date=posted if posted_only else date,
        classroom_link=f"https://classroom.google.com/c/synth-c1/a/{item}/details",
        posted=posted,
        status=None if posted_only else status,
        detected=detected,
        origin=item if detected else None,
        folder=folder,
        cited=cited,
    )


def agenda_document(entries: list[AgendaEntry], version: int = 2) -> dict[str, Any]:
    """`agenda.json` as spec 001 writes it."""
    from alfabeta.agenda import _as_json  # pyright: ignore[reportPrivateUsage]

    return {"version": version, "school_year": SCHOOL_YEAR, "entries": [_as_json(e) for e in entries]}


def _merge(target: dict[str, Any], patch: dict[str, Any]) -> None:
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _merge(cast("dict[str, Any]", target[key]), cast("dict[str, Any]", value))
        else:
            target[key] = value


def _with_offset(when: dict[str, Any]) -> dict[str, Any]:
    """Google keeps an instant: a local date-time is read in the event's zone, as the real API does."""
    if "dateTime" not in when:
        return when
    moment = dt.datetime.fromisoformat(str(when["dateTime"]))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo(str(when.get("timeZone", "Europe/Madrid"))))
    return {**when, "dateTime": moment.isoformat()}


def _shown_in(event: dict[str, Any], zone: str) -> dict[str, Any]:
    """The event as Google answers it: every dateTime in `zone`, the calendar's unless the request names one."""
    shown = dict(event)
    for side in ("start", "end"):
        when = cast("dict[str, Any] | None", event.get(side))
        if when and "dateTime" in when:
            moment = dt.datetime.fromisoformat(str(when["dateTime"])).astimezone(ZoneInfo(zone))
            shown[side] = {**when, "dateTime": moment.isoformat()}
    return shown


def _side(event: dict[str, Any], name: str) -> dict[str, Any]:
    return cast("dict[str, Any]", event[name])


def _bounds(event: dict[str, Any]) -> tuple[dt.datetime, dt.datetime]:
    def at(when: dict[str, Any]) -> dt.datetime:
        if "dateTime" in when:
            moment = dt.datetime.fromisoformat(str(when["dateTime"]))
            return moment if moment.tzinfo else moment.replace(tzinfo=MADRID)
        return dt.datetime.combine(dt.date.fromisoformat(str(when["date"])), dt.time(), MADRID)

    return at(cast("dict[str, Any]", event["start"])), at(cast("dict[str, Any]", event["end"]))


@dataclass
class FakeCalendar:
    """One calendar in memory, served through `HttpTransport.request`."""

    events: dict[str, dict[str, Any]] = field(default_factory=lambda: {})
    fail: set[str] = field(default_factory=lambda: set())
    page_size: int = 2500
    zone: str = "Europe/Madrid"  # the calendar's own time zone
    created_at: str = "2026-11-02T14:00:00Z"
    requests: list[tuple[str, str]] = field(default_factory=lambda: [])

    # --- what a test sets up or reads ---

    def put(self, eid: str, event: dict[str, Any]) -> None:
        """An event already in the calendar (the family's, the connector's or one of alfabeta's)."""
        self.events[eid] = {"id": eid, "status": "confirmed", "created": self.created_at, **event}

    def writes(self) -> list[tuple[str, str]]:
        """Every request that is not a read."""
        return [r for r in self.requests if r[0] != "GET"]

    def live(self) -> dict[str, dict[str, Any]]:
        return {k: v for k, v in self.events.items() if v.get("status") != "cancelled"}

    # --- HttpTransport ---

    def request(
        self, method: str, url: str, *, headers: dict[str, str] | None = None, body: bytes | None = None
    ) -> Response:
        parsed = urllib.parse.urlparse(url)
        path = parsed.path.split("/events", 1)[1]
        eid = urllib.parse.unquote(path.lstrip("/"))
        data = cast("dict[str, Any]", json.loads(body)) if body else {}
        target = eid or str(data.get("id", ""))
        self.requests.append((method, target))
        query = urllib.parse.parse_qs(parsed.query)
        zone = query.get("timeZone", [self.zone])[0]
        if method == "GET" and not eid:
            return self._list(query, zone)
        if target in self.fail and method != "GET":
            return Response(500)
        if method == "GET":
            found = self.events.get(eid)
            return Response(404) if found is None else _json(_shown_in(found, zone))
        if method == "POST":
            if target in self.events:
                return Response(409)
            stored = {"status": "confirmed", "created": self.created_at, **data}
            stored["start"], stored["end"] = _with_offset(_side(stored, "start")), _with_offset(_side(stored, "end"))
            self.events[target] = stored
            return _json(stored)
        current = self.events.get(eid)
        if current is None:
            return Response(404)
        if method == "PUT":
            replaced = {"id": eid, "created": current.get("created", self.created_at), **data}
            replaced["start"], replaced["end"] = (
                _with_offset(_side(replaced, "start")),
                _with_offset(_side(replaced, "end")),
            )
            self.events[eid] = replaced
            return _json(replaced)
        if method == "PATCH":
            _merge(current, data)
            for side in ("start", "end"):
                if side in data:
                    current[side] = _with_offset(cast("dict[str, Any]", current[side]))
            return _json(current)
        if method == "DELETE":
            if current.get("status") == "cancelled":
                return Response(410)
            current["status"] = "cancelled"
            return Response(204)
        raise AssertionError(f"unexpected {method}")

    def _list(self, query: dict[str, list[str]], zone: str) -> Response:
        assert query.get("singleEvents") == ["true"]
        assert "showDeleted" not in query
        low = dt.datetime.fromisoformat(query["timeMin"][0])
        high = dt.datetime.fromisoformat(query["timeMax"][0])
        wanted = [p.split("=", 1) for p in query.get("privateExtendedProperty", [])]
        found: list[dict[str, Any]] = []
        for event in self.events.values():
            if event.get("status") == "cancelled":
                continue
            private = cast("dict[str, str]", event.get("extendedProperties", {}).get("private", {}))
            if any(private.get(k) != v for k, v in wanted):
                continue
            start, end = _bounds(event)
            if end > low and start < high:
                found.append(_shown_in(event, zone))
        offset = int(query.get("pageToken", ["0"])[0])
        page = found[offset : offset + self.page_size]
        answer: dict[str, Any] = {"items": page}
        if offset + self.page_size < len(found):
            answer["nextPageToken"] = str(offset + self.page_size)
        return _json(answer)


def _json(data: dict[str, Any]) -> Response:
    return Response(200, json.dumps(data).encode())
