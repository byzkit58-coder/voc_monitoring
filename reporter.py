from __future__ import annotations

import sys

from reporters import report_writer
from reporters.report_writer import (
    LATEST_FIELDS,
    NEW_POST_FIELDS,
    RUN_SUMMARY_FIELDS,
    SUMMARY_FIELDS,
    MonitoringReportPaths,
    ReportPaths,
    RunReportStats,
    write_cumulative_summary_report,
    write_latest_new_posts_report,
    write_monitoring_reports,
    write_named_report,
    write_table,
)

__all__ = [
    "LATEST_FIELDS",
    "NEW_POST_FIELDS",
    "RUN_SUMMARY_FIELDS",
    "SUMMARY_FIELDS",
    "MonitoringReportPaths",
    "ReportPaths",
    "RunReportStats",
    "write_cumulative_summary_report",
    "write_latest_new_posts_report",
    "write_monitoring_reports",
    "write_named_report",
    "write_table",
]

sys.modules[__name__] = report_writer
