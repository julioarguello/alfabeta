"""The watchdog of the scheduled Classroom read: a notice when it never starts (spec 006 FR-015b, #307). Mac only.

Every notice the read gives needs `classroom refresh` to run. A read that never starts — the job
refused by macOS (#306), unloaded, its plist gone, the Mac asleep or off through the whole window —
says nothing, so a second launchd job per student checks, after each `[schedule]` time and its
window, that the read did start. Its program is `/bin/sh` with the script below: no `uv`, no
Python, nothing of the clone, so what stops the read cannot stop the check (measured 2026-12-01: an
`sh` job spawns, `launchctl print` tells a loaded job from a missing one, `osascript` shows the
notification).

The read and the install keep the expectation in `data/classroom-watchdog/`, as plain integers the
script compares: `due` holds the instant the check may complain and the scheduled time it is about;
each scheduled read that starts inside its window moves it to the next time (so does an install).
The script notifies when `due` passes, and again at most once a day while no read starts; the
agenda carries a line while it is overdue. Nothing in these
files names the student, an account or a class; the notice names the student by id.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import plistlib
from typing import TYPE_CHECKING, Any

from alfabeta.state import write_atomic

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
GRACE_MINUTES = 10  # the shortest window after a `[schedule]` time (FR-015)
MARGIN_MINUTES = 10  # after the window, before the check: the read logs a stop at the window's end
FOLDER = "classroom-watchdog"
LABEL_PREFIX = "io.alfabeta.classroom-watchdog."
LOG = "classroom-watchdog.log"
PROGRAM = "/bin/sh"
NAME = "alfabeta-watchdog"  # the script's $0
ADVICE = "Hoy, sincroniza como siempre con Claude."
# Why the read did not start, as far as the script can tell without privileges, most certain first.
REASONS = ("agent_missing", "agent_unloaded", "mac_asleep", "spawn_failed", "not_started")
AGAIN_SECONDS = 20 * 3600  # while it lasts, the notice again at most once in this long: once a school day
SETTLE_SECONDS = 120  # a check that runs late (the Mac woke) lets the late read write `skipped` first
# $1 the watchdog folder, $2 the read's plist, $3 the read's label, $4 the advice, $5 SETTLE_SECONDS.
# Integers only are compared; the notice and the advice reach `osascript` as arguments, never as
# AppleScript. A file that is missing or damaged ends the script without a word.
SCRIPT = f"""\
w=$1 plist=$2 job=$3 advice=$4 settle=$5
[ -r "$w/due" ] || exit 0
read due slot < "$w/due" || exit 0
now=$(date +%s)
[ "$now" -ge "$due" ] || exit 0
if [ -r "$w/notified" ]; then
  read told last < "$w/notified"
  [ "$told" = "$due" ] && [ "$now" -lt "$((${{last:-0}} + {AGAIN_SECONDS}))" ] && exit 0
fi
[ "$now" -ge "$((due + 300))" ] && sleep "$settle"
skipped=$(cat "$w/skipped" 2>/dev/null)
if [ ! -f "$plist" ]; then reason=agent_missing
elif ! launchctl print "gui/$(id -u)/$job" >/dev/null 2>&1; then reason=agent_unloaded
elif [ "${{skipped:-0}}" -ge "$slot" ]; then reason=mac_asleep
elif launchctl print "gui/$(id -u)/$job" 2>/dev/null | grep -qi "spawn failed"; then reason=spawn_failed
else reason=not_started
fi
stamp() {{ TZ=Europe/Madrid date "$@"; }}
at=$(stamp -r "$slot" +%Y-%m-%dT%H:%M 2>/dev/null || echo "$slot")
if osascript -e 'on run argv' -e 'display notification (item 1 of argv) with title (item 2 of argv)' \\
  -e 'end run' "$(cat "$w/notice") ($reason). $advice" alfabeta >/dev/null 2>&1; then
  echo "$due $(date +%s)" > "$w/notified"
  echo "alfabeta: $(stamp +%Y-%m-%dT%H:%M:%S) ⚠ the scheduled read of $at did not start ($reason); the family was notified"
else
  echo "alfabeta: $(stamp +%Y-%m-%dT%H:%M:%S) ⚠ the scheduled read of $at did not start ($reason); the Mac could not show it"
fi
"""


def label(student: str) -> str:
    """The watchdog's label: no id, no name."""
    return LABEL_PREFIX + hashlib.sha256(student.encode()).hexdigest()[:12]


def window(wait_minutes: int) -> int:
    """Minutes after a `[schedule]` time in which a scheduled read may start (FR-015)."""
    return max(wait_minutes, GRACE_MINUTES)


def next_slot(times: Mapping[str, str], after: dt.datetime) -> dt.datetime | None:
    """The first `[schedule]` time strictly after `after`, within a week; None with no time at all."""
    for ahead in range(8):
        day = after + dt.timedelta(days=ahead)
        value = times.get(DAYS[day.weekday()], "")
        if not value:
            continue
        hour, minute = (int(part) for part in value.split(":"))
        slot = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if slot > after:
            return slot
    return None


def notice(student: str, slot: dt.datetime) -> str:
    """The notification's text before the reason, in Spanish: the student by id and the time."""
    return (
        f"alfabeta ({student}): la lectura programada de Classroom del {slot:%d/%m} a las {slot:%H:%M} no ha arrancado"
    )


def expect(data_dir: Path, student: str, times: Mapping[str, str], wait_minutes: int, now: dt.datetime) -> None:
    """Expect the next scheduled read after `now`; with no `[schedule]` time, expect none."""
    folder = data_dir / FOLDER
    slot = next_slot(times, now)
    if slot is None:
        (folder / "due").unlink(missing_ok=True)
        return
    due = slot + dt.timedelta(minutes=window(wait_minutes) + MARGIN_MINUTES)
    write_atomic(folder / "notice", notice(student, slot) + "\n")
    write_atomic(folder / "due", f"{int(due.timestamp())} {int(slot.timestamp())}\n")


def forget(data_dir: Path) -> None:
    """No scheduled read is expected any more (the agent is uninstalled): no notice, no agenda line."""
    (data_dir / FOLDER / "due").unlink(missing_ok=True)


def skipped(data_dir: Path, now: dt.datetime) -> None:
    """A scheduled read started after its window (the Mac slept through it): the script's `mac_asleep`."""
    write_atomic(data_dir / FOLDER / "skipped", f"{int(now.timestamp())}\n")


def overdue(data_dir: Path, now: dt.datetime) -> dt.datetime | None:
    """The scheduled time whose read has not started although its check is due, or None."""
    path = data_dir / FOLDER / "due"
    try:
        due, slot = (int(part) for part in path.read_text().split())
    except (OSError, ValueError):
        return None
    if now.timestamp() < due:
        return None
    return dt.datetime.fromtimestamp(slot, tz=now.tzinfo)


def agenda_notices(data_dir: Path, now: dt.datetime) -> tuple[str, ...]:
    """The agenda's line while the scheduled read has not started since its time."""
    slot = overdue(data_dir, now)
    if slot is None:
        return ()
    return (
        f"⚠ La lectura programada de Classroom no arranca desde el {slot:%d/%m} a las {slot:%H:%M}. "
        "Sincroniza con Claude y pídele que revise el agente.",
    )


def calendar(entries: list[dict[str, int]], wait_minutes: int) -> list[dict[str, int]]:
    """The read's `StartCalendarInterval`, each entry moved past its window; a day may roll over."""
    shift = window(wait_minutes) + MARGIN_MINUTES
    moved: list[dict[str, int]] = []
    for entry in entries:
        minutes = entry["Hour"] * 60 + entry["Minute"] + shift
        days, minutes = divmod(minutes, 24 * 60)
        moved.append({"Weekday": (entry["Weekday"] + days) % 7, "Hour": minutes // 60, "Minute": minutes % 60})
    return moved


def render(
    student: str,
    data_dir: Path,
    read_plist: Path,
    read_label: str,
    entries: list[dict[str, int]],
    wait_minutes: int,
    path: tuple[str, ...],
) -> str:
    """The watchdog's plist: at each check time, and when the session starts (a Mac off all afternoon)."""
    job: dict[str, Any] = {
        "Label": label(student),
        "ProgramArguments": [
            PROGRAM,
            "-c",
            SCRIPT,
            NAME,
            str(data_dir / FOLDER),
            str(read_plist),
            read_label,
            ADVICE,
            str(SETTLE_SECONDS),
        ],
        "EnvironmentVariables": {"PATH": ":".join(path)},
        "StartCalendarInterval": calendar(entries, wait_minutes),
        "RunAtLoad": True,
        "StandardOutPath": str(data_dir / LOG),
        "StandardErrorPath": str(data_dir / LOG),
    }
    return plistlib.dumps(job, sort_keys=True).decode()
