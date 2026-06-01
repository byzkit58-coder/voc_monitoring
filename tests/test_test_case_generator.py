from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

import pytest

import config
from generators import test_case_generator
from storage import db


def test_rule_based_test_case_generation_classifies_regression() -> None:
    item = {
        "update_id": "11195-001",
        "section": "오류 수정",
        "item_title": "PDF 출력 오류 수정",
        "item_body": "일부 도면에서 선이 누락되던 문제를 수정했습니다.",
        "source_url": "https://architect.drimage.com/news/update/11195",
        "parsed_at": "2026-06-01T12:00:00+09:00",
    }

    cases = test_case_generator.generate_cases([item], use_ai=False)

    assert len(cases) == 1
    assert cases[0]["update_id"] == "11195-001"
    assert cases[0]["priority"] == "High"
    assert cases[0]["test_type"] == "Regression"
    assert cases[0]["test_steps"].startswith("1.")
    assert "누락" in cases[0]["expected_result"]


def test_testcase_mode_reads_update_items_and_writes_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "data" / "monitor.db"
    settings = config.Settings(
        mode="testcases",
        url="https://architect.drimage.com/news/update/11195",
        forum_url="https://architect.drimage.com/forum",
        pages=10,
        interval_hours=None,
        once=False,
        report_only=False,
        use_ai=False,
        include_body_keywords=False,
        notify=False,
        db_path=db_path,
        reports_dir=tmp_path / "reports",
        run_log=tmp_path / "logs" / "run.log",
        errors_log=tmp_path / "logs" / "errors.log",
        lock_path=tmp_path / "logs" / "monitor.lock",
        slack_webhook_url="",
        discord_webhook_url="",
    )
    rows = [
        {
            "update_id": "11195-002",
            "section": "신규 기능",
            "item_title": "새 도구 추가",
            "item_body": "모델 검토용 새 도구를 추가했습니다.",
            "source_url": settings.url,
            "parsed_at": "2026-06-01T12:00:00+09:00",
        }
    ]
    with db.connect(db_path) as conn:
        db.init_update_items(conn)
        _ = db.replace_update_items(conn, rows)
    monkeypatch.setattr(test_case_generator, "OUTPUT_CSV", tmp_path / "output" / "test_cases" / "update_test_cases.csv")
    monkeypatch.setattr(test_case_generator, "OUTPUT_XLSX", tmp_path / "output" / "test_cases" / "update_test_cases.xlsx")

    exit_code = test_case_generator.run_testcase_mode(settings)

    assert exit_code == 0
    assert test_case_generator.OUTPUT_CSV.exists()
    assert test_case_generator.OUTPUT_XLSX.exists()
    with test_case_generator.OUTPUT_CSV.open("r", encoding="utf-8-sig", newline="") as handle:
        output_rows = list(csv.DictReader(handle))
    assert output_rows[0]["test_case_id"].startswith("TC-11195-002")
    assert output_rows[0]["priority"] in {"High", "Medium"}
    with sqlite3.connect(db_path) as conn:
        count = conn.execute("select count(*) from update_items").fetchone()[0]
    assert count == 1
