"""The watchdog of the scheduled Classroom read (spec 006 FR-015b, #307).

Its script runs for real under `/bin/sh`, with `launchctl`, `osascript` and `id` replaced by fakes
on its `PATH`: no test loads a job, shows a notification or writes to `~/Library`.
"""

from __future__ import annotations

import datetime as dt
import os
import plistlib
import stat
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import pytest

from alfabeta.classroom import agent, watchdog
from alfabeta.classroom.agent import ClassroomAgent, ClassroomAgentSpec

STUDENT = "s9"
TIMES = {
    "monday": "16:15",
    "tuesday": "16:15",
    "wednesday": "15:15",
    "thursday": "",
    "friday": "16:15",
    "saturday": "",
    "sunday": "23:30",
}
NOW = dt.datetime(2026, 12, 1, 9, 0)  # a Tuesday morning


@dataclass
class FakeLaunchctl:
    """Records each load, and whether the watchdog's expectation was there when it loaded."""

    data_dir: Path
    calls: list[tuple[str, str]] = field(default_factory=lambda: [])
    due_at_load: list[bool] = field(default_factory=lambda: [])
    unloaded: set[str] = field(default_factory=lambda: set())
    refuse: str = ""  # a label prefix whose load launchd refuses

    def bootstrap(self, plist: Path) -> bool:
        self.calls.append(("bootstrap", plist.name))
        if plist.name.startswith(watchdog.LABEL_PREFIX):
            self.due_at_load.append((self.data_dir / watchdog.FOLDER / "due").is_file())
        return not (self.refuse and plist.name.startswith(self.refuse))

    def bootout(self, job: str) -> bool:
        self.calls.append(("bootout", job))
        return True

    def loaded(self, job: str) -> bool:
        return job not in self.unloaded


def _made(tmp_path: Path, now: dt.datetime = NOW) -> ClassroomAgent:
    found = {"uv": "/opt/homebrew/bin/uv", "docker": "/usr/local/bin/docker"}
    return ClassroomAgent(
        tmp_path / "LaunchAgents", FakeLaunchctl(tmp_path / "data"), which=found.get, clock=lambda: now
    )


def _spec(tmp_path: Path, times: dict[str, str] | None = None, wait: int = 60) -> ClassroomAgentSpec:
    repository = tmp_path / "alfabeta"
    repository.mkdir(exist_ok=True)
    return ClassroomAgentSpec(STUDENT, tmp_path / "home", repository, tmp_path / "data", times or TIMES, wait)


def _job(made: ClassroomAgent) -> dict[str, Any]:
    return plistlib.loads((made.agents_dir / f"{watchdog.label(STUDENT)}.plist").read_bytes())


def _due(data: Path) -> tuple[int, int]:
    due, slot = (int(part) for part in (data / watchdog.FOLDER / "due").read_text().split())
    return due, slot


def test_the_watchdog_runs_no_uv_and_checks_after_each_window(tmp_path: Path) -> None:
    made = _made(tmp_path)
    assert made.install(_spec(tmp_path))["watchdog"] == "installed"
    job = _job(made)
    # What stops the read must not stop the check: an Apple binary, nothing of the clone (#306).
    assert job["ProgramArguments"][:2] == ["/bin/sh", "-c"]
    assert not any("homebrew" in part or "python" in part for part in job["ProgramArguments"])
    assert str(tmp_path / "alfabeta") not in job["ProgramArguments"]
    assert job["EnvironmentVariables"] == {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}
    assert job["RunAtLoad"] is True  # a Mac off all afternoon is checked when the session starts
    # Each time plus its window (60) and the margin (10); Sunday 23:30 rolls over to Monday 00:40.
    assert job["StartCalendarInterval"] == [
        {"Weekday": 1, "Hour": 17, "Minute": 25},
        {"Weekday": 2, "Hour": 17, "Minute": 25},
        {"Weekday": 3, "Hour": 16, "Minute": 25},
        {"Weekday": 5, "Hour": 17, "Minute": 25},
        {"Weekday": 1, "Hour": 0, "Minute": 40},
    ]
    assert job["ProgramArguments"][4:] == [
        str(tmp_path / "data" / watchdog.FOLDER),
        str(made.agents_dir / f"{agent.label(STUDENT)}.plist"),
        agent.label(STUDENT),
        watchdog.ADVICE,
        str(watchdog.SETTLE_SECONDS),
    ]
    assert job["StandardOutPath"] == str(tmp_path / "data" / watchdog.LOG)
    assert STUDENT not in watchdog.label(STUDENT).removeprefix(watchdog.LABEL_PREFIX)


def test_a_short_wait_still_checks_after_the_grace_window(tmp_path: Path) -> None:
    made = _made(tmp_path)
    made.install(_spec(tmp_path, {"monday": "16:15"}, wait=0))
    assert _job(made)["StartCalendarInterval"] == [{"Weekday": 1, "Hour": 16, "Minute": 35}]


def test_install_expects_the_next_time_before_the_watchdog_loads(tmp_path: Path) -> None:
    made = _made(tmp_path)
    made.install(_spec(tmp_path))
    slot = dt.datetime(2026, 12, 1, 16, 15)
    assert _due(tmp_path / "data") == (int((slot + dt.timedelta(minutes=70)).timestamp()), int(slot.timestamp()))
    notice = (tmp_path / "data" / watchdog.FOLDER / "notice").read_text()
    assert notice == f"alfabeta ({STUDENT}): la lectura programada de Classroom del 01/12 a las 16:15 no ha arrancado\n"
    assert cast("FakeLaunchctl", made.launchctl).due_at_load == [True]


def test_an_agent_installed_before_the_watchdog_gets_it_without_reloading_the_read(tmp_path: Path) -> None:
    made = _made(tmp_path)
    made.install(_spec(tmp_path))
    (made.agents_dir / f"{watchdog.label(STUDENT)}.plist").unlink()  # as installed before #307
    launchctl = cast("FakeLaunchctl", made.launchctl)
    launchctl.calls.clear()
    out = made.install(_spec(tmp_path))
    assert (out["agent"], out["watchdog"]) == ("unchanged", "installed")
    assert launchctl.calls == [("bootstrap", f"{watchdog.label(STUDENT)}.plist")]


def test_reinstalling_loads_again_a_job_unloaded_under_its_plist(tmp_path: Path) -> None:
    made = _made(tmp_path)
    made.install(_spec(tmp_path))
    launchctl = cast("FakeLaunchctl", made.launchctl)
    launchctl.unloaded = {agent.label(STUDENT), watchdog.label(STUDENT)}  # the watchdog's agent_unloaded
    launchctl.calls.clear()
    out = made.install(_spec(tmp_path))
    assert (out["agent"], out["watchdog"]) == ("installed", "installed")
    assert launchctl.calls == [
        ("bootstrap", f"{agent.label(STUDENT)}.plist"),
        ("bootstrap", f"{watchdog.label(STUDENT)}.plist"),
    ]


@pytest.mark.parametrize("refused", [agent.LABEL_PREFIX, watchdog.LABEL_PREFIX])
def test_a_refused_load_leaves_nothing_installed(tmp_path: Path, refused: str) -> None:
    made = _made(tmp_path)
    made.install(_spec(tmp_path))  # one already in place, then a change launchd refuses
    cast("FakeLaunchctl", made.launchctl).refuse = refused
    with pytest.raises(agent.AgentError) as raised:
        made.install(_spec(tmp_path, TIMES | {"thursday": "17:00"}))
    assert raised.value.reason == "launchctl_failed"
    assert not list(made.agents_dir.glob("*.plist"))
    assert not (tmp_path / "data" / watchdog.FOLDER / "due").exists()


def test_uninstall_removes_the_watchdog_and_its_expectation(tmp_path: Path) -> None:
    made = _made(tmp_path)
    made.install(_spec(tmp_path))
    assert made.remove(STUDENT, tmp_path / "data")["removed"] is True
    assert not list(made.agents_dir.glob("*.plist"))
    assert not (tmp_path / "data" / watchdog.FOLDER / "due").exists()
    assert watchdog.agenda_notices(tmp_path / "data", NOW + dt.timedelta(days=30)) == ()


@pytest.mark.parametrize(
    ("after", "expected"),
    [
        (dt.datetime(2026, 12, 1, 9, 0), dt.datetime(2026, 12, 1, 16, 15)),  # later today
        (dt.datetime(2026, 12, 1, 16, 15), dt.datetime(2026, 12, 2, 15, 15)),  # a read at its time: tomorrow's
        (dt.datetime(2026, 12, 3, 9, 0), dt.datetime(2026, 12, 4, 16, 15)),  # Thursday has none
        (dt.datetime(2026, 12, 5, 9, 0), dt.datetime(2026, 12, 6, 23, 30)),
    ],
)
def test_the_next_time_is_strictly_after(after: dt.datetime, expected: dt.datetime) -> None:
    assert watchdog.next_slot(TIMES, after) == expected


def test_a_schedule_with_no_time_expects_nothing(tmp_path: Path) -> None:
    data = tmp_path / "data"
    watchdog.expect(data, STUDENT, TIMES, 60, NOW)
    watchdog.expect(data, STUDENT, dict.fromkeys(TIMES, ""), 60, NOW)
    assert not (data / watchdog.FOLDER / "due").exists()


def test_the_agenda_line_holds_while_the_read_has_not_started(tmp_path: Path) -> None:
    data = tmp_path / "data"
    watchdog.expect(data, STUDENT, TIMES, 60, NOW)
    assert watchdog.agenda_notices(data, dt.datetime(2026, 12, 1, 17, 24)) == ()
    (line,) = watchdog.agenda_notices(data, dt.datetime(2026, 12, 1, 17, 25))
    assert line.startswith("⚠ La lectura programada de Classroom no arranca desde el 01/12 a las 16:15.")
    # A Mac off for days: still the first time missed.
    assert watchdog.agenda_notices(data, dt.datetime(2026, 12, 4, 9, 0)) == (line,)
    watchdog.expect(data, STUDENT, TIMES, 60, dt.datetime(2026, 12, 4, 16, 15))  # a read starts
    assert watchdog.agenda_notices(data, dt.datetime(2026, 12, 4, 18, 0)) == ()


def test_a_damaged_expectation_says_nothing(tmp_path: Path) -> None:
    folder = tmp_path / "data" / watchdog.FOLDER
    folder.mkdir(parents=True)
    (folder / "due").write_text("half")
    assert watchdog.overdue(tmp_path / "data", NOW) is None


# The script itself, under /bin/sh with fake tools.


@dataclass
class Bench:
    folder: Path
    plist: Path
    tools: Path
    calls: Path

    def run(self) -> subprocess.CompletedProcess[str]:
        env = {"PATH": f"{self.tools}:/usr/bin:/bin", "CALLS": str(self.calls)}
        argv = ["/bin/sh", "-c", watchdog.SCRIPT, watchdog.NAME, str(self.folder), str(self.plist), "job.x"]
        return subprocess.run(
            [*argv, watchdog.ADVICE, "7"], env=env, capture_output=True, text=True, check=True, timeout=10
        )

    def notified(self) -> list[str]:
        if not self.calls.exists():
            return []
        return [line for line in self.calls.read_text().splitlines() if line.startswith("osascript")]


def _tool(folder: Path, name: str, body: str) -> None:
    path = folder / name
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _bench(tmp_path: Path, print_exit: int = 0, print_text: str = "state = waiting", show: int = 0) -> Bench:
    tools, folder = tmp_path / "tools", tmp_path / "data" / watchdog.FOLDER
    tools.mkdir()
    folder.mkdir(parents=True)
    calls = tmp_path / "calls"
    _tool(tools, "id", "echo 501")
    # A late check waits for the late read: here the wait is when it writes `skipped`.
    _tool(tools, "sleep", f'echo "sleep $*" >> "$CALLS"; date +%s > "{folder}/skipped"')
    _tool(tools, "launchctl", f'echo "launchctl $*" >> "$CALLS"; echo "{print_text}"; exit {print_exit}')
    # The notice is the second-to-last argument, the title the last.
    _tool(tools, "osascript", 'for a; do t=$p; p=$a; done; echo "osascript [$t] [$p]" >> "$CALLS"; exit ' + str(show))
    plist = tmp_path / "read.plist"
    plist.write_text("<plist/>")
    (folder / "notice").write_text("alfabeta (s9): la lectura programada de Classroom del 01/12 a las 16:15\n")
    return Bench(folder, plist, tools, calls)


def _expect(bench: Bench, due_in: int, slot_ago: int = 4200) -> int:
    now = int(time.time())
    (bench.folder / "due").write_text(f"{now + due_in} {now - slot_ago}\n")
    return now + due_in


def test_the_script_says_nothing_before_the_check_is_due(tmp_path: Path) -> None:
    bench = _bench(tmp_path)
    _expect(bench, due_in=600)
    assert bench.run().stdout == "" and bench.notified() == []


def test_the_script_says_nothing_without_an_expectation(tmp_path: Path) -> None:
    bench = _bench(tmp_path)
    assert bench.run().stdout == "" and bench.notified() == []


def test_a_read_that_never_started_is_notified_once(tmp_path: Path) -> None:
    bench = _bench(tmp_path)
    due = _expect(bench, due_in=-60)
    out = bench.run()
    assert bench.notified() == [
        "osascript [alfabeta (s9): la lectura programada de Classroom del 01/12 a las 16:15 (not_started). "
        f"{watchdog.ADVICE}] [alfabeta]"
    ]
    assert (bench.folder / "notified").read_text().split()[0] == str(due)
    assert out.stdout.startswith("alfabeta: ") and "did not start (not_started); the family was notified" in out.stdout
    assert STUDENT not in out.stdout
    bench.run()  # the next check of the same time
    assert len(bench.notified()) == 1


@pytest.mark.parametrize(
    ("setup", "reason"),
    [
        ({"gone": True}, "agent_missing"),
        ({"print_exit": 113}, "agent_unloaded"),
        ({"skipped": True}, "mac_asleep"),
        ({"print_text": "last exit reason = spawn failed"}, "spawn_failed"),
    ],
)
def test_the_notice_says_why_as_far_as_it_can_tell(tmp_path: Path, setup: dict[str, Any], reason: str) -> None:
    bench = _bench(
        tmp_path, print_exit=setup.get("print_exit", 0), print_text=setup.get("print_text", "state = waiting")
    )
    _expect(bench, due_in=-60, slot_ago=4200)
    if setup.get("gone"):
        bench.plist.unlink()
    if setup.get("skipped"):  # the read ran when the Mac woke, after its window
        (bench.folder / "skipped").write_text(f"{int(time.time()) - 30}\n")
    bench.run()
    (call,) = bench.notified()
    assert f"({reason})." in call


def test_while_it_lasts_the_notice_comes_again_once_a_day(tmp_path: Path) -> None:
    bench = _bench(tmp_path)
    due = _expect(bench, due_in=-60)
    now = int(time.time())
    (bench.folder / "notified").write_text(f"{due} {now - watchdog.AGAIN_SECONDS + 600}\n")
    bench.run()
    assert bench.notified() == []  # told less than a day ago
    (bench.folder / "notified").write_text(f"{due} {now - watchdog.AGAIN_SECONDS - 1}\n")
    bench.run()
    assert len(bench.notified()) == 1


def test_a_late_check_lets_the_late_read_say_the_mac_slept(tmp_path: Path) -> None:
    bench = _bench(tmp_path)
    _expect(bench, due_in=-600)  # the Mac woke after the check's time: both jobs start together
    bench.run()
    assert "sleep 7" in bench.calls.read_text()
    assert "(mac_asleep)." in bench.notified()[0]


def test_a_check_on_time_does_not_wait(tmp_path: Path) -> None:
    bench = _bench(tmp_path)
    _expect(bench, due_in=-60)
    bench.run()
    assert "sleep" not in bench.calls.read_text()


def test_a_skip_before_the_time_is_not_a_sleep_through_it(tmp_path: Path) -> None:
    bench = _bench(tmp_path)
    _expect(bench, due_in=-60, slot_ago=4200)
    (bench.folder / "skipped").write_text(f"{int(time.time()) - 86400}\n")  # yesterday's
    bench.run()
    assert "(not_started)." in bench.notified()[0]


def test_a_notice_the_mac_could_not_show_is_tried_again(tmp_path: Path) -> None:
    bench = _bench(tmp_path, show=1)
    _expect(bench, due_in=-60)
    out = bench.run()
    assert "the Mac could not show it" in out.stdout and not (bench.folder / "notified").exists()
    bench.run()
    assert len(bench.notified()) == 2


def test_the_notice_never_becomes_applescript(tmp_path: Path) -> None:
    bench = _bench(tmp_path)
    _expect(bench, due_in=-60)
    (bench.folder / "notice").write_text('" & (do shell script "touch /tmp/x") & "\n')
    bench.run()
    (call,) = bench.notified()
    assert call.startswith('osascript [" & (do shell script')  # one argument, as given


def test_the_installed_script_is_the_one_tested(tmp_path: Path) -> None:
    made = _made(tmp_path)
    made.install(_spec(tmp_path))
    assert _job(made)["ProgramArguments"][2:4] == [watchdog.SCRIPT, watchdog.NAME]
    assert os.path.basename(_job(made)["ProgramArguments"][0]) == "sh"
