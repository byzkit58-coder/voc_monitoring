from __future__ import annotations

import json
import os
import sqlite3
import zipfile
from pathlib import Path
from typing import Final, TypeAlias
from xml.etree import ElementTree

import requests

import config
from reporters import report_writer

OUTPUT_CSV: Final[Path] = Path("output/test_cases/update_test_cases.csv")
OUTPUT_XLSX: Final[Path] = Path("output/test_cases/update_test_cases.xlsx")
UPDATE_XLSX: Final[Path] = Path("output/update_items.xlsx")
OPENAI_RESPONSES_URL: Final[str] = "https://api.openai.com/v1/responses"
DEFAULT_OPENAI_MODEL: Final[str] = "gpt-4.1-mini"
REQUEST_TIMEOUT: Final[tuple[int, int]] = (5, 30)
FIELDS: Final[list[str]] = [
    "test_case_id",
    "update_id",
    "update_section",
    "test_target",
    "test_objective",
    "precondition",
    "test_steps",
    "expected_result",
    "priority",
    "test_type",
    "source_update",
    "source_url",
]
JsonValue: TypeAlias = str | int | float | bool | None | list["JsonValue"] | dict[str, "JsonValue"]


class CaseGenerationError(RuntimeError):
    pass


def run_testcase_mode(settings: config.Settings) -> int:
    update_items = load_update_items(settings.db_path, UPDATE_XLSX)
    cases = generate_cases(update_items, settings.use_ai)
    _ = report_writer.write_table(cases, FIELDS, OUTPUT_CSV, OUTPUT_XLSX)
    print(f"Loaded update items: {len(update_items)}")
    print(f"Generated test cases: {len(cases)}")
    print(f"CSV saved: {OUTPUT_CSV}")
    print(f"XLSX saved: {OUTPUT_XLSX}")
    return 0


def load_update_items(db_path: Path, xlsx_path: Path) -> list[dict[str, str]]:
    rows = _load_update_items_from_db(db_path)
    if rows:
        return rows
    if xlsx_path.exists():
        return _load_update_items_from_xlsx(xlsx_path)
    return []


def generate_cases(update_items: list[dict[str, str]], use_ai: bool = True) -> list[dict[str, str]]:
    if use_ai and os.getenv("OPENAI_API_KEY"):
        try:
            return _generate_cases_with_openai(update_items)
        except (CaseGenerationError, requests.RequestException, json.JSONDecodeError, KeyError, TypeError):
            pass
    return [_rule_based_case(item, index) for index, item in enumerate(update_items, start=1)]


def _rule_based_case(item: dict[str, str], index: int) -> dict[str, str]:
    title = item["item_title"]
    body = item["item_body"]
    test_type = _test_type(title, body)
    priority = _priority(title, body, test_type)
    target = _target(title, body)
    return {
        "test_case_id": f"TC-{item['update_id']}-{index:03d}",
        "update_id": item["update_id"],
        "update_section": item["section"],
        "test_target": target,
        "test_objective": f"업데이트 항목 '{title}'이 의도대로 동작하는지 검증한다.",
        "precondition": "테스트 가능한 최신 빌드가 설치되어 있고 관련 테스트 데이터가 준비되어 있다.",
        "test_steps": _steps(target, title),
        "expected_result": _expected_result(title, body, test_type),
        "priority": priority,
        "test_type": test_type,
        "source_update": f"{title}\n{body}",
        "source_url": item["source_url"],
    }


def _load_update_items_from_db(db_path: Path) -> list[dict[str, str]]:
    if not db_path.exists():
        return []
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        table = conn.execute(
            "select name from sqlite_master where type = 'table' and name = 'update_items'",
        ).fetchone()
        if table is None:
            return []
        rows = conn.execute(
            "select update_id, section, item_title, item_body, source_url, parsed_at "
            "from update_items order by id",
        ).fetchall()
    return [{key: str(row[key]) for key in row.keys()} for row in rows]


def _load_update_items_from_xlsx(path: Path) -> list[dict[str, str]]:
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("xl/worksheets/sheet1.xml")
    root = ElementTree.fromstring(xml)
    namespace = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    rows: list[list[str]] = []
    for row in root.findall(".//x:row", namespace):
        values: list[str] = []
        for cell in row.findall("x:c", namespace):
            text_node = cell.find(".//x:t", namespace)
            values.append("" if text_node is None or text_node.text is None else text_node.text)
        rows.append(values)
    if not rows:
        return []
    headers = rows[0]
    return [dict(zip(headers, row, strict=False)) for row in rows[1:] if any(row)]


def _generate_cases_with_openai(update_items: list[dict[str, str]]) -> list[dict[str, str]]:
    api_key = os.getenv("OPENAI_API_KEY", "")
    response = requests.post(
        OPENAI_RESPONSES_URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        data=json.dumps(_openai_body(update_items), ensure_ascii=False).encode("utf-8"),
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    payload = response.json()
    text = _extract_output_text(payload)
    parsed = json.loads(text)
    if not isinstance(parsed, list):
        raise CaseGenerationError("OpenAI output must be a list")
    cases = [_normalize_case(item) for item in parsed]
    if len(cases) < len(update_items):
        raise CaseGenerationError("OpenAI output has fewer cases than update items")
    return cases


def _openai_body(update_items: list[dict[str, str]]) -> dict[str, JsonValue]:
    return {
        "model": os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL),
        "input": [
            {
                "role": "system",
                "content": "업데이트 항목을 QA 테스트 케이스 초안 JSON 배열로 변환하세요. 실제 실행 결과가 아닌 설계 초안으로 작성하세요.",
            },
            {"role": "user", "content": json.dumps(update_items, ensure_ascii=False)},
        ],
    }


def _extract_output_text(payload: JsonValue) -> str:
    if not isinstance(payload, dict):
        raise CaseGenerationError("response must be object")
    output_text = payload.get("output_text")
    if isinstance(output_text, str):
        return output_text
    output = payload.get("output")
    if not isinstance(output, list):
        raise CaseGenerationError("output missing")
    for item in output:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if isinstance(part, dict) and part.get("type") == "output_text" and isinstance(part.get("text"), str):
                return str(part["text"])
    raise CaseGenerationError("output text missing")


def _normalize_case(value: JsonValue) -> dict[str, str]:
    if not isinstance(value, dict):
        raise CaseGenerationError("case must be object")
    return {field: str(value[field]) for field in FIELDS}


def _test_type(title: str, body: str) -> str:
    text = f"{title}\n{body}"
    if any(keyword in text for keyword in ["오류", "버그", "수정", "개선", "문제", "실패"]):
        return "Regression"
    if any(keyword in text for keyword in ["UI", "문구", "이벤트", "배너", "표시"]):
        return "Functional"
    return "Functional"


def _priority(title: str, body: str, test_type: str) -> str:
    text = f"{title}\n{body}"
    if test_type == "Regression":
        return "High"
    if any(keyword in text for keyword in ["신규", "추가", "기능", "콘텐츠"]):
        return "High"
    if any(keyword in text for keyword in ["UI", "문구", "이벤트", "배너"]):
        return "Medium"
    return "Medium"


def _target(title: str, body: str) -> str:
    text = f"{title}\n{body}"
    if any(keyword in text for keyword in ["PDF", "출력", "내보내기"]):
        return "출력/PDF"
    if any(keyword in text for keyword in ["파일", "열기", "불러오기"]):
        return "파일 열기"
    if any(keyword in text for keyword in ["UI", "화면", "표시", "문구"]):
        return "UI/표시"
    if any(keyword in text for keyword in ["속도", "성능", "대용량"]):
        return "성능/속도"
    return "업데이트 기능"


def _steps(target: str, title: str) -> str:
    return "\n".join(
        [
            f"1. 최신 빌드에서 '{target}' 관련 화면 또는 기능에 접근한다.",
            f"2. 업데이트 항목 '{title}'과 관련된 대표 사용자 시나리오를 수행한다.",
            "3. 정상 케이스와 기존 회귀 가능 케이스를 각각 확인한다.",
            "4. 화면 표시, 저장 결과, 오류 메시지 여부를 기록한다.",
        ],
    )


def _expected_result(title: str, body: str, test_type: str) -> str:
    if test_type == "Regression":
        return f"'{title}' 관련 기존 오류가 재현되지 않고, {body} 상태가 검증된다."
    return f"'{title}' 기능이 설명된 업데이트 내용대로 동작하며 사용자가 검증 가능한 결과를 확인할 수 있다."
