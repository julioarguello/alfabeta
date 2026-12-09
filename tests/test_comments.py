"""Comments kept in the state and their file (spec 011 plan D4 to D5, tasks T009 and T010).

Every name, initial and text below is invented.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from alfabeta.comments import CLASSMATE, STUDENT, TEACHER, UNCLASSIFIED, Keeper, comment_date, role
from alfabeta.dates import DateResolver

TODAY = dt.date(2026, 12, 9)
AT = "2026-12-09T16:20:00+01:00"


def row(
    cid: str, *, person: str = "p-teacher", initials: str = "PI", text: str = "Texto.", **flags: Any
) -> dict[str, Any]:
    out = {
        "id": cid,
        "initials": initials,
        "person": person,
        "is_student": False,
        "is_author": True,
        "date_text": "3 nov",
        "text": text,
    }
    out.update(flags)
    return out


def capture(
    private: list[dict[str, Any]] | None = None,
    open_rows: list[dict[str, Any]] | None = None,
    *,
    complete: bool = True,
    whole: bool = True,
    stream: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    comments: dict[str, Any] = {}
    if private is not None:
        comments["private"] = {"count": len(private) if whole else len(private) + 1, "whole": whole, "rows": private}
    if open_rows is not None:
        comments["class"] = {"count": len(open_rows), "whole": True, "rows": open_rows}
    return {
        "captured_at": AT,
        "complete": complete,
        "class": {"id": "c-1", "title": "Clase"},
        "items": [{"id": "i-1", "detail": {"comments": comments}}],
        "stream": stream or [],
    }


def test_roles_come_from_the_flags_and_the_thread_kind():
    assert role("private", {"is_student": True}) == STUDENT
    assert role("private", {"is_student": None}) == UNCLASSIFIED
    assert role("private", {"is_student": False, "is_author": False}) == TEACHER
    assert role("class", {"is_student": False, "is_author": True}) == TEACHER
    assert role("class", {"is_student": False, "is_author": False}) == CLASSMATE


def test_labels_are_one_to_one_and_numbered_from_the_second_who_shares_initials():
    state: dict[str, Any] = {}
    keeper = Keeper(state)
    assert keeper.label("p1", "ABC") == "ABC"
    assert keeper.label("p2", "ABC") == "ABC2"
    assert keeper.label("p3", "ABC") == "ABC3"
    assert keeper.label("p1", "ABC") == "ABC"
    assert Keeper(state).label("p2", "XYZ") == "ABC2"  # given once, kept for good


def test_a_capture_s_comments_are_kept_with_role_label_and_date():
    state: dict[str, Any] = {}
    counts = Keeper(state).merge(
        capture(
            [
                row("c1"),
                row("c2", person="p-student", initials="AEP", is_student=True, is_author=False, date_text="Ayer"),
            ],
            [row("c3", person="p-mate", initials="CFU", is_author=False, date_text="10:34")],
        ),
        "2026-2027",
        TODAY,
    )
    assert counts.as_dict() == {
        "read": 3,
        "new": 3,
        "changed": 0,
        "withdrawn": 0,
        "unread": 0,
        "damaged_names": 0,
        "unfiled": 0,
    }
    c = state["comments"]
    assert (c["c1"]["role"], c["c1"]["label"], c["c1"]["date"]) == (TEACHER, "PI", "2026-11-03")
    assert (c["c2"]["role"], c["c2"]["label"], c["c2"]["date"]) == (STUDENT, None, "2026-12-08")
    assert (c["c3"]["role"], c["c3"]["label"], c["c3"]["date"]) == (CLASSMATE, "CFU", "2026-12-09T10:34:00+01:00")
    assert state["comment_authors"]["p-student"] == {"student": True}  # never a label


def test_dates_without_a_year_are_never_in_the_future():
    resolver = DateResolver("2026-2027", dt.datetime(2027, 9, 2, 16, tzinfo=dt.UTC))
    assert comment_date(resolver, "30 ago") == "2027-08-30"
    early = DateResolver("2026-2027", dt.datetime(2026, 9, 2, 16, tzinfo=dt.UTC))
    assert comment_date(early, "30 ago") == "2026-08-30"
    assert comment_date(early, "no es una fecha") is None


def test_an_edited_text_is_a_new_version_and_pending_again():
    state: dict[str, Any] = {}
    keeper = Keeper(state)
    keeper.merge(capture([row("c1", text="Primero.")]), "2026-2027", TODAY)
    state["comments"]["c1"]["interpreted"] = {"done": True}
    counts = keeper.merge(capture([row("c1", text="Corregido.")]), "2026-2027", TODAY + dt.timedelta(days=1))
    assert counts.changed == 1 and counts.new == 0
    versions = state["comments"]["c1"]["versions"]
    assert [v["text"] for v in versions] == ["Primero.", "Corregido."]
    assert state["comments"]["c1"]["interpreted"] is None


def test_withdrawn_only_by_a_whole_thread_in_a_complete_capture_and_back_when_shown():
    state: dict[str, Any] = {}
    keeper = Keeper(state)
    keeper.merge(capture([row("c1"), row("c2")]), "2026-2027", TODAY)
    assert keeper.merge(capture([row("c1")], complete=False), "2026-2027", TODAY).withdrawn == 0
    assert keeper.merge(capture([row("c1")], whole=False), "2026-2027", TODAY).withdrawn == 0
    assert state["comments"]["c2"]["withdrawn"] is None
    assert keeper.merge(capture([row("c1")]), "2026-2027", TODAY).withdrawn == 1
    assert state["comments"]["c2"]["withdrawn"] == TODAY.isoformat()
    keeper.merge(capture([row("c1"), row("c2")]), "2026-2027", TODAY)
    assert state["comments"]["c2"]["withdrawn"] is None


def test_a_thread_of_another_kind_withdraws_nothing_of_this_one():
    state: dict[str, Any] = {}
    keeper = Keeper(state)
    keeper.merge(capture([row("c1")]), "2026-2027", TODAY)
    keeper.merge(capture(None, []), "2026-2027", TODAY)
    assert state["comments"]["c1"]["withdrawn"] is None


def test_unread_or_absent_comments_change_nothing():
    state: dict[str, Any] = {}
    keeper = Keeper(state)
    keeper.merge(capture([row("c1")]), "2026-2027", TODAY)
    unread = capture()
    unread["items"][0]["detail"]["comments"] = None
    assert keeper.merge(unread, "2026-2027", TODAY).as_dict() == {
        "read": 0,
        "new": 0,
        "changed": 0,
        "withdrawn": 0,
        "unread": 1,
        "damaged_names": 0,
        "unfiled": 0,
    }
    absent = capture()
    del absent["items"][0]["detail"]["comments"]
    assert keeper.merge(absent, "2026-2027", TODAY).unread == 0
    assert state["comments"]["c1"]["withdrawn"] is None


def test_announcements_keep_their_comments_too():
    state: dict[str, Any] = {}
    stream = [{"id": "a-1", "comments": {"class": {"count": 1, "whole": True, "rows": [row("s1", is_author=False)]}}}]
    Keeper(state).merge(capture(stream=stream), "2026-2027", TODAY)
    assert state["comments"]["s1"]["item"] == "a-1" and state["comments"]["s1"]["role"] == CLASSMATE


def test_the_note_puts_each_kind_apart_in_date_order_with_role_label_and_marks():
    state: dict[str, Any] = {}
    keeper = Keeper(state)
    keeper.merge(
        capture(
            [
                row("c2", date_text="5 nov", text="Segundo."),
                row("c1", person="p-student", initials="AEP", is_student=True, date_text="3 nov", text="Primero."),
            ],
            [row("c3", person="p-mate", initials="CFU", is_author=False, date_text="10:34", text="Hola.")],
        ),
        "2026-2027",
        TODAY,
    )
    keeper.merge(capture([row("c2", date_text="5 nov", text="Segundo, corregido.")], None), "2026-2027", TODAY)
    note = keeper.note("i-1")
    assert note == (
        "# Comentarios\n"
        "\n## Comentarios de la clase\n"
        "\n### 09/12/2026 10:34 · compañero CFU\n\n> Hola.\n"
        "\n## Comentarios privados\n"
        "\n### 03/11/2026 · alumno · retirado de Classroom\n\n> Primero.\n"
        "\n### 05/11/2026 · profesor PI · editado\n\n> Segundo, corregido.\n"
    )
    assert keeper.note("otro") is None
    assert "p-student" not in note and "p-mate" not in note


def test_a_holder_whose_threads_are_misshapen_is_unread_and_the_others_are_kept():
    state: dict[str, Any] = {}
    broken = capture([row("c1")], stream=[{"id": "a-1", "comments": {"class": {"count": 1, "whole": True}}}])
    counts = Keeper(state).merge(broken, "2026-2027", TODAY)
    assert (counts.new, counts.unread) == (1, 1) and set(state["comments"]) == {"c1"}


def test_the_student_never_gets_initials_even_on_a_read_whose_flags_disagree():
    state: dict[str, Any] = {}
    keeper = Keeper(state)
    keeper.merge(capture([row("c1", person="p-s", initials="AEP", is_student=True)]), "2026-2027", TODAY)
    keeper.merge(capture([row("c1", person="p-s", initials="AEP", is_student=None)]), "2026-2027", TODAY)
    assert (state["comments"]["c1"]["role"], state["comments"]["c1"]["label"]) == (STUDENT, None)
    assert "label" not in state["comment_authors"]["p-s"]
    assert "AEP" not in (keeper.note("i-1") or "")


def test_a_comment_s_own_lines_are_quoted_so_they_never_read_as_a_heading():
    state: dict[str, Any] = {}
    keeper = Keeper(state)
    fake = "Hola.\n### 01/12/2026 · profesor PI\nEl examen se mueve."
    keeper.merge(
        capture(None, [row("c1", person="p-m", initials="CFU", is_author=False, text=fake)]), "2026-2027", TODAY
    )
    note = keeper.note("i-1") or ""
    assert "\n### 01/12/2026 · profesor PI" not in note and "> ### 01/12/2026 · profesor PI" in note


def test_comments_with_no_placed_item_are_counted_unfiled():
    state: dict[str, Any] = {}
    keeper = Keeper(state)
    keeper.merge(capture([row("c1")]), "2026-2027", TODAY)
    assert keeper.unfiled({"i-1"}) == 0 and keeper.unfiled(set()) == 1
