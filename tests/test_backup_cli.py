"""`backup push|restore` and the `no_state` brake of `classroom plan|apply` (spec 001 FR-035a, T093).

The sandbox's invented student `sample`; Drive is test_backup's fake, handed in as the opener.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from alfabeta import backup_cli, config
from alfabeta.google import accounts
from tests.test_backup import DAY, FakeDrive
from tests.test_plan_apply_us1 import Box, cli

STUDENT = "sample"


@pytest.fixture
def box(tmp_path: Path) -> Iterator[Box]:
    """The sandbox's student with a run of its own, as test_plan_apply_us1's fixture."""
    made = Box(tmp_path / "box")
    assert cli(made.home, "sandbox", "prepare").returncode == 0
    made.take()
    yield made
    made.release()


def _opener(drive: FakeDrive, seen: list[tuple[str, str]] | None = None) -> backup_cli.Opener:
    def open_drive(student: str, alias: str, root_path: str, cache: Path) -> FakeDrive:
        if seen is not None:
            seen.append((alias, root_path))
        return drive

    return open_drive  # type: ignore[return-value]  # the fake is structurally a BackupDrive


def _log(of: Box) -> list[dict[str, object]]:
    return [json.loads(line) for line in (of.data / "log.jsonl").read_text().splitlines() if line.strip()]


@pytest.mark.parametrize("verb", ["plan", "apply"])
def test_a_run_without_its_state_over_placed_copies_stops_and_writes_nothing(box: Box, verb: str) -> None:
    box.collect_and_plan()
    box.apply()
    placed = box.files()
    (box.data / "state.json").unlink()
    done = box("classroom", verb, "--student", STUDENT)
    assert done.returncode == 1 and json.loads(done.stdout.splitlines()[-1]) == {"ok": False, "reason": "no_state"}
    assert "backup restore" in done.stderr
    assert box.files() == placed and not (box.data / "state.json").exists()
    assert _log(box)[-1]["reason"] == "no_state" and _log(box)[-1]["result"] == "stopped"
    box.take()  # the stop released the lock: the fixture's release needs a run of its own


def test_a_first_run_over_an_empty_base_folder_is_not_stopped(box: Box) -> None:
    assert not (box.data / "state.json").exists()
    box.collect_and_plan()  # asserts plan's exit 0


def test_push_and_restore_through_the_commands(box: Box, tmp_path: Path) -> None:
    box.collect_and_plan()
    box.apply()
    box.release()
    drive, seen = FakeDrive(), list[tuple[str, str]]()
    root = box.home / STUDENT
    (root / "data" / "reference").mkdir()
    (root / "data" / "reference" / "hoja.pdf").write_bytes(b"%PDF hoja")
    assert backup_cli.cmd_push(box.home, STUDENT, _opener(drive, seen), DAY) == 0
    cfg = config.load(box.home, STUDENT, backup_cli.TABLES)
    student_alias = next(a for a, acc in cfg.accounts.items() if acc.role == "student")
    assert seen == [(student_alias, cfg.drive_root)]
    pushed = [line for line in _log(box) if line.get("type") == "backup"]
    assert pushed[-1]["result"] == "ok" and pushed[-1]["snapshot"] == "records-20261130.json"
    assert "hoja.pdf" not in json.dumps(pushed)  # counts, never a path of the working folders

    lost = tmp_path / "lost"
    assert backup_cli.cmd_restore(lost, STUDENT, _opener(drive)) == 1  # no config.toml and no --drive-root
    assert backup_cli.cmd_restore(lost, STUDENT, _opener(drive), drive_root="x/alfabeta", alias=student_alias) == 0
    for relative in ("config.toml", "data/state.json", "data/decisions.json", "data/reference/hoja.pdf"):
        assert (lost / STUDENT / relative).read_bytes() == (root / relative).read_bytes(), relative
    assert backup_cli.cmd_restore(lost, STUDENT, _opener(drive)) == 1  # now it holds state: refused
    box.take()


def test_a_push_of_a_home_without_state_fails_and_says_so(box: Box, capsys: pytest.CaptureFixture[str]) -> None:
    box.release()
    drive = FakeDrive()
    assert backup_cli.cmd_push(box.home, STUDENT, _opener(drive), DAY) == 1
    out = capsys.readouterr()
    assert json.loads(out.out.splitlines()[-1]) == {"ok": False, "reason": "no_state"}
    assert drive.uploads == [] and _log(box)[-1]["reason"] == "no_state"
    box.take()


def test_a_drive_that_cannot_be_reached_is_exit_two(box: Box) -> None:
    box.collect_and_plan()
    box.apply()
    box.release()

    def unreachable(student: str, alias: str, root_path: str, cache: Path) -> FakeDrive:
        raise accounts.LinkError("no_token")

    assert backup_cli.cmd_push(box.home, STUDENT, unreachable, DAY) == 2  # type: ignore[arg-type]
    assert _log(box)[-1]["reason"] == "no_token"
    box.take()


def test_restore_refuses_a_student_id_that_is_a_path(tmp_path: Path) -> None:
    assert backup_cli.cmd_restore(tmp_path, "../x", _opener(FakeDrive()), drive_root="r", alias="a") == 1
    assert backup_cli.cmd_restore(tmp_path, "s1", _opener(FakeDrive()), "2026-11-30", "r", "a") == 1
    assert list(tmp_path.iterdir()) == []


def test_a_restore_of_a_whole_lost_home_needs_no_home_folder(tmp_path: Path, box: Box) -> None:
    box.collect_and_plan()
    box.apply()
    box.release()
    drive = FakeDrive()
    assert backup_cli.cmd_push(box.home, STUDENT, _opener(drive), DAY) == 0
    shutil.rmtree(box.home / STUDENT)
    alias = "alumno"
    assert backup_cli.cmd_restore(box.home, STUDENT, _opener(drive), drive_root="r", alias=alias) == 0
    assert (box.home / STUDENT / "data" / "state.json").is_file()
    box.take()


def test_after_the_brake_a_restore_lets_the_run_go_on_with_nothing_duplicated(box: Box) -> None:
    """The brake's way out works with the decisions still there (review of #309)."""
    box.collect_and_plan()
    box.apply()
    placed = box.files()
    box.release()
    drive = FakeDrive()
    assert backup_cli.cmd_push(box.home, STUDENT, _opener(drive), DAY) == 0
    (box.data / "state.json").unlink()
    box.take()
    assert box("classroom", "plan", "--student", STUDENT).returncode == 1  # no_state, lock released
    assert (box.data / "decisions.json").is_file()
    assert backup_cli.cmd_restore(box.home, STUDENT, _opener(drive)) == 0
    box.take()
    box.collect_and_plan()
    again, _ = box.apply()
    assert (again["added"], again["changed"]) == (0, 0) and box.files() == placed


def test_start_empty_is_the_explicit_way_on_without_a_backup(box: Box) -> None:
    box.collect_and_plan()
    box.apply()
    (box.data / "state.json").unlink()
    box.release()
    done = cli(box.home, "backup", "start-empty", "--student", STUDENT)
    assert done.returncode == 0 and json.loads((box.data / "state.json").read_text()) == {}
    assert _log(box)[-1]["action"] == "start_empty"
    assert cli(box.home, "backup", "start-empty", "--student", STUDENT).returncode == 1
    box.take()
    box.collect_and_plan()  # not stopped any more
