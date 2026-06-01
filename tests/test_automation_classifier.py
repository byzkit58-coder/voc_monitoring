from __future__ import annotations

import csv
from pathlib import Path

import pytest

from analyzers import automation_classifier


def test_classify_ui_case_as_automation_fit() -> None:
    case = _case("BTN-1", "UI 문구 노출", "1. 페이지 이동\n2. 버튼 클릭", "문구가 표시된다")

    result = automation_classifier.classify_case(case)

    assert result["automation_feasibility"] == "자동화 적합"
    assert "Playwright" in result["suggested_automation_method"]
    assert result["manual_test_reason"] == ""


def test_classify_reward_and_log_case_as_partial() -> None:
    case = _case("STATE-1", "보상 지급 상태값 확인", "1. 보상 수령\n2. 로그 확인", "상태값이 변경된다")

    result = automation_classifier.classify_case(case)

    assert result["automation_feasibility"] == "부분 자동화 가능"
    assert "Log Analysis" in result["suggested_automation_method"]
    assert result["manual_test_reason"]


def test_classify_balance_graphics_case_as_manual() -> None:
    case = _case("UX-1", "전투 체감과 그래픽 품질 평가", "1. 전투 진행", "재미가 개선된다")

    result = automation_classifier.classify_case(case)

    assert result["automation_feasibility"] == "수동 테스트 권장"
    assert "정성 판단" in result["manual_test_reason"]


def test_automation_mode_writes_augmented_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    input_csv = tmp_path / "input.csv"
    output_csv = tmp_path / "update_test_cases_with_automation.csv"
    output_xlsx = tmp_path / "update_test_cases_with_automation.xlsx"
    rows = [_case("BTN-2", "페이지 이동 버튼 클릭", "1. 버튼 클릭", "대상 페이지로 이동한다")]
    with input_csv.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=automation_classifier.INPUT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    monkeypatch.setattr(automation_classifier, "INPUT_CSV", input_csv)
    monkeypatch.setattr(automation_classifier, "INPUT_XLSX", tmp_path / "missing.xlsx")
    monkeypatch.setattr(automation_classifier, "OUTPUT_CSV", output_csv)
    monkeypatch.setattr(automation_classifier, "OUTPUT_XLSX", output_xlsx)

    exit_code = automation_classifier.run_automation_mode()

    assert exit_code == 0
    assert output_csv.exists()
    assert output_xlsx.exists()
    with output_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        output_rows = list(csv.DictReader(handle))
    assert output_rows[0]["automation_feasibility"] == "자동화 적합"


def _case(case_id: str, objective: str, steps: str, expected: str) -> dict[str, str]:
    return {
        "test_case_id": case_id,
        "update_id": "UP-1",
        "update_section": "업데이트",
        "test_target": "UI/표시",
        "test_objective": objective,
        "precondition": "최신 빌드",
        "test_steps": steps,
        "expected_result": expected,
        "priority": "Medium",
        "test_type": "Functional",
        "source_update": objective,
        "source_url": "https://architect.drimage.com/news/update/11195",
    }
