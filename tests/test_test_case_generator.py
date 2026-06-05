from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

import pytest

import config
from generators import test_case_generator
from storage import db


def test_generator_excludes_non_testable_notice_phrases() -> None:
    items = [
        _item("UP-001", "안녕하세요. 업데이트 내용을 안내드립니다."),
        _item("UP-001-A", "새로운 기회의 땅, 아키텍트입니다."),
        _item("UP-001-B", "신규 콘텐츠"),
        _item("UP-002", "특정 아이템의 구매 제한 수량이 3개로 변경됩니다."),
    ]

    cases = test_case_generator.generate_cases(items, use_ai=False)

    assert len(cases) == 1
    assert cases[0]["source_update_id"] == "UP-002"
    assert "안내드립니다" not in cases[0]["source_text"]


def test_shop_limit_patch_generates_actionable_high_quality_case() -> None:
    item = _item("UP-003", "특정 아이템의 구매 제한 수량이 변경됨")

    case = test_case_generator.generate_cases([item], use_ai=False)[0]

    assert case["test_target"] == "상점 구매 제한 로직"
    assert case["scenario_type"] == "Item/Shop"
    assert "상점에 진입한다" in case["test_steps"]
    assert "제한 수량을 초과" in case["test_steps"]
    assert "재화 차감" in case["expected_result"]
    assert int(case["quality_score"]) >= 90
    assert case["needs_review"] == "false"


def test_low_quality_case_is_excluded_from_default_report() -> None:
    weak = {
        "test_case_id": "TC-LOW",
        "source_update_id": "UP-LOW",
        "source_text": "버전 안내",
        "test_target": "기타",
        "scenario_type": "Feature",
        "test_objective": "업데이트 내용 확인",
        "precondition": "정보 없음",
        "test_steps": "1. 패치노트를 확인한다.",
        "expected_result": "정상적으로 반영되었는지 확인",
        "priority": "Low",
        "test_type": "Functional",
        "automation_candidate": "수동 테스트 권장",
        "quality_score": "0",
        "needs_review": "true",
        "excluded_reason": "",
    }

    rows = test_case_generator.filter_cases_by_quality([weak])

    assert rows == []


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
            "update_id": "UP-004",
            "section": "상점",
            "item_title": "상점 아이템 구매 제한 수량 변경",
            "item_body": "구매 제한 초과 시 추가 구매가 차단되도록 개선됩니다.",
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
    with test_case_generator.OUTPUT_CSV.open("r", encoding="utf-8-sig", newline="") as handle:
        output_rows = list(csv.DictReader(handle))
    assert output_rows[0]["source_update_id"] == "UP-004"
    assert output_rows[0]["quality_score"]
    with sqlite3.connect(db_path) as conn:
        count = conn.execute("select count(*) from update_items").fetchone()[0]
    assert count == 1


def _item(update_id: str, text: str) -> dict[str, str]:
    return {
        "update_id": update_id,
        "section": "패치",
        "item_title": text,
        "item_body": text,
        "source_url": "https://architect.drimage.com/news/update/11195",
        "parsed_at": "2026-06-01T12:00:00+09:00",
    }
