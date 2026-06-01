from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import analyzer
import config
from crawlers.forum_crawler import crawl_posts_for_monitoring, log_error
from notifiers import messenger
from reporters import report_writer
from storage import db
from storage import notification_logs


@dataclass(frozen=True, slots=True)
class RunResult:
    crawled_count: int
    new_count: int
    updated_count: int
    crawl_failures: int
    analysis_failures: int
    report_paths: report_writer.MonitoringReportPaths


def run_once(settings: config.Settings) -> RunResult:
    run_at = datetime.now(UTC).astimezone()
    _log_run(settings.run_log, f"started pages={settings.pages} report_only={settings.report_only}")
    with db.connect(settings.db_path) as conn:
        db.init_db(conn)
        if settings.report_only:
            result = _write_reports(conn, [], _empty_stats(), settings, run_at)
        else:
            result = _crawl_analyze_report(conn, settings, run_at)
    _log_run(
        settings.run_log,
        "finished "
        f"crawled={result.crawled_count} new={result.new_count} updated={result.updated_count} "
        f"crawl_failures={result.crawl_failures} analysis_failures={result.analysis_failures}",
    )
    _print_result(settings, result)
    return result


def run_once_as_exit_code(settings: config.Settings) -> int:
    _ = run_once(settings)
    return 0


def log_run(run_log: Path, message: str) -> None:
    _log_run(run_log, message)


def _crawl_analyze_report(conn: sqlite3.Connection, settings: config.Settings, run_at: datetime) -> RunResult:
    posts, crawl_failures = crawl_posts_for_monitoring(
        range(1, settings.pages + 1),
        settings.include_body_keywords,
        settings.forum_url,
    )
    new_urls: list[str] = []
    new_posts: list[db.PostRecord] = []
    updated_urls: list[str] = []
    analysis_failures = 0
    for post in posts:
        change = db.upsert_post(conn, post)
        if change.status == "unchanged":
            continue
        if change.status == "new":
            new_urls.append(change.post.post_url)
            new_posts.append(change.post)
        if change.status == "updated":
            updated_urls.append(change.post.post_url)
        try:
            analysis = analyzer.analyze_post(change.post, use_ai=settings.use_ai)
            db.insert_analysis(conn, analysis)
        except (analyzer.AnalysisError, json.JSONDecodeError, sqlite3.DatabaseError, OSError) as exc:
            analysis_failures += 1
            log_error("analysis", change.post.post_url, exc, settings.errors_log)
    changed_urls = [*new_urls, *updated_urls]
    stats = report_writer.RunReportStats(len(posts), len(new_urls), len(updated_urls), crawl_failures, analysis_failures)
    result = _write_reports(conn, changed_urls, stats, settings, run_at)
    if settings.notify:
        _notify_new_posts(conn, new_posts, settings, run_at)
    return result


def _notify_new_posts(
    conn: sqlite3.Connection,
    posts: list[db.PostRecord],
    settings: config.Settings,
    run_at: datetime,
) -> None:
    notification_logs.init_notification_logs(conn)
    pending_urls = notification_logs.filter_unnotified(conn, [post.post_url for post in posts])
    if not pending_urls:
        _log_run(settings.run_log, "notification pending_posts=0 attempted_posts=0 sent_channels=0")
        return
    pending_url_set = set(pending_urls)
    pending_posts = [post for post in posts if post.post_url in pending_url_set]
    result = messenger.send_bug_post_notifications(
        pending_posts,
        settings.slack_webhook_url,
        settings.discord_webhook_url,
        settings.errors_log,
    )
    if result.sent_channels > 0:
        _ = notification_logs.mark_notified(conn, pending_urls, _notification_channel(settings), run_at.isoformat(timespec="seconds"))
    _log_run(
        settings.run_log,
        f"notification pending_posts={len(pending_posts)} attempted_posts={result.attempted_posts} sent_channels={result.sent_channels}",
    )


def _notification_channel(settings: config.Settings) -> str:
    channels: list[str] = []
    if settings.slack_webhook_url:
        channels.append("slack")
    if settings.discord_webhook_url:
        channels.append("discord")
    return "+".join(channels)


def _write_reports(
    conn: sqlite3.Connection,
    changed_urls: list[str],
    stats: report_writer.RunReportStats,
    settings: config.Settings,
    run_at: datetime,
) -> RunResult:
    paths = report_writer.write_monitoring_reports(conn, changed_urls, stats, settings.reports_dir, run_at)
    return RunResult(
        crawled_count=stats.crawled_count,
        new_count=stats.new_count,
        updated_count=stats.updated_count,
        crawl_failures=stats.crawl_failures,
        analysis_failures=stats.analysis_failures,
        report_paths=paths,
    )


def _empty_stats() -> report_writer.RunReportStats:
    return report_writer.RunReportStats(crawled_count=0, new_count=0, updated_count=0, crawl_failures=0, analysis_failures=0)


def _log_run(run_log: Path, message: str) -> None:
    run_log.parent.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now(UTC).astimezone().isoformat(timespec='seconds')}\t{message}\n"
    with run_log.open("a", encoding="utf-8") as handle:
        _ = handle.write(line)


def _print_result(settings: config.Settings, result: RunResult) -> None:
    print(f"Crawled posts: {result.crawled_count}")
    print(f"Crawl failures: {result.crawl_failures}")
    print(f"New posts: {result.new_count}")
    print(f"Updated posts: {result.updated_count}")
    print(f"New or changed posts: {result.new_count + result.updated_count}")
    print(f"Analysis failures: {result.analysis_failures}")
    print(f"DB saved: {settings.db_path}")
    print(f"New posts CSV saved: {result.report_paths.new_posts_csv}")
    print(f"New posts XLSX saved: {result.report_paths.new_posts_xlsx}")
    print(f"Summary CSV saved: {result.report_paths.summary_csv}")
    print(f"Summary XLSX saved: {result.report_paths.summary_xlsx}")
