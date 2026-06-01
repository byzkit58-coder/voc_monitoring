from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import pytest
from bs4 import BeautifulSoup

import analyzer
import config
import crawler
import db
import reporter
import scheduler


NOW: Final[str] = "2026-06-01T10:30:00+09:00"


def sample_post() -> db.PostRecord:
    return db.PostRecord(
        post_url="https://architect.drimage.com/forum/free/777",
        title="파일 열기 오류",
        author="tester",
        body="파일이 안 열림",
        created_at="2026. 06. 01. 10:00",
        matched_keywords="오류|안 열림",
        content_hash=db.make_content_hash("파일 열기 오류", "파일이 안 열림"),
        first_seen_at=NOW,
        last_seen_at=NOW,
        crawled_at=NOW,
    )


def test_cli_settings_parse_automation_options() -> None:
    settings = config.settings_from_args(
        [
            "--pages",
            "7",
            "--interval-hours",
            "3",
            "--once",
            "--report-only",
            "--no-ai",
            "--include-body-keywords",
        ],
    )

    assert settings.pages == 7
    assert settings.interval_hours == 3
    assert settings.once is True
    assert settings.report_only is True
    assert settings.use_ai is False
    assert settings.include_body_keywords is True
    assert settings.reports_dir == Path("output/reports")


def test_file_lock_blocks_concurrent_runs(tmp_path: Path) -> None:
    lock_path = tmp_path / "monitor.lock"

    with scheduler.single_instance(lock_path):
        with pytest.raises(scheduler.LockAlreadyHeldError):
            with scheduler.single_instance(lock_path):
                pass

    assert not lock_path.exists()


def test_crawler_can_filter_by_body_keywords(monkeypatch: pytest.MonkeyPatch) -> None:
    list_html = (
        '<ul class="post_list"><li class="post_item">'
        '<div class="post_title"><a href="/forum/free/777">'
        '<div class="post_title_inner"><span class="text">일반 문의</span></div>'
        "</a></div>"
        '<span class="profile_author_text">tester</span>'
        '<span class="post_date">2026.06.01</span>'
        "</li></ul>"
    )
    detail_html = (
        '<section class="section_post_detail">'
        '<h2 class="detail_title">일반 문의</h2>'
        '<span class="user_info_text">tester</span>'
        '<span class="user_info_time">2026. 06. 01. 10:00</span>'
        '<div class="detail_editor"><p>파일이 안 열림</p></div>'
        "</section>"
    )

    def fake_fetch_html(url: str) -> BeautifulSoup:
        html = detail_html if url.endswith("/777") else list_html
        return BeautifulSoup(html, "html.parser")

    monkeypatch.setattr(crawler, "fetch_html", fake_fetch_html)

    title_only, _ = crawler.crawl_posts_for_monitoring(pages=range(1, 2))
    body_included, _ = crawler.crawl_posts_for_monitoring(
        pages=range(1, 2),
        include_body_keywords=True,
    )

    assert title_only == []
    assert body_included[0].matched_keywords == "안 열림"


def test_reporter_writes_timestamped_and_latest_reports(tmp_path: Path) -> None:
    reports_dir = tmp_path / "reports"
    run_at = datetime(2026, 6, 1, 10, 30, tzinfo=UTC)
    post = sample_post()

    with db.connect(tmp_path / "monitor.db") as conn:
        db.init_db(conn)
        _ = db.upsert_post(conn, post)
        db.insert_analysis(conn, analyzer.rule_based_analyze(post))
        paths = reporter.write_monitoring_reports(
            conn,
            [post.post_url],
            reporter.RunReportStats(
                crawled_count=1,
                new_count=1,
                updated_count=0,
                crawl_failures=0,
                analysis_failures=0,
            ),
            reports_dir,
            run_at,
        )

    assert paths.new_posts_csv.name == "new_posts_20260601_1930.csv"
    assert paths.summary_xlsx.name == "summary_20260601_1930.xlsx"
    assert (reports_dir / "latest_new_posts_report.xlsx").exists()
    assert (reports_dir / "latest_summary_report.xlsx").exists()
    with paths.new_posts_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        assert list(csv.DictReader(handle))[0]["제목"] == "파일 열기 오류"
    summary_text = paths.summary_csv.read_text(encoding="utf-8-sig")
    assert "총 수집 글 수" in summary_text
    assert "최근 24시간 신규 글 수" in summary_text
