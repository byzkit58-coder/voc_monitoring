from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest
import requests

import db
from analyzers import bug_signal_analyzer
from notifiers import messenger
from storage import notification_logs

NOW: Final[str] = "2026-06-01T10:30:00+09:00"


def sample_post() -> db.PostRecord:
    title = "실행 중 튕김 오류"
    body = "저장 버튼을 누른 뒤 프로그램이 종료됩니다."
    return db.PostRecord(
        post_url="https://architect.drimage.com/forum/free/bug-1",
        title=title,
        author="qa-user",
        body=body,
        created_at="2026. 06. 01. 10:00",
        matched_keywords="오류|튕김|종료",
        content_hash=db.make_content_hash(title, body),
        first_seen_at=NOW,
        last_seen_at=NOW,
        crawled_at=NOW,
    )


def test_bug_signal_marks_crash_like_post_as_high_severity() -> None:
    post = sample_post()

    signal = bug_signal_analyzer.analyze_post_signal(post)

    assert signal.severity_candidate == "높음"
    assert "튕김" in signal.matched_keywords
    assert signal.reason


def test_notification_log_filters_already_sent_urls(tmp_path: Path) -> None:
    post = sample_post()
    db_path = tmp_path / "monitor.db"

    with db.connect(db_path) as conn:
        notification_logs.init_notification_logs(conn)
        first_pending = notification_logs.filter_unnotified(conn, [post.post_url])
        _ = notification_logs.mark_notified(conn, [post.post_url], "discord", NOW)
        second_pending = notification_logs.filter_unnotified(conn, [post.post_url])

    assert first_pending == [post.post_url]
    assert second_pending == []


def test_messenger_skips_without_webhook(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_post(*_args: str, **_kwargs: str) -> requests.Response:
        pytest.fail("webhook should not be called without a configured URL")

    monkeypatch.setattr(requests, "post", fail_post)

    result = messenger.send_bug_post_notifications(
        [sample_post()],
        slack_webhook_url="",
        discord_webhook_url="",
        error_log=tmp_path / "errors.log",
    )

    assert result.sent_channels == 0
    assert result.attempted_posts == 0
