from __future__ import annotations

from pathlib import Path

import pytest

from reporters import dashboard
from reporters import report_writer


def test_dashboard_loads_sample_reports_without_live_site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sample_dir = tmp_path / "sample_reports"
    fields = ["test_case_id", "automation_feasibility", "severity", "feature_area", "symptom_type"]
    rows = [
        {
            "test_case_id": "TC-SAMPLE-001",
            "automation_feasibility": "자동화 적합",
            "severity": "High",
            "feature_area": "설치/실행",
            "symptom_type": "실행 불가",
        }
    ]
    _ = report_writer.write_table(rows, fields, sample_dir / "sample_update_test_cases.csv", sample_dir / "sample_update_test_cases.xlsx")
    _ = report_writer.write_table(
        rows,
        fields,
        sample_dir / "sample_update_test_cases_with_automation.csv",
        sample_dir / "sample_update_test_cases_with_automation.xlsx",
    )
    _ = report_writer.write_table(rows, fields, sample_dir / "sample_analysis.csv", sample_dir / "sample_analysis.xlsx")
    _ = report_writer.write_table(
        [{"title": "샘플 버그 의심 글", "post_url": "https://example.test/forum/1"}],
        ["title", "post_url"],
        sample_dir / "sample_forum_bug_posts.csv",
        sample_dir / "sample_forum_bug_posts.xlsx",
    )
    _ = report_writer.write_table(
        [{"bug_report_id": "BR-SAMPLE-001", "report_status": "버그 의심 후보"}],
        ["bug_report_id", "report_status"],
        sample_dir / "sample_bug_report_candidates.csv",
        sample_dir / "sample_bug_report_candidates.xlsx",
    )
    monkeypatch.setattr(dashboard, "DB_PATH", tmp_path / "missing.db")
    monkeypatch.setattr(dashboard, "TEST_CASES_PATH", tmp_path / "missing_test_cases.csv")
    monkeypatch.setattr(dashboard, "AUTOMATION_PATH", tmp_path / "missing_automation.csv")
    monkeypatch.setattr(dashboard, "BUG_REPORTS_PATH", tmp_path / "missing_bug_reports.csv")
    monkeypatch.setattr(dashboard, "SAMPLE_DIR", sample_dir)

    data = dashboard.load_dashboard_data()

    assert data["test_case_count"] == 1
    assert data["automation_fit_count"] == 1
    assert data["bug_post_count"] == 1
    assert data["bug_report_count"] == 1
    assert data["severity_distribution"] == {"High": 1}
