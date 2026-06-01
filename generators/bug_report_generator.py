from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, TypeAlias

import requests

import config
from generators import xlsx_reader
from reporters import report_writer
from storage import db

OUTPUT_CSV: Final[Path] = Path("output/bug_reports/bug_report_candidates.csv")
OUTPUT_XLSX: Final[Path] = Path("output/bug_reports/bug_report_candidates.xlsx")
FORUM_XLSX: Final[Path] = Path("output/forum_bug_posts.xlsx")
OPENAI_RESPONSES_URL: Final[str] = "https://api.openai.com/v1/responses"
DEFAULT_OPENAI_MODEL: Final[str] = "gpt-4.1-mini"
REQUEST_TIMEOUT: Final[tuple[int, int]] = (5, 30)
FIELDS: Final[list[str]] = [
    "bug_report_id",
    "summary",
    "source_post_url",
    "source_title",
    "reporter",
    "environment",
    "steps_to_reproduce",
    "actual_result",
    "expected_result",
    "severity",
    "priority",
    "evidence",
    "missing_info",
    "confidence_score",
    "report_status",
    "generated_at",
]
JsonValue: TypeAlias = str | int | float | bool | None | list["JsonValue"] | dict[str, "JsonValue"]


class BugReportGenerationError(RuntimeError):
    pass


def run_bugreport_mode(settings: config.Settings) -> int:
    posts = load_bug_posts(settings.db_path, FORUM_XLSX)
    reports = generate_bug_reports(posts, settings.use_ai)
    _ = report_writer.write_table(reports, FIELDS, OUTPUT_CSV, OUTPUT_XLSX)
    print(f"Loaded bug candidate posts: {len(posts)}")
    print(f"Generated bug report candidates: {len(reports)}")
    print(f"CSV saved: {OUTPUT_CSV}")
    print(f"XLSX saved: {OUTPUT_XLSX}")
    return 0


def post_to_input(post: db.PostRecord) -> dict[str, str]:
    return {
        "post_url": post.post_url,
        "title": post.title,
        "author": post.author,
        "body": post.body,
        "created_at": post.created_at,
        "matched_keywords": post.matched_keywords,
        "severity": "",
        "confidence_score": "",
    }


def load_bug_posts(db_path: Path, xlsx_path: Path) -> list[dict[str, str]]:
    rows = _load_posts_from_db(db_path)
    if rows:
        return rows
    if xlsx_path.exists():
        return _load_posts_from_xlsx(xlsx_path)
    return []


def generate_bug_reports(posts: list[dict[str, str]], use_ai: bool = True) -> list[dict[str, str]]:
    if use_ai and os.getenv("OPENAI_API_KEY"):
        try:
            return _generate_with_openai(posts)
        except (BugReportGenerationError, requests.RequestException, json.JSONDecodeError, KeyError, TypeError):
            pass
    return [_rule_based_report(post, index) for index, post in enumerate(posts, start=1)]


def _load_posts_from_db(db_path: Path) -> list[dict[str, str]]:
    if not db_path.exists():
        return []
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        table = conn.execute("select name from sqlite_master where type = 'table' and name = 'posts'").fetchone()
        if table is None:
            return []
        rows = conn.execute(
            "select p.post_url, p.title, p.author, p.body, p.created_at, p.matched_keywords, "
            "coalesce(a.severity, '') as severity, coalesce(a.confidence_score, '') as confidence_score "
            "from posts p left join analysis a on a.id = (select max(id) from analysis where post_url = p.post_url) "
            "order by p.first_seen_at desc",
        ).fetchall()
    return [{key: "" if row[key] is None else str(row[key]) for key in row.keys()} for row in rows]


def _load_posts_from_xlsx(path: Path) -> list[dict[str, str]]:
    rows = xlsx_reader.read_first_sheet(path)
    if not rows:
        return []
    headers = rows[0]
    raw_rows = [dict(zip(headers, row, strict=False)) for row in rows[1:] if any(row)]
    return [_normalize_post_row(row) for row in raw_rows]


def _normalize_post_row(row: dict[str, str]) -> dict[str, str]:
    return {
        "post_url": _first(row, ["post_url", "URL", "게시글 URL"]),
        "title": _first(row, ["title", "제목"]),
        "author": _first(row, ["author", "작성자"]),
        "body": _first(row, ["body", "본문"]),
        "created_at": _first(row, ["created_at", "작성일"]),
        "matched_keywords": _first(row, ["matched_keywords", "매칭 키워드"]),
        "severity": _first(row, ["severity", "심각도"]),
        "confidence_score": _first(row, ["confidence_score", "신뢰도"]),
    }


def _rule_based_report(post: dict[str, str], index: int) -> dict[str, str]:
    title = post["title"]
    body = post["body"]
    severity = _severity(title, body, post.get("severity", ""))
    generated_at = datetime.now(UTC).astimezone().isoformat(timespec="seconds")
    return {
        "bug_report_id": f"BR-{generated_at[:10].replace('-', '')}-{index:04d}",
        "summary": _summary(title, body),
        "source_post_url": post["post_url"],
        "source_title": title,
        "reporter": post["author"] or "정보 없음",
        "environment": _environment(body),
        "steps_to_reproduce": _steps_to_reproduce(body),
        "actual_result": _actual_result(title, body),
        "expected_result": _expected_result(title),
        "severity": severity,
        "priority": _priority(severity, title, body),
        "evidence": _evidence(title, body, post.get("matched_keywords", "")),
        "missing_info": "; ".join(_missing_info(body)),
        "confidence_score": _confidence(post.get("confidence_score", ""), body),
        "report_status": "버그 의심 후보",
        "generated_at": generated_at,
    }


def _generate_with_openai(posts: list[dict[str, str]]) -> list[dict[str, str]]:
    api_key = os.getenv("OPENAI_API_KEY", "")
    response = requests.post(
        OPENAI_RESPONSES_URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        data=json.dumps(_openai_body(posts), ensure_ascii=False).encode("utf-8"),
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    parsed = json.loads(_extract_output_text(response.json()))
    if not isinstance(parsed, list):
        raise BugReportGenerationError("OpenAI output must be a list")
    reports = [_normalize_report(item) for item in parsed]
    if len(reports) < len(posts):
        raise BugReportGenerationError("OpenAI output has fewer reports than posts")
    return reports


def _openai_body(posts: list[dict[str, str]]) -> dict[str, JsonValue]:
    return {
        "model": os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL),
        "input": [
            {
                "role": "system",
                "content": (
                    "게시글을 QA 버그 리포트 초안 JSON 배열로 변환하세요. 실제 버그로 확정하지 말고 "
                    "report_status는 '버그 의심 후보'로 두세요. 모든 필수 컬럼을 문자열로 채우세요."
                ),
            },
            {"role": "user", "content": json.dumps(posts, ensure_ascii=False)},
        ],
    }


def _extract_output_text(payload: JsonValue) -> str:
    if not isinstance(payload, dict):
        raise BugReportGenerationError("response must be object")
    output_text = payload.get("output_text")
    if isinstance(output_text, str):
        return output_text
    output = payload.get("output")
    if not isinstance(output, list):
        raise BugReportGenerationError("output missing")
    for item in output:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if isinstance(part, dict) and part.get("type") == "output_text" and isinstance(part.get("text"), str):
                return str(part["text"])
    raise BugReportGenerationError("output text missing")


def _normalize_report(value: JsonValue) -> dict[str, str]:
    if not isinstance(value, dict):
        raise BugReportGenerationError("report must be object")
    report = {field: str(value[field]) for field in FIELDS}
    if report["report_status"] != "버그 의심 후보":
        report["report_status"] = "버그 의심 후보"
    return report


def _severity(title: str, body: str, analysis_severity: str) -> str:
    text = f"{title}\n{body}"
    if any(term in text for term in ["실행 불가", "접속 불가", "결제", "데이터 손실", "먹통", "튕김", "종료", "불가"]):
        return "High"
    if any(term in text for term in ["UI", "문구", "표시", "깨짐"]):
        return "Low"
    if analysis_severity in {"높음", "High", "높음"}:
        return "High"
    return "Medium"


def _priority(severity: str, title: str, body: str) -> str:
    if severity == "High":
        return "High"
    if any(term in f"{title}\n{body}" for term in ["결제", "라이선스", "저장", "출력"]):
        return "High"
    if severity == "Low":
        return "Low"
    return "Medium"


def _steps_to_reproduce(body: str) -> str:
    steps = [line.strip() for line in body.splitlines() if re.match(r"^\s*(\d+[\.)]|[①②③④⑤]|step\s*\d*)", line, re.IGNORECASE)]
    return "\n".join(steps) if steps else "본문에 재현 절차 없음"


def _environment(body: str) -> str:
    matches = re.findall(r"(Windows\s?\d+|macOS|Android|iOS|Chrome|Edge|서버\s*\S+|v?\d+\.\d+(?:\.\d+)?)", body, re.IGNORECASE)
    return ", ".join(dict.fromkeys(matches)) if matches else "정보 없음"


def _missing_info(body: str) -> list[str]:
    missing: list[str] = []
    checks = [
        ("버전", r"v?\d+\.\d+"),
        ("OS/기기", r"Windows|macOS|Android|iOS|기기"),
        ("서버", r"서버"),
        ("캐릭터/계정 상태", r"캐릭터|계정"),
        ("스크린샷", r"스크린샷|캡처|이미지"),
        ("에러 메시지", r"에러|오류|error|exception"),
        ("재현 절차", r"^\s*(\d+[\.)]|[①②③④⑤]|step\s*\d*)"),
    ]
    for label, pattern in checks:
        if re.search(pattern, body, re.IGNORECASE | re.MULTILINE) is None:
            missing.append(label)
    return missing


def _summary(title: str, body: str) -> str:
    return title.strip() or body.strip()[:80] or "요약 정보 없음"


def _actual_result(title: str, body: str) -> str:
    return body.strip()[:500] if body.strip() else f"게시글 제목 기준 증상: {title}"


def _expected_result(title: str) -> str:
    return f"'{title}' 상황에서 사용자가 의도한 기능이 오류 없이 정상 동작해야 합니다."


def _evidence(title: str, body: str, matched_keywords: str) -> str:
    return f"제목: {title}\n매칭 키워드: {matched_keywords}\n본문: {body[:500]}"


def _confidence(raw_score: str, body: str) -> str:
    if raw_score.strip().isdigit():
        return raw_score.strip()
    return "70" if len(body.strip()) >= 30 else "55"


def _first(row: dict[str, str], keys: list[str]) -> str:
    for key in keys:
        value = row.get(key, "")
        if value:
            return value
    return ""
