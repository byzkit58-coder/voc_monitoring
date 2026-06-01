from __future__ import annotations

import sqlite3


def init_notification_logs(conn: sqlite3.Connection) -> None:
    _ = conn.execute(
        "create table if not exists notification_logs ("
        "id integer primary key autoincrement,"
        "post_url text not null unique,"
        "channel text not null,"
        "notified_at text not null"
        ")"
    )


def filter_unnotified(conn: sqlite3.Connection, post_urls: list[str]) -> list[str]:
    if not post_urls:
        return []
    placeholders = ",".join("?" for _ in post_urls)
    rows = conn.execute(
        "select post_url from notification_logs where post_url in (" + placeholders + ")",
        tuple(post_urls),
    ).fetchall()
    notified = {str(row["post_url"]) for row in rows}
    return [post_url for post_url in post_urls if post_url not in notified]


def mark_notified(conn: sqlite3.Connection, post_urls: list[str], channel: str, notified_at: str) -> int:
    if not post_urls:
        return 0
    rows = [(post_url, channel, notified_at) for post_url in post_urls]
    cursor = conn.executemany(
        "insert or ignore into notification_logs (post_url, channel, notified_at) values (?, ?, ?)",
        rows,
    )
    return cursor.rowcount
