from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

DB_PATH = Path("data/architect_bug_monitor.db")


@dataclass(frozen=True, slots=True)
class PostRecord:
    post_url: str
    title: str
    author: str
    body: str
    created_at: str
    matched_keywords: str
    content_hash: str
    first_seen_at: str
    last_seen_at: str
    crawled_at: str


@dataclass(frozen=True, slots=True)
class PostChange:
    status: Literal["new", "updated", "unchanged"]
    post: PostRecord


@dataclass(frozen=True, slots=True)
class AnalysisRecord:
    post_url: str
    feature_area: str
    symptom_type: str
    severity: str
    possible_causes: list[str]
    missing_info: list[str]
    confidence_score: int
    reasoning_summary: str
    analyzed_at: str


@contextmanager
def connect(db_path: Path = DB_PATH) -> Generator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(conn: sqlite3.Connection) -> None:
    _ = conn.executescript(
        "create table if not exists posts ("
        """
            id integer primary key autoincrement,
            post_url text not null unique,
            title text not null,
            author text not null,
            body text not null,
            created_at text not null,
            matched_keywords text not null,
            content_hash text not null,
            first_seen_at text not null,
            last_seen_at text not null,
            crawled_at text not null
        );"""
        + "create table if not exists analysis ("
        """
            id integer primary key autoincrement,
            post_url text not null,
            feature_area text not null,
            symptom_type text not null,
            severity text not null,
            possible_causes text not null,
            missing_info text not null,
            confidence_score integer not null,
            reasoning_summary text not null,
            analyzed_at text not null
        );"""
    )


def init_update_items(conn: sqlite3.Connection) -> None:
    _ = conn.execute(
        "create table if not exists update_items ("
        "id integer primary key autoincrement,"
        "update_id text not null unique,"
        "section text not null,"
        "item_title text not null,"
        "item_body text not null,"
        "source_url text not null,"
        "parsed_at text not null"
        ")"
    )


def replace_update_items(conn: sqlite3.Connection, rows: list[dict[str, str]]) -> int:
    if not rows:
        return 0
    source_url = rows[0]["source_url"]
    _ = conn.execute("delete from update_items where source_url = ?", (source_url,))
    _ = conn.executemany(
        "insert into update_items (update_id, section, item_title, item_body, source_url, parsed_at) "
        "values (?, ?, ?, ?, ?, ?)",
        [
            (
                row["update_id"],
                row["section"],
                row["item_title"],
                row["item_body"],
                row["source_url"],
                row["parsed_at"],
            )
            for row in rows
        ],
    )
    return len(rows)


def make_content_hash(title: str, body: str) -> str:
    return hashlib.sha256(f"{title}\n{body}".encode("utf-8")).hexdigest()


def upsert_post(conn: sqlite3.Connection, post: PostRecord) -> PostChange:
    existing = conn.execute("select * from posts where post_url = ?", (post.post_url,)).fetchone()
    if existing is None:
        _insert_post(conn, post)
        return PostChange("new", post)
    existing_hash = str(existing["content_hash"])
    first_seen = str(existing["first_seen_at"])
    merged = PostRecord(
        post_url=post.post_url,
        title=post.title,
        author=post.author,
        body=post.body,
        created_at=post.created_at,
        matched_keywords=post.matched_keywords,
        content_hash=post.content_hash,
        first_seen_at=first_seen,
        last_seen_at=post.last_seen_at,
        crawled_at=post.crawled_at,
    )
    if existing_hash == post.content_hash:
        _ = conn.execute(
            "update posts set last_seen_at = ?, crawled_at = ? where post_url = ?",
            (post.last_seen_at, post.crawled_at, post.post_url),
        )
        return PostChange("unchanged", merged)
    _update_post(conn, merged)
    return PostChange("updated", merged)


def insert_analysis(conn: sqlite3.Connection, analysis: AnalysisRecord) -> None:
    _ = conn.execute(
        "insert into analysis ("
        """
            post_url, feature_area, symptom_type, severity, possible_causes,
            missing_info, confidence_score, reasoning_summary, analyzed_at
        ) values (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            analysis.post_url,
            analysis.feature_area,
            analysis.symptom_type,
            analysis.severity,
            json.dumps(analysis.possible_causes, ensure_ascii=False),
            json.dumps(analysis.missing_info, ensure_ascii=False),
            analysis.confidence_score,
            analysis.reasoning_summary,
            analysis.analyzed_at,
        ),
    )


def latest_rows_for_urls(conn: sqlite3.Connection, post_urls: list[str]) -> list[dict[str, str]]:
    if not post_urls:
        return []
    placeholders = ",".join("?" for _ in post_urls)
    rows = conn.execute(
        "select p.post_url, p.title, p.author, p.body, p.created_at, p.matched_keywords, "
        """
               p.first_seen_at, p.last_seen_at, p.crawled_at,
               a.feature_area, a.symptom_type, a.severity, a.possible_causes,
               a.missing_info, a.confidence_score, a.reasoning_summary, a.analyzed_at
        from posts p
        left join analysis a on a.id = (
            select max(id) from analysis where post_url = p.post_url
        )
        where p.post_url in ("""
        + placeholders
        + ") order by p.last_seen_at desc",
        tuple(post_urls),
    ).fetchall()
    return [_string_row(row) for row in rows]


def summary_rows(conn: sqlite3.Connection) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    rows.extend(_count_rows(conn, "기능 영역별 건수", "feature_area"))
    rows.extend(_count_rows(conn, "증상 유형별 건수", "symptom_type"))
    rows.extend(_count_rows(conn, "심각도별 건수", "severity"))
    rows.extend(_keyword_rows(conn))
    avg = conn.execute("select avg(confidence_score) as value from analysis").fetchone()
    value = "" if avg is None or avg["value"] is None else f"{float(avg['value']):.2f}"
    rows.append({"section": "평균 confidence_score", "name": "전체", "count": "", "average_confidence_score": value})
    return rows


def _insert_post(conn: sqlite3.Connection, post: PostRecord) -> None:
    _ = conn.execute(
        "insert into posts ("
        """
            post_url, title, author, body, created_at, matched_keywords,
            content_hash, first_seen_at, last_seen_at, crawled_at
        ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            post.post_url,
            post.title,
            post.author,
            post.body,
            post.created_at,
            post.matched_keywords,
            post.content_hash,
            post.first_seen_at,
            post.last_seen_at,
            post.crawled_at,
        ),
    )


def _update_post(conn: sqlite3.Connection, post: PostRecord) -> None:
    _ = conn.execute(
        "update posts set title = ?, author = ?, body = ?, created_at = ?, "
        """
            matched_keywords = ?, content_hash = ?, last_seen_at = ?, crawled_at = ?
        where post_url = ?""",
        (
            post.title,
            post.author,
            post.body,
            post.created_at,
            post.matched_keywords,
            post.content_hash,
            post.last_seen_at,
            post.crawled_at,
            post.post_url,
        ),
    )


def _count_rows(conn: sqlite3.Connection, section: str, column: str) -> list[dict[str, str]]:
    query = f"select {column} as name, count(*) as count from analysis group by {column} order by count desc, name"
    return [
        {"section": section, "name": str(row["name"]), "count": str(row["count"]), "average_confidence_score": ""}
        for row in conn.execute(query).fetchall()
    ]


def _keyword_rows(conn: sqlite3.Connection) -> list[dict[str, str]]:
    counts: dict[str, int] = {}
    for row in conn.execute("select matched_keywords from posts").fetchall():
        for keyword in str(row["matched_keywords"]).split("|"):
            if keyword:
                counts[keyword] = counts.get(keyword, 0) + 1
    return [
        {"section": "상위 매칭 키워드", "name": keyword, "count": str(count), "average_confidence_score": ""}
        for keyword, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:20]
    ]


def _string_row(row: sqlite3.Row) -> dict[str, str]:
    return {key: "" if row[key] is None else str(row[key]) for key in row.keys()}
