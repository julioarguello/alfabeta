import json
import re

import pytest

from alfabeta.google import calendar
from alfabeta.google.transport import Response
from tests.conftest import CALENDAR_ID, FakeTransport, json_response

SPEC = calendar.EventSpec("Entrega · Física · Prueba", "2026-10-28T16:00:00", "2026-10-28T16:30:00", (0, 1440))


def _client(t: FakeTransport) -> calendar.CalendarClient:
    return calendar.CalendarClient(t, "acceso", CALENDAR_ID)


def test_event_id_is_valid_base32hex_and_stable():
    eid = calendar.event_id("classroom:123")
    assert re.fullmatch(r"[a-v0-9]{5,1024}", eid)
    assert eid == calendar.event_id("classroom:123") != calendar.event_id("classroom:124")


def test_body_reminders_are_explicit_and_bounded():
    body = SPEC.body()
    assert body["reminders"] == {
        "useDefault": False,
        "overrides": [{"method": "popup", "minutes": 0}, {"method": "popup", "minutes": 1440}],
    }
    assert body["start"]["timeZone"] == "Europe/Madrid"
    with pytest.raises(ValueError):
        calendar.EventSpec("x", SPEC.start, SPEC.end, (1, 2, 3, 4, 5, 6)).body()
    with pytest.raises(ValueError):
        calendar.EventSpec("x", SPEC.start, SPEC.end, (40321,)).body()


def test_upsert_creates_when_absent():
    t = FakeTransport([Response(404), json_response(200, {"id": "e"})])
    assert _client(t).upsert("eeeee", SPEC) == "created"
    assert t.calls[1][0] == "POST"
    assert json.loads(t.calls[1][3] or b"{}")["id"] == "eeeee"
    assert "%40" in t.calls[1][1]  # the calendar id is quoted, not passed raw


def test_upsert_unchanged_writes_nothing():
    current = {
        **SPEC.body(),
        "start": {"dateTime": "2026-10-28T16:00:00+01:00"},
        "end": {"dateTime": "2026-10-28T16:30:00+01:00"},
        "status": "confirmed",
    }
    t = FakeTransport([json_response(200, current)])
    assert _client(t).upsert("eeeee", SPEC) == "unchanged"
    assert len(t.calls) == 1


def test_upsert_updates_on_difference():
    current = {**SPEC.body(), "summary": "otro"}
    t = FakeTransport([json_response(200, current), json_response(200, {})])
    assert _client(t).upsert("eeeee", SPEC) == "updated"
    assert t.calls[1][0] == "PATCH"  # spec 003 T007: a field alfabeta does not own survives
    assert json.loads(t.calls[1][3] or b"{}")["status"] == "confirmed"


def test_upsert_conflict_on_insert_revives_the_id():
    t = FakeTransport([Response(404), Response(409), json_response(200, {})])
    assert _client(t).upsert("eeeee", SPEC) == "updated"
    assert [c[0] for c in t.calls] == ["GET", "POST", "PATCH"]


def test_delete_absent_is_fine():
    _client(FakeTransport([Response(410)])).delete("eeeee")


# --- spec 003 T007: the private property, the listing of owned events, PATCH ---

OWNED = calendar.EventSpec(
    "Entrega · Mates · Ficha inventada",
    "2026-11-04T12:00:00",
    "2026-11-04T12:55:00",
    private=(("alfabeta", "s9"), ("kind", "due"), ("item", "synth-a1")),
)


def test_the_body_carries_the_private_property_and_a_changed_kind_is_a_difference():
    body = OWNED.body()
    assert body["extendedProperties"] == {"private": {"alfabeta": "s9", "kind": "due", "item": "synth-a1"}}
    assert "extendedProperties" not in SPEC.body()  # the probe's event has none
    other = calendar.EventSpec(
        OWNED.summary, OWNED.start, OWNED.end, private=(("alfabeta", "s9"), ("kind", "posted"), ("item", "synth-a1"))
    )
    assert calendar.owned_fields(OWNED.body()) != calendar.owned_fields(other.body())
    assert calendar.owned_fields(OWNED.body()) == calendar.owned_fields(
        {**OWNED.body(), "colorId": "5", "start": {"dateTime": "2026-11-04T12:00:00+01:00"}}
    )
    # The same instant written in another zone is the same start.
    assert calendar.owned_fields(OWNED.body()) == calendar.owned_fields(
        {
            **OWNED.body(),
            "start": {"dateTime": "2026-11-04T06:00:00-05:00"},
            "end": {"dateTime": "2026-11-04T11:55:00Z"},
        }
    )
    assert calendar.local_time({"dateTime": "2026-11-04T11:00:00Z"}) == "2026-11-04T12:00:00"


def test_list_owned_filters_by_the_student_pages_and_never_asks_for_deleted_events():
    from urllib.parse import parse_qs, urlparse

    t = FakeTransport(
        [
            json_response(200, {"items": [{"id": "a"}], "nextPageToken": "p2"}),
            json_response(200, {"items": [{"id": "b"}]}),
        ]
    )
    low, high = "2026-08-01T00:00:00+02:00", "2027-08-02T00:00:00+02:00"
    assert [e["id"] for e in _client(t).list_owned("s9", low, high)] == ["a", "b"]
    first, second = (parse_qs(urlparse(c[1]).query) for c in t.calls)
    assert first == {
        "privateExtendedProperty": ["alfabeta=s9"],
        "singleEvents": ["true"],
        "maxResults": ["2500"],
        "timeMin": [low],
        "timeMax": [high],
        "timeZone": ["Europe/Madrid"],  # times come back in Madrid, whatever the calendar's own zone
    }
    assert second["pageToken"] == ["p2"] and "showDeleted" not in second
    assert all(c[0] == "GET" for c in t.calls)


def test_list_events_without_a_filter_lists_every_event_of_the_window():
    from urllib.parse import parse_qs, urlparse

    t = FakeTransport([json_response(200, {"items": []})])
    assert _client(t).list_events("2026-08-01T00:00:00+02:00", "2027-08-02T00:00:00+02:00") == []
    assert "privateExtendedProperty" not in parse_qs(urlparse(t.calls[0][1]).query)


def test_update_patches_the_owned_fields_only():
    t = FakeTransport([json_response(200, {})])
    _client(t).update("eeeee", OWNED)
    method, _, _, body = t.calls[0]
    assert method == "PATCH"
    assert sorted(json.loads(body or b"{}")) == [
        "description",
        "end",
        "extendedProperties",
        "reminders",
        "start",
        "status",
        "summary",
    ]
