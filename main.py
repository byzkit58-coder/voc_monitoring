from __future__ import annotations

import sys
from collections.abc import Sequence

import config
import forum_monitor
import scheduler
from analyzers import automation_classifier
from crawlers import update_crawler
from generators import bug_report_generator
from generators import test_case_generator


def main(argv: Sequence[str] = ()) -> int:
    settings = config.settings_from_args(argv)
    try:
        with scheduler.single_instance(settings.lock_path):
            if settings.mode == "forum":
                return scheduler.run_with_optional_loop(settings, forum_monitor.run_once_as_exit_code)
            if settings.mode == "update":
                return update_crawler.run_update_mode(settings)
            if settings.mode == "testcases":
                return test_case_generator.run_testcase_mode(settings)
            if settings.mode == "automation":
                return automation_classifier.run_automation_mode()
            if settings.mode == "bugreports":
                return bug_report_generator.run_bugreport_mode(settings)
            if settings.mode == "all":
                return run_all_modes(settings)
            print(f"Unsupported mode: {settings.mode}")
            return 2
    except scheduler.LockAlreadyHeldError as exc:
        forum_monitor.log_run(settings.run_log, f"skipped: {exc}")
        print(f"Another run is already active: {settings.lock_path}")
        return 2


def run_all_modes(settings: config.Settings) -> int:
    steps = [
        ("update", update_crawler.run_update_mode),
        ("testcases", test_case_generator.run_testcase_mode),
        ("automation", _run_automation_step),
        ("forum", forum_monitor.run_once_as_exit_code),
        ("bugreports", bug_report_generator.run_bugreport_mode),
    ]
    for name, step in steps:
        print(f"== {name} ==")
        exit_code = step(settings)
        if exit_code != 0:
            return exit_code
    return 0


def _run_automation_step(_settings: config.Settings) -> int:
    return automation_classifier.run_automation_mode()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
