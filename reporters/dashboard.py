from __future__ import annotations

import csv
import importlib
import sqlite3
from collections import Counter
from pathlib import Path
from types import ModuleType
from typing import Final

DB_PATH: Final[Path] = Path("data/architect_bug_monitor.db")
TEST_CASES_PATH: Final[Path] = Path("output/test_cases/update_test_cases.csv")
AUTOMATION_PATH: Final[Path] = Path("output/test_cases/update_test_cases_with_automation.csv")
BUG_REPORTS_PATH: Final[Path] = Path("output/bug_reports/bug_report_candidates.csv")
SAMPLE_DIR: Final[Path] = Path("output/sample_reports")


def load_dashboard_data() -> dict[str, int | list[dict[str, str]] | dict[str, int]]:
    test_cases = _read_csv(TEST_CASES_PATH, SAMPLE_DIR / "sample_update_test_cases.csv")
    automation = _read_csv(AUTOMATION_PATH, SAMPLE_DIR / "sample_update_test_cases_with_automation.csv")
    bug_reports = _read_csv(BUG_REPORTS_PATH, SAMPLE_DIR / "sample_bug_report_candidates.csv")
    posts = _load_posts()
    analyses = _load_latest_analysis()
    return {
        "test_case_count": len(test_cases),
        "automation_fit_count": _count_value(automation, "automation_feasibility", "자동화 적합"),
        "automation_partial_count": _count_value(automation, "automation_feasibility", "부분 자동화 가능"),
        "automation_manual_count": _count_value(automation, "automation_feasibility", "수동 테스트 권장"),
        "bug_post_count": len(posts),
        "bug_report_count": len(bug_reports),
        "severity_distribution": _distribution(analyses, "severity"),
        "feature_distribution": _distribution(analyses, "feature_area"),
        "symptom_distribution": _distribution(analyses, "symptom_type"),
        "recent_posts": posts[:10],
        "recent_bug_reports": bug_reports[:10],
    }


def main() -> None:
    st = importlib.import_module("streamlit")
    data = load_dashboard_data()
    _ = _call(st, "set_page_config", page_title="QA Monitor Portfolio", layout="wide")
    _ = _call(st, "title", "QA 업데이트/버그 모니터링 대시보드")
    _metrics(st, data)
    _ = _call(st, "subheader", "심각도별 분포")
    _ = _call(st, "bar_chart", data["severity_distribution"])
    _ = _call(st, "subheader", "기능 영역 분포")
    _ = _call(st, "bar_chart", data["feature_distribution"])
    _ = _call(st, "subheader", "증상 유형 분포")
    _ = _call(st, "bar_chart", data["symptom_distribution"])
    _ = _call(st, "subheader", "최근 신규 버그 의심 글")
    _ = _call(st, "dataframe", data["recent_posts"], use_container_width=True)
    _ = _call(st, "subheader", "최근 생성 버그 리포트 후보")
    _ = _call(st, "dataframe", data["recent_bug_reports"], use_container_width=True)


def _metrics(st: ModuleType, data: dict[str, int | list[dict[str, str]] | dict[str, int]]) -> None:
    labels = [
        ("생성 TC", "test_case_count"),
        ("자동화 적합", "automation_fit_count"),
        ("부분 자동화", "automation_partial_count"),
        ("수동 권장", "automation_manual_count"),
        ("버그 의심 글", "bug_post_count"),
        ("버그 리포트 후보", "bug_report_count"),
    ]
    for label, key in labels:
        _ = _call(st, "metric", label, data[key])


def _load_posts() -> list[dict[str, str]]:
    if DB_PATH.exists():
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            table = conn.execute("select name from sqlite_master where type = 'table' and name = 'posts'").fetchone()
            if table is not None:
                rows = conn.execute(
                    "select created_at, author, title, post_url, matched_keywords, first_seen_at "
                    "from posts order by first_seen_at desc limit 50",
                ).fetchall()
                return [_string_row(row) for row in rows]
    return _read_csv(SAMPLE_DIR / "sample_forum_bug_posts.csv", SAMPLE_DIR / "sample_forum_bug_posts.csv")


def _load_latest_analysis() -> list[dict[str, str]]:
    if not DB_PATH.exists():
        return _read_csv(SAMPLE_DIR / "sample_analysis.csv", SAMPLE_DIR / "sample_analysis.csv")
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        table = conn.execute("select name from sqlite_master where type = 'table' and name = 'analysis'").fetchone()
        if table is None:
            return _read_csv(SAMPLE_DIR / "sample_analysis.csv", SAMPLE_DIR / "sample_analysis.csv")
        rows = conn.execute(
            "select feature_area, symptom_type, severity from analysis "
            "where id in (select max(id) from analysis group by post_url)",
        ).fetchall()
    return [_string_row(row) for row in rows]


def _read_csv(primary: Path, fallback: Path) -> list[dict[str, str]]:
    path = primary if primary.exists() else fallback
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _count_value(rows: list[dict[str, str]], field: str, value: str) -> int:
    return sum(1 for row in rows if row.get(field) == value)


def _distribution(rows: list[dict[str, str]], field: str) -> dict[str, int]:
    counts = Counter(row.get(field, "정보 없음") or "정보 없음" for row in rows)
    return dict(counts)


def _string_row(row: sqlite3.Row) -> dict[str, str]:
    return {key: "" if row[key] is None else str(row[key]) for key in row.keys()}


def _call(module: ModuleType, name: str, *args: object, **kwargs: object) -> object:
    return getattr(module, name)(*args, **kwargs)


if __name__ == "__main__":
    main()
