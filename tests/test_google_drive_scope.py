"""No Drive call leaves the alfabeta folder (spec 004 FR-009a, T023). Every id is invented."""

from __future__ import annotations

import inspect
import json
import logging
import urllib.parse
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from alfabeta.google.drive import FOLDER, DriveError, OutsideFolderError, ScopedDrive
from tests.conftest import FakeTransport, json_response

if TYPE_CHECKING:
    from collections.abc import Callable

    from alfabeta.google.transport import Response

OUTSIDE = "fuera-1"


def folder(item_id: str, parent: str, name: str = "carpeta") -> dict[str, Any]:
    return {"id": item_id, "name": name, "mimeType": FOLDER, "parents": [parent]}


def file(item_id: str, parent: str, name: str = "ficha.pdf") -> dict[str, Any]:
    return {"id": item_id, "name": name, "mimeType": "application/pdf", "parents": [parent], "size": "3"}


def listing(*items: dict[str, Any]) -> Response:
    return json_response(200, {"files": list(items)})


def tree_responses() -> list[Response]:
    """Resolve «alfabeta», then list it (a topic and a file), then list the topic (one file)."""
    return [
        listing(folder("raiz", "root", "alfabeta")),
        listing(folder("tema-1", "raiz", "Tema 01"), file("ficha-0", "raiz")),
        listing(file("ficha-1", "tema-1")),
    ]


def opened(tmp_path: Path) -> tuple[ScopedDrive, FakeTransport]:
    t = FakeTransport(tree_responses())
    drive = ScopedDrive.open(t, "acceso", "alfabeta", tmp_path / "drive.json")
    assert not t.responses
    return drive, t


# Each public method, called with an id outside the tree. A new public method must be added here.
CALLS: dict[str, Callable[[ScopedDrive], object]] = {
    "children": lambda d: d.children(OUTSIDE),
    "get": lambda d: d.get(OUTSIDE),
    "create_folder": lambda d: d.create_folder(OUTSIDE, "nueva"),
    "upload": lambda d: d.upload(OUTSIDE, "a.pdf", b"abc", "application/pdf"),
    "update": lambda d: d.update(OUTSIDE, b"abc", "application/pdf"),
    "content": lambda d: d.content(OUTSIDE),
    "head_revision": lambda d: d.head_revision(OUTSIDE),
    "ancestors": lambda d: d.ancestors(OUTSIDE),
    "lookup": lambda d: d.lookup(OUTSIDE, "state.json"),
    "listing": lambda d: d.listing(OUTSIDE),
    "listed": lambda d: d.listed(OUTSIDE),
    "made_for": lambda d: d.made_for(OUTSIDE, {"alfabeta_for": "foto-1"}),
    "share_reader": lambda d: d.share_reader(OUTSIDE, "familia@example.com"),
    "share_writer": lambda d: d.share_writer(OUTSIDE, "familia@example.com"),
    "export": lambda d: d.export(OUTSIDE),
    "trash_backup": lambda d: d.trash_backup(OUTSIDE),
    "convert": lambda d: d.convert(OUTSIDE, "tema-1", "application/vnd.google-apps.document", {"alfabeta_for": "x"}),
}
# These take no id, or only answer: the feed drops what is outside instead of refusing (tests below).
NO_ID = {"contains", "items", "relist", "start_page_token", "changes"}


def test_every_public_method_is_in_the_table():
    public = {
        name
        for name, _ in inspect.getmembers(ScopedDrive, inspect.isfunction)
        if not name.startswith("_") and name not in NO_ID
    }
    assert len(public) >= 5, "the sweep found too few methods to mean anything"
    assert public == set(CALLS)


@pytest.mark.parametrize("name", sorted(CALLS))
def test_an_outside_id_is_refused_before_any_request(tmp_path: Path, name: str):
    drive, t = opened(tmp_path)
    before = len(t.calls)
    with pytest.raises(OutsideFolderError):
        CALLS[name](drive)
    assert len(t.calls) == before


def test_positive_control_inside_ids_are_accepted(tmp_path: Path):
    drive, t = opened(tmp_path)
    assert [f.id for f in drive.children("raiz")] == ["tema-1", "ficha-0"]  # by name: «Tema 01» < «ficha.pdf»
    assert len(t.calls) == 3  # children() reads this run's listing, it sends nothing
    assert drive.contains("ficha-1")
    assert not drive.contains(OUTSIDE)
    t.responses.append(json_response(200, file("ficha-1", "tema-1")))
    assert drive.get("ficha-1").id == "ficha-1"


def test_the_allowlist_is_rebuilt_on_every_run(tmp_path: Path):
    first, _ = opened(tmp_path)
    assert json.loads((tmp_path / "drive.json").read_text()) == {"root_id": "raiz", "root_path": "alfabeta"}
    # The next run reads the cached root and lists again; a file added in between is now inside.
    t = FakeTransport(
        [
            json_response(200, folder("raiz", "root", "alfabeta")),
            listing(folder("tema-1", "raiz", "Tema 01")),
            listing(file("ficha-1", "tema-1"), file("ficha-2", "tema-1")),
        ]
    )
    second = ScopedDrive.open(t, "acceso", "alfabeta", tmp_path / "drive.json")
    assert t.calls[0][0] == "GET" and "/files/raiz?" in t.calls[0][1]
    assert second.contains("ficha-2") and not first.contains("ficha-2")
    assert not second.contains("ficha-0")  # gone from Drive, gone from the allowlist


def test_a_trashed_root_fails_the_run(tmp_path: Path):
    (tmp_path / "drive.json").write_text(json.dumps({"root_id": "raiz", "root_path": "alfabeta"}))
    t = FakeTransport([json_response(200, {**folder("raiz", "root", "alfabeta"), "trashed": True})])
    with pytest.raises(DriveError, match="trash"):
        ScopedDrive.open(t, "acceso", "alfabeta", tmp_path / "drive.json")


def test_a_changed_root_path_is_resolved_again_not_taken_from_the_cache(tmp_path: Path):
    # The cache names a wider folder than the configuration now does: it must not be trusted.
    (tmp_path / "drive.json").write_text(json.dumps({"root_id": "familia", "root_path": "Familia"}))
    t = FakeTransport(tree_responses())
    drive = ScopedDrive.open(t, "acceso", "alfabeta", tmp_path / "drive.json")
    assert drive.root.id == "raiz"
    assert "name+%3D+%27alfabeta%27" in t.calls[0][1]
    assert not drive.contains("familia")
    assert json.loads((tmp_path / "drive.json").read_text())["root_id"] == "raiz"


def test_a_listing_follows_every_page(tmp_path: Path):
    t = FakeTransport(
        [
            listing(folder("raiz", "root", "alfabeta")),
            json_response(200, {"files": [file("ficha-a", "raiz")], "nextPageToken": "p2"}),
            listing(file("ficha-b", "raiz")),
        ]
    )
    drive = ScopedDrive.open(t, "acceso", "alfabeta", tmp_path / "drive.json")
    assert "pageToken=p2" in t.calls[2][1]
    assert drive.contains("ficha-a") and drive.contains("ficha-b")


@pytest.mark.parametrize("found", [0, 2])
def test_the_root_must_resolve_to_exactly_one_folder(tmp_path: Path, found: int):
    items = [folder(f"raiz-{n}", "root", "alfabeta") for n in range(found)]
    with pytest.raises(DriveError, match=f"found {found}"):
        ScopedDrive.open(FakeTransport([listing(*items)]), "acceso", "alfabeta", tmp_path / "drive.json")
    assert not (tmp_path / "drive.json").exists()


def test_a_nested_root_walks_its_path_and_quotes_names(tmp_path: Path):
    t = FakeTransport(
        [
            listing(folder("familia", "root", "Familia d'Ana")),
            listing(folder("raiz", "familia", "alfabeta")),
            listing(),
        ]
    )
    drive = ScopedDrive.open(t, "acceso", "Familia d'Ana/alfabeta", tmp_path / "drive.json")
    assert drive.root.id == "raiz"
    assert "d%5C%27Ana" in t.calls[0][1]  # the quote is escaped inside the query


# --- the root-only open of the owner's refresh (spec 005 T044, research R14) -----------------------


def cached(tmp_path: Path) -> Path:
    cache = tmp_path / "drive.json"
    cache.write_text(json.dumps({"root_id": "raiz", "root_path": "alfabeta"}, indent=1) + "\n")
    return cache


def test_the_root_only_open_reads_the_cached_root_and_lists_nothing(tmp_path: Path):
    t = FakeTransport([json_response(200, folder("raiz", "root", "alfabeta"))])
    drive = ScopedDrive.open_root(t, "acceso", "alfabeta", cached(tmp_path))
    assert len(t.calls) == 1  # one GET of the root by id; no `in parents` listing at all
    method, url, _, _ = t.calls[0]
    assert method == "GET" and "/files/raiz?" in url and "parents" not in urllib.parse.unquote(url.split("?")[0])
    assert drive.root.id == "raiz" and drive.items() == []


def test_the_root_only_open_still_refuses_what_it_has_not_found(tmp_path: Path):
    t = FakeTransport([json_response(200, folder("raiz", "root", "alfabeta"))])
    drive = ScopedDrive.open_root(t, "acceso", "alfabeta", cached(tmp_path))
    with pytest.raises(OutsideFolderError):
        drive.content("ficha-1")  # inside Drive's alfabeta folder, but not looked up: not allowed yet
    assert len(t.calls) == 1
    t.responses += [listing(file("ficha-1", "raiz", "state.json")), json_response(200, {"headRevisionId": "r1"})]
    found = drive.lookup("raiz", "state.json")
    assert found is not None and drive.head_revision("ficha-1") == "r1"  # a look-up joins the allowlist


def test_the_root_only_open_without_a_cache_resolves_the_path_and_caches_it(tmp_path: Path):
    t = FakeTransport([listing(folder("raiz", "root", "alfabeta"))])
    drive = ScopedDrive.open_root(t, "acceso", "alfabeta", tmp_path / "drive.json")
    assert drive.root.id == "raiz" and len(t.calls) == 1
    assert json.loads((tmp_path / "drive.json").read_text()) == {"root_id": "raiz", "root_path": "alfabeta"}


def test_the_root_only_open_refuses_a_trashed_root(tmp_path: Path):
    t = FakeTransport([json_response(200, {**folder("raiz", "root", "alfabeta"), "trashed": True})])
    with pytest.raises(DriveError, match="trash"):
        ScopedDrive.open_root(t, "acceso", "alfabeta", cached(tmp_path))


# --- the change feed (spec 005 T006) -------------------------------------------------------------

FIXTURES = Path(__file__).parent / "fixtures" / "notes"


def page(name: str) -> Response:
    return json_response(200, json.loads((FIXTURES / name).read_text()))


def test_the_feed_keeps_inside_and_recorded_changes_only(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    drive, t = opened(tmp_path)
    t.responses.append(page("changes-mixed.json"))
    with caplog.at_level("DEBUG"):
        logging.getLogger("alfabeta.google.drive").debug("control")  # caplog does see this module's logger
        kept, cursor = drive.changes("200", frozenset({"ficha-1"}))
    assert "control" in caplog.text
    assert [(c.file_id, c.left) for c in kept] == [("foto-1", False), ("ficha-1", True)]
    assert cursor == "201"
    assert drive.contains("foto-1") and not drive.contains("ficha-1")
    assert "fuera" not in caplog.text and "FUERA" not in caplog.text
    assert "fields=nextPageToken" in t.calls[-1][1] and "restrictToMyDrive=true" in t.calls[-1][1]


def test_the_feed_asks_for_a_files_properties_and_keeps_them(tmp_path: Path):
    """A change alfabeta wrote is told from the family's by a property: a change without it reads as theirs."""
    drive, t = opened(tmp_path)
    changed = {
        "name": "a.md",
        "mimeType": "text/markdown",
        "parents": ["raiz"],
        "md5Checksum": "m",
        "trashed": False,
        "properties": {"alfabeta_written": "m"},
    }
    t.responses.append(
        json_response(200, {"changes": [{"fileId": "a", "removed": False, "file": changed}], "newStartPageToken": "9"})
    )
    drive.changes("8", frozenset())
    asked = urllib.parse.parse_qs(urllib.parse.urlsplit(t.calls[-1][1]).query)["fields"][0]
    assert "properties" in asked.split("file(", 1)[1]
    assert drive.listed("a").prop("alfabeta_written") == "m"


def test_a_folder_that_joins_is_listed_whole_once(tmp_path: Path):
    drive, t = opened(tmp_path)
    moved_in = {"name": "Tema 02", "mimeType": FOLDER, "parents": ["raiz"], "trashed": False}
    t.responses += [
        json_response(
            200, {"changes": [{"fileId": "tema-2", "removed": False, "file": moved_in}], "newStartPageToken": "9"}
        ),
        listing(file("ficha-2", "tema-2")),
    ]
    kept, _ = drive.changes("8", frozenset())
    assert [c.file_id for c in kept] == ["tema-2", "ficha-2"]
    assert drive.contains("ficha-2")


def test_a_recorded_folder_that_leaves_takes_its_recorded_files_with_it(tmp_path: Path):
    drive, t = opened(tmp_path)
    t.responses.append(
        json_response(200, {"changes": [{"fileId": "tema-1", "removed": True}], "newStartPageToken": "9"})
    )
    kept, _ = drive.changes("8", frozenset({"ficha-1"}))
    assert [(c.file_id, c.left) for c in kept] == [("ficha-1", True)]
    assert not drive.contains("tema-1") and not drive.contains("ficha-1")


def test_the_feed_follows_every_page_and_returns_the_new_start(tmp_path: Path):
    drive, t = opened(tmp_path)
    t.responses += [
        json_response(200, {"changes": [], "nextPageToken": "8b"}),
        json_response(200, {"changes": [], "newStartPageToken": "9"}),
    ]
    assert drive.changes("8", frozenset()) == ([], "9")
    assert "pageToken=8b" in t.calls[-1][1]


def test_ancestors_name_the_path_below_the_root(tmp_path: Path):
    drive, _ = opened(tmp_path)
    assert [f.id for f in drive.ancestors("ficha-1")] == ["tema-1"]
    assert drive.ancestors("tema-1") == []


def test_lookup_asks_drive_now_and_joins_the_answer(tmp_path: Path):
    drive, t = opened(tmp_path)
    t.responses.append(listing(file("nuevo-1", "tema-1", "state.json")))
    found = drive.lookup("tema-1", "state.json")
    assert found is not None and found.id == "nuevo-1"
    assert drive.contains("nuevo-1")
    assert "name+%3D+%27state.json%27" in t.calls[-1][1]


def test_a_change_to_the_root_itself_keeps_the_tree(tmp_path: Path):
    drive, t = opened(tmp_path)
    renamed = {"name": "alfabeta (compartida)", "mimeType": FOLDER, "parents": ["mi-unidad"], "trashed": False}
    t.responses.append(
        json_response(
            200,
            {
                "changes": [{"fileId": "raiz", "removed": False, "file": renamed}, {"changeType": "drive"}],
                "newStartPageToken": "9",
            },
        )
    )
    assert drive.changes("8", frozenset({"ficha-1"})) == ([], "9")
    assert drive.contains("ficha-1")


def test_a_trashed_root_in_the_feed_fails_the_run(tmp_path: Path):
    drive, t = opened(tmp_path)
    trashed = {"name": "alfabeta", "mimeType": FOLDER, "parents": ["mi-unidad"], "trashed": True}
    t.responses.append(json_response(200, {"changes": [{"fileId": "raiz", "removed": False, "file": trashed}]}))
    with pytest.raises(DriveError, match="trash"):
        drive.changes("8", frozenset())


def test_two_items_with_one_name_are_an_error_not_a_guess(tmp_path: Path):
    drive, t = opened(tmp_path)
    t.responses.append(listing(file("a", "tema-1", "state.json"), file("b", "tema-1", "state.json")))
    with pytest.raises(DriveError, match="more than one"):
        drive.lookup("tema-1", "state.json")


def test_listing_one_folder_asks_one_query_and_joins_the_allowlist(tmp_path: Path):
    # The Mac's sync lists `reports/` alone (spec 005 T036): a look-up, then that folder, never the tree.
    t = FakeTransport([json_response(200, folder("raiz", "root", "alfabeta"))])
    drive = ScopedDrive.open_root(t, "acceso", "alfabeta", cached(tmp_path))
    with pytest.raises(OutsideFolderError):
        drive.listing("informes")  # not found yet: refused before any request
    t.responses += [listing(folder("informes", "raiz", "reports"))]
    reports = drive.lookup("raiz", "reports")
    assert reports is not None
    t.responses += [
        listing(
            file("inf-2", "informes", "Informe 20261029-0815.md"), file("inf-1", "informes", "Informe 20261028-1605.md")
        )
    ]
    found = drive.listing("informes")
    assert [f.name for f in found] == ["Informe 20261028-1605.md", "Informe 20261029-0815.md"]
    assert len(t.calls) == 3 and drive.contains("inf-1")
    q = urllib.parse.parse_qs(urllib.parse.urlparse(t.calls[-1][1]).query)["q"][0]
    assert q == "'informes' in parents and trashed = false"


def sent_metadata(body: bytes | None) -> object:
    """The JSON part of a multipart upload."""
    assert body is not None
    return json.loads(body.split(b"\r\n\r\n", 1)[1].split(b"\r\n--", 1)[0])


def test_an_update_renames_in_the_same_request_as_its_content(tmp_path: Path):
    # A page's PDF loses the student's mark when alfabeta writes a correction (spec 005 FR-008, #241).
    drive, t = opened(tmp_path)
    done = {**file("ficha-1", "tema-1", "ficha.pdf"), "md5Checksum": "900150983cd24fb0d6963f7d28e17f72"}
    t.responses += [json_response(200, done), json_response(200, done)]
    made = drive.update("ficha-1", b"abc", "application/pdf", {"alfabeta_for": "foto-1"}, name="ficha.pdf")
    assert made.name == "ficha.pdf" and drive.listed("ficha-1").name == "ficha.pdf"
    method, url, _, body = t.calls[-1]
    assert method == "PATCH" and "/upload/" in url
    assert sent_metadata(body) == {"properties": {"alfabeta_for": "foto-1"}, "name": "ficha.pdf"}
    drive.update("ficha-1", b"abc", "application/pdf")
    assert sent_metadata(t.calls[-1][3]) == {}  # no name: the file keeps the one it has
