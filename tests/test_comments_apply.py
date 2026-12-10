"""Comments from a capture to their files in the base folder (spec 011 US1, SC-001, SC-003; tasks T008, T012-T015).

The sandbox's invented class, with comments planted in its capture as a keyed read writes them:
initials and a hash, never a name. Every initial and text below is invented.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Any

import pytest

from tests.test_plan_apply_us1 import TOPIC, Box, cli

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

PERSON = {"teacher": "a" * 64, "student": "b" * 64, "mate": "c" * 64}
TEXTS = ("Revisad el apartado 3 inventado.", "Ya lo he corregido, inventado.", "¿Entra la página 40 inventada?")
NO_TOPIC = "2026-2027/FyQ/20261022 - No topic/classroom"


def _row(cid: str, who: str, text: str, date: str, **flags: Any) -> dict[str, Any]:
    initials = {"teacher": "PIN", "student": "AEP", "mate": "CFU"}[who]
    return {
        "id": cid,
        "initials": initials,
        "person": PERSON[who],
        "is_student": who == "student",
        "is_author": who == "teacher",
        "date_text": date,
        "text": text,
        **flags,
    }


def _plant(capture: dict[str, Any]) -> None:
    items = {i["id"]: i for i in capture["items"]}
    items["synth-20"]["detail"]["comments"] = {
        "private": {
            "count": 2,
            "whole": True,
            "rows": [_row("k1", "teacher", TEXTS[0], "20 oct"), _row("k2", "student", TEXTS[1], "Ayer")],
        },
        "class": {"count": 1, "whole": True, "rows": [_row("k3", "mate", TEXTS[2], "21 oct")]},
    }
    posts = {p["id"]: p for p in capture["stream"]}
    posts["synth-30"]["comments"] = {
        "class": {"count": 1, "whole": True, "rows": [_row("k4", "mate", "Gracias, inventado.", "10:00")]}
    }
    capture["damaged_names"] = 0


@pytest.fixture
def box(tmp_path: Path) -> Iterator[Box]:
    b = Box(tmp_path / "box")
    assert cli(b.home, "sandbox", "prepare").returncode == 0
    b.take()
    yield b
    b.release()


def _run(box: Box) -> tuple[dict[str, object], str]:
    assert box("sandbox", "stage", "--student", "sample", "--captures").returncode == 0
    [staged] = list((box.home / "downloads").glob("alfabeta-capture-*synth-1-*.json"))
    capture = json.loads(staged.read_text())
    _plant(capture)
    staged.write_text(json.dumps(capture, ensure_ascii=False))
    assert box("download", "collect", "--student", "sample").returncode == 0
    planned = box("classroom", "plan", "--student", "sample")
    assert planned.returncode == 0, planned.stderr
    assert box("sandbox", "stage", "--student", "sample", "--batch", "0").returncode == 0
    box("download", "collect", "--student", "sample")
    return box.apply()


def test_comments_land_beside_their_item_and_announcement_and_nothing_else_moves(box: Box, tmp_path: Path):
    plain = Box(tmp_path / "plain")
    assert cli(plain.home, "sandbox", "prepare").returncode == 0
    plain.take()
    plain.collect_and_plan()
    plain.apply()
    without = plain.files()
    plain.release()

    _, summary = _run(box)
    files = box.files()
    folder = f"{TOPIC}/20261006 - Ficha inventada de mezclas"
    note = (box.base / folder / "comentarios.md").read_text()
    assert note == (
        "# Comentarios\n"
        "\n## Comentarios de la clase\n"
        f"\n### 21/10/2026 · compañero CFU\n\n> {TEXTS[2]}\n"
        "\n## Comentarios privados\n"
        f"\n### 20/10/2026 · profesor PIN\n\n> {TEXTS[0]}\n"
        f"\n### 26/10/2026 · alumno\n\n> {TEXTS[1]}\n"
    )
    [aside] = [f for f in files if f.startswith(NO_TOPIC) and f.endswith(" - comentarios.md")]
    assert "Gracias, inventado." in (box.base / aside).read_text()
    # Two comments files, and every other file where a run without comments puts it.
    assert sorted(set(files) - set(without)) == sorted([f"{folder}/comentarios.md", aside])
    assert set(without) <= set(files)
    assert "comments: 4 new, 0 changed, 0 withdrawn" in summary


def test_no_text_initials_or_hash_reaches_the_log_or_the_printed_lines(box: Box):
    result, summary = _run(box)
    line = json.loads((box.data / "log.jsonl").read_text().splitlines()[-1])
    assert line["comments"] == {
        "read": 4,
        "new": 4,
        "changed": 0,
        "withdrawn": 0,
        "unread": 0,
        "damaged_names": 0,
        "unfiled": 0,
    }
    # The sandbox's student has no Claude key: nothing is sent, and the comments wait (spec 011 FR-010).
    waiting = line["interpretation"]
    assert (waiting["calls"], waiting["waiting"]) == (0, 4) and waiting["ended"]
    assert "comments waiting to be interpreted: 4" in summary
    printed = json.dumps(result, ensure_ascii=False) + summary + (box.data / "log.jsonl").read_text()
    for secret in (*TEXTS, "PIN", "CFU", "AEP", *PERSON.values()):
        assert secret not in printed, secret


def test_a_second_apply_with_nothing_new_rewrites_nothing(box: Box):
    _run(box)
    files = box.files()
    again, _ = box.apply()
    assert (again["added"], again["changed"]) == (0, 0) and box.files() == files


def _read_in(box: Box, *cids: str) -> None:
    """Keep, for each comment, the fact an interpretation would (the sandbox's student has no Claude key)."""
    path = box.data / "state.json"
    kept = json.loads(path.read_text())
    for cid in cids:
        record = kept["comments"][cid]
        record["interpreted"] = {
            "hash": hashlib.sha256(record["versions"][-1]["text"].encode()).hexdigest(),
            "on": "2026-10-26",
            "by_teacher": record["role"] == "teacher",
            "facts": [{"kind": "notice", "date": None, "moved": False, "sentence": f"Dato {cid}."}],
        }
    path.write_text(json.dumps(kept))


def test_a_topic_s_item_gets_its_class_comments_clarifications_and_nothing_else_does(box: Box):
    _run(box)
    before = box.files()
    _read_in(box, "k1", "k2", "k3", "k4")  # k1 and k2 are private; k4's announcement has no topic
    box.apply()
    note = f"{TOPIC}/20261006 - Ficha inventada de mezclas/aclaraciones de los comentarios.md"
    after = box.files()
    assert set(after) - set(before) == {note}
    assert (box.base / note).read_text().splitlines()[2:] == [
        "- 21/10/2026 · Un compañero dice: Dato k3. Classroom no lo confirma."
    ]
    again, _ = box.apply()
    assert (again["added"], again["changed"]) == (0, 0) and box.files() == after


def test_the_clarifications_go_with_their_comment_unless_the_family_edited_them(box: Box):
    _run(box)
    note = box.base / f"{TOPIC}/20261006 - Ficha inventada de mezclas/aclaraciones de los comentarios.md"
    path = box.data / "state.json"

    def silence() -> None:
        kept = json.loads(path.read_text())
        kept["comments"]["k3"]["interpreted"] = None
        path.write_text(json.dumps(kept))

    _read_in(box, "k3")
    box.apply()
    assert note.is_file()
    silence()
    box.apply()
    assert not note.exists()
    _read_in(box, "k3")
    box.apply()
    note.write_text(note.read_text() + "De la familia.\n")
    silence()
    box.apply()
    assert "De la familia." in note.read_text()
    kept = json.loads(path.read_text())
    assert not [k for k in kept["replicas"] if k.endswith("#clarifications")]  # it no longer counts as alfabeta's


def test_a_note_whose_name_another_took_is_not_taken_away(box: Box):
    """Two items whose notes swap names: the one that moves does not unlink what now holds its old one."""
    _run(box)
    _read_in(box, "k3")
    box.apply()
    note = f"{TOPIC}/20261006 - Ficha inventada de mezclas/aclaraciones de los comentarios.md"
    path = box.data / "state.json"
    kept = json.loads(path.read_text())
    [key] = [k for k in kept["replicas"] if k.endswith("#clarifications")]
    other = box.base / f"{TOPIC}/de otro.md"
    other.write_text("La nota de otro elemento.\n")
    kept["replicas"][key]["path"] = f"{TOPIC}/de otro.md"
    path.write_text(json.dumps(kept))
    box.apply()
    assert other.read_text() == "La nota de otro elemento.\n" and (box.base / note).is_file()
