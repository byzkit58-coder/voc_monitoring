from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, TypeAlias, TypedDict

import requests

from storage import db

OPENAI_RESPONSES_URL: Final[str] = "https://api.openai.com/v1/responses"
DEFAULT_OPENAI_MODEL: Final[str] = "gpt-4.1-mini"
REQUEST_TIMEOUT: Final[tuple[int, int]] = (5, 30)
ERROR_LOG: Final[Path] = Path("logs/errors.log")
JsonValue: TypeAlias = str | int | float | bool | None | list["JsonValue"] | dict[str, "JsonValue"]


class AnalysisPayload(TypedDict):
    feature_area: str
    symptom_type: str
    severity: str
    possible_causes: list[str]
    missing_info: list[str]
    confidence_score: int
    reasoning_summary: str


class AnalysisError(RuntimeError):
    pass


def analyze_post(post: db.PostRecord, use_ai: bool = True) -> db.AnalysisRecord:
    api_key = os.getenv("OPENAI_API_KEY")
    model = os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)
    if not use_ai or not api_key:
        return rule_based_analyze(post)
    try:
        payload = parse_analysis_json(_request_openai_json(post, api_key, model))
    except (requests.RequestException, json.JSONDecodeError, KeyError, TypeError, AnalysisError) as exc:
        _log_error("openai_analysis", post.post_url, exc)
        return rule_based_analyze(post)
    return _record_from_payload(post.post_url, payload, "openai")


def rule_based_analyze(post: db.PostRecord) -> db.AnalysisRecord:
    text = f"{post.title}\n{post.body}"
    payload: AnalysisPayload = {
        "feature_area": _feature_area(text),
        "symptom_type": _symptom_type(text),
        "severity": _severity(text),
        "possible_causes": _possible_causes(text),
        "missing_info": ["재현 단계", "사용 환경", "오류 메시지 또는 화면 캡처"],
        "confidence_score": 70 if _severity(text) == "높음" or len(post.body) >= 20 else 55,
        "reasoning_summary": "rule-based keyword classification",
    }
    return _record_from_payload(post.post_url, payload, "rule-based")


def parse_analysis_json(raw_json: str) -> AnalysisPayload:
    parsed = json.loads(raw_json)
    if not isinstance(parsed, dict):
        raise AnalysisError("analysis JSON must be an object")
    causes = parsed["possible_causes"]
    missing = parsed["missing_info"]
    if not isinstance(causes, list) or not isinstance(missing, list):
        raise AnalysisError("analysis arrays are missing")
    payload: AnalysisPayload = {
        "feature_area": _required_text(parsed["feature_area"], "feature_area"),
        "symptom_type": _required_text(parsed["symptom_type"], "symptom_type"),
        "severity": _validated_severity(str(parsed["severity"])),
        "possible_causes": _required_text_list(causes, "possible_causes"),
        "missing_info": _required_text_list(missing, "missing_info"),
        "confidence_score": _confidence(parsed["confidence_score"]),
        "reasoning_summary": _required_text(parsed["reasoning_summary"], "reasoning_summary"),
    }
    return payload


def _request_openai_json(post: db.PostRecord, api_key: str, model: str) -> str:
    response = requests.post(
        OPENAI_RESPONSES_URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        data=json.dumps(_openai_request_body(post, model), ensure_ascii=False).encode("utf-8"),
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return _extract_output_text(json.loads(response.text))


def _openai_request_body(post: db.PostRecord, model: str) -> dict[str, JsonValue]:
    return {
        "model": model,
        "input": [
            {"role": "system", "content": "게시글을 VOC 버그 리포트로 분류하고 JSON만 반환하세요."},
            {"role": "user", "content": f"제목: {post.title}\n본문: {post.body}"},
        ],
        "text": {"format": {"type": "json_schema", "name": "bug_analysis", "strict": True, "schema": _schema()}},
    }


def _schema() -> dict[str, JsonValue]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "feature_area",
            "symptom_type",
            "severity",
            "possible_causes",
            "missing_info",
            "confidence_score",
            "reasoning_summary",
        ],
        "properties": {
            "feature_area": {"type": "string"},
            "symptom_type": {"type": "string"},
            "severity": {"type": "string", "enum": ["높음", "중간", "낮음"]},
            "possible_causes": {"type": "array", "items": {"type": "string"}},
            "missing_info": {"type": "array", "items": {"type": "string"}},
            "confidence_score": {"type": "integer"},
            "reasoning_summary": {"type": "string"},
        },
    }


def _extract_output_text(payload: JsonValue) -> str:
    if not isinstance(payload, dict):
        raise AnalysisError("OpenAI response must be an object")
    output = payload.get("output")
    if not isinstance(output, list):
        raise AnalysisError("OpenAI output missing")
    for item in output:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if isinstance(part, dict) and part.get("type") == "output_text":
                text = part.get("text")
                if isinstance(text, str):
                    return text
    output_text = payload.get("output_text")
    if isinstance(output_text, str):
        return output_text
    raise AnalysisError("OpenAI output text missing")


def _record_from_payload(post_url: str, payload: AnalysisPayload, source: str) -> db.AnalysisRecord:
    return db.AnalysisRecord(
        post_url=post_url,
        feature_area=payload["feature_area"],
        symptom_type=payload["symptom_type"],
        severity=payload["severity"],
        possible_causes=payload["possible_causes"],
        missing_info=payload["missing_info"],
        confidence_score=payload["confidence_score"],
        reasoning_summary=f"{source}: {payload['reasoning_summary']}",
        analyzed_at=datetime.now(UTC).astimezone().isoformat(timespec="seconds"),
    )


def _feature_area(text: str) -> str:
    if any(keyword in text for keyword in ["로그인", "계정"]):
        return "로그인/계정"
    if any(keyword in text for keyword in ["설치", "실행", "종료", "튕김", "멈춤", "먹통"]):
        return "설치/실행"
    if any(keyword in text for keyword in ["파일", "열림", "불러오기"]):
        return "파일 열기"
    if any(keyword in text for keyword in ["렌더", "그래픽", "깨짐"]):
        return "렌더링/그래픽"
    if any(keyword in text for keyword in ["출력", "PDF", "내보내기", "저장"]):
        return "출력/PDF"
    if any(keyword in text for keyword in ["느림", "속도", "성능"]):
        return "성능/속도"
    if any(keyword in text for keyword in ["UI", "표시", "안 나옴", "이상"]):
        return "UI/표시"
    return "기타"


def _symptom_type(text: str) -> str:
    if any(keyword in text for keyword in ["튕김", "종료"]):
        return "튕김/종료"
    if any(keyword in text for keyword in ["멈춤", "먹통"]):
        return "멈춤/먹통"
    if any(keyword in text for keyword in ["안 열림", "안 나옴", "불가", "안됨", "안 됨"]):
        return "실행 불가"
    if any(keyword in text for keyword in ["느림"]):
        return "성능 저하"
    if any(keyword in text for keyword in ["깨짐"]):
        return "표시 깨짐"
    return "오류/문제"


def _severity(text: str) -> str:
    if any(keyword in text for keyword in ["튕김", "종료", "먹통", "불가", "실패"]):
        return "높음"
    if any(keyword in text for keyword in ["안됨", "오류", "에러", "멈춤", "느림"]):
        return "중간"
    return "낮음"


def _possible_causes(text: str) -> list[str]:
    if any(keyword in text for keyword in ["로그인", "계정"]):
        return ["인증 세션 만료", "계정 상태 불일치", "서버 인증 응답 지연"]
    if any(keyword in text for keyword in ["설치", "실행", "튕김", "종료"]):
        return ["클라이언트 파일 손상", "OS 또는 런처 호환성", "초기화 중 예외"]
    if "느림" in text:
        return ["서버 응답 지연", "클라이언트 리소스 부족", "네트워크 지연"]
    return ["클라이언트 상태 불일치", "서버 응답 오류", "사용 환경별 재현 조건"]


def _validated_severity(value: str) -> str:
    if value in {"높음", "중간", "낮음"}:
        return value
    raise AnalysisError("severity is invalid")


def _confidence(value: JsonValue) -> int:
    if isinstance(value, bool):
        raise AnalysisError("confidence_score must be numeric")
    if isinstance(value, int | float):
        score = int(value)
        if 0 <= score <= 100:
            return score
    raise AnalysisError("confidence_score is out of range")


def _required_text(value: JsonValue, field_name: str) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise AnalysisError(f"{field_name} is missing")


def _required_text_list(values: list[JsonValue], field_name: str) -> list[str]:
    cleaned = [item.strip() for item in values if isinstance(item, str) and item.strip()]
    if cleaned:
        return cleaned
    raise AnalysisError(f"{field_name} is missing")


def _log_error(stage: str, url: str, error: BaseException) -> None:
    ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now(UTC).astimezone().isoformat(timespec='seconds')}\t{stage}\t{url}\t{error}\n"
    with ERROR_LOG.open("a", encoding="utf-8") as handle:
        _ = handle.write(line)
