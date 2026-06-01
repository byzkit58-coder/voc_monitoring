from __future__ import annotations

import csv
from pathlib import Path

import analyzer
import config
import pytest
from generators import bug_report_generator
from storage import db


def sample_post() -> db.PostRecord:
    title = "저장 후 실행 불가 문제"
    body = "저장 버튼을 누른 뒤 다시 실행하면 프로그램이 열리지 않습니다."
    return db.PostRecord(
        post_url="https://architect.drimage.com/forum/9001",
        title=title,
        author="community-user",
        body=body,
        created_at="2026. 06. 01. 10:00",
        matched_keywords="불가|문제|안 열림",
        content_hash=db.make_content_hash(title, body),
        first_seen_at="2026-06-01T10:30:00+09:00",
        last_seen_at="2026-06-01T10:30:00+09:00",
        crawled_at="2026-06-01T10:30:00+09:00",
    )


def test_rule_based_bug_report_keeps_candidate_status_and_defaults() -> None:
    report = bug_report_generator.generate_bug_reports([bug_report_generator.post_to_input(sample_post())], use_ai=False)[0]

    assert report["report_status"] == "버그 의심 후보"
    assert report["environment"] == "정보 없음"
    assert report["steps_to_reproduce"] == "본문에 재현 절차 없음"
    assert report["severity"] == "High"
    assert "버전" in report["missing_info"]


def test_bugreport_mode_reads_db_and_writes_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "data" / "monitor.db"
    settings = config.Settings(
        mode="bugreports",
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
    post = sample_post()
    with db.connect(db_path) as conn:
        db.init_db(conn)
        _ = db.upsert_post(conn, post)
        db.insert_analysis(conn, analyzer.rule_based_analyze(post))
    monkeypatch.setattr(bug_report_generator, "OUTPUT_CSV", tmp_path / "output" / "bug_reports" / "bug_report_candidates.csv")
    monkeypatch.setattr(bug_report_generator, "OUTPUT_XLSX", tmp_path / "output" / "bug_reports" / "bug_report_candidates.xlsx")

    exit_code = bug_report_generator.run_bugreport_mode(settings)

    assert exit_code == 0
    assert bug_report_generator.OUTPUT_CSV.exists()
    assert bug_report_generator.OUTPUT_XLSX.exists()
    with bug_report_generator.OUTPUT_CSV.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["source_post_url"] == post.post_url
    assert rows[0]["report_status"] == "버그 의심 후보"
