from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import requests

from analyzers import bug_signal_analyzer
from storage import db

REQUEST_TIMEOUT: Final[tuple[int, int]] = (5, 15)


@dataclass(frozen=True, slots=True)
class NotificationResult:
    attempted_posts: int
    sent_channels: int


def send_bug_post_notifications(
    posts: list[db.PostRecord],
    slack_webhook_url: str,
    discord_webhook_url: str,
    error_log: Path,
) -> NotificationResult:
    if not posts or (not slack_webhook_url and not discord_webhook_url):
        return NotificationResult(attempted_posts=0, sent_channels=0)
    message = _message(posts)
    sent_channels = 0
    if slack_webhook_url:
        sent_channels += _post_json(slack_webhook_url, {"text": message}, "slack", error_log)
    if discord_webhook_url:
        sent_channels += _post_json(discord_webhook_url, {"content": message}, "discord", error_log)
    return NotificationResult(attempted_posts=len(posts), sent_channels=sent_channels)


def _message(posts: list[db.PostRecord]) -> str:
    lines = [f"Architect 신규 버그 의심 글 {len(posts)}건"]
    for post in posts[:10]:
        signal = bug_signal_analyzer.analyze_post_signal(post)
        lines.extend(
            [
                f"- 제목: {post.title}",
                f"  작성자: {post.author}",
                f"  매칭 키워드: {', '.join(signal.matched_keywords) or post.matched_keywords}",
                f"  심각도 후보: {signal.severity_candidate}",
                f"  게시글 URL: {post.post_url}",
                f"  수집 시각: {post.crawled_at}",
            ]
        )
    return "\n".join(lines)


def _post_json(url: str, payload: dict[str, str], channel: str, error_log: Path) -> int:
    try:
        response = requests.post(
            url,
            headers={"Content-Type": "application/json"},
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
    except (requests.RequestException, OSError) as exc:
        _log_error(channel, url, exc, error_log)
        return 0
    return 1


def _log_error(stage: str, url: str, error: BaseException, error_log: Path) -> None:
    error_log.parent.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now(UTC).astimezone().isoformat(timespec='seconds')}\t{stage}\t{url}\t{error}\n"
    with error_log.open("a", encoding="utf-8") as handle:
        _ = handle.write(line)
