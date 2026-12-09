#!/usr/bin/env python3
"""The container read (spec 006, amendment of 2026-11-17): sign in if needed, then capture Classroom.

Runs inside the image of `docker/classroom/Dockerfile`; imports nothing from `alfabeta`. It reads one
JSON line on stdin — `{"run", "account", "password", "signin"}`, plus `fetch` on the attachments
pass — and writes one JSON line per event on stdout, the last one `{"event": "end", ...}` with its
outcome and stop code. No line carries the account or the password.

- **Sign-in** (FR-027): only when the profile has no live session and `signin` is true. It clears
  the profile's cookies, opens Google's sign-in, types the account and the password, presses only
  Enter in those two fields, and waits for Classroom. Any other page stops it with a code; nothing is
  typed past a check (constitution IV).
- **Account check** (FR-006): the signed-in account must be the one given, read from the page's
  `aria-label`s and compared in memory; another account is `session_expired`.
- **Read** (FR-030): alfabeta's own extractor, unchanged, injected into Classroom's home page; the
  skill's calls, class by class; each capture returned through the page and written to the out
  folder under the extractor's own file name.
- **Guard** (FR-030, FR-027): presses and form submits cancelled on Classroom pages, but for the
  extractor's own press of «Trabajo de clase»'s «Ver más publicaciones» (#288), counted apart;
  main-frame and frame document loads only on the pages the phase allows; form, quiz and download
  hosts refused. Every block is counted.
- **Browser zone and locale** (FR-029): `Europe/Madrid`, `es-ES`.
- **Progress**: one event per step (`home`, `signin_start`, `signin`, `account`, `classes`, each
  `class` with its index), so the host can say where the read is; the end event names the `step`
  it stopped in. Right after a sign-in Classroom may still be painting: the account check and the
  class list are polled for a few seconds before they count as `unexpected_ui`.
- **A dead page** (FR-028): when the page's renderer dies — Chrome out of memory in Docker, as
  measured — the read ends there with `browser_crashed`, keeping the classes already written; the
  classes after it are not tried, and no step's own reading of the dead page names the stop.
- **Attachments** (FR-030's exception, the run's second pass): with `fetch` — the attachments the
  host's `classroom plan` asked for out of this run's captures — the read never signs in; after the
  account check it fetches each one through the page's request context (the session's cookies),
  only by spec 001 research R4's routes and only for the attachment id it is listed under, into
  `out/inbox/<item>__<attachment>/<name>`. The request context does not go through the guard's
  route, so each hop is checked here: redirects are followed by hand within the R4 hosts and the
  measured content hosts; one hop per file to the sign-in's `/ServiceLogin` is followed, since a live
  session answers it with a redirect back (#290); any other hop to Google's sign-in, or a page the
  sign-in serves, is the expired session (the rest is not brought); any other host is refused and
  logged by host only. Drive's warning for a file too large to scan for viruses — a page whose one
  `download-form` confirms the download — is followed once per file, only on Drive's download path,
  only for the same attachment id, at an address built from the form's hidden inputs (#298). Any
  other HTML page, a wrong length or an oversized body is not a file: not brought. The request context
  holds a whole answer in memory, so on Drive's download path a HEAD comes first and a file it
  declares over `FETCH_MAX_BYTES` is never asked for by it (#300). Such a file is brought after
  every other one by Chrome's own download, which writes to disk as it comes: only the address the
  HEAD answered for is let through the guard, while a tab of its own opens it; the answer must be a
  download from that very address, of the declared length, before `LARGE_UNTIL_SECONDS` and never
  stalled; anything else is not brought, and the pass goes on. Over `LARGE_MAX_BYTES`, or a page,
  it is `too_large`. A HEAD with no length, or a Docs export (sent no HEAD), is still asked for whole
  through the request context, under its cap.

The tests run this module directly with Playwright's Chromium against a local fake, setting the
host constants below in the module object; nothing here reads them from the environment.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import time
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

CLASSROOM_HOME = "https://classroom.google.com/u/0/h"
SIGN_IN_URL = "https://accounts.google.com/ServiceLogin?service=classroom&continue=" + CLASSROOM_HOME
ACCOUNT_HOSTS = frozenset({"accounts.google.com"})
# Pages Google's sign-in redirects through to set its cookies (research S14's guard).
# Measured 2026-11-18 on the first real container read: after the password, CheckCookie →
# accounts.google.es/accounts/SetSID → Classroom (the profile's history); without it the sign-in
# succeeded and the guard stopped the read (`redirects: 1`).
REDIRECT_HOSTS = frozenset({"accounts.youtube.com", "accounts.google.es", "www.google.com", "www.google.es"})
CLASSROOM_HOSTS = frozenset({"classroom.google.com"})
FORM_HOSTS = frozenset({"forms.gle", "forms.google.com"})
DOWNLOAD_HOSTS = frozenset({"drive.usercontent.google.com"})
# Spec 001 research R4's routes, by origin, for the attachments pass (plan.py builds the addresses).
DRIVE_DOWNLOAD = "https://drive.usercontent.google.com/download"
DOCS_ORIGIN = "https://docs.google.com"
DOCS_EXPORT = re.compile(r"^/(document|spreadsheets|presentation)/d/([A-Za-z0-9_-]+)/export(/pdf)?$")
# Hosts a fetch may be redirected to besides R4's own. Each refused host reaches the run's log line
# (`refused_hosts`), and only a measured one is added here. Measured 2026-11-24 (spike S10c, 15 of 15
# Google files of the refresh): a document's export answers 307 to `doc-<x>-<y>-docstext`, a
# presentation's to `doc-<x>-<y>-slides`, both on googleusercontent.com, which serve the PDF. A
# spreadsheet's was not measured: it stays refused until it is.
FETCH_REDIRECT_NETLOCS: frozenset[str] = frozenset()
FETCH_CONTENT_HOST = re.compile(r"^doc-[0-9a-z]{1,4}-[0-9a-z]{1,4}-(docstext|slides)\.googleusercontent\.com$")
# Where a Google export with no session cookie of its own sends the request (S10c, the same day): the
# account's sign-in host, which with a live session answers a redirect straight back to the export
# host, setting its cookie, and asks for nothing. That one hop is followed, once per file; a sign-in
# host that answers anything else (a page, another of its own pages) is an expired session.
SERVICE_LOGIN_PATH = "/ServiceLogin"
FETCH_MAX_HOPS = 5
# The request context holds a whole answer, in its driver and again in Python, before any check of it
# can run: measured 2026-11-28 in this image under a 1536 MB limit (the read's floor, #274), a 50 MB body
# peaked at 1045 MB and a 131 MB one killed the driver, so did the GET of a 634 MB one with its body never
# read. Every copied file but one video was at most 44 MB. A file over this is not brought (#300), and on
# Drive's download path a HEAD learns its size before the GET is sent.
FETCH_MAX_BYTES = 64 * 1024 * 1024
FETCH_TIMEOUT_MS = 120_000
# Such a file is brought by Chrome's own download instead (#300): measured 2026-11-28 in this image under
# the same limit, a 640 MB download held 570 MB of anonymous memory, Chrome's own before it began (516 MB),
# while 16 MB ranges through the request context kept every one and reached the limit. Chrome writes it
# here, as `<guid>.crdownload` until it ends; the tests set it to their own folder.
DOWNLOADS = Path("/tmp/downloads")
LARGE_MAX_BYTES = 2 * 1024 * 1024 * 1024
# How long the address may take to start a download, and how long a download may go without growing.
LARGE_START_MS = 60_000
LARGE_STALL_SECONDS = 120
# The host kills a read at 45 minutes (`RUN_TIMEOUT_SECONDS`): past this, from the read's start, no large
# download starts or goes on, so the end event is always written.
LARGE_UNTIL_SECONDS = 38 * 60
# Drive's virus-scan warning is a small page (about 2.7 KB, S10h 2026-11-27): a bigger one is not read for its form.
SCAN_WARNING_MAX_BYTES = 64 * 1024
# The warning form's hidden inputs as measured (S10h), and Drive's `resourcekey` for a file shared by link:
# a form with any other sends nothing.
SCAN_FORM_FIELDS = frozenset({"id", "export", "authuser", "confirm", "uuid", "at", "resourcekey"})
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,200}$")
# Spec 001 FR-007's pages: home, classwork, stream, item details.
CLASSROOM_PAGES = re.compile(r"^/u/\d+/(h(/[^/]*)?|w/[^/]+/t/all|c/[^/]+(/(a|m|mc)/[^/]+/details)?)$")
EXTRACTOR = Path("/app/extract.js")
PROFILE = Path("/profile")
OUT = Path("/out")
TIMEZONE = "Europe/Madrid"
LOCALE = "es-ES"
CHANNEL: str | None = "chrome"
# Playwright's defaults that keep cookies out of a keychain; removed as in research S7 so a profile
# is read back the same way. The tests keep them (a mock keychain), so no test touches a real one.
IGNORE_DEFAULT_ARGS: list[str] = ["--use-mock-keychain", "--password-store=basic"]
# The extractor's own pause between pages is multiplied by this; the tests set it to 0.
PACE = 1.0
# Class ids to capture; empty = every class (the tests name one or two to stay fast).
ONLY: frozenset[str] = frozenset()
# How long the account check waits for the page to name an account, and how many times the class
# list is read, LIST_PAUSE_MS apart, before it is `unexpected_ui` (the tests shorten both).
ACCOUNT_WAIT_SECONDS = 15
LIST_TRIES = 4
LIST_PAUSE_MS = 5000

# Playwright 1.64.1's words for a call on a page whose renderer died (research S16).
CRASH_PHRASES = ("Target crashed", "Page crashed")
# Codes only a live sign-in page gives, or no page at all: kept when the page died after them, since
# the host acts on them (the `wrong_password` mark). Every other code is what a step makes of a
# dead page once it swallowed the error (`unreachable`, then `session_expired`; `challenge` by
# time-out; `unexpected_ui`), and is renamed at the end.
CRASH_KEEPS = ("wrong_password", "no_password", "second_factor", "rejected", "other_sign_in")
# How long the last read of the page may take at the end of a read that stopped (`died`).
DIED_WAIT_MS = 5000

EMAIL_FIELD = "#identifierId, input[name=identifier], input[type=email]"
PASSWORD_FIELD = "input[name=Passwd], input[type=password]"
CAPTCHA_MARKS = (
    "escribe el texto que escuches o veas",
    "type the text you hear or see",
    "demuestra que eres",
    "verifica que eres",
    "verify it's you",
    "tráfico inusual",
    "unusual traffic",
    "captcha",
)
WRONG_PASSWORD_MARKS = ("contraseña incorrecta", "wrong password")
SECOND_FACTOR_PATHS = ("/totp", "/ipp", "/sk", "/az", "/dp", "/iap", "/selection", "/ootp")

# The one press the read lets through: «Trabajo de clase»'s «Ver más publicaciones», pressed by the
# extractor's script (not a person's input) to show a topic's items past its first 10, and counted as
# `more_presses` beside the blocked counts (#288; spec 006 research S17). The extractor's MORE_BUTTON.
MORE_BUTTON = 'button[jsname="t6Kl7b"], button[aria-label="Ver más publicaciones"]'
GUARD_JS = """
(() => {
  if (!window.__abClassroom) return;
  const count = (k) => { try { window.__abCount(k); } catch (_) {} };
  const MORE = __MORE__;
  const more = (e) => e.type === "click" && !e.isTrusted && /\\/w\\/[^/]+\\/t\\/all$/.test(location.pathname)
    && e.target instanceof Element && e.target.closest(MORE) !== null;
  for (const type of ["click", "submit", "keydown", "pointerdown", "mousedown"]) {
    window.addEventListener(type, (e) => {
      if (more(e)) { count("more_presses"); return; }
      e.preventDefault(); e.stopImmediatePropagation(); count("presses");
    }, true);
  }
  const block = function () { count("form_submits"); };
  HTMLFormElement.prototype.submit = block;
  HTMLFormElement.prototype.requestSubmit = block;
})();
""".replace("__MORE__", json.dumps(MORE_BUTTON))

BROWSER_CHECK_JS = """
() => {
  const f = (iso) => new Intl.DateTimeFormat(navigator.language, { hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
  return {
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    locale: navigator.language,
    winter: f("2026-01-15T07:00:00Z"),
    summer: f("2026-07-15T06:00:00Z"),
  };
}
"""

ACCOUNTS_JS = """
() => {
  const found = new Set();
  for (const e of document.querySelectorAll('[aria-label]')) {
    for (const m of (e.getAttribute('aria-label').match(/[\\w.+-]+@[\\w-]+(\\.[\\w-]+)+/g) || [])) found.add(m.toLowerCase());
  }
  return [...found];
}
"""

CLASSES_JS = """
({ run }) => {
  const X = window.alfabetaExtract;
  const capture = X.captureClasses({ run, doc: document, path: location.pathname, now: () => new Date() });
  return { name: X.fileName(capture), capture };
}
"""

# Spec 011 plan D1: with the student's key, each comment author's name becomes an HMAC-SHA256 inside
# the page; with none (`null`) no comment is read.
CLASS_JS = """
async ({ run, classId, title, account, pace, commentKey }) => {
  const X = window.alfabetaExtract;
  let hash = null;
  if (commentKey) {
    // A key the page cannot use leaves every comment unread (`null`), never the class.
    hash = async () => { throw new Error("no hmac"); };
    try {
      const enc = new TextEncoder();
      const key = await crypto.subtle.importKey("raw", enc.encode(commentKey), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
      hash = async (_key, name) => [...new Uint8Array(await crypto.subtle.sign("HMAC", key, enc.encode(name)))]
        .map((b) => b.toString(16).padStart(2, "0")).join("");
    } catch (_) { /* the throwing hash stays */ }
  }
  const capture = await X.captureClass({
    run, classId, title, account,
    load: X.iframeLoader(window, { comments: Boolean(commentKey) }),
    sleep: (ms) => new Promise((r) => setTimeout(r, ms * pace)),
    now: () => new Date(),
    random: Math.random,
    commentKey, hash,
  });
  return { name: X.fileName(capture), capture };
}
"""


def emit(event: dict[str, Any]) -> None:
    """One JSON line on stdout; the host reads them as they come."""
    print(json.dumps(event, ensure_ascii=False), flush=True)


def says_crashed(err: BaseException) -> bool:
    """Whether an error's first line says the page died: Playwright's `Target crashed` or `Page crashed`.

    Only the first line, and only those two phrases: the rest of a Playwright error is a call log,
    which can quote a selector or a typed value, and the first line of a script's own error carries
    its message. The text is never printed.
    """
    lines = str(err).splitlines()
    return bool(lines) and any(phrase in lines[0] for phrase in CRASH_PHRASES)


class Crash:
    """Whether the page's renderer died, by either of two signals (measured 2026-11-19, #268).

    Playwright's `crash` event on the page, and the error of the call that was pending or came next.
    A step that swallows its errors hides the second: a load on a dead page (`net::ERR_ABORTED` in
    Playwright's Chromium, `Page crashed` in the image's Chrome) is `unreachable` to `open_home`.
    And the event can come after that load has failed (Chromium on Linux), so at its end `run`
    asks the page itself (`died`), which waits for the answer (spec 006 research S16).
    """

    def __init__(self) -> None:
        self.seen = False

    def mark(self, *_: Any) -> None:
        """The page's `crash` event."""
        self.seen = True

    def caught(self, err: BaseException) -> bool:
        """Whether the page is dead, now that `err` was raised; an error that says so is remembered."""
        if says_crashed(err):
            self.seen = True
        return self.seen


# A path segment kept in the log: a plain word (`signin`, `SetSID`), a version (`v3`) or a short
# number (an account index); any other segment — an id, an encoded address, a token — is `ID`.
PLAIN_SEGMENT = re.compile(r"[A-Za-z]{1,24}|v\d{1,2}|\d{1,3}")


def loggable_path(url: str) -> str:
    """A Google page's path for the log: no query, no fragment, every segment not plain as `ID`, at most 120 characters."""
    segments = urlsplit(url).path.split("/")
    return "/".join(s if not s or PLAIN_SEGMENT.fullmatch(s) else "ID" for s in segments)[:120]


class Guard:
    """Request routing by phase (`signin` or `read`), with its counts."""

    def __init__(self) -> None:
        self.phase = "read"
        self.blocked: dict[str, int] = {}
        self.breached = False
        self.signin_loads: set[tuple[str, str, bool, str, bool]] = set()
        # The one address a large file's download may load, while its tab opens it (#300).
        self.download_url: str | None = None

    def note_signin_load(self, url: str, main_frame: bool, via: str, allowed: bool) -> None:
        """While signing in, each document load once, what narrowing needs (T017).

        Host, path (Google's own hosts only: any other is logged by host alone, as `kind` does), main
        frame or not, `via` the guard's route (`allowed`: let through) or a server's redirect, already
        fetched when seen (`allowed`: what the route would have done).
        """
        if self.phase != "signin":
            return
        host = urlsplit(url).hostname or ""
        google = host in ACCOUNT_HOSTS | REDIRECT_HOSTS | CLASSROOM_HOSTS
        key = (host, loggable_path(url) if google else "", main_frame, via, allowed)
        if key in self.signin_loads:
            return
        self.signin_loads.add(key)
        emit(
            {
                "event": "signin_load",
                "host": host,
                "path": key[1],
                "main_frame": main_frame,
                "via": via,
                "allowed": allowed,
            }
        )

    def _count(self, kind: str) -> None:
        self.blocked[kind] = self.blocked.get(kind, 0) + 1

    def allows_document(self, url: str, main_frame: bool) -> bool:
        """Whether a document load may go on in the current phase."""
        parts = urlsplit(url)
        host = parts.hostname or ""
        if host in CLASSROOM_HOSTS and (host not in ACCOUNT_HOSTS or parts.path.startswith("/u/")):
            # Classroom's pages keep their own rule in every phase; only the sign-in's landing (a
            # main frame) may be any Classroom page.
            return bool(CLASSROOM_PAGES.match(parts.path) or (self.phase == "signin" and main_frame))
        if self.phase == "signin" and main_frame and (host in ACCOUNT_HOSTS or host in REDIRECT_HOSTS):
            return True
        return bool(self.phase == "signin" and not main_frame and host in ACCOUNT_HOSTS | REDIRECT_HOSTS)

    def route(self, route: Any, request: Any) -> None:
        """Playwright's route handler: abort and count what the guard refuses."""
        if (
            self.download_url is not None
            and request.url == self.download_url
            and request.resource_type == "document"
            and request.frame.parent_frame is None
        ):
            route.continue_()
            return
        parts = urlsplit(request.url)
        host = parts.hostname or ""
        if request.resource_type == "document":
            main_frame = request.frame.parent_frame is None
            self.note_signin_load(request.url, main_frame, "route", self.allows_document(request.url, main_frame))
        if host in FORM_HOSTS or (host == "docs.google.com" and parts.path.startswith("/forms")):
            self._count("form_hosts")
            route.abort()
            return
        if host in DOWNLOAD_HOSTS or parts.path.endswith("/export"):
            self._count("downloads")
            route.abort()
            return
        if request.resource_type == "document":
            main_frame = request.frame.parent_frame is None
            if not self.allows_document(request.url, main_frame):
                self._count("pages" if main_frame else "frames")
                route.abort()
                return
        route.continue_()

    def watch(self, request: Any) -> None:
        """Every request, redirects included: Playwright routes only the first URL of a redirect chain.

        A document a server redirected outside what the phase allows has already been fetched when
        it is seen; it is counted and breaks the read, which stops at the next step (FR-030: a
        server-chosen redirect from an allowed GET is the guard's weaker guarantee, never silent).
        Google's own sign-in host in the read phase is the expired session's signal, not a breach.
        """
        if request.redirected_from is None or request.resource_type != "document":
            return
        main_frame = request.frame.parent_frame is None
        self.note_signin_load(request.url, main_frame, "redirect", self.allows_document(request.url, main_frame))
        if self.allows_document(request.url, main_frame) or kind(request.url).startswith("accounts:"):
            return
        self._count("redirects")
        self.breached = True
        target = kind(request.url)
        # Where it went, by category; a Classroom or Google path holds no account and no query.
        path = urlsplit(request.url).path if target.startswith(("accounts:", "classroom", "redirect")) else ""
        event: dict[str, Any] = {
            "event": "redirect",
            "to": target.split(":")[0],
            "path": path,
            "main_frame": main_frame,
        }
        if target == "other":
            event["host"] = urlsplit(request.url).hostname or ""  # the host alone: what to allow, if it is Google's
        emit(event)

    def bump(self, kind: str) -> None:
        """A count from the page's guard script (presses, form submits), whatever document or frame."""
        self._count(str(kind))


def kind(url: str) -> str:
    """A page as a category; Google's sign-in pages by path (which holds no account), others never by address."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if host in CLASSROOM_HOSTS and (host not in ACCOUNT_HOSTS or parts.path.startswith("/u/")):
        return "classroom"
    if host in ACCOUNT_HOSTS:
        return "accounts:" + parts.path
    if host in REDIRECT_HOSTS:
        return "redirect"
    if parts.scheme in ("chrome-error", "about", "chrome"):
        return "internal"
    return "other"


def body_text(page: Any) -> str:
    """The page's visible text in lower case, or empty while it changes."""
    try:
        return (page.inner_text("body", timeout=3000) or "").lower()
    except Exception:
        return ""


def stop_code(category: str, body: str) -> str | None:
    """Why the sign-in must stop on this page, or None while it may go on."""
    if any(mark in body for mark in WRONG_PASSWORD_MARKS):
        return "wrong_password"
    if any(mark in body for mark in CAPTCHA_MARKS):
        return "challenge"
    if category.startswith("accounts:"):
        path = category.removeprefix("accounts:")
        if "/rejected" in path or "deniedsigninrejected" in path:
            return "rejected"
        if "/challenge/" in path and not path.endswith("/challenge/pwd"):
            if path.endswith("/recaptcha"):
                return "challenge"
            if any(path.endswith(p) for p in SECOND_FACTOR_PATHS):
                return "second_factor"
            return "challenge"
        if "/speedbump" in path:
            return "challenge"
        if "/chooser" in path or "/accountchooser" in path:
            return "other_sign_in"
    if category in ("other", "internal"):
        return "other_sign_in"
    return None


def field(page: Any, selector: str) -> Any:
    """The first visible element of `selector`: Google's pages keep hidden inputs beside the real one."""
    return page.locator(selector).filter(visible=True).first


def wait_for(page: Any, selector: str, seconds: float) -> str:
    """`field`, `classroom` or `stop:<code>`; logs each sign-in page by host and path, never a query."""
    end = time.monotonic() + seconds
    last = None
    while time.monotonic() < end:
        category = kind(page.url)
        if category != last:
            parts = urlsplit(page.url)
            host = parts.hostname if category.startswith(("accounts:", "redirect", "classroom")) else "other"
            path = parts.path if category.startswith(("accounts:", "redirect", "classroom")) else ""
            emit({"event": "signin_page", "host": host, "path": path})
            last = category
        if category == "classroom":
            return "classroom"
        code = stop_code(category, body_text(page))
        if code:
            return "stop:" + code
        try:
            if field(page, selector).count():
                return "field"
        except Exception:
            pass
        time.sleep(0.5)
    return "stop:challenge"


def _type(page: Any, selector: str, value: str) -> bool:
    """Fill one field and press Enter; False if the page moved on.

    Playwright's error for a failed fill quotes the value in its call log, so the exception is
    dropped here, never printed or chained (constitution III; FR-031).
    """
    try:
        field(page, selector).fill(value, timeout=10000)
        page.keyboard.press("Enter")
    except Exception:
        return False
    return True


def sign_in(ctx: Any, page: Any, guard: Guard, account: str, password: str | None) -> str | None:
    """None when Classroom is reached, else the stop code."""
    if password is None:
        return "no_password"
    guard.phase = "signin"
    ctx.clear_cookies()  # from a clean start: the account page, never an account chooser (FR-027)
    try:
        page.goto(SIGN_IN_URL, wait_until="domcontentloaded", timeout=45000)
    except Exception:
        guard.phase = "read"
        return "unreachable"
    step = wait_for(page, EMAIL_FIELD, 30)
    if step == "field":
        if not _type(page, EMAIL_FIELD, account):
            guard.phase = "read"
            return "challenge"
        emit({"event": "typed", "field": "account"})
        step = wait_for(page, PASSWORD_FIELD, 45)
        if step == "field":
            if not _type(page, PASSWORD_FIELD, password):
                guard.phase = "read"
                return "challenge"
            emit({"event": "typed", "field": "password"})
            step = wait_for(page, "#never-shown", 60)
    guard.phase = "read"
    if step == "classroom":
        return None
    return step.removeprefix("stop:") if step.startswith("stop:") else "challenge"


def open_home(page: Any) -> str:
    """`alive`, `expired` or `unreachable`: one load of Classroom's home page."""
    try:
        page.goto(CLASSROOM_HOME, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(int(3000 * PACE) + 500)
    except Exception:
        return "unreachable"
    return "alive" if kind(page.url) == "classroom" else "expired"


def account_matches(page: Any, account: str) -> bool | None:
    """Whether the page names the expected account; None when it names none."""
    found = page.evaluate(ACCOUNTS_JS)
    if not found:
        return None
    return account.strip().lower() in found


def wait_account(page: Any, account: str) -> bool | None:
    """`account_matches`, asked again each second for up to ACCOUNT_WAIT_SECONDS while it names none."""
    deadline = time.monotonic() + ACCOUNT_WAIT_SECONDS
    while True:
        found = account_matches(page, account)
        if found is not None or time.monotonic() >= deadline:
            return found
        page.wait_for_timeout(1000)


def died(page: Any, crash: Crash) -> bool:
    """Whether the page's renderer died: the event already seen, or one read a dead page cannot answer.

    The read needs the renderer, so on a dead page it ends with the crash's error as soon as
    Playwright learns of it, however late the `crash` event is; on a live page it returns at once,
    or runs out of DIED_WAIT_MS, which is no crash.
    """
    if crash.seen:
        return True
    try:
        page.inner_text("html", timeout=DIED_WAIT_MS)
    except Exception as err:
        return crash.caught(err)
    return False


def comment_counts(capture: dict[str, Any]) -> dict[str, int]:
    """Spec 011 plan D6: counts only, never a text, a name or initials; empty when none were read."""
    if "damaged_names" not in capture:
        return {}
    holders = [i.get("detail") or {} for i in capture.get("items", [])] + list(capture.get("stream", []))
    threads = [t for h in holders if h.get("comments") for t in h["comments"].values()]
    return {
        "comments": sum(len(t["rows"]) for t in threads),
        "comment_threads_not_whole": sum(1 for t in threads if not t["whole"]),
        "comment_holders_unread": sum(1 for h in holders if "comments" in h and h["comments"] is None),
        "comment_rows_unclassified": sum(1 for t in threads for r in t["rows"] if r["is_student"] is None),
        "damaged_names": int(capture["damaged_names"]),
    }


def capture(
    page: Any, guard: Guard, run: str, out: Path, crash: Crash, comment_key: str | None = None
) -> dict[str, Any]:
    """The extractor's calls over every class; returns the end event's fields.

    A class that raises stops alone (`unexpected_ui`), unless the page died: no class after it could
    be read, so the read ends there with `browser_crashed` and keeps the classes already written.
    """
    page.evaluate(EXTRACTOR.read_text())
    listed = page.evaluate(CLASSES_JS, {"run": run})
    for _ in range(LIST_TRIES - 1):  # a page still painting after a sign-in lists nothing yet
        if listed["capture"]["type"] != "stop" or listed["capture"]["reason"] != "unexpected_ui":
            break
        page.wait_for_timeout(LIST_PAUSE_MS)
        listed = page.evaluate(CLASSES_JS, {"run": run})
    out.mkdir(parents=True, exist_ok=True)
    (out / listed["name"]).write_text(json.dumps(listed["capture"], ensure_ascii=False))
    classes = listed["capture"]
    if classes["type"] == "stop":
        emit({"event": "classes", "stop": classes["reason"]})
        return {"outcome": "stopped", "reason": classes["reason"], "classes": {"read": 0, "failed": 0}}
    wanted = [c for c in classes["classes"] if not ONLY or c["id"] in ONLY]
    emit({"event": "classes", "listed": len(classes["classes"]), "to_read": len(wanted)})
    read, failed, reason = 0, 0, None
    for index, cls in enumerate(wanted, start=1):
        emit({"event": "class_start", "index": index, "total": len(wanted)})
        if guard.breached:
            reason = "unexpected_ui"
            break
        try:
            got = page.evaluate(
                CLASS_JS,
                {
                    "run": run,
                    "classId": cls["id"],
                    "title": cls["title"],
                    "account": classes["account_index"],
                    "pace": PACE,
                    "commentKey": comment_key,
                },
            )
        except Exception as err:
            failed += 1
            if crash.caught(err):
                reason = "browser_crashed"
                emit({"event": "class", "id": cls["id"], "type": "stop", "reason": reason, "complete": False})
                break
            reason = reason or "unexpected_ui"
            emit({"event": "class", "id": cls["id"], "type": "stop", "reason": "unexpected_ui", "complete": False})
            continue
        if guard.breached:  # a redirect outside the allowance during this class: not kept, read stops (FR-030)
            failed += 1
            reason = "unexpected_ui"
            emit({"event": "class", "id": cls["id"], "type": "stop", "reason": "unexpected_ui", "complete": False})
            break
        (out / got["name"]).write_text(json.dumps(got["capture"], ensure_ascii=False))
        c = got["capture"]
        emit(
            {
                "event": "class",
                "id": cls["id"],
                "type": c["type"],
                "reason": c.get("reason"),
                "complete": c.get("complete"),
                **comment_counts(c),
            }
        )
        if c["type"] == "class":
            read += 1
            continue
        failed += 1
        if c["reason"] == "unexpected_ui":  # FR-008: only that class stops
            reason = reason or "unexpected_ui"
            continue
        reason = c["reason"]  # session_expired (FR-009) or challenge: the rest waits for the next read
        break
    # A stop with nothing failed yet (a breach caught before the first class) is no `ok` (FR-030).
    outcome = "ok" if not failed and not reason else ("partial" if read else "stopped")
    return {"outcome": outcome, "reason": reason, "classes": {"read": read, "failed": failed}}


def r4_id(url: str) -> str | None:
    """The Drive id an R4 address fetches, or None if it is not one of R4's routes."""
    parts = urlsplit(url)
    origin = f"{parts.scheme}://{parts.netloc}"
    query = parse_qs(parts.query)
    if f"{origin}{parts.path}" == DRIVE_DOWNLOAD:
        ids = query.get("id", [])
        if len(ids) == 1 and query.get("export") == ["download"] and SAFE_ID.match(ids[0]):
            return ids[0]
        return None
    if origin == DOCS_ORIGIN:
        match = DOCS_EXPORT.match(parts.path)
        return match.group(2) if match else None
    return None


def safe_name(name: object) -> bool:
    """One path component: the teacher's file name, never a way out of the inbox folder."""
    return (
        isinstance(name, str)
        and 0 < len(name) <= 255
        and name not in (".", "..")
        and not any(c in name for c in ("/", "\\", "\0"))
    )


def fetch_netlocs() -> set[str]:
    """Where a fetch may go: R4's two origins and the measured redirect hosts."""
    return {urlsplit(DRIVE_DOWNLOAD).netloc, urlsplit(DOCS_ORIGIN).netloc} | set(FETCH_REDIRECT_NETLOCS)


def fetch_may_follow(url: str, scheme: str) -> bool:
    """Whether a fetch follows a redirect to `url`: R4's origins or a measured content host, same scheme."""
    parts = urlsplit(url)
    if parts.scheme != scheme:
        return False
    return parts.netloc in fetch_netlocs() or bool(FETCH_CONTENT_HOST.fullmatch(parts.netloc))


class _ScanWarning(HTMLParser):
    """Drive's virus-scan warning, read for its `download-form` only: the action and the hidden inputs."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms = 0
        self.action = ""
        self.method = ""
        self.values: dict[str, str] = {}
        self.repeated = False
        self._inside = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Note the form and, inside it, each hidden input; a name given twice spoils it."""
        a = {k: v or "" for k, v in attrs}
        if tag == "form":
            self._inside = a.get("id") == "download-form"
            if self._inside:
                self.forms += 1
                self.action, self.method = a.get("action", ""), (a.get("method") or "get").lower()
        elif tag == "input" and self._inside and a.get("type", "").lower() == "hidden" and a.get("name"):
            name = a["name"]
            self.repeated = self.repeated or name in self.values
            self.values[name] = a.get("value", "")

    def handle_endtag(self, tag: str) -> None:
        """A form ends."""
        if tag == "form":
            self._inside = False


def scan_confirmation(response: Any, current: str, attachment: str) -> str | None:
    """The address that confirms a download Drive's virus-scan warning stopped, or None if it is not one (#298).

    Only a page answered on Drive's download path, small (declared and read), holding one
    `download-form` (GET, its action that same path) whose hidden inputs are all of the measured ones
    (`SCAN_FORM_FIELDS`), none twice, `id` the listed attachment and `export` `download`. The address
    is built from those hidden inputs, never taken from the page as written. The body is read only
    once the path and the declared length pass.
    """
    here = urlsplit(current)
    if f"{here.scheme}://{here.netloc}{here.path}" != DRIVE_DOWNLOAD:
        return None
    declared = response.headers.get("content-length")
    if declared and (not declared.isdigit() or int(declared) > SCAN_WARNING_MAX_BYTES):
        return None
    body = response.body()
    if len(body) > SCAN_WARNING_MAX_BYTES:
        return None
    form = _ScanWarning()
    form.feed(body.decode("utf-8", "replace"))
    form.close()
    target = urlsplit(urljoin(current, form.action))
    if (
        form.forms != 1
        or form.repeated
        or form.method != "get"
        or f"{target.scheme}://{target.netloc}{target.path}" != DRIVE_DOWNLOAD
        or not set(form.values) <= SCAN_FORM_FIELDS
        or form.values.get("id") != attachment
        or form.values.get("export") != "download"
    ):
        return None
    return f"{DRIVE_DOWNLOAD}?{urlencode(form.values)}"


def head_length(page: Any, current: str) -> tuple[int | None, bool]:
    """What Drive's download path declares to a HEAD (#300): the length, and whether it is a page.

    Measured on a confirmed address (S10h, 2026-11-27: 200 with the file's Content-Length). Only a 200
    declares: a redirect or any other status says nothing, nor does an answer with no length, and the
    GET is sent as before. Any other host is sent no HEAD: none was measured there.
    """
    here = urlsplit(current)
    if f"{here.scheme}://{here.netloc}{here.path}" != DRIVE_DOWNLOAD:
        return None, False
    head = page.request.fetch(
        current, method="HEAD", max_redirects=0, timeout=FETCH_TIMEOUT_MS, fail_on_status_code=False
    )
    length = head.headers.get("content-length", "")
    html = head.headers.get("content-type", "").split(";")[0].strip().lower() == "text/html"
    status = head.status
    head.dispose()
    return (int(length) if status == 200 and length.isdigit() else None), html


class NotAFile(Exception):
    """The large file's address loaded a page: no download started."""


def downloaded(before: set[str], size: int) -> tuple[str | None, int]:
    """How a download new since `before` stands in `DOWNLOADS`, and the most bytes any new one holds.

    `ended`: one has ended with `size` bytes. `length`: one ended with another length and none is
    still being written. Another download ending there while this one runs (one a tab started too
    late to be waited for) is not taken for this one.
    """
    ended = other = running = False
    have = 0
    for name in set(os.listdir(DOWNLOADS)) - before:
        with contextlib.suppress(OSError):  # renamed as it ends, between the listing and here
            length = (DOWNLOADS / name).stat().st_size
            have = max(have, length)
            if name.endswith(".crdownload"):
                running = True
            elif length == size:
                ended = True
            else:
                other = True
    if ended:
        return "ended", have
    return ("length" if other and not running else None), have


def wait_large(tab: Any, size: int, until: float, before: set[str]) -> str | None:
    """Wait for a large file's download to end on disk: None when it did, else why it was given up."""
    grown, still = -1, time.monotonic()
    while True:
        state, have = downloaded(before, size)
        if state == "ended":
            return None
        if state == "length" or have > size:
            return "length"
        now = time.monotonic()
        if have > grown:
            grown, still = have, now
        if now - still >= LARGE_STALL_SECONDS:
            return "large_stalled"
        if now >= until:
            return "large_time"
        tab.wait_for_timeout(500)


def bring_large(
    page: Any, guard: Guard, wanted: dict[str, Any], url: str, size: int, out: Path, until: float
) -> tuple[str, str | None, str | None]:
    """Bring one file over `FETCH_MAX_BYTES` by Chrome's own download, straight to disk (#300).

    `url` is the address Drive's download path just answered a HEAD for, 200 with no redirect. Only it
    is let through the guard, as a main frame, while a tab of its own opens it. The answer must start
    a download (a page is no file), from that very address (one a server redirected to is cancelled as
    it starts), and end with exactly the declared length, before `until`, never `LARGE_STALL_SECONDS`
    without growing. Whatever fails, the file is not brought, nothing of it is kept (every download
    the tab started is cancelled and deleted), and the pass goes on.
    """
    item, attachment, name = (str(wanted[k]) for k in ("item", "attachment", "expected_name"))
    if size > LARGE_MAX_BYTES:
        return "not_brought", "too_large", None
    if time.monotonic() >= until:
        return "not_brought", "large_time", None
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    before = set(os.listdir(DOWNLOADS))
    tab = page.context.new_page()
    started_here: list[Any] = []  # every download the tab starts, even one too late to be waited for
    download: Any = None
    try:
        tab.on("download", lambda each: started_here.append(each))
        guard.download_url = url
        try:
            with tab.expect_download(timeout=LARGE_START_MS) as started:
                try:
                    tab.goto(url, timeout=LARGE_START_MS)
                except Exception:
                    pass  # a download ends the navigation with an error; whether one began is told next
                else:
                    raise NotAFile
            download = started.value
        except Exception:
            return "not_brought", "large_no_download", None
        finally:
            guard.download_url = None
        why = "large_redirect" if download.url != url else wait_large(tab, size, until, before)
        if why is None:
            try:
                why = None if Path(download.path()).stat().st_size == size else "length"
            except Exception:
                why = "large_failed"
        if why is not None:
            return "not_brought", why, None
        folder = out / "inbox" / f"{item}__{attachment}"
        folder.mkdir(parents=True, exist_ok=True)
        part = out / "inbox" / f".part-{item}__{attachment}"  # beside the folders, as fetch_one writes
        download.save_as(part)
        os.replace(part, folder / name)
        return "brought", None, None
    finally:
        for each in {id(d): d for d in [*started_here, *([download] if download is not None else [])]}.values():
            with contextlib.suppress(Exception):
                each.cancel()
            with contextlib.suppress(Exception):
                each.delete()
        with contextlib.suppress(Exception):
            tab.close()


def fetch_one(page: Any, wanted: dict[str, Any], out: Path, large: Any = None) -> tuple[str, str | None, str | None]:
    """Fetch one listed attachment: (`brought`|`not_brought`|`refused`|`expired`, why, refused host).

    A file Drive declares over `FETCH_MAX_BYTES` is `large` with no `large` given; with it, that
    function brings it, given the address and the declared length (#300).
    """
    item, attachment, url, name = (wanted.get(k) for k in ("item", "attachment", "url", "expected_name"))
    if not (isinstance(item, str) and SAFE_ID.match(item) and isinstance(attachment, str) and safe_name(name)):
        return "refused", "name", None
    if not isinstance(url, str) or r4_id(url) != attachment or not SAFE_ID.match(attachment):
        return "refused", "route", None
    current = url
    scheme = urlsplit(url).scheme
    bounced = False  # the one hop through the sign-in host (SERVICE_LOGIN_PATH) taken
    confirmed = False  # the one confirmation of Drive's virus-scan warning sent (#298)
    for _ in range(FETCH_MAX_HOPS + 1):
        try:
            size, html = head_length(page, current)
            if size is not None and size > FETCH_MAX_BYTES:
                if html:  # a page that large is not read for anything
                    return "not_brought", "too_large", None
                if large is None:
                    return "large", None, None
                return large(current, size)
            response = page.request.get(current, max_redirects=0, timeout=FETCH_TIMEOUT_MS, fail_on_status_code=False)
        except Exception:
            return "not_brought", "error", None
        # On the sign-in host, not on one of the fetch's own (the tests serve both from one machine).
        at_sign_in = (urlsplit(current).hostname or "") in ACCOUNT_HOSTS and not fetch_may_follow(current, scheme)
        if 300 <= response.status < 400:
            location = response.headers.get("location")
            response.dispose()
            if not location:
                return "not_brought", "redirect", None
            following = urljoin(current, location)
            parts = urlsplit(following)
            if fetch_may_follow(following, scheme):
                current = following
                continue
            if (parts.hostname or "") in ACCOUNT_HOSTS:
                # Once per file, from one of the fetch's own hosts to the sign-in's own redirect page,
                # with no credentials in the address: the session answers it.
                if (
                    not bounced
                    and not at_sign_in
                    and parts.path == SERVICE_LOGIN_PATH
                    and parts.scheme == scheme
                    and "@" not in parts.netloc
                ):
                    bounced = True
                    current = following
                    continue
                return "expired", None, None
            return "refused", "host", parts.hostname or ""
        if at_sign_in:
            # The sign-in host answered with a page of its own: it asks for the account, whatever the
            # file's name says it is (a `.html` attachment is no sign-in page).
            response.dispose()
            return "expired", None, None
        if response.status != 200:
            return "not_brought", f"status_{response.status}", None
        headers = response.headers
        html = headers.get("content-type", "").split(";")[0].strip().lower() == "text/html"
        if html and not str(name).lower().endswith((".html", ".htm")):
            confirm = None if confirmed else scan_confirmation(response, current, attachment)
            response.dispose()
            if confirm is None:
                return "not_brought", "html", None
            confirmed = True
            current = confirm
            continue
        declared = headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > FETCH_MAX_BYTES:
            return "not_brought", "too_large", None
        body = response.body()
        if len(body) > FETCH_MAX_BYTES:
            return "not_brought", "too_large", None
        # The request context unpacks a compressed body; its Content-Length is then the packed size.
        if declared and declared.isdigit() and not headers.get("content-encoding") and int(declared) != len(body):
            return "not_brought", "length", None
        folder = out / "inbox" / f"{item}__{attachment}"
        folder.mkdir(parents=True, exist_ok=True)
        # Written beside the attachments' folders, never inside one: a read killed mid-write leaves a
        # file no download's path names, so the host never moves it, whatever the teacher's file name.
        part = out / "inbox" / f".part-{item}__{attachment}"
        part.write_bytes(body)
        os.replace(part, folder / str(name))
        return "brought", None, None
    return "not_brought", "redirect", None


def fetch(page: Any, guard: Guard, wanted: list[Any], out: Path, until: float) -> dict[str, Any]:
    """The attachments pass: each listed attachment once, never retried; an expired session ends it.

    A file over `FETCH_MAX_BYTES` waits until every other one is done, then is asked for again from
    its listed address (a warning's confirmation is not kept that long) and brought to disk (#300):
    its event says `large`.
    """
    counts = {"brought": 0, "not_brought": 0, "refused": 0}
    reason = None
    later: list[dict[str, Any]] = []
    for index, entry in enumerate(wanted):
        one = entry if isinstance(entry, dict) else {}
        result, why, host = fetch_one(page, one, out)
        if result == "large":
            later.append(one)
            continue
        if result == "expired":
            reason = "session_expired"
            counts["not_brought"] += len(wanted) - index + len(later)
            expired: dict[str, Any] = {"event": "attachment", "result": "not_brought", "why": "session_expired"}
            if later:
                expired["large_waiting"] = len(later)  # of the files it stands for, those over the cap
            emit(expired)
            break
        counts[result] += 1
        event: dict[str, Any] = {"event": "attachment", "result": result, "why": why}
        if host is not None:
            event["host"] = host
        emit(event)
    for index, one in enumerate(later if reason is None else []):
        brought_by: list[bool] = []

        def bring(
            url: str, size: int, one: dict[str, Any] = one, brought_by: list[bool] = brought_by
        ) -> tuple[str, str | None, str | None]:
            brought_by.append(True)
            return bring_large(page, guard, one, url, size, out, until)

        if time.monotonic() >= until:  # past the budget, not even asked for again
            result, why, host = "not_brought", "large_time", None
            brought_by.append(True)
        else:
            result, why, host = fetch_one(page, one, out, bring)
        if result == "expired":
            reason = "session_expired"
            counts["not_brought"] += len(later) - index
            emit(
                {
                    "event": "attachment",
                    "result": "not_brought",
                    "why": "session_expired",
                    "large_waiting": len(later) - index,
                }
            )
            break
        if result == "large":  # not returned with `bring` given; never counted as brought
            result, why = "not_brought", "too_large"
        counts[result] += 1
        event = {"event": "attachment", "result": result, "why": why}
        if brought_by:  # its download was tried (a file now small is brought as any other)
            event["large"] = True
        if host is not None:
            event["host"] = host
        emit(event)
    return {"outcome": "stopped" if reason else "ok", "reason": reason, "attachments": counts}


def run(request: dict[str, Any]) -> dict[str, Any]:
    """The whole read; returns the end event."""
    from playwright.sync_api import sync_playwright

    started = time.monotonic()
    account = str(request.get("account") or "")
    guard = Guard()
    crash = Crash()
    page: Any = None
    end: dict[str, Any] = {"event": "end", "outcome": "stopped", "reason": None, "classes": {"read": 0, "failed": 0}}
    PROFILE.mkdir(mode=0o700, parents=True, exist_ok=True)
    DOWNLOADS.mkdir(mode=0o700, parents=True, exist_ok=True)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(PROFILE),
            channel=CHANNEL,
            headless=True,
            locale=LOCALE,
            timezone_id=TIMEZONE,
            ignore_default_args=IGNORE_DEFAULT_ARGS,
            service_workers="block",  # a worker's requests would not go through the route
            downloads_path=str(DOWNLOADS),  # only a large file's download writes there (#300)
        )
        try:
            ctx.add_init_script(
                "window.__abClassroom = "
                + json.dumps(sorted(CLASSROOM_HOSTS))
                + ".includes(location.hostname) && location.pathname.startsWith('/u/');"
            )
            ctx.add_init_script(GUARD_JS)
            ctx.route("**/*", guard.route)
            ctx.on("request", guard.watch)
            ctx.expose_binding("__abCount", lambda _source, kind: guard.bump(kind))
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.on("crash", crash.mark)
            emit({"event": "browser", **page.evaluate(BROWSER_CHECK_JS)})
            end["step"] = "home"
            state = open_home(page)
            emit({"event": "home", "state": state})
            if state == "unreachable":
                end["reason"] = "unreachable"
                return end
            fetching = "fetch" in request
            if state == "expired":
                if not request.get("signin") or fetching:  # the attachments pass never signs in
                    end["reason"] = "session_expired"
                    return end
                end["step"] = "signin"
                emit({"event": "signin_start"})
                code = sign_in(ctx, page, guard, account, request.get("password"))
                emit({"event": "signin", "result": code or "signed_in"})
                if code:
                    end["reason"] = code
                    return end
                end["step"] = "home"
                state = open_home(page)
                emit({"event": "home", "state": state})
                if state != "alive":
                    end["reason"] = "session_expired"
                    return end
            end["step"] = "account"
            matches = wait_account(page, account)
            if matches is None:
                emit({"event": "account", "result": "none"})
                end["reason"] = "unexpected_ui"
                return end
            if not matches:
                emit({"event": "account", "result": "other_account"})
                end["reason"] = "session_expired"
                return end
            emit({"event": "account", "result": "ok"})
            if guard.breached:
                end["reason"] = "unexpected_ui"
                return end
            if fetching:
                end["step"] = "attachments"
                end.update(fetch(page, guard, list(request["fetch"]), OUT, started + LARGE_UNTIL_SECONDS))
                return end
            end["step"] = "classes"
            end.update(capture(page, guard, str(request["run"]), OUT, crash, request.get("comment_key") or None))
            return end
        except Exception as err:  # never a traceback (it could carry what was typed); the step is kept
            crash.caught(err)
            end.update({"outcome": "stopped", "reason": "unexpected_ui"})
            return end
        finally:
            # A dead page is the stop, whatever the step made of it (`unreachable`, `session_expired`,
            # `challenge`, `unexpected_ui`); a pass that still ended well keeps its `ok`.
            renamable = end["outcome"] != "ok" and end["reason"] not in CRASH_KEEPS
            if renamable and page is not None and died(page, crash):
                end["reason"] = "browser_crashed"
            end["blocked"] = dict(guard.blocked)
            end["seconds"] = int(time.monotonic() - started)
            ctx.close()


def main() -> int:
    """Read the request line, run, print the end event; 0 ok, 3 partial, 1 stopped."""
    line = sys.stdin.readline()
    sys.stdin.close()
    try:
        request = json.loads(line)
    except ValueError:
        emit({"event": "end", "outcome": "stopped", "reason": "unexpected_ui", "classes": {"read": 0, "failed": 0}})
        return 1
    if (
        not isinstance(request, dict)
        or not request.get("account")
        or not request.get("run")
        or ("fetch" in request and not isinstance(request["fetch"], list))
    ):
        emit({"event": "end", "outcome": "stopped", "reason": "unexpected_ui", "classes": {"read": 0, "failed": 0}})
        return 1
    try:
        end = run(request)
    except Exception:
        end = {"event": "end", "outcome": "stopped", "reason": "unexpected_ui", "classes": {"read": 0, "failed": 0}}
    del request
    emit(end)
    return 0 if end["outcome"] == "ok" else 3 if end["outcome"] == "partial" else 1


if __name__ == "__main__":
    sys.exit(main())
