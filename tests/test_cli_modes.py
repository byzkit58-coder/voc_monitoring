from __future__ import annotations

from pathlib import Path

import pytest

import forum_monitor
import main
from analyzers import automation_classifier
from crawlers import update_crawler
from generators import bug_report_generator
from generators import test_case_generator


def test_all_mode_runs_pipeline_steps_in_order(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def update_step(_settings: object) -> int:
        calls.append("update")
        return 0

    def testcase_step(_settings: object) -> int:
        calls.append("testcases")
        return 0

    def automation_step() -> int:
        calls.append("automation")
        return 0

    def forum_step(_settings: object) -> int:
        calls.append("forum")
        return 0

    def bugreport_step(_settings: object) -> int:
        calls.append("bugreports")
        return 0

    monkeypatch.setenv("ARCHITECT_MONITOR_DB_PATH", str(tmp_path / "data" / "monitor.db"))
    monkeypatch.setenv("ARCHITECT_MONITOR_REPORTS_DIR", str(tmp_path / "output"))
    monkeypatch.setenv("ARCHITECT_MONITOR_RUN_LOG", str(tmp_path / "logs" / "run.log"))
    monkeypatch.setenv("ARCHITECT_MONITOR_ERRORS_LOG", str(tmp_path / "logs" / "errors.log"))
    monkeypatch.setenv("ARCHITECT_MONITOR_LOCK_PATH", str(tmp_path / "logs" / "monitor.lock"))
    monkeypatch.setattr(update_crawler, "run_update_mode", update_step)
    monkeypatch.setattr(test_case_generator, "run_testcase_mode", testcase_step)
    monkeypatch.setattr(automation_classifier, "run_automation_mode", automation_step)
    monkeypatch.setattr(forum_monitor, "run_once_as_exit_code", forum_step)
    monkeypatch.setattr(bug_report_generator, "run_bugreport_mode", bugreport_step)

    exit_code = main.main(["--mode", "all", "--url", "https://architect.drimage.com/news/update/11195", "--pages", "10"])

    assert exit_code == 0
    assert calls == ["update", "testcases", "automation", "forum", "bugreports"]
