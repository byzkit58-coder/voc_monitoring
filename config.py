from __future__ import annotations

import argparse
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

DEFAULT_DB_PATH: Final[Path] = Path("data/architect_bug_monitor.db")
DEFAULT_REPORTS_DIR: Final[Path] = Path("output/reports")
DEFAULT_LOGS_DIR: Final[Path] = Path("logs")
DEFAULT_RUN_LOG: Final[Path] = DEFAULT_LOGS_DIR / "run.log"
DEFAULT_ERRORS_LOG: Final[Path] = DEFAULT_LOGS_DIR / "errors.log"
DEFAULT_LOCK_PATH: Final[Path] = DEFAULT_LOGS_DIR / "architect_bug_monitor.lock"
DEFAULT_PAGES: Final[int] = 10
MAX_PAGES: Final[int] = 10
DEFAULT_UPDATE_URL: Final[str] = "https://architect.drimage.com/news/update/11195"
DEFAULT_FORUM_URL: Final[str] = "https://architect.drimage.com/forum"


@dataclass(frozen=True, slots=True)
class Settings:
    mode: str
    url: str
    forum_url: str
    pages: int
    interval_hours: int | None
    once: bool
    report_only: bool
    use_ai: bool
    include_body_keywords: bool
    notify: bool
    db_path: Path
    reports_dir: Path
    run_log: Path
    errors_log: Path
    lock_path: Path
    slack_webhook_url: str
    discord_webhook_url: str


def settings_from_args(argv: Sequence[str] | None = None) -> Settings:
    load_env_file(Path(".env"))
    parser = _parser()
    namespace = parser.parse_args(argv)
    pages = int(namespace.pages)
    if pages < 1 or pages > MAX_PAGES:
        parser.error(f"--pages must be between 1 and {MAX_PAGES}")
    return Settings(
        mode=str(namespace.mode),
        url=str(namespace.url),
        forum_url=_env("ARCHITECT_FORUM_URL", DEFAULT_FORUM_URL),
        pages=pages,
        interval_hours=namespace.interval_hours,
        once=bool(namespace.once),
        report_only=bool(namespace.report_only),
        use_ai=bool(namespace.use_ai),
        include_body_keywords=bool(namespace.include_body_keywords),
        notify=bool(namespace.notify),
        db_path=Path(_env("ARCHITECT_MONITOR_DB_PATH", str(DEFAULT_DB_PATH))),
        reports_dir=Path(_env("ARCHITECT_MONITOR_REPORTS_DIR", str(DEFAULT_REPORTS_DIR))),
        run_log=Path(_env("ARCHITECT_MONITOR_RUN_LOG", str(DEFAULT_RUN_LOG))),
        errors_log=Path(_env("ARCHITECT_MONITOR_ERRORS_LOG", str(DEFAULT_ERRORS_LOG))),
        lock_path=Path(_env("ARCHITECT_MONITOR_LOCK_PATH", str(DEFAULT_LOCK_PATH))),
        slack_webhook_url=_env("SLACK_WEBHOOK_URL", ""),
        discord_webhook_url=_env("DISCORD_WEBHOOK_URL", ""),
    )


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        _ = os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Architect board bug monitoring")
    _ = parser.add_argument(
        "--mode",
        choices=["forum", "update", "testcases", "automation", "bugreports", "all"],
        default=_env("ARCHITECT_MONITOR_MODE", "forum"),
    )
    _ = parser.add_argument("--url", default=_env("ARCHITECT_UPDATE_URL", DEFAULT_UPDATE_URL))
    _ = parser.add_argument("--pages", type=int, default=_env_int("ARCHITECT_MONITOR_PAGES", DEFAULT_PAGES))
    _ = parser.add_argument("--interval-hours", type=int, default=_env_optional_int("ARCHITECT_MONITOR_INTERVAL_HOURS"))
    _ = parser.add_argument("--once", action="store_true", default=_env_bool("ARCHITECT_MONITOR_ONCE", False))
    _ = parser.add_argument("--report-only", action="store_true", default=_env_bool("ARCHITECT_MONITOR_REPORT_ONLY", False))
    _ = parser.add_argument("--no-ai", action="store_false", dest="use_ai", default=_env_bool("ARCHITECT_MONITOR_USE_AI", True))
    _ = parser.add_argument(
        "--include-body-keywords",
        action="store_true",
        default=_env_bool("ARCHITECT_MONITOR_INCLUDE_BODY_KEYWORDS", False),
    )
    _ = parser.add_argument("--notify", action="store_true", default=_env_bool("ARCHITECT_MONITOR_NOTIFY", False))
    return parser


def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    return default if value is None or not value.strip() else value


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return int(value)


def _env_optional_int(name: str) -> int | None:
    value = os.getenv(name)
    if value is None or not value.strip():
        return None
    return int(value)


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}
