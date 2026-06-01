from __future__ import annotations

import csv
import zipfile
from pathlib import Path
from typing import Final
from xml.etree import ElementTree

from reporters import report_writer

INPUT_CSV: Final[Path] = Path("output/test_cases/update_test_cases.csv")
INPUT_XLSX: Final[Path] = Path("output/test_cases/update_test_cases.xlsx")
OUTPUT_CSV: Final[Path] = Path("output/test_cases/update_test_cases_with_automation.csv")
OUTPUT_XLSX: Final[Path] = Path("output/test_cases/update_test_cases_with_automation.xlsx")
INPUT_FIELDS: Final[list[str]] = [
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
        return _load_xlsx(xlsx_path)
    return []


def augment_case(test_case: dict[str, str]) -> dict[str, str]:
    return {**test_case, **classify_case(test_case)}


def classify_case(test_case: dict[str, str]) -> dict[str, str]:
    text = _case_text(test_case)
    if _contains(text, ["전투 체감", "밸런스", "그래픽 품질", "재미", "감성", "UX 감성"]):
        return _manual_result(text)
    if _contains(text, ["보상", "상태값", "로그", "서버 상태", "정산"]):
        return _partial_result(text)
    if _contains(text, ["문구", "노출", "버튼", "클릭", "페이지 이동", "API", "응답", "표시", "화면"]):
        return _fit_result(text)
    return _partial_result(text)


def _fit_result(text: str) -> dict[str, str]:
    methods = _methods(text)
    return {
        "automation_feasibility": "자동화 적합",
        "automation_reason": "화면 이동, UI 표시, 버튼 클릭 또는 응답 확인처럼 기대 결과가 명확해 자동 검증 대상으로 적합합니다.",
        "suggested_automation_method": " + ".join(methods),
        "automation_scope": "주요 정상 경로와 핵심 회귀 경로를 자동화 후보로 정의합니다.",
        "manual_test_reason": "",
    }


def _partial_result(text: str) -> dict[str, str]:
    methods = _methods(text)
    if "Log Analysis" not in methods and _contains(text, ["로그", "상태값", "보상"]):
        methods.append("Log Analysis")
    return {
        "automation_feasibility": "부분 자동화 가능",
        "automation_reason": "일부 조건 준비, 보상 지급, 상태값 또는 로그 확인은 자동화할 수 있으나 최종 판정에는 보조 확인이 필요합니다.",
        "suggested_automation_method": " + ".join(methods),
        "automation_scope": "데이터 준비, API/로그 확인, 주요 화면 도달 여부를 자동화하고 최종 판정은 리뷰합니다.",
        "manual_test_reason": "환경 세팅, 계정 상태, 서버 로그 또는 운영 데이터 확인이 필요할 수 있습니다.",
    }


def _manual_result(text: str) -> dict[str, str]:
    methods = _methods(text)
    if not methods:
        methods = ["Image Matching"]
    return {
        "automation_feasibility": "수동 테스트 권장",
        "automation_reason": "전투 체감, 밸런스, 그래픽 품질, 재미/UX 감성은 정성 판단 비중이 높습니다.",
        "suggested_automation_method": " + ".join(methods),
        "automation_scope": "스크린샷 비교나 로그 수집은 보조 도구로만 활용합니다.",
        "manual_test_reason": "정성 판단과 사용자 체감 평가가 필요합니다.",
    }


def _methods(text: str) -> list[str]:
    methods: list[str] = []
    if _contains(text, ["버튼", "클릭", "페이지", "문구", "노출", "화면", "표시"]):
        methods.append("Playwright")
    if _contains(text, ["API", "응답", "상태값", "서버"]):
        methods.append("API Check")
    if _contains(text, ["문구", "이미지 내", "OCR"]):
        methods.append("OCR")
    if _contains(text, ["그래픽", "이미지", "화면 비교", "품질"]):
        methods.append("Image Matching")
    if _contains(text, ["로그", "보상", "정산"]):
        methods.append("Log Analysis")
    return methods or ["Playwright"]


def _case_text(test_case: dict[str, str]) -> str:
    return "\n".join(test_case.get(field, "") for field in INPUT_FIELDS)


def _contains(text: str, keywords: list[str]) -> bool:
    return any(keyword.lower() in text.lower() for keyword in keywords)


def _load_xlsx(path: Path) -> list[dict[str, str]]:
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
