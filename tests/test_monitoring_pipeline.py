from __future__ import annotations

import csv
import sqlite3
from pathlib import Path
from typing import Final

import pytest

import analyzer
import db
import forum_monitor
import main
import reporter
from notifiers import messenger


NOW: Final[str] = "2026-06-01T10:30:00+09:00"


def sample_post(url: str = "https://architect.drimage.com/forum/free/1", body: str = "설치 후 실행 안됨") -> db.PostRecord:
    return db.PostRecord(
        post_url=url,
        title="설치 실행 문제",
        author="tester",
        body=body,
        created_at="2026. 06. 01. 10:00",
        matched_keywords="안됨|문제",
        content_hash=db.make_content_hash("설치 실행 문제", body),
        first_seen_at=NOW,
        last_seen_at=NOW,
        crawled_at=NOW,
    )


def test_db_upsert_detects_new_unchanged_and_updated_posts(tmp_path: Path) -> None:
    db_path = tmp_path / "monitor.db"
    post = sample_post()
    updated = sample_post(body="설치 후 실행 안됨 오류 코드 E01")

    with db.connect(db_path) as conn:
        db.init_db(conn)
        first = db.upsert_post(conn, post)
        second = db.upsert_post(conn, post)
        third = db.upsert_post(conn, updated)

    assert first.status == "new"
    assert second.status == "unchanged"
    assert third.status == "updated"
    assert third.post.body == "설치 후 실행 안됨 오류 코드 E01"


def test_rule_based_analysis_returns_required_classification() -> None:
    result = analyzer.rule_based_analyze(sample_post(body="로그인 후 앱이 튕김"))

    assert result.feature_area == "로그인/계정"
    assert result.symptom_type == "튕김/종료"
    assert result.severity == "높음"
    assert result.confidence_score >= 60
    assert result.possible_causes
    assert result.missing_info


def test_openai_analysis_falls_back_when_json_is_incomplete(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log_path = tmp_path / "logs" / "openai-fallback.log"

    def fake_request(_post: db.PostRecord, _api_key: str, _model: str) -> str:
        return '{"feature_area": "설치/실행"}'

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(analyzer, "ERROR_LOG", log_path)
    monkeypatch.setattr(analyzer, "_request_openai_json", fake_request)

    result = analyzer.analyze_post(sample_post())

    assert result.feature_area == "설치/실행"
    assert result.symptom_type == "실행 불가"
    assert result.reasoning_summary.startswith("rule-based")
    assert "openai_analysis" in log_path.read_text(encoding="utf-8")


def test_reporter_writes_latest_and_cumulative_reports(tmp_path: Path) -> None:
    db_path = tmp_path / "monitor.db"
    output_dir = tmp_path / "output"
    post = sample_post()
    analysis = analyzer.rule_based_analyze(post)

    with db.connect(db_path) as conn:
        db.init_db(conn)
        _ = db.upsert_post(conn, post)
        db.insert_analysis(conn, analysis)
        latest_paths = reporter.write_latest_new_posts_report(conn, [post.post_url], output_dir)
        summary_paths = reporter.write_cumulative_summary_report(conn, output_dir)

    assert latest_paths.csv_path.name == "latest_new_posts_report.csv"
    assert latest_paths.xlsx_path.name == "latest_new_posts_report.xlsx"
    assert summary_paths.csv_path.name == "cumulative_summary_report.csv"
    with latest_paths.csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        latest_rows = list(csv.DictReader(handle))
    assert latest_rows[0]["post_url"] == post.post_url
    assert "기능 영역별 건수" in summary_paths.csv_path.read_text(encoding="utf-8-sig")


def test_main_processes_only_new_or_changed_posts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "data" / "monitor.db"
    output_dir = tmp_path / "output"
    log_path = tmp_path / "logs" / "errors.log"
    post = sample_post()
    analyzed: list[str] = []

    def fake_crawl_posts(_pages: range, _include_body_keywords: bool, _start_url: str) -> tuple[list[db.PostRecord], int]:
        return [post], 0

    def fake_analyze_post(item: db.PostRecord, use_ai: bool = True) -> db.AnalysisRecord:
        assert use_ai is True
        analyzed.append(item.post_url)
        return analyzer.rule_based_analyze(item)

    monkeypatch.setattr(forum_monitor, "crawl_posts_for_monitoring", fake_crawl_posts)
    monkeypatch.setattr(analyzer, "analyze_post", fake_analyze_post)
    monkeypatch.setenv("ARCHITECT_MONITOR_DB_PATH", str(db_path))
    monkeypatch.setenv("ARCHITECT_MONITOR_REPORTS_DIR", str(output_dir))
    monkeypatch.setenv("ARCHITECT_MONITOR_ERRORS_LOG", str(log_path))
    monkeypatch.setenv("ARCHITECT_MONITOR_LOCK_PATH", str(tmp_path / "logs" / "monitor.lock"))

    first_code = main.main()
    second_code = main.main()

    output = capsys.readouterr().out
    assert first_code == 0
    assert second_code == 0
    assert analyzed == [post.post_url]
    assert "New or changed posts: 1" in output
    assert "New or changed posts: 0" in output
    with sqlite3.connect(db_path) as conn:
        analysis_count = conn.execute("select count(*) from analysis").fetchone()[0]
    assert analysis_count == 1


def test_forum_notify_sends_only_new_posts_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "data" / "monitor.db"
    post = sample_post()
    sent_batches: list[list[str]] = []

    def fake_crawl_posts(_pages: range, _include_body_keywords: bool, _start_url: str) -> tuple[list[db.PostRecord], int]:
        return [post], 0

    def fake_analyze_post(item: db.PostRecord, use_ai: bool = True) -> db.AnalysisRecord:
        _ = use_ai
        return analyzer.rule_based_analyze(item)

    def fake_send(
        posts: list[db.PostRecord],
        slack_webhook_url: str,
        discord_webhook_url: str,
        error_log: Path,
    ) -> messenger.NotificationResult:
        _ = slack_webhook_url
        _ = discord_webhook_url
        _ = error_log
        sent_batches.append([item.post_url for item in posts])
        return messenger.NotificationResult(attempted_posts=len(posts), sent_channels=1)

    monkeypatch.setattr(forum_monitor, "crawl_posts_for_monitoring", fake_crawl_posts)
    monkeypatch.setattr(analyzer, "analyze_post", fake_analyze_post)
    monkeypatch.setattr(messenger, "send_bug_post_notifications", fake_send)
    monkeypatch.setenv("ARCHITECT_MONITOR_DB_PATH", str(db_path))
    monkeypatch.setenv("ARCHITECT_MONITOR_REPORTS_DIR", str(tmp_path / "output"))
    monkeypatch.setenv("ARCHITECT_MONITOR_ERRORS_LOG", str(tmp_path / "logs" / "errors.log"))
    monkeypatch.setenv("ARCHITECT_MONITOR_LOCK_PATH", str(tmp_path / "logs" / "monitor.lock"))
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://example.invalid/webhook")

    first_code = main.main(["--notify"])
    second_code = main.main(["--notify"])

    assert first_code == 0
    assert second_code == 0
    assert sent_batches == [[post.post_url]]
    with sqlite3.connect(db_path) as conn:
        notification_count = conn.execute("select count(*) from notification_logs").fetchone()[0]
    assert notification_count == 1
