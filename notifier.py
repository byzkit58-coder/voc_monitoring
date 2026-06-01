from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import requests

REQUEST_TIMEOUT: Final[tuple[int, int]] = (5, 15)


def send_new_posts_summary(
    rows: list[dict[str, str]],
    slack_webhook_url: str,
    discord_webhook_url: str,
    error_log: Path,
) -> int:
    if not rows:
        return 0
    message = _message(rows)
    sent = 0
    if slack_webhook_url:
        sent += _post_json(slack_webhook_url, {"text": message}, "slack", error_log)
    if discord_webhook_url:
        sent += _post_json(discord_webhook_url, {"content": message}, "discord", error_log)
    return sent


def _message(rows: list[dict[str, str]]) -> str:
    lines = [f"Architect 신규/수정 게시글 {len(rows)}건"]
    for row in rows[:10]:
        title = row.get("title", "")
        severity = row.get("severity", "")
        url = row.get("post_url", "")
        lines.append(f"- [{severity}] {title} {url}")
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
    except requests.RequestException as exc:
        _log_error(channel, url, exc, error_log)
        return 0
    return 1


def _log_error(stage: str, url: str, error: BaseException, error_log: Path) -> None:
    error_log.parent.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now(UTC).astimezone().isoformat(timespec='seconds')}\t{stage}\t{url}\t{error}\n"
    with error_log.open("a", encoding="utf-8") as handle:
        _ = handle.write(line)
