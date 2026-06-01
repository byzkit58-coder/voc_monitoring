from __future__ import annotations

import csv
import sqlite3
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from storage import db

LATEST_FIELDS = [
    "post_url",
    "title",
    "author",
    "body",
    "created_at",
    "matched_keywords",
    "first_seen_at",
    "last_seen_at",
    "crawled_at",
    "feature_area",
    "symptom_type",
    "severity",
    "possible_causes",
    "missing_info",
    "confidence_score",
    "reasoning_summary",
    "analyzed_at",
]
SUMMARY_FIELDS = ["section", "name", "count", "average_confidence_score"]
NEW_POST_FIELDS = [
    "작성일",
    "작성자",
    "제목",
    "URL",
    "매칭 키워드",
    "기능 영역",
    "증상 유형",
    "심각도",
    "원인 후보",
    "부족 정보",
    "신뢰도",
]
RUN_SUMMARY_FIELDS = ["section", "name", "count", "average_confidence_score"]


@dataclass(frozen=True, slots=True)
class ReportPaths:
    csv_path: Path
    xlsx_path: Path


@dataclass(frozen=True, slots=True)
class RunReportStats:
    crawled_count: int
    new_count: int
    updated_count: int
    crawl_failures: int
    analysis_failures: int


@dataclass(frozen=True, slots=True)
class MonitoringReportPaths:
    new_posts_csv: Path
    new_posts_xlsx: Path
    summary_csv: Path
    summary_xlsx: Path


def write_latest_new_posts_report(conn: sqlite3.Connection, post_urls: list[str], output_dir: Path) -> ReportPaths:
    rows = db.latest_rows_for_urls(conn, post_urls)
    return write_named_report(rows, LATEST_FIELDS, output_dir, "latest_new_posts_report")


def write_cumulative_summary_report(conn: sqlite3.Connection, output_dir: Path) -> ReportPaths:
    rows = db.summary_rows(conn)
    return write_named_report(rows, SUMMARY_FIELDS, output_dir, "cumulative_summary_report")


def write_monitoring_reports(
    conn: sqlite3.Connection,
    changed_urls: list[str],
    stats: RunReportStats,
    reports_dir: Path,
    run_at: datetime,
) -> MonitoringReportPaths:
    timestamp = run_at.astimezone().strftime("%Y%m%d_%H%M")
    new_rows = _new_post_rows(conn, changed_urls)
    summary_rows = _run_summary_rows(conn, stats, run_at)
    new_csv = reports_dir / f"new_posts_{timestamp}.csv"
    new_xlsx = reports_dir / f"new_posts_{timestamp}.xlsx"
    summary_csv = reports_dir / f"summary_{timestamp}.csv"
    summary_xlsx = reports_dir / f"summary_{timestamp}.xlsx"
    _ = write_table(new_rows, NEW_POST_FIELDS, new_csv, new_xlsx)
    _ = write_table(summary_rows, RUN_SUMMARY_FIELDS, summary_csv, summary_xlsx)
    if changed_urls:
        _ = write_table(
            new_rows,
            NEW_POST_FIELDS,
            reports_dir / "latest_new_posts_report.csv",
            reports_dir / "latest_new_posts_report.xlsx",
        )
    _ = write_table(
        summary_rows,
        RUN_SUMMARY_FIELDS,
        reports_dir / "latest_summary_report.csv",
        reports_dir / "latest_summary_report.xlsx",
    )
    return MonitoringReportPaths(new_csv, new_xlsx, summary_csv, summary_xlsx)


def write_named_report(rows: list[dict[str, str]], fieldnames: list[str], output_dir: Path, stem: str) -> ReportPaths:
    csv_path = output_dir / f"{stem}.csv"
    xlsx_path = output_dir / f"{stem}.xlsx"
    _ = write_table(rows, fieldnames, csv_path, xlsx_path)
    return ReportPaths(csv_path, xlsx_path)


def _new_post_rows(conn: sqlite3.Connection, changed_urls: list[str]) -> list[dict[str, str]]:
    rows = db.latest_rows_for_urls(conn, changed_urls)
    return [
        {
            "작성일": row["created_at"],
            "작성자": row["author"],
            "제목": row["title"],
            "URL": row["post_url"],
            "매칭 키워드": row["matched_keywords"],
            "기능 영역": row["feature_area"],
            "증상 유형": row["symptom_type"],
            "심각도": row["severity"],
            "원인 후보": row["possible_causes"],
            "부족 정보": row["missing_info"],
            "신뢰도": row["confidence_score"],
        }
        for row in rows
    ]


def _run_summary_rows(conn: sqlite3.Connection, stats: RunReportStats, run_at: datetime) -> list[dict[str, str]]:
    rows = [
        _summary_row("전체", "총 수집 글 수", _scalar_count(conn, "select count(*) from posts")),
        _summary_row("이번 실행", "이번 실행 신규 글 수", stats.new_count),
        _summary_row("이번 실행", "이번 실행 수정 글 수", stats.updated_count),
        _summary_row("이번 실행", "이번 실행 크롤링 글 수", stats.crawled_count),
        _summary_row("이번 실행", "크롤링 실패 수", stats.crawl_failures),
        _summary_row("이번 실행", "분석 실패 수", stats.analysis_failures),
        _summary_row("최근", "최근 24시간 신규 글 수", _recent_count(conn, run_at, hours=24)),
        _summary_row("최근", "최근 7일 신규 글 수", _recent_count(conn, run_at, hours=24 * 7)),
    ]
    rows.extend(_latest_count_rows(conn, "기능 영역별 건수", "feature_area"))
    rows.extend(_latest_count_rows(conn, "증상 유형별 건수", "symptom_type"))
    rows.extend(_latest_count_rows(conn, "심각도별 건수", "severity"))
    avg = conn.execute("select avg(confidence_score) as value from analysis").fetchone()
    value = "" if avg is None or avg["value"] is None else f"{float(avg['value']):.2f}"
    rows.append({"section": "분석", "name": "평균 confidence_score", "count": "", "average_confidence_score": value})
    return rows


def _summary_row(section: str, name: str, count: int) -> dict[str, str]:
    return {"section": section, "name": name, "count": str(count), "average_confidence_score": ""}


def _scalar_count(conn: sqlite3.Connection, query: str) -> int:
    value = conn.execute(query).fetchone()
    if value is None:
        return 0
    return int(value[0])


def _recent_count(conn: sqlite3.Connection, run_at: datetime, hours: int) -> int:
    threshold = (run_at - timedelta(hours=hours)).astimezone().isoformat(timespec="seconds")
    row = conn.execute("select count(*) from posts where first_seen_at >= ?", (threshold,)).fetchone()
    if row is None:
        return 0
    return int(row[0])


def _latest_count_rows(conn: sqlite3.Connection, section: str, column: str) -> list[dict[str, str]]:
    query = (
        f"select a.{column} as name, count(*) as count from analysis a "
        "where a.id in (select max(id) from analysis group by post_url) "
        f"group by a.{column} order by count desc, name"
    )
    return [_summary_row(section, str(row["name"]), int(row["count"])) for row in conn.execute(query).fetchall()]


def write_table(rows: list[dict[str, str]], fieldnames: list[str], csv_path: Path, xlsx_path: Path) -> tuple[Path, Path]:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    _write_xlsx(rows, fieldnames, xlsx_path)
    return csv_path, xlsx_path


def _write_xlsx(rows: list[dict[str, str]], fieldnames: list[str], path: Path) -> None:
    sheet_rows = [fieldnames, *[[row.get(field, "") for field in fieldnames] for row in rows]]
    sheet_xml = "".join(_xlsx_row(row_index, row_values) for row_index, row_values in enumerate(sheet_rows, start=1))
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _content_types_xml())
        archive.writestr("_rels/.rels", _root_rels_xml())
        archive.writestr("xl/workbook.xml", _workbook_xml())
        archive.writestr("xl/_rels/workbook.xml.rels", _workbook_rels_xml())
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            + '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            + f'<dimension ref="A1:{_column_name(len(fieldnames))}{len(sheet_rows)}"/>'
            + f"<sheetData>{sheet_xml}</sheetData></worksheet>",
        )


def _xlsx_row(row_index: int, row_values: list[str]) -> str:
    cells = "".join(
        f'<c r="{_column_name(column_index)}{row_index}" t="inlineStr"><is>'
        + f'<t xml:space="preserve">{escape(value)}</t></is></c>'
        for column_index, value in enumerate(row_values, start=1)
    )
    return f'<row r="{row_index}">{cells}</row>'


def _column_name(index: int) -> str:
    name = ""
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        name = chr(65 + remainder) + name
    return name


def _content_types_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        + '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        + '<Default Extension="xml" ContentType="application/xml"/>'
        + '<Override PartName="/xl/workbook.xml" '
        + 'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        + '<Override PartName="/xl/worksheets/sheet1.xml" '
        + 'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        + "</Types>"
    )


def _root_rels_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        + 'Target="xl/workbook.xml"/></Relationships>'
    )


def _workbook_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        + '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        + 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        + '<sheets><sheet name="report" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )


def _workbook_rels_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        + 'Target="worksheets/sheet1.xml"/></Relationships>'
    )
