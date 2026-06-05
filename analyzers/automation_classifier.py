from __future__ import annotations

import csv
from pathlib import Path
from typing import Final

from generators import xlsx_reader
from reporters import report_writer

INPUT_CSV: Final[Path] = Path("output/test_cases/update_test_cases.csv")
INPUT_XLSX: Final[Path] = Path("output/test_cases/update_test_cases.xlsx")
OUTPUT_CSV: Final[Path] = Path("output/test_cases/update_test_cases_with_automation.csv")
OUTPUT_XLSX: Final[Path] = Path("output/test_cases/update_test_cases_with_automation.xlsx")
INPUT_FIELDS: Final[list[str]] = [
    "test_case_id",
    "source_update_id",
    "source_text",
    "test_target",
    "scenario_type",
    "test_objective",
    "precondition",
    "test_steps",
    "expected_result",
    "priority",
    "test_type",
    "automation_candidate",
    "quality_score",
    "needs_review",
    "excluded_reason",
]
AUTOMATION_FIELDS: Final[list[str]] = [
    "automation_feasibility",
    "automation_reason",
    "suggested_automation_method",
    "automation_scope",
    "manual_test_reason",
]
OUTPUT_FIELDS: Final[list[str]] = [*INPUT_FIELDS, *AUTOMATION_FIELDS]


def run_automation_mode() -> int:
    cases = load_test_cases(INPUT_CSV, INPUT_XLSX)
    rows = [augment_case(case) for case in cases]
    _ = report_writer.write_table(rows, OUTPUT_FIELDS, OUTPUT_CSV, OUTPUT_XLSX)
    print(f"Loaded test cases: {len(cases)}")
    print(f"Classified automation candidates: {len(rows)}")
    print(f"CSV saved: {OUTPUT_CSV}")
    print(f"XLSX saved: {OUTPUT_XLSX}")
    return 0


def load_test_cases(csv_path: Path, xlsx_path: Path) -> list[dict[str, str]]:
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            return [dict(row) for row in csv.DictReader(handle)]
    if xlsx_path.exists():
        rows = xlsx_reader.read_first_sheet(xlsx_path)
        if not rows:
            return []
        return [dict(zip(rows[0], row, strict=False)) for row in rows[1:] if any(row)]
    return []


def augment_case(test_case: dict[str, str]) -> dict[str, str]:
    return {**test_case, **classify_case(test_case)}


def classify_case(test_case: dict[str, str]) -> dict[str, str]:
    text = _case_text(test_case)
    scenario = test_case.get("scenario_type", "")
    if scenario == "Balance" or _contains(text, ["밸런스", "체감", "그래픽 품질", "재미", "UX 감성"]):
        return _manual_result(text)
    if scenario == "Reward/Event" or _contains(text, ["보상", "지급", "중복", "만료", "로그", "상태값"]):
        return _partial_result(text)
    if _contains(text, ["버튼", "클릭", "페이지", "화면", "표시", "API", "응답", "로그인", "상점", "구매"]):
        return _fit_result(text)
    return _partial_result(text)


def _fit_result(text: str) -> dict[str, str]:
    methods = _methods(text)
    return {
        "automation_feasibility": "자동화 적합",
        "automation_reason": "사용자 행동, 화면 표시, 버튼 클릭, 페이지 이동 또는 응답 확인을 자동 검증할 수 있습니다.",
        "suggested_automation_method": " + ".join(methods),
        "automation_scope": "정상 경로와 주요 예외 경로를 자동화 후보로 정의합니다.",
        "manual_test_reason": "",
    }


def _partial_result(text: str) -> dict[str, str]:
    methods = _methods(text)
    if "Log Analysis" not in methods:
        methods.append("Log Analysis")
    return {
        "automation_feasibility": "부분 자동화 가능",
        "automation_reason": "조건 준비, 보상 지급, 상태값 또는 로그 확인은 자동화할 수 있으나 최종 판정 보완이 필요합니다.",
        "suggested_automation_method": " + ".join(methods),
        "automation_scope": "조건 충족, UI 진입, API/로그 확인은 자동화하고 최종 지급 상태는 수동으로 보완합니다.",
        "manual_test_reason": "계정 상태, 서버 로그, 운영 데이터 확인이 필요할 수 있습니다.",
    }


def _manual_result(text: str) -> dict[str, str]:
    methods = _methods(text)
    return {
        "automation_feasibility": "수동 테스트 권장",
        "automation_reason": "밸런스, 그래픽 품질, 재미/UX 감성 평가는 정성 판단 비중이 높습니다.",
        "suggested_automation_method": " + ".join(methods or ["Image Matching"]),
        "automation_scope": "로그 수집이나 이미지 비교는 보조 지표로만 사용합니다.",
        "manual_test_reason": "정성 판단과 사용자 체감 평가가 필요합니다.",
    }


def _methods(text: str) -> list[str]:
    methods: list[str] = []
    if _contains(text, ["버튼", "클릭", "페이지", "화면", "표시", "로그인", "상점", "구매"]):
        methods.append("Playwright")
    if _contains(text, ["API", "응답", "상태값", "서버"]):
        methods.append("API Check")
    if _contains(text, ["문구", "텍스트", "OCR"]):
        methods.append("OCR")
    if _contains(text, ["그래픽", "이미지", "화면 비교"]):
        methods.append("Image Matching")
    if _contains(text, ["로그", "보상", "지급", "만료"]):
        methods.append("Log Analysis")
    return methods or ["Playwright"]


def _case_text(test_case: dict[str, str]) -> str:
    return "\n".join(test_case.get(field, "") for field in INPUT_FIELDS)


def _contains(text: str, keywords: list[str]) -> bool:
    lowered = text.lower()
    return any(keyword.lower() in lowered for keyword in keywords)
