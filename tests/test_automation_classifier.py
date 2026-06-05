from __future__ import annotations

import csv
from pathlib import Path

import pytest

from analyzers import automation_classifier


def test_classify_ui_case_as_automation_fit() -> None:
    case = _case("UI", "화면 진입 및 UI 표시", "1. 화면에 진입한다.\n2. 버튼을 클릭한다.\n3. 표시 상태를 확인한다.")

    result = automation_classifier.classify_case(case)

    assert result["automation_feasibility"] == "자동화 적합"
    assert "Playwright" in result["suggested_automation_method"]
    assert result["manual_test_reason"] == ""


def test_classify_reward_case_as_partial() -> None:
    case = _case("Reward/Event", "이벤트 보상 지급 로직", "1. 조건을 충족한다.\n2. 보상을 수령한다.\n3. 중복 수령을 시도한다.")

    result = automation_classifier.classify_case(case)

    assert result["automation_feasibility"] == "부분 자동화 가능"
    assert "Log Analysis" in result["suggested_automation_method"]
    assert result["manual_test_reason"]


def test_classify_balance_case_as_manual() -> None:
    case = _case("Balance", "밸런스 수치 적용 범위", "1. 변경 대상을 준비한다.\n2. 효과를 확인한다.\n3. 체감을 기록한다.")

    result = automation_classifier.classify_case(case)

    assert result["automation_feasibility"] == "수동 테스트 권장"
    assert "정성 판단" in result["manual_test_reason"]


def test_automation_mode_writes_augmented_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    input_csv = tmp_path / "input.csv"
    output_csv = tmp_path / "update_test_cases_with_automation.csv"
    output_xlsx = tmp_path / "update_test_cases_with_automation.xlsx"
    rows = [_case("UI", "화면 진입 및 UI 표시", "1. 화면에 진입한다.\n2. 버튼을 클릭한다.\n3. 표시 상태를 확인한다.")]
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
    with output_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        output_rows = list(csv.DictReader(handle))
    assert output_rows[0]["automation_feasibility"] == "자동화 적합"


def _case(scenario_type: str, target: str, steps: str) -> dict[str, str]:
    return {
        "test_case_id": "TC-SAMPLE-001",
        "source_update_id": "UP-1",
        "source_text": target,
        "test_target": target,
        "scenario_type": scenario_type,
        "test_objective": f"{target} 검증",
        "precondition": "최신 빌드와 테스트 데이터가 준비되어 있다.",
        "test_steps": steps,
        "expected_result": "관찰 가능한 결과가 표시되고 예외 조건이 차단된다.",
        "priority": "High",
        "test_type": "Functional",
        "automation_candidate": "자동화 적합",
        "quality_score": "85",
        "needs_review": "false",
        "excluded_reason": "",
    }
