from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

import pytest

import config
from crawlers import update_crawler


def test_parse_update_items_uses_candidate_content_and_removes_noise() -> None:
    html = (
        '<main><p>메뉴</p><section class="detail_content">'
        "<h2>기능 개선</h2>"
        "<p>파일 열기 개선: DWG 파일을 더 안정적으로 불러옵니다.</p>"
        "<p>공유</p>"
        "<h2>오류 수정</h2>"
        "<ul><li>PDF 출력 오류 수정 - 일부 도면에서 선이 누락되던 문제를 수정했습니다.</li></ul>"
        "</section><footer>footer</footer></main>"
    )

    items = update_crawler.parse_update_items(html, "https://architect.drimage.com/news/update/11195", "2026-06-01T12:00:00+09:00")

    assert [item.section for item in items] == ["기능 개선", "오류 수정"]
    assert items[0].item_title == "파일 열기 개선"
    assert "공유" not in items[0].item_body
    assert items[0].source_url.endswith("/11195")


def test_update_mode_falls_back_and_writes_db_csv_xlsx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "data" / "monitor.db"
    output_csv = tmp_path / "output" / "update_items.csv"
    output_xlsx = tmp_path / "output" / "update_items.xlsx"
    settings = config.Settings(
        mode="update",
        url="https://architect.drimage.com/news/update/11195",
        forum_url="https://architect.drimage.com/forum",
        pages=10,
        interval_hours=None,
        once=False,
        report_only=False,
        use_ai=False,
        include_body_keywords=False,
        notify=False,
        db_path=db_path,
        reports_dir=tmp_path / "reports",
        run_log=tmp_path / "logs" / "run.log",
        errors_log=tmp_path / "logs" / "errors.log",
        lock_path=tmp_path / "logs" / "monitor.lock",
        slack_webhook_url="",
        discord_webhook_url="",
    )

    def fail_fetch(_url: str) -> tuple[str, str]:
        raise update_crawler.UpdateCrawlError("network down")

    monkeypatch.setattr(update_crawler, "fetch_update_html", fail_fetch)
    monkeypatch.setattr(update_crawler, "OUTPUT_CSV", output_csv)
    monkeypatch.setattr(update_crawler, "OUTPUT_XLSX", output_xlsx)

    exit_code = update_crawler.run_update_mode(settings)

    assert exit_code == 0
    assert output_csv.exists()
    assert output_xlsx.exists()
    with output_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["section"] == "샘플 업데이트"
    with sqlite3.connect(db_path) as conn:
        count = conn.execute("select count(*) from update_items").fetchone()[0]
    assert count == 3
    assert "network down" in settings.errors_log.read_text(encoding="utf-8")
