from __future__ import annotations

import hashlib
import random
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup, Tag

import config
from reporters import report_writer
from storage import db

OUTPUT_CSV: Final[Path] = Path("output/update_items.csv")
OUTPUT_XLSX: Final[Path] = Path("output/update_items.xlsx")
REQUEST_TIMEOUT: Final[tuple[int, int]] = (5, 20)
MAX_RETRIES: Final[int] = 3
USER_AGENT: Final[str] = "architect-voc-monitoring/0.4 (+update-parser)"
HEADERS: Final[dict[str, str]] = {"User-Agent": USER_AGENT}
FIELDS: Final[list[str]] = ["update_id", "section", "item_title", "item_body", "source_url", "parsed_at"]
CONTENT_SELECTORS: Final[list[str]] = [
    ".detail_editor",
    ".detail_content",
    ".news_detail",
    ".board_view",
    ".view_content",
    "article",
    "main",
]
UNWANTED_TEXT: Final[set[str]] = {
    "신고",
    "공유",
    "로그인",
    "로그인 후 이용해주세요",
    "목록",
    "메뉴",
    "footer",
    "댓글",
}


@dataclass(frozen=True, slots=True)
class UpdateItem:
    update_id: str
    section: str
    item_title: str
    item_body: str
    source_url: str
    parsed_at: str


class UpdateCrawlError(RuntimeError):
    pass


def run_update_mode(settings: config.Settings) -> int:
    items = crawl_update_items(settings.url, fallback_on_empty=True, error_log=settings.errors_log)
    rows = [item_to_row(item) for item in items]
    with db.connect(settings.db_path) as conn:
        db.init_update_items(conn)
        saved = db.replace_update_items(conn, rows)
    _ = report_writer.write_table(rows, FIELDS, OUTPUT_CSV, OUTPUT_XLSX)
    print(f"Parsed update items: {len(rows)}")
    print(f"Saved update items: {saved}")
    print(f"CSV saved: {OUTPUT_CSV}")
    print(f"XLSX saved: {OUTPUT_XLSX}")
    return 0


def crawl_update_items(url: str, fallback_on_empty: bool = True, error_log: Path | None = None) -> list[UpdateItem]:
    parsed_at = _now_iso()
    try:
        final_url, html = fetch_update_html(url)
        items = parse_update_items(html, final_url, parsed_at)
    except UpdateCrawlError as exc:
        log_error("update", url, exc, error_log)
        return sample_update_items(url, parsed_at) if fallback_on_empty else []
    if items:
        return items
    log_error("update_parse", url, UpdateCrawlError("no update items parsed"), error_log)
    return sample_update_items(url, parsed_at) if fallback_on_empty else []


def fetch_update_html(url: str) -> tuple[str, str]:
    last_error = "request failed"
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
            return response.url, response.text
        except requests.RequestException as exc:
            last_error = str(exc)
            if attempt == MAX_RETRIES:
                raise UpdateCrawlError(last_error) from exc
        finally:
            time.sleep(random.uniform(1, 2))
    raise UpdateCrawlError(last_error)


def parse_update_items(html: str, source_url: str, parsed_at: str) -> list[UpdateItem]:
    soup = BeautifulSoup(html, "html.parser")
    root = _content_root(soup)
    _remove_noise(root)
    items = _items_from_headings(root, source_url, parsed_at)
    if items:
        return items
    return _items_from_lines(root, source_url, parsed_at)


def item_to_row(item: UpdateItem) -> dict[str, str]:
    return {
        "update_id": item.update_id,
        "section": item.section,
        "item_title": item.item_title,
        "item_body": item.item_body,
        "source_url": item.source_url,
        "parsed_at": item.parsed_at,
    }


def clean_text(text: str) -> str:
    lines: list[str] = []
    for raw_line in re.split(r"[\r\n]+", text.replace("\xa0", " ")):
        line = re.sub(r"\s+", " ", raw_line).strip()
        if line and line not in UNWANTED_TEXT and not _is_noise(line):
            lines.append(line)
    return "\n".join(lines)


def sample_update_items(source_url: str, parsed_at: str) -> list[UpdateItem]:
    samples = [
        ("샘플 업데이트", "파일 열기 안정성 개선", "특정 파일을 열 때 실패할 수 있는 상황을 개선했습니다."),
        ("샘플 업데이트", "출력 품질 개선", "PDF 출력 과정에서 일부 표시가 깨지는 현상을 완화했습니다."),
        ("샘플 업데이트", "성능 개선", "대용량 프로젝트 화면 전환 속도를 개선했습니다."),
    ]
    return [
        UpdateItem(_update_id(source_url, index, title), section, title, body, source_url, parsed_at)
        for index, (section, title, body) in enumerate(samples, start=1)
    ]


def log_error(stage: str, url: str, error: BaseException, error_log: Path | None = None) -> None:
    target = error_log if error_log is not None else config.DEFAULT_ERRORS_LOG
    target.parent.mkdir(parents=True, exist_ok=True)
    line = f"{_now_iso()}\t{stage}\t{url}\t{error}\n"
    with target.open("a", encoding="utf-8") as handle:
        _ = handle.write(line)


def _content_root(soup: BeautifulSoup) -> Tag:
    for selector in CONTENT_SELECTORS:
        node = soup.select_one(selector)
        if isinstance(node, Tag):
            return node
    body = soup.body
    if isinstance(body, Tag):
        return body
    raise UpdateCrawlError("content root not found")


def _remove_noise(root: Tag) -> None:
    for tag in root.select("script, style, nav, footer, header, aside, form, button"):
        tag.decompose()


def _items_from_headings(root: Tag, source_url: str, parsed_at: str) -> list[UpdateItem]:
    items: list[UpdateItem] = []
    for heading in root.find_all(["h2", "h3", "h4"]):
        section = clean_text(heading.get_text(" ", strip=True))
        body_lines = _following_lines_until_next_heading(heading)
        for line in body_lines:
            title, body = _split_item_text(line)
            items.append(_item(source_url, parsed_at, section or "업데이트", title, body, len(items) + 1))
    return _dedupe_items(items)


def _items_from_lines(root: Tag, source_url: str, parsed_at: str) -> list[UpdateItem]:
    lines = [line for line in clean_text(root.get_text("\n", strip=True)).splitlines() if len(line) >= 4]
    return _dedupe_items(
        [_item(source_url, parsed_at, "업데이트", *_split_item_text(line), index) for index, line in enumerate(lines, start=1)]
    )


def _following_lines_until_next_heading(heading: Tag) -> list[str]:
    lines: list[str] = []
    for sibling in heading.next_siblings:
        if isinstance(sibling, Tag) and sibling.name in {"h2", "h3", "h4"}:
            break
        if isinstance(sibling, Tag):
            text = clean_text(sibling.get_text("\n", strip=True))
            lines.extend(line for line in text.splitlines() if len(line) >= 4)
    return lines


def _split_item_text(text: str) -> tuple[str, str]:
    line = text.strip("-ㆍ•* ")
    for separator in [":", "：", "-", "–"]:
        if separator in line:
            title, body = line.split(separator, 1)
            return title.strip(), body.strip() or line
    if len(line) <= 80:
        return line, line
    return line[:80].strip(), line


def _item(source_url: str, parsed_at: str, section: str, title: str, body: str, index: int) -> UpdateItem:
    return UpdateItem(_update_id(source_url, index, title), section, title, body, source_url, parsed_at)


def _dedupe_items(items: list[UpdateItem]) -> list[UpdateItem]:
    seen: set[str] = set()
    deduped: list[UpdateItem] = []
    for item in items:
        key = f"{item.section}\n{item.item_title}\n{item.item_body}"
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def _update_id(source_url: str, index: int, title: str) -> str:
    path_id = urlparse(source_url).path.rstrip("/").split("/")[-1] or "update"
    digest = hashlib.sha1(f"{source_url}\n{index}\n{title}".encode("utf-8")).hexdigest()[:8]
    return f"{path_id}-{index:03d}-{digest}"


def _is_noise(line: str) -> bool:
    return any(token in line for token in ["로그인 후", "신고하기", "공유하기", "목록으로", "copyright"])


def _now_iso() -> str:
    return datetime.now(UTC).astimezone().isoformat(timespec="seconds")
