from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Final, TypeAlias

import requests

import config
from generators import test_case_design_rules
from generators import xlsx_reader
from reporters import report_writer

OUTPUT_CSV: Final[Path] = Path("output/test_cases/update_test_cases.csv")
OUTPUT_XLSX: Final[Path] = Path("output/test_cases/update_test_cases.xlsx")
UPDATE_XLSX: Final[Path] = Path("output/update_items.xlsx")
OPENAI_RESPONSES_URL: Final[str] = "https://api.openai.com/v1/responses"
DEFAULT_OPENAI_MODEL: Final[str] = "gpt-4.1-mini"
REQUEST_TIMEOUT: Final[tuple[int, int]] = (5, 30)
FIELDS: Final[list[str]] = test_case_design_rules.CASE_FIELDS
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
    testable = [item for item in update_items if classify_testability(item)[0]]
    if use_ai and os.getenv("OPENAI_API_KEY"):
        try:
            return filter_cases_by_quality(_generate_cases_with_openai(testable))
        except (CaseGenerationError, requests.RequestException, json.JSONDecodeError, KeyError, TypeError):
            pass
    return filter_cases_by_quality([test_case_design_rules.build_case(item, index) for index, item in enumerate(testable, start=1)])


def classify_testability(item: dict[str, str]) -> tuple[bool, str]:
    return test_case_design_rules.classify_testability(item)


def filter_cases_by_quality(cases: list[dict[str, str]]) -> list[dict[str, str]]:
    return test_case_design_rules.filter_cases_by_quality(cases)


def quality_score(test_case: dict[str, str]) -> int:
    return test_case_design_rules.quality_score(test_case)


def _load_update_items_from_db(db_path: Path) -> list[dict[str, str]]:
    if not db_path.exists():
        return []
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        table = conn.execute("select name from sqlite_master where type = 'table' and name = 'update_items'").fetchone()
        if table is None:
            return []
        rows = conn.execute("select update_id, section, item_title, item_body, source_url, parsed_at from update_items order by id").fetchall()
    return [{key: str(row[key]) for key in row.keys()} for row in rows]


def _load_update_items_from_xlsx(path: Path) -> list[dict[str, str]]:
    rows = xlsx_reader.read_first_sheet(path)
    if not rows:
        return []
    headers = rows[0]
    return [dict(zip(headers, row, strict=False)) for row in rows[1:] if any(row)]


def _generate_cases_with_openai(update_items: list[dict[str, str]]) -> list[dict[str, str]]:
    response = requests.post(
        OPENAI_RESPONSES_URL,
        headers={"Authorization": f"Bearer {os.getenv('OPENAI_API_KEY', '')}", "Content-Type": "application/json"},
        data=json.dumps(_openai_body(update_items), ensure_ascii=False).encode("utf-8"),
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    parsed = json.loads(_extract_output_text(response.json()))
    if not isinstance(parsed, list):
        raise CaseGenerationError("OpenAI output must be a list")
    return [test_case_design_rules.normalize_case(item) for item in parsed if isinstance(item, dict)]


def _openai_body(update_items: list[dict[str, str]]) -> dict[str, JsonValue]:
    return {
        "model": os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL),
        "input": [
            {"role": "system", "content": "패치노트에서 테스트 가능한 항목만 사용자 행동 기반 QA 테스트 케이스 JSON 배열로 생성하세요. 금지 표현과 단순 확인 TC는 제외하세요."},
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
