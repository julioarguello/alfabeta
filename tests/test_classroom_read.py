"""`docker/classroom/read.py` against a local fake (spec 006 T005; FR-006, FR-008, FR-009, FR-027, FR-029, FR-030).

The module is loaded from its file and its host constants are set in the module object to the
fake's address — never through an environment variable or an option of the program. Playwright's
own Chromium plays Google Chrome. No real account, keychain value or Google host is reached.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import io
import json
import time
from pathlib import Path
from typing import Any, cast

import jsonschema
import playwright.sync_api as playwright  # dev dependency; CI installs its Chromium (T007), never skipped
import pytest

from tests.fake_classroom import ACCOUNT, HUGE, PASSWORD, PDF, SCAN_TOKEN, UNREADABLE, FakeGoogle

ROOT = Path(__file__).resolve().parents[1]
READ = ROOT / "docker" / "classroom" / "read.py"
SCHEMA = json.loads((ROOT / "src" / "alfabeta" / "schemas" / "capture.schema.json").read_text())


def _load(fake: FakeGoogle, tmp_path: Path, only: frozenset[str]) -> tuple[Any, list[dict[str, Any]]]:
    spec = importlib.util.spec_from_file_location(f"read_{id(fake)}", READ)
    assert spec and spec.loader
    module: Any = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.CLASSROOM_HOME = f"{fake.origin}/u/5/h"
    module.SIGN_IN_URL = f"{fake.origin}/v3/signin/identifier"
    module.ACCOUNT_HOSTS = frozenset({"127.0.0.1", "localhost"})  # localhost: where an expired session lands
    module.CLASSROOM_HOSTS = frozenset({"127.0.0.1"})
    module.REDIRECT_HOSTS = frozenset()
    module.EXTRACTOR = ROOT / "skills" / "classroom-sync" / "scripts" / "extract.js"
    module.PROFILE = tmp_path / "profile"
    module.OUT = tmp_path / "out"
    module.DOWNLOADS = tmp_path / "downloads"
    module.CHANNEL = None
    module.IGNORE_DEFAULT_ARGS = []
    module.PACE = 0.0
    module.ACCOUNT_WAIT_SECONDS = 0
    module.LIST_PAUSE_MS = 100
    module.ONLY = only
    module.FORM_HOSTS = frozenset({"forms.invalid"})
    module.DRIVE_DOWNLOAD = f"{fake.other_origin}/download"
    module.DOCS_ORIGIN = fake.other_origin
    events: list[dict[str, Any]] = []
    module.emit = events.append
    return module, events


def _read(
    mode: str,
    tmp_path: Path,
    request: dict[str, Any],
    only: frozenset[str] = frozenset({"none"}),
    seed: Any = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], FakeGoogle]:
    with FakeGoogle(mode) as fake:
        module, events = _load(fake, tmp_path, only)
        if seed:
            seed(module, fake)
        end: dict[str, Any] = module.run({"run": "run0000000000001", "account": ACCOUNT, **request})
        return end, events, fake


SIGN_IN = {"password": PASSWORD, "signin": True}


def _no_secret(events: list[dict[str, Any]], end: dict[str, Any], tmp_path: Path) -> None:
    text = json.dumps(events, ensure_ascii=False) + json.dumps(end, ensure_ascii=False)
    out = tmp_path / "out"
    captures: list[Path] = sorted(out.glob("*.json")) if out.exists() else []
    for path in captures:
        text += path.read_text()
    assert PASSWORD not in text and ACCOUNT not in text


def test_signs_in_reads_and_writes_valid_captures(tmp_path: Path) -> None:
    end, events, fake = _read("ok", tmp_path, SIGN_IN, only=frozenset({"synth-71"}))
    assert end["outcome"] == "ok" and end["classes"] == {"read": 1, "failed": 0}, end
    assert fake.password_attempts == 1
    captures = sorted((tmp_path / "out").glob("alfabeta-capture-run0000000000001-*.json"))
    assert len(captures) == 2
    for path in captures:
        data = json.loads(path.read_text())
        jsonschema.validate(data, SCHEMA)
        if data["type"] == "class":
            assert data["complete"] is True and data["items"]
    # The guard, each count on its own: the planted press, form submit, form host, and two frames
    # (a page outside FR-007's pages, a third-party one); the outside page never reaches the server.
    blocked = end["blocked"]
    assert blocked.get("presses", 0) >= 1 and blocked.get("form_submits", 0) >= 1 and blocked.get("form_hosts", 0) >= 1
    assert blocked.get("frames", 0) >= 2
    assert "/u/5/outside" not in fake.served
    # The sign-in pages are logged by host and path only.
    pages = [e for e in events if e["event"] == "signin_page"]
    assert pages and all("?" not in e["path"] for e in pages)
    # And every document the sign-in loaded, once each: its pages and the redirect after the password
    # (`/v3/signin/check` to Classroom), by route or redirect (T017). A host not Google's — the home's
    # planted frames, when they load before the sign-in ends — has no path in the log.
    noted = [e for e in events if e["event"] == "signin_load"]
    loads = {(e["host"], e["path"], e["main_frame"], e["via"], e["allowed"]) for e in noted}
    assert ("127.0.0.1", "/v3/signin/identifier", True, "route", True) in loads
    assert ("127.0.0.1", "/v3/signin/check", True, "route", True) in loads
    assert ("127.0.0.1", "/u/5/h", True, "redirect", True) in loads  # where the check redirects
    assert all("?" not in path for _, path, _, _, _ in loads) and len(loads) == len(noted)
    assert all(path == "" for host, path, _, _, _ in loads if host not in ("127.0.0.1", "localhost"))
    # Only while signing in: none after the sign-in's result.
    after = [e["event"] for e in events].index("signin")
    assert not [e for e in events[after:] if e["event"] == "signin_load"]
    _no_secret(events, end, tmp_path)


def test_a_topic_past_10_items_is_read_whole_and_the_only_press_let_through_is_its_button(tmp_path: Path) -> None:
    # #288: the extractor presses «Ver más publicaciones»; the page's own press is still cancelled.
    end, _, _ = _read("more", tmp_path, SIGN_IN, only=frozenset({"synth-71"}))
    assert end["outcome"] == "ok" and end["classes"] == {"read": 1, "failed": 0}, end
    (path,) = [p for p in (tmp_path / "out").glob("*.json") if json.loads(p.read_text())["type"] == "class"]
    data = json.loads(path.read_text())
    assert data["complete"] is True
    assert len([i for i in data["items"] if i["topic"] == "t-more"]) == 12
    # Two presses: this topic's, and the saved page's own topic of 10 (2026-10-25), which brings none.
    assert end["blocked"].get("more_presses") == 2
    assert end["blocked"].get("presses", 0) >= 2  # the home page's planted press and this page's own
    # Had this page's own press gone through, its handler would have added a row: it is not there.
    assert not [i for i in data["items"] if i["title"] == "Si se ve, el guard falló"]


@pytest.mark.parametrize("mode", ["long_stream", "boxed_stream"])
def test_the_stream_is_read_past_its_first_load(tmp_path: Path, mode: str) -> None:
    # #293: the stream loads older posts when scrolled to its bottom, in the hidden frame too, whether
    # its document or a box inside it is what scrolls.
    end, _, _ = _read(mode, tmp_path, SIGN_IN, only=frozenset({"synth-71"}))
    assert end["outcome"] == "ok" and end["classes"] == {"read": 1, "failed": 0}, end
    (path,) = [p for p in (tmp_path / "out").glob("*.json") if json.loads(p.read_text())["type"] == "class"]
    data = json.loads(path.read_text())
    older = sorted(int(s["id"]) for s in data["stream"] if 8200 <= int(s["id"]) < 8300)
    assert older == list(range(8200, 8211)) and data["complete"] is True


def test_the_guard_lets_through_the_extractors_button_only() -> None:
    # The same button the extractor presses (its MORE_BUTTON), and nothing in the guard wider than it.
    module = _production()
    source = (ROOT / "skills" / "classroom-sync" / "scripts" / "extract.js").read_text()
    assert f"const MORE_BUTTON = '{module.MORE_BUTTON}';" in source
    assert "!e.isTrusted" in module.GUARD_JS and "/t\\/all$/" in module.GUARD_JS


def test_a_live_profile_reads_without_signing_in(tmp_path: Path) -> None:
    def seed(module: Any, fake: FakeGoogle) -> None:
        with playwright.sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(str(module.PROFILE), headless=True)
            ctx.add_cookies([{"name": "fakesid", "value": "ok", "url": fake.origin, "expires": time.time() + 3600}])
            ctx.close()

    end, events, fake = _read("ok", tmp_path, {"password": None, "signin": False}, seed=seed)
    assert end["outcome"] == "ok" and end["classes"] == {"read": 0, "failed": 0} and fake.password_attempts == 0
    assert not [e for e in events if e["event"] == "typed"]


def test_no_session_and_sign_in_forbidden_is_session_expired_with_nothing_typed(tmp_path: Path) -> None:
    end, events, fake = _read("ok", tmp_path, {"password": None, "signin": False})
    assert end["reason"] == "session_expired" and end["outcome"] == "stopped"
    assert fake.password_attempts == 0 and not [e for e in events if e["event"] == "typed"]


def test_no_password_when_a_sign_in_is_needed(tmp_path: Path) -> None:
    end, _, fake = _read("ok", tmp_path, {"password": None, "signin": True})
    assert end["reason"] == "no_password" and fake.password_attempts == 0


def test_cookies_are_cleared_so_no_account_chooser_shows(tmp_path: Path) -> None:
    def seed(module: Any, fake: FakeGoogle) -> None:
        with playwright.sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(str(module.PROFILE), headless=True)
            ctx.add_cookies([{"name": "fakestale", "value": "1", "url": fake.origin, "expires": time.time() + 3600}])
            ctx.close()

    end, events, _ = _read("ok", tmp_path, SIGN_IN, seed=seed)
    assert end["outcome"] == "ok", end
    assert not [e for e in events if e["event"] == "signin_page" and "chooser" in e["path"]]


@pytest.mark.parametrize(
    ("mode", "code", "typed"),
    [
        ("captcha", "challenge", ["account"]),
        ("rejected", "rejected", ["account"]),
        ("second_factor", "second_factor", ["account", "password"]),
        ("other_sign_in", "other_sign_in", ["account"]),
    ],
)
def test_a_check_stops_the_sign_in_and_nothing_is_typed_past_it(
    tmp_path: Path, mode: str, code: str, typed: list[str]
) -> None:
    end, events, _ = _read(mode, tmp_path, SIGN_IN)
    assert end["reason"] == code and end["outcome"] == "stopped", end
    if mode == "other_sign_in":
        assert end["blocked"].get("pages", 0) >= 1  # the sign-in's guard refused the other site's page
    assert [e["field"] for e in events if e["event"] == "typed"] == typed
    _no_secret(events, end, tmp_path)


def test_a_wrong_password_is_tried_once(tmp_path: Path) -> None:
    end, events, fake = _read("ok", tmp_path, {"password": "otra-inventada", "signin": True})
    assert end["reason"] == "wrong_password" and fake.password_attempts == 1
    assert "otra-inventada" not in json.dumps(events)


def test_another_account_is_session_expired_with_nothing_read(tmp_path: Path) -> None:
    end, events, _ = _read("other_account", tmp_path, SIGN_IN)
    assert end["reason"] == "session_expired" and end["classes"] == {"read": 0, "failed": 0}
    assert {"event": "account", "result": "other_account"} in events
    assert not list((tmp_path / "out").glob("*.json")) if (tmp_path / "out").exists() else True


def test_an_unreadable_class_stops_alone(tmp_path: Path) -> None:
    end, events, _ = _read("ok", tmp_path, SIGN_IN, only=frozenset({UNREADABLE, "synth-71"}))
    assert end["outcome"] == "partial" and end["reason"] == "unexpected_ui", end
    assert end["classes"] == {"read": 1, "failed": 1}
    stops = [e for e in events if e["event"] == "class" and e["type"] == "stop"]
    assert [e["reason"] for e in stops] == ["unexpected_ui"]


def test_a_session_ending_midway_keeps_the_classes_read(tmp_path: Path) -> None:
    end, _, _ = _read("expire_mid", tmp_path, SIGN_IN, only=frozenset({"synth-71", "synth-74", "synth-75"}))
    assert end["outcome"] == "partial" and end["reason"] == "session_expired", end
    assert end["classes"]["read"] == 1


def test_the_browser_runs_in_madrid_and_spanish(tmp_path: Path) -> None:
    _, events, _ = _read("ok", tmp_path, {"password": None, "signin": False})
    browser = next(e for e in events if e["event"] == "browser")
    assert browser["timezone"] == "Europe/Madrid" and browser["locale"] == "es-ES"
    # 07:00Z in January and 06:00Z in July are both 08:00 in Madrid (winter and summer time).
    assert browser["winter"] == "08:00" and browser["summer"] == "08:00"


def test_a_fill_that_fails_leaks_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    end, events, _ = _read("readonly", tmp_path, SIGN_IN)
    assert end["reason"] == "challenge"
    out = capsys.readouterr()
    assert PASSWORD not in out.out + out.err + json.dumps(events, ensure_ascii=False)


def test_a_redirect_outside_breaks_the_read(tmp_path: Path) -> None:
    end, _, _ = _read("redirect", tmp_path, SIGN_IN, only=frozenset({"synth-71"}))
    assert end["blocked"].get("redirects", 0) >= 1
    assert end["outcome"] == "stopped" and end["reason"] == "unexpected_ui"


def _main(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, line: str) -> tuple[int, list[dict[str, Any]]]:
    with FakeGoogle("ok") as fake:
        module, events = _load(fake, tmp_path, frozenset({"none"}))
        monkeypatch.setattr("sys.stdin", io.StringIO(line))
        return module.main(), events


def test_main_reads_one_line_and_ends_with_a_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    request = json.dumps({"run": "run0000000000001", "account": ACCOUNT, "password": None, "signin": False})
    code, events = _main(tmp_path, monkeypatch, request + "\n")
    assert code == 1 and events[-1]["event"] == "end" and events[-1]["reason"] == "session_expired"


@pytest.mark.parametrize("line", ["not json\n", '{"account": "alumno@example.test"}\n', '{"run": "r"}\n'])
def test_main_refuses_a_bad_request_without_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    code, events = _main(tmp_path, monkeypatch, line)
    stopped = {"event": "end", "outcome": "stopped", "reason": "unexpected_ui", "classes": {"read": 0, "failed": 0}}
    assert code == 1 and events[-1] == stopped
    assert "Traceback" not in capsys.readouterr().err


def test_a_redirect_during_a_class_drops_it_and_stops_the_read(tmp_path: Path) -> None:
    end, events, _ = _read("redirect_in_class", tmp_path, SIGN_IN, only=frozenset({"synth-71", "synth-75"}))
    assert end["outcome"] == "stopped" and end["reason"] == "unexpected_ui", end
    assert end["classes"]["read"] == 0 and end["blocked"].get("redirects", 0) >= 1
    assert not list((tmp_path / "out").glob("*-synth-71-*.json"))  # the breaching class is not kept
    redirects = [e for e in events if e["event"] == "redirect"]
    assert redirects and all("?" not in e["path"] for e in redirects)


def _live(*origins: str) -> Any:
    """A seed that leaves a live session in the profile, its cookie on each origin named."""

    def seed(module: Any, fake: FakeGoogle) -> None:
        with playwright.sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(str(module.PROFILE), headless=True)
            for origin in origins:
                url = getattr(fake, origin)
                ctx.add_cookies([{"name": "fakesid", "value": "ok", "url": url, "expires": time.time() + 3600}])
            ctx.close()

    return seed


def _want(item: str, file_id: str, name: str, url: str | None = None) -> dict[str, Any]:
    return {
        "item": item,
        "attachment": file_id,
        "url": url or f"{{drive}}?id={file_id}&export=download&authuser=5",
        "expected_name": name,
    }


def _fetch(
    tmp_path: Path,
    wanted: list[dict[str, Any]],
    seed: Any = None,
    request: dict[str, Any] | None = None,
    mode: str = "ok",
    **constants: Any,
) -> tuple[dict[str, Any], list[dict[str, Any]], FakeGoogle]:
    with FakeGoogle(mode) as fake:
        module, events = _load(fake, tmp_path, frozenset({"none"}))
        for name, value in constants.items():
            setattr(module, name, value)
        (seed or _live("origin", "other_origin"))(module, fake)
        for w in wanted:
            w["url"] = w["url"].replace("{drive}", module.DRIVE_DOWNLOAD).replace("{docs}", module.DOCS_ORIGIN)
        base = {"run": "run0000000000001", "account": ACCOUNT, "password": None, "signin": False}
        end: dict[str, Any] = module.run(base | (request or {}) | {"fetch": wanted})
        return end, events, fake


def _inbox(tmp_path: Path, item: str, file_id: str, name: str) -> Path:
    return tmp_path / "out" / "inbox" / f"{item}__{file_id}" / name


def test_listed_attachments_are_fetched_into_the_inbox(tmp_path: Path) -> None:
    wanted = [
        _want("i1", "f-pdf", "Tema 3.pdf"),
        _want("i2", "f-hop", "Ejercicios.pdf"),  # a redirect within R4's host is followed
        _want("i3", "doc-1", "Apuntes.pdf", "{docs}/document/d/doc-1/export?format=pdf&authuser=5"),
    ]
    end, events, fake = _fetch(tmp_path, wanted)
    assert end["outcome"] == "ok" and end["attachments"] == {"brought": 3, "not_brought": 0, "refused": 0}, end
    assert _inbox(tmp_path, "i1", "f-pdf", "Tema 3.pdf").read_bytes() == PDF
    assert _inbox(tmp_path, "i2", "f-hop", "Ejercicios.pdf").read_bytes() == PDF
    assert _inbox(tmp_path, "i3", "doc-1", "Apuntes.pdf").read_bytes() == PDF
    assert fake.password_attempts == 0 and not [e for e in events if e["event"] == "typed"]
    assert fake.heads and set(fake.heads) == {"/download"}  # no HEAD on the export's hosts (#300)
    _no_secret(events, end, tmp_path)


def test_an_unlisted_file_a_non_r4_route_or_a_bad_name_is_refused_before_its_request(tmp_path: Path) -> None:
    wanted = [
        _want("i1", "f-pdf", "a.pdf", "{drive}?id=f-other&export=download&authuser=5"),  # not its own id
        _want("i2", "f-pdf", "a.pdf", "http://third.invalid/download?id=f-pdf&export=download"),
        _want("i3", "f-pdf", "a.pdf", "https://docs.google.com/forms/d/f-pdf/viewform"),
        _want("i4", "quiz", "a.pdf", "{docs}/forms/d/quiz/export"),
        _want("i5", "f-pdf", "../fuera.pdf"),
        _want("i/6", "f-pdf", "a.pdf"),
    ]
    end, events, fake = _fetch(tmp_path, wanted)
    assert end["attachments"] == {"brought": 0, "not_brought": 0, "refused": 6}, end
    assert "/download" not in fake.served and not any("/forms/" in path for path in fake.served)
    assert not (tmp_path / "out" / "inbox").exists() and not (tmp_path / "fuera.pdf").exists()
    assert [e["why"] for e in events if e["event"] == "attachment"] == ["route"] * 4 + ["name"] * 2


def test_a_redirect_to_another_host_is_refused_and_logged_by_host_only(tmp_path: Path) -> None:
    end, events, _ = _fetch(tmp_path, [_want("i1", "f-away", "a.pdf")])
    assert end["attachments"]["refused"] == 1
    assert {"event": "attachment", "result": "refused", "why": "host", "host": "third.invalid"} in events


def test_a_page_or_a_missing_file_is_not_brought_and_not_retried(tmp_path: Path) -> None:
    end, events, fake = _fetch(tmp_path, [_want("i1", "f-html", "a.pdf"), _want("i2", "f-gone", "b.pdf")])
    assert end["outcome"] == "ok" and end["attachments"] == {"brought": 0, "not_brought": 2, "refused": 0}
    assert [e["why"] for e in events if e["event"] == "attachment"] == ["html", "status_404"]
    assert fake.served.count("/download") == 2


def test_drive_s_virus_scan_warning_is_confirmed_once_and_the_file_brought(tmp_path: Path) -> None:
    # A Drive file too large to scan answers a warning page whose `download-form` confirms the download
    # (S10h, 2026-11-27): sent back once, by an address built from its hidden inputs, it brings the file;
    # the page's token is never written to an event (#298).
    end, events, fake = _fetch(tmp_path, [_want("i1", "f-scan", "Vídeo.mp4"), _want("i2", "f-pdf", "b.pdf")])
    assert end["outcome"] == "ok" and end["attachments"] == {"brought": 2, "not_brought": 0, "refused": 0}, end
    assert _inbox(tmp_path, "i1", "f-scan", "Vídeo.mp4").read_bytes() == PDF
    assert fake.served.count("/download") == 3
    assert SCAN_TOKEN not in json.dumps(events) + json.dumps(end)


@pytest.mark.parametrize(
    ("file_id", "asked"),
    [
        ("f-scan-loop", 2),  # its confirmation answers the warning again: one confirmation per file
        ("f-scan-other", 1),  # the form names another file
        ("f-scan-away", 1),  # the form is sent to another host
        ("f-scan-two", 1),  # two forms: which one is the confirmation is not known
        ("f-scan-twice", 1),  # an input given twice
        ("f-scan-post", 1),  # a POST is never sent
        ("f-scan-view", 1),  # not a download
        ("f-scan-extra", 1),  # an input the warning was not measured with
        ("f-scan-big", 1),  # over the warning's cap: not read for a form
    ],
)
def test_a_warning_page_that_is_not_this_file_s_confirmation_is_not_brought(
    tmp_path: Path, file_id: str, asked: int
) -> None:
    end, events, fake = _fetch(tmp_path, [_want("i1", file_id, "Vídeo.mp4")])
    assert end["outcome"] == "ok" and end["attachments"] == {"brought": 0, "not_brought": 1, "refused": 0}, end
    assert [e["why"] for e in events if e["event"] == "attachment"] == ["html"]
    assert fake.served.count("/download") == asked
    assert not (tmp_path / "out" / "inbox" / f"i1__{file_id}").exists()


def test_a_warning_on_the_docs_export_is_not_confirmed(tmp_path: Path) -> None:
    # Only Drive's download path answers the warning that is confirmed; the same page elsewhere is a page.
    wanted = [_want("i1", "f-scan", "Apuntes.pdf", "{docs}/document/d/f-scan/export?format=pdf&authuser=5")]
    end, events, fake = _fetch(tmp_path, wanted)
    assert end["attachments"] == {"brought": 0, "not_brought": 1, "refused": 0}, end
    assert [e["why"] for e in events if e["event"] == "attachment"] == ["html"]
    assert "/download" not in fake.served


def test_a_download_host_without_its_cookie_is_answered_by_the_live_session(tmp_path: Path) -> None:
    # Classroom's session lives, the download host has no cookie of its own: as Google's export did on
    # 2026-11-24 (S10c), it sends the request to the sign-in's /ServiceLogin, which redirects back and
    # sets it. Followed once, nothing typed; the next file already has the cookie (#290).
    wanted = [_want("i1", "doc-1", "Apuntes.pdf", "{docs}/document/d/doc-1/export?format=pdf&authuser=5")]
    wanted += [_want("i2", "f-pdf", "b.pdf")]
    end, events, fake = _fetch(tmp_path, wanted, seed=_live("origin"))
    assert end["outcome"] == "ok" and end["reason"] is None, end
    assert end["attachments"] == {"brought": 2, "not_brought": 0, "refused": 0}, end
    assert _inbox(tmp_path, "i1", "doc-1", "Apuntes.pdf").read_bytes() == PDF
    assert _inbox(tmp_path, "i2", "f-pdf", "b.pdf").read_bytes() == PDF
    assert fake.service_logins == 1 and "/content/doc-1" in fake.served
    assert fake.password_attempts == 0 and not [e for e in events if e["event"] == "typed"]


@pytest.mark.parametrize("name", ["a.pdf", "inicio.html"])
def test_a_sign_in_page_on_a_download_is_an_expired_session_whatever_the_file_name(tmp_path: Path, name: str) -> None:
    # Classroom still opens, but the sign-in will not answer for the download host: its page ends the
    # pass, and is never saved as the file, not even under a name that says it is a page.
    wanted = [_want("i1", "f-pdf", name), _want("i2", "f-pdf", "b.pdf")]
    end, events, fake = _fetch(tmp_path, wanted, seed=_live("origin"), mode="sso_refused")
    assert end["outcome"] == "stopped" and end["reason"] == "session_expired"
    assert end["attachments"] == {"brought": 0, "not_brought": 2, "refused": 0}
    assert fake.served.count("/download") == 1 and fake.service_logins == 1
    assert not (tmp_path / "out" / "inbox").exists()
    assert fake.password_attempts == 0 and not [e for e in events if e["event"] == "typed"]


@pytest.mark.parametrize("file_id", ["f-signin", "f-userinfo"])
def test_a_hop_to_the_sign_in_other_than_its_service_login_is_an_expired_session(tmp_path: Path, file_id: str) -> None:
    # Only the sign-in's /ServiceLogin, with no credentials in the address, is followed: any other
    # hop there ends the pass before its request, and nothing is typed.
    wanted = [_want("i1", file_id, "a.pdf"), _want("i2", "f-pdf", "b.pdf")]
    end, events, fake = _fetch(tmp_path, wanted)
    assert end["outcome"] == "stopped" and end["reason"] == "session_expired"
    assert fake.service_logins == 0 and "/v3/signin/identifier" not in fake.served
    assert fake.served.count("/download") == 1
    assert fake.password_attempts == 0 and not [e for e in events if e["event"] == "typed"]


def test_a_second_sign_in_hop_for_one_file_is_an_expired_session(tmp_path: Path) -> None:
    # The sign-in redirects back but the host still has no cookie: /ServiceLogin is followed once per
    # file, so its second answer is the session not answering, not a loop.
    wanted = [_want("i1", "f-pdf", "a.pdf"), _want("i2", "f-pdf", "b.pdf")]
    end, _, fake = _fetch(tmp_path, wanted, seed=_live("origin"), mode="sso_no_cookie")
    assert end["outcome"] == "stopped" and end["reason"] == "session_expired"
    assert end["attachments"] == {"brought": 0, "not_brought": 2, "refused": 0}
    assert fake.service_logins == 1 and fake.served.count("/download") == 2


@pytest.mark.parametrize(
    ("url", "follows"),
    [
        ("https://doc-08-14-docstext.googleusercontent.com/export/abc/def", True),
        ("https://doc-0g-7k-slides.googleusercontent.com/export/abc", True),
        ("http://doc-08-14-docstext.googleusercontent.com/export/abc", False),  # another scheme
        ("https://doc-08-14-sheets.googleusercontent.com/export/abc", False),  # not measured yet
        ("https://doc-08-14-docstext.googleusercontent.com.evil.invalid/x", False),
        ("https://lh3.googleusercontent.com/x", False),
        ("https://accounts.google.com/ServiceLogin", False),
    ],
)
def test_only_the_measured_content_hosts_are_followed(tmp_path: Path, url: str, follows: bool) -> None:
    spec = importlib.util.spec_from_file_location("read_hosts", READ)
    assert spec and spec.loader
    module: Any = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.fetch_may_follow(url, "https") is follows


def test_the_attachments_pass_never_signs_in(tmp_path: Path) -> None:
    def no_session(module: Any, fake: FakeGoogle) -> None:
        pass

    end, events, fake = _fetch(tmp_path, [_want("i1", "f-pdf", "a.pdf")], seed=no_session, request=SIGN_IN)
    assert end["reason"] == "session_expired" and fake.password_attempts == 0
    assert not [e for e in events if e["event"] == "typed"] and "/download" not in fake.served


class ModuleContainer:
    """`ReadContainer` that runs this very `read.py` in-process against the fake, both passes."""

    def __init__(self, module: Any) -> None:
        self.module = module
        self.requests: list[dict[str, Any]] = []

    def available(self) -> bool:
        return True

    def ensure_image(self) -> str:
        return "in-process"

    def memory(self, image: str) -> None:
        return None  # not read: the read goes on

    def run(self, image: str, request: dict[str, Any], profile: Path, out: Path, on_event: Any) -> dict[str, Any]:
        self.requests.append({k: v for k, v in request.items() if k != "password"})
        self.module.PROFILE, self.module.OUT, self.module.emit = profile, out, on_event
        return cast("dict[str, Any]", self.module.run(dict(request)))


def test_refresh_places_what_the_real_read_fetched(tmp_path: Path) -> None:
    from alfabeta import state
    from alfabeta.classroom import refresh
    from tests.test_classroom_refresh import FakeNotifier, FakeSteps, FakeStore

    with FakeGoogle("ok") as fake:
        module, _ = _load(fake, tmp_path, frozenset({"none"}))  # the class list alone: fast
        data = tmp_path / "home" / "s9" / "data"
        module.PROFILE = data / "classroom-profile"
        _live("origin", "other_origin")(module, fake)
        url = f"{module.DRIVE_DOWNLOAD}?id=f-pdf&export=download&authuser=5"
        wanted = {"item": "synth-71-i1", "attachment": "f-pdf", "url": url, "expected_name": "Tema 3.pdf"}
        steps = FakeSteps(downloads=[wanted | {"batch": 0, "why": "new"}])
        reader = ModuleContainer(module)
        cfg = refresh.RefreshConfig("s9", ACCOUNT, True, data, 5)
        deps = refresh.Deps(reader, FakeStore(), FakeNotifier(), steps, dt.date(2026, 11, 18), False, "command")
        result = refresh.refresh(cfg, state.Lock(tmp_path / "home", data), deps, None)
    assert result["outcome"] == "ok", result
    assert result["capture"]["attachments"] == {"brought": 1, "not_brought": 0, "refused": 0}
    assert (data / "inbox" / "synth-71-i1__f-pdf" / "Tema 3.pdf").read_bytes() == PDF
    assert [r.get("fetch") is not None for r in reader.requests] == [False, True]
    assert sorted(p.name for p in (data / refresh.HANDOVER).iterdir())[0].startswith("alfabeta-capture-")


def test_a_body_over_the_limit_is_not_brought(tmp_path: Path) -> None:
    # Declared too large to Drive's HEAD, too large with nothing declared, and declared too large by an
    # export, which is sent no HEAD.
    wanted = [
        _want("i1", "f-pdf", "a.pdf"),
        _want("i2", "f-nolen", "b.pdf"),
        _want("i3", "doc-1", "c.pdf", "{docs}/document/d/doc-1/export?format=pdf&authuser=5"),
    ]
    end, events, _ = _fetch(tmp_path, wanted, FETCH_MAX_BYTES=5, LARGE_MAX_BYTES=5)
    assert end["attachments"]["not_brought"] == 3
    assert [e["why"] for e in events if e["event"] == "attachment"] == ["too_large"] * 3
    assert not (tmp_path / "out" / "inbox").exists() or not list((tmp_path / "out" / "inbox").rglob("*.pdf"))


def _attachment_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in e.items() if k != "event"} for e in events if e["event"] == "attachment"]


def _left_nothing(tmp_path: Path, item: str, file_id: str) -> None:
    assert not (tmp_path / "out" / "inbox" / f"{item}__{file_id}").exists()
    assert not list((tmp_path / "out" / "inbox").glob(".part-*")) if (tmp_path / "out" / "inbox").exists() else True


def test_a_file_drive_declares_over_the_limit_is_brought_by_a_download_after_the_others(tmp_path: Path) -> None:
    # #300: the request context would hold the whole answer before any check, so it never GETs a file
    # the HEAD declares over its cap; Chrome's own download writes it to disk, after every other file.
    wanted = [_want("i1", "f-huge", "clase.mp4"), _want("i2", "f-pdf", "a.pdf")]
    end, events, fake = _fetch(tmp_path, wanted, FETCH_MAX_BYTES=10_000)
    assert end["outcome"] == "ok" and end["attachments"] == {"brought": 2, "not_brought": 0, "refused": 0}, end
    assert _attachment_events(events) == [
        {"result": "brought", "why": None},
        {"result": "brought", "why": None, "large": True},
    ]
    assert fake.got == ["f-pdf", "f-huge"]  # the second is Chrome's, last
    assert _inbox(tmp_path, "i1", "f-huge", "clase.mp4").read_bytes() == HUGE
    assert not list((tmp_path / "downloads").iterdir())  # Chrome's copy is not kept
    assert not end["blocked"].get("downloads") and not end["blocked"].get("redirects"), end


def test_a_large_file_behind_the_warning_is_confirmed_again_and_downloaded(tmp_path: Path) -> None:
    # The warning is asked for again when its turn comes (its confirmation is not kept), and the
    # confirmed address is the one Chrome loads.
    end, events, fake = _fetch(tmp_path, [_want("i1", "f-scan-huge", "clase.mp4")], FETCH_MAX_BYTES=10_000)
    assert end["attachments"] == {"brought": 1, "not_brought": 0, "refused": 0}, end
    assert fake.got == ["f-scan-huge"] * 3
    assert _inbox(tmp_path, "i1", "f-scan-huge", "clase.mp4").read_bytes() == HUGE
    assert SCAN_TOKEN not in json.dumps(events) + json.dumps(end)


@pytest.mark.parametrize(
    ("file_id", "constants", "large"),
    [
        ("f-huge", {"LARGE_MAX_BYTES": 10_000}, True),  # over what is downloaded at all
        ("f-huge-page", {}, False),  # a page that large is not read for anything
    ],
)
def test_a_file_too_large_even_to_download_is_never_asked_for(
    tmp_path: Path, file_id: str, constants: dict[str, Any], large: bool
) -> None:
    end, events, fake = _fetch(tmp_path, [_want("i1", file_id, "clase.mp4")], FETCH_MAX_BYTES=10_000, **constants)
    assert end["attachments"] == {"brought": 0, "not_brought": 1, "refused": 0}, end
    expected: dict[str, Any] = {"result": "not_brought", "why": "too_large"} | ({"large": True} if large else {})
    assert _attachment_events(events) == [expected]
    assert fake.got == []


def test_the_guard_lets_through_only_the_large_file_s_own_address() -> None:
    module = _production()
    guard = module.Guard()

    class Frame:
        parent_frame: Any = None

    class Request:
        def __init__(self, url: str, kind: str = "document") -> None:
            self.url, self.resource_type, self.frame = url, kind, Frame()

    class Route:
        def __init__(self) -> None:
            self.done = ""

        def continue_(self) -> None:
            self.done = "continued"

        def abort(self) -> None:
            self.done = "aborted"

    address = "https://drive.usercontent.google.com/download?id=f1&export=download&confirm=t"
    cases = [(None, address, "aborted"), (address, address, "continued"), (address, address + "&x=1", "aborted")]
    for allowed, url, done in cases:
        guard.download_url = allowed
        route = Route()
        guard.route(route, Request(url))
        assert route.done == done, (allowed, url)
    route = Route()
    guard.route(route, Request(address, "image"))  # the one address, but not as the tab's page
    assert route.done == "aborted"
    inner = Request(address)
    inner.frame.parent_frame = Frame()  # nor in a frame
    route = Route()
    guard.route(route, inner)
    assert route.done == "aborted"


@pytest.mark.parametrize(
    ("file_id", "constants", "whys"),
    [
        # a server's redirect is followed by Chrome itself: the file it brings is dropped, and counted
        ("f-huge-hop", {}, {"large_redirect"}),
        # no download: Chrome would play it in a page
        ("f-huge-inline", {"LARGE_START_MS": 5_000}, {"large_no_download"}),
        ("f-huge-slow", {"LARGE_STALL_SECONDS": 1, "LARGE_UNTIL_SECONDS": 30}, {"large_stalled"}),
        (
            "f-huge-short",
            {"LARGE_STALL_SECONDS": 1, "LARGE_UNTIL_SECONDS": 30},
            {"large_stalled", "large_failed", "length"},
        ),
        ("f-huge-other", {}, {"length"}),
        ("f-huge", {"LARGE_UNTIL_SECONDS": 0}, {"large_time"}),
    ],
)
def test_a_large_file_that_does_not_download_whole_is_not_brought_and_the_pass_goes_on(
    tmp_path: Path, file_id: str, constants: dict[str, Any], whys: set[str]
) -> None:
    wanted = [_want("i1", file_id, "clase.mp4"), _want("i2", "f-pdf", "a.pdf")]
    end, events, fake = _fetch(tmp_path, wanted, FETCH_MAX_BYTES=10_000, **constants)
    assert end["outcome"] == "ok" and end["attachments"] == {"brought": 1, "not_brought": 1, "refused": 0}, end
    large = [e for e in _attachment_events(events) if e.get("large")]
    assert len(large) == 1 and large[0]["result"] == "not_brought" and large[0]["why"] in whys, events
    _left_nothing(tmp_path, "i1", file_id)
    assert not list((tmp_path / "downloads").iterdir())
    if file_id == "f-huge-hop":
        # Chrome went where the server sent it (the fake's hosts are both sign-in hosts, so the guard's
        # redirect count does not see it here): the event's `why` says so, and nothing of it is kept.
        assert fake.got == ["f-pdf", "f-huge-hop", "f-huge"]
    if file_id == "f-huge":  # past the budget it is not even asked for again
        assert fake.got == ["f-pdf"] and fake.head_ids.count("f-huge") == 1


def test_two_large_files_one_failing_the_other_is_still_brought(tmp_path: Path) -> None:
    wanted = [_want("i1", "f-huge-slow", "a.mp4"), _want("i2", "f-huge", "b.mp4"), _want("i3", "f-pdf", "c.pdf")]
    end, events, _ = _fetch(tmp_path, wanted, FETCH_MAX_BYTES=10_000, LARGE_STALL_SECONDS=1, LARGE_UNTIL_SECONDS=60)
    assert end["attachments"] == {"brought": 2, "not_brought": 1, "refused": 0}, end
    assert _attachment_events(events) == [
        {"result": "brought", "why": None},
        {"result": "not_brought", "why": "large_stalled", "large": True},
        {"result": "brought", "why": None, "large": True},
    ]
    assert _inbox(tmp_path, "i2", "f-huge", "b.mp4").read_bytes() == HUGE
    _left_nothing(tmp_path, "i1", "f-huge-slow")
    assert not list((tmp_path / "downloads").iterdir())


def test_a_session_that_expires_among_the_large_files_counts_them_all(tmp_path: Path) -> None:
    wanted = [_want("i1", "f-huge-expire", "a.mp4"), _want("i2", "f-huge", "b.mp4"), _want("i3", "f-pdf", "c.pdf")]
    end, events, fake = _fetch(tmp_path, wanted, FETCH_MAX_BYTES=10_000)
    assert end["reason"] == "session_expired"
    assert end["attachments"] == {"brought": 1, "not_brought": 2, "refused": 0}, end
    assert _attachment_events(events) == [
        {"result": "brought", "why": None},
        {"result": "not_brought", "why": "session_expired", "large_waiting": 2},
    ]
    assert "f-huge" not in fake.got


def test_an_expired_session_counts_a_large_file_waiting_its_turn(tmp_path: Path) -> None:
    wanted = [_want("i1", "f-huge", "clase.mp4"), _want("i2", "f-signin", "a.pdf"), _want("i3", "f-pdf", "b.pdf")]
    end, events, fake = _fetch(tmp_path, wanted, FETCH_MAX_BYTES=10_000)
    assert end["reason"] == "session_expired"
    assert end["attachments"] == {"brought": 0, "not_brought": 3, "refused": 0}, end
    assert _attachment_events(events) == [{"result": "not_brought", "why": "session_expired", "large_waiting": 1}]
    assert "f-huge" not in fake.got


def test_a_file_under_the_limit_is_brought_after_its_head(tmp_path: Path) -> None:
    end, _, fake = _fetch(tmp_path, [_want("i1", "f-huge", "clase.mp4")], FETCH_MAX_BYTES=len(HUGE))
    assert end["attachments"]["brought"] == 1, end
    assert _inbox(tmp_path, "i1", "f-huge", "clase.mp4").read_bytes() == HUGE and fake.got == ["f-huge"]


def test_a_compressed_body_is_brought_whole(tmp_path: Path) -> None:
    end, _, _ = _fetch(tmp_path, [_want("i1", "f-gzip", "a.pdf")])
    assert end["attachments"]["brought"] == 1, end
    folder = _inbox(tmp_path, "i1", "f-gzip", "a.pdf").parent
    assert (folder / "a.pdf").read_bytes() == PDF * 50 and [p.name for p in folder.iterdir()] == ["a.pdf"]
    assert not list(folder.parent.glob(".part-*"))


def test_a_redirect_that_changes_scheme_is_not_followed(tmp_path: Path) -> None:
    end, events, _ = _fetch(tmp_path, [_want("i1", "f-scheme", "a.pdf")], ACCOUNT_HOSTS=frozenset({"127.0.0.1"}))
    assert end["attachments"]["refused"] == 1
    assert {"event": "attachment", "result": "refused", "why": "host", "host": "localhost"} in events


def _production() -> Any:
    """`read.py` with its own constants, as the image runs it (no fake's hosts)."""
    spec = importlib.util.spec_from_file_location("read_production", READ)
    assert spec and spec.loader
    module: Any = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_sign_in_load_is_logged_without_query_or_token() -> None:
    module = _production()
    path = module.loggable_path(
        "https://accounts.google.com/v3/signin/" + "Ab1_" * 8 + "/x?continue=https://a.invalid#f"
    )
    assert path == "/v3/signin/ID/x"
    assert module.loggable_path("https://accounts.google.es/accounts/SetSID") == "/accounts/SetSID"
    assert module.loggable_path("https://classroom.google.com/u/0/c/Clase123Inventada") == "/u/0/c/ID"
    for personal in ("persona.inventada@colegio.invalid", "persona.inventada%40colegio.invalid", "a+b.c"):
        assert module.loggable_path(f"https://accounts.google.com/u/{personal}/h") == "/u/ID/h"
    assert len(module.loggable_path("https://accounts.google.com/" + "a/" * 100)) == 120


def test_a_sign_in_load_on_another_host_is_logged_by_host_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    # A school's own sign-in or a frame elsewhere: never its address (`kind`'s rule), and only while signing in.
    module = _production()
    events: list[dict[str, Any]] = []
    monkeypatch.setattr(module, "emit", events.append)
    guard = module.Guard()
    guard.note_signin_load("https://sso.colegio.invalid/u/persona.inventada/login?x=1", True, "redirect", False)
    assert events == []  # not signing in
    guard.phase = "signin"
    guard.note_signin_load("https://sso.colegio.invalid/u/persona.inventada/login?x=1", True, "redirect", False)
    guard.note_signin_load("https://sso.colegio.invalid/otra/ruta", True, "redirect", False)  # the same key: once
    guard.note_signin_load("https://accounts.google.com/v3/signin/identifier?hl=es", True, "route", True)
    assert events == [
        {
            "event": "signin_load",
            "host": "sso.colegio.invalid",
            "path": "",
            "main_frame": True,
            "via": "redirect",
            "allowed": False,
        },
        {
            "event": "signin_load",
            "host": "accounts.google.com",
            "path": "/v3/signin/identifier",
            "main_frame": True,
            "via": "route",
            "allowed": True,
        },
    ]


def test_the_measured_setsid_redirect_is_allowed_only_while_signing_in() -> None:
    module = _production()
    guard = module.Guard()
    setsid = "https://accounts.google.es/accounts/SetSID"
    guard.phase = "signin"
    assert guard.allows_document(setsid, True)
    guard.phase = "read"
    assert not guard.allows_document(setsid, True)


class _Frame:
    parent_frame = None


class _Request:
    def __init__(self, url: str) -> None:
        self.url = url
        self.redirected_from = object()
        self.resource_type = "document"
        self.frame = _Frame()


def test_a_redirect_to_an_unknown_host_names_the_host_only() -> None:
    module = _production()
    events: list[dict[str, Any]] = []
    module.emit = events.append
    guard = module.Guard()
    guard.watch(_Request("https://accounts.google.de/accounts/SetSID?continue=x&ssdc=1"))
    assert guard.breached
    assert events == [
        {"event": "redirect", "to": "other", "path": "", "main_frame": True, "host": "accounts.google.de"}
    ]


def test_each_step_says_where_the_read_is(tmp_path: Path) -> None:
    end, events, _ = _read("ok", tmp_path, SIGN_IN, only=frozenset({"synth-71"}))
    steps = [e["event"] for e in events if e["event"] in ("home", "signin_start", "signin", "account", "classes")]
    assert steps == ["home", "signin_start", "signin", "home", "account", "classes"]
    assert [e.get("state") for e in events if e["event"] == "home"] == ["expired", "alive"]
    assert {"event": "account", "result": "ok"} in events
    listed = next(e for e in events if e["event"] == "classes")
    assert listed["to_read"] == 1 and listed["listed"] >= 1
    assert [e for e in events if e["event"] == "class_start"] == [{"event": "class_start", "index": 1, "total": 1}]
    assert end["step"] == "classes"


def test_a_stop_names_its_step(tmp_path: Path) -> None:
    end, _, _ = _read("ok", tmp_path, {"password": None, "signin": False})
    assert end["reason"] == "session_expired" and end["step"] == "home"
    end, _, _ = _read("captcha", tmp_path / "c", SIGN_IN)
    assert end["reason"] == "challenge" and end["step"] == "signin"


def test_a_page_that_names_no_account_stops_at_the_account_check(tmp_path: Path) -> None:
    end, events, _ = _read("no_account", tmp_path, SIGN_IN)
    assert end["reason"] == "unexpected_ui" and end["step"] == "account"
    assert {"event": "account", "result": "none"} in events


def test_a_class_list_painted_late_is_read_again(tmp_path: Path) -> None:
    def slow(module: Any, fake: FakeGoogle) -> None:
        module.LIST_PAUSE_MS = 700  # three more tries: 0.7, 1.4, 2.1 s; the cards come at 1.5 s
        _live("origin")(module, fake)

    with FakeGoogle("slow_list") as fake:
        module, events = _load(fake, tmp_path, frozenset({"none"}))
        slow(module, fake)
        end: dict[str, Any] = module.run(
            {"run": "run0000000000001", "account": ACCOUNT, "password": None, "signin": False}
        )
    assert end["outcome"] == "ok", end
    assert next(e for e in events if e["event"] == "classes")["listed"] >= 1


class _ListingPage:
    """A page whose class list holds one class: enough for `capture` to reach its loop."""

    def evaluate(self, script: str, arg: Any = None) -> Any:
        if arg is None:
            return None  # the extractor's source
        capture = {"type": "classes", "classes": [{"id": "c1", "title": "t"}], "account_index": 0}
        return {"name": "alfabeta-capture-r-classes.json", "capture": capture}

    def wait_for_timeout(self, ms: int) -> None:
        pass


def test_a_breach_before_the_first_class_is_a_stop_not_ok(tmp_path: Path) -> None:
    module = _production()
    module.EXTRACTOR = ROOT / "skills" / "classroom-sync" / "scripts" / "extract.js"
    events: list[dict[str, Any]] = []
    module.emit = events.append
    guard = module.Guard()
    guard.breached = True
    result = module.capture(_ListingPage(), guard, "r", tmp_path, module.Crash())
    assert result == {"outcome": "stopped", "reason": "unexpected_ui", "classes": {"read": 0, "failed": 0}}


def test_an_exception_in_the_read_keeps_its_step(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with FakeGoogle("ok") as fake:
        module, _ = _load(fake, tmp_path, frozenset({"none"}))
        _live("origin")(module, fake)

        def boom(*_: Any) -> Any:
            raise RuntimeError("x")

        monkeypatch.setattr(module, "capture", boom)
        end: dict[str, Any] = module.run(
            {"run": "r0000000000000001", "account": ACCOUNT, "password": None, "signin": False}
        )
    assert end["outcome"] == "stopped" and end["reason"] == "unexpected_ui" and end["step"] == "classes"
    assert "blocked" in end and "seconds" in end


def _recording(module: Any, said: list[bool]) -> None:
    """Keep what `says_crashed` answered for each error it was shown."""
    says = module.says_crashed

    def recording(err: BaseException) -> bool:
        said.append(says(err))
        return said[-1]

    module.says_crashed = recording


def _dying_at(marker: str, said: list[bool]) -> Any:
    """A seed: a live session, and the page's renderer dies when a request for `marker` is routed.

    `chrome://crash` is Chromium's own crash page. What follows — the page's `crash` event and the
    error of the call that was pending — is the browser's and Playwright's, not this test's.
    """

    def seed(module: Any, fake: FakeGoogle) -> None:
        _live("origin")(module, fake)
        _recording(module, said)
        holder: dict[str, Any] = {}
        capture, route = module.capture, module.Guard.route

        def capturing(page: Any, *rest: Any) -> Any:
            holder["page"] = page
            return capture(page, *rest)

        def routing(self: Any, routed: Any, request: Any) -> None:
            if marker in request.url and "page" in holder:
                with contextlib.suppress(playwright.Error):
                    holder.pop("page").goto("chrome://crash")
                with contextlib.suppress(playwright.Error):
                    routed.abort()
                return
            route(self, routed, request)

        module.capture, module.Guard.route = capturing, routing

    return seed


def test_a_browser_that_dies_midway_stops_there_with_browser_crashed(tmp_path: Path) -> None:
    said: list[bool] = []
    only = frozenset({"synth-71", "synth-74", "synth-75"})
    live = {"password": None, "signin": False}
    end, events, _ = _read("ok", tmp_path, live, only=only, seed=_dying_at("synth-74", said))
    assert end["outcome"] == "partial" and end["reason"] == "browser_crashed", end
    assert end["classes"] == {"read": 1, "failed": 1} and end["step"] == "classes"
    stops = [e for e in events if e["event"] == "class" and e["type"] == "stop"]
    assert [e["reason"] for e in stops] == ["browser_crashed"]
    # The class after the dead one is not tried: a dead page reads nothing.
    assert [e["index"] for e in events if e["event"] == "class_start"] == [1, 2]
    # Playwright's own error for the pending call was read as the crash (`Page.evaluate: Target crashed`).
    assert said == [True]
    assert len(list((tmp_path / "out").glob("alfabeta-capture-*-synth-7*.json"))) == 1  # the class read is kept


def test_a_browser_dead_before_the_read_is_browser_crashed_not_what_it_looks_like(tmp_path: Path) -> None:
    said: list[bool] = []

    def seed(module: Any, fake: FakeGoogle) -> None:
        _live("origin")(module, fake)
        _recording(module, said)
        open_home = module.open_home

        def dead_home(page: Any) -> str:
            with contextlib.suppress(playwright.Error):
                page.goto("chrome://crash")
            return cast("str", open_home(page))

        module.open_home = dead_home

    end, events, _ = _read("ok", tmp_path, {"password": None, "signin": False}, seed=seed)
    # The step swallowed the dead load's error: all it saw was `unreachable`.
    assert {"event": "home", "state": "unreachable"} in events
    # The end names the crash, in the step it happened — by the page's `crash` event where it has
    # arrived by then (macOS Chromium, the image's Chrome), by the last read of the page where it
    # has not (Chromium on Linux: this test read `unreachable` there before `died` existed).
    assert end["outcome"] == "stopped" and end["reason"] == "browser_crashed" and end["step"] == "home", end


def test_a_dead_page_whose_crash_event_never_came_is_told_by_the_last_read(tmp_path: Path) -> None:
    said: list[bool] = []

    def seed(module: Any, fake: FakeGoogle) -> None:
        _live("origin")(module, fake)
        _recording(module, said)
        open_home = module.open_home

        def unheard(self: Any, *_: Any) -> None:
            """The event is not heard: Linux Chromium's late event."""

        module.Crash.mark = unheard

        def dead_home(page: Any) -> str:
            with contextlib.suppress(playwright.Error):
                page.goto("chrome://crash")
            return cast("str", open_home(page))

        module.open_home = dead_home

    end, events, _ = _read("ok", tmp_path, {"password": None, "signin": False}, seed=seed)
    assert {"event": "home", "state": "unreachable"} in events
    assert end["outcome"] == "stopped" and end["reason"] == "browser_crashed" and end["step"] == "home", end
    assert said == [True]  # one error was read, the last read's, and it said the page had died


class _Answering:
    """A page whose last read answers, or raises the error given; it counts the reads."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error, self.reads = error, 0

    def inner_text(self, selector: str, timeout: int) -> str:
        self.reads += 1
        if self.error is not None:
            raise self.error
        return "x"


def test_died_asks_the_page_only_when_no_crash_was_seen_and_reads_only_a_crash_as_one() -> None:
    module = _production()
    seen = module.Crash()
    seen.mark()
    page = _Answering()
    assert module.died(page, seen) is True and page.reads == 0
    alive = _Answering()
    assert module.died(alive, module.Crash()) is False and alive.reads == 1
    dead, crash = _Answering(Exception("Page.inner_text: Target crashed ")), module.Crash()
    assert module.died(dead, crash) is True and crash.seen
    slow = _Answering(Exception("Page.inner_text: Timeout 5000ms exceeded."))
    assert module.died(slow, module.Crash()) is False


class _TwoClasses(_ListingPage):
    """Two classes listed; reading a class raises the error given."""

    def __init__(self, error: Exception) -> None:
        self.error = error
        self.asked: list[str] = []

    def evaluate(self, script: str, arg: Any = None) -> Any:
        if arg is not None and "classId" in arg:
            self.asked.append(arg["classId"])
            raise self.error
        if arg is None:
            return None
        classes = [{"id": "c1", "title": "t"}, {"id": "c2", "title": "u"}]
        capture = {"type": "classes", "classes": classes, "account_index": 0}
        return {"name": "alfabeta-capture-r-classes.json", "capture": capture}


def _captured(tmp_path: Path, error: Exception) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
    module = _production()
    module.EXTRACTOR = ROOT / "skills" / "classroom-sync" / "scripts" / "extract.js"
    events: list[dict[str, Any]] = []
    module.emit = events.append
    page = _TwoClasses(error)
    return module.capture(page, module.Guard(), "r", tmp_path, module.Crash()), page.asked, events


def test_the_error_of_a_dead_page_alone_stops_the_classes(tmp_path: Path) -> None:
    # The text Playwright 1.64.1 raised for the pending call on 2026-11-19; the test above gets it
    # from a real browser, this one shows it is enough without the page's `crash` event.
    result, asked, events = _captured(tmp_path, Exception("Page.evaluate: Target crashed "))
    assert result == {"outcome": "stopped", "reason": "browser_crashed", "classes": {"read": 0, "failed": 1}}
    assert asked == ["c1"] and [e["reason"] for e in events if e["event"] == "class"] == ["browser_crashed"]


def test_any_other_error_in_a_class_stops_that_class_alone(tmp_path: Path) -> None:
    result, asked, events = _captured(tmp_path, RuntimeError("x"))
    assert result == {"outcome": "stopped", "reason": "unexpected_ui", "classes": {"read": 0, "failed": 2}}
    assert asked == ["c1", "c2"] and [e["reason"] for e in events if e["event"] == "class"] == ["unexpected_ui"] * 2


@pytest.mark.parametrize(
    ("text", "crashed"),
    [
        ("Page.evaluate: Target crashed ", True),  # a call pending or made on a dead page
        ("Page.wait_for_timeout: Page crashed", True),
        ("Page.goto: net::ERR_ABORTED; maybe frame was detached?", False),  # a load on a dead page
        ('Locator.fill: Timeout 10000ms exceeded.\nCall log:\n  - fill("crashed")', False),  # a call log is not read
        ("Page.evaluate: Error: «The site crashed» has no classwork tab", False),  # a script's own message
        ("", False),
    ],
)
def test_only_an_errors_first_line_says_crashed(text: str, crashed: bool) -> None:
    assert _production().says_crashed(Exception(text)) is crashed


def test_a_code_read_before_the_page_died_is_kept(tmp_path: Path) -> None:
    def seed(module: Any, fake: FakeGoogle) -> None:
        sign_in = module.sign_in

        def dying_after(ctx: Any, page: Any, *rest: Any) -> Any:
            code = sign_in(ctx, page, *rest)
            with contextlib.suppress(playwright.Error):
                page.goto("chrome://crash")
            with contextlib.suppress(playwright.Error):
                page.evaluate("1")  # the next call: the page's `crash` event arrives with its error
            return code

        module.sign_in = dying_after

    end, _, _ = _read("ok", tmp_path, {"password": "otra-inventada", "signin": True}, seed=seed)
    assert end["reason"] == "wrong_password" and end["outcome"] == "stopped", end


def test_a_page_that_dies_after_the_sign_in_is_browser_crashed_not_session_expired(tmp_path: Path) -> None:
    def seed(module: Any, fake: FakeGoogle) -> None:
        open_home = module.open_home
        loads: list[int] = []

        def home(page: Any) -> str:
            loads.append(1)
            if len(loads) == 2:  # the load after the sign-in
                with contextlib.suppress(playwright.Error):
                    page.goto("chrome://crash")
            return cast("str", open_home(page))

        module.open_home = home

    end, events, _ = _read("ok", tmp_path, SIGN_IN, seed=seed)
    assert {"event": "signin", "result": "signed_in"} in events
    # The dead load is `unreachable`, which this step calls `session_expired`: neither names the stop.
    assert end["outcome"] == "stopped" and end["reason"] == "browser_crashed" and end["step"] == "home", end


def test_comments_are_read_with_their_names_hashed_in_the_page(tmp_path: Path) -> None:
    """Spec 011 plan D1: with the key, Chromium's own HMAC replaces every name; none leaves the page."""
    import hashlib
    import hmac

    from tests.fake_classroom import COMMENT_STUDENT, COMMENT_TEACHER

    end, events, _ = _read(
        "comments", tmp_path, {**SIGN_IN, "comment_key": "clave-inventada"}, only=frozenset({"synth-71"})
    )
    assert end["outcome"] == "ok", end
    [path] = [p for p in (tmp_path / "out").glob("*.json") if json.loads(p.read_text())["type"] == "class"]
    text = path.read_text()
    data = json.loads(text)
    jsonschema.validate(data, SCHEMA)
    threads = [i["detail"]["comments"] for i in data["items"] if i["type"] == "assignment"]
    assert threads and all(t["private"]["whole"] for t in threads)
    rows = threads[0]["private"]["rows"]
    expected = hmac.new(b"clave-inventada", COMMENT_STUDENT.encode(), hashlib.sha256).hexdigest()
    assert [(r["initials"], r["is_student"], r["is_author"]) for r in rows] == [
        ("PI", False, True),
        ("AIP", True, False),
    ]
    assert rows[1]["person"] == expected
    seen = text + json.dumps(events, ensure_ascii=False) + json.dumps(end, ensure_ascii=False)
    for leak in (COMMENT_STUDENT, COMMENT_TEACHER, "clave-inventada", "alumno@example.org"):
        assert leak not in seen, leak
    [event] = [e for e in events if e["event"] == "class"]
    assert event["comments"] == 2 * len(threads) and event["damaged_names"] == 0


def test_without_a_key_no_comment_is_read(tmp_path: Path) -> None:
    end, events, _ = _read("comments", tmp_path, SIGN_IN, only=frozenset({"synth-71"}))
    assert end["outcome"] == "ok", end
    for path in (tmp_path / "out").glob("*.json"):
        data = json.loads(path.read_text())
        assert "damaged_names" not in data
        assert all("comments" not in (i.get("detail") or {}) for i in data.get("items", []))
    assert all("comments" not in e for e in events if e["event"] == "class")
