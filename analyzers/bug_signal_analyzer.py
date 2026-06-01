from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from storage import db

HIGH_TERMS: Final[set[str]] = {"튕김", "종료", "먹통", "멈춤", "실패", "불가", "안 열림"}
MEDIUM_TERMS: Final[set[str]] = {"오류", "에러", "안 됨", "안됨", "안 되", "안되", "안돼", "문제", "깨짐", "느림"}


@dataclass(frozen=True, slots=True)
class BugSignal:
    severity_candidate: str
    matched_keywords: list[str]
    reason: str


def analyze_post_signal(post: db.PostRecord) -> BugSignal:
    keywords = [keyword for keyword in post.matched_keywords.split("|") if keyword]
    text = f"{post.title}\n{post.body}\n{post.matched_keywords}"
    severity = _severity_candidate(text, keywords)
    return BugSignal(
        severity_candidate=severity,
        matched_keywords=keywords,
        reason=_reason_for(severity, keywords),
    )


def _severity_candidate(text: str, keywords: list[str]) -> str:
    if any(term in text for term in HIGH_TERMS) or any(term in HIGH_TERMS for term in keywords):
        return "높음"
    if any(term in text for term in MEDIUM_TERMS) or any(term in MEDIUM_TERMS for term in keywords):
        return "중간"
    return "낮음"


def _reason_for(severity: str, keywords: list[str]) -> str:
    keyword_text = ", ".join(keywords) if keywords else "키워드 없음"
    return f"{severity} 심각도 후보: 매칭 키워드({keyword_text}) 기준"
