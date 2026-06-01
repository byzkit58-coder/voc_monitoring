from __future__ import annotations

import random
import re
import time
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, TypedDict
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag

from reporters import report_writer
from storage import db

START_URL: Final[str] = "https://architect.drimage.com/forum"
DEFAULT_BASE_URL: Final[str] = "https://architect.drimage.com"
USER_AGENT: Final[str] = "architect-voc-monitoring/0.3 (+requests-beautifulsoup-sqlite)"
KEYWORDS: Final[list[str]] = [
    "버그",
    "안 됨",
    "안됨",
    "문제",
    "안 되",
    "안되",
    "안돼",
    "잘못",
    "오류",
    "에러",
    "실패",
    "멈춤",
    "튕김",
    "종료",
    "먹통",
    "이상",
    "안 열림",
    "안 나옴",
    "깨짐",
    "느림",
    "불가",
]
AUTHOR_FIELD: Final[str] = "작성자"
TITLE_FIELD: Final[str] = "제목"
BODY_FIELD: Final[str] = "본문"
URL_FIELD: Final[str] = "게시글 URL"
CREATED_FIELD: Final[str] = "작성일"
KEYWORDS_FIELD: Final[str] = "매칭된 키워드"
CRAWLED_FIELD: Final[str] = "크롤링 시각"
FIELDNAMES: Final[list[str]] = [
    AUTHOR_FIELD,
    TITLE_FIELD,
    BODY_FIELD,
    URL_FIELD,
    CREATED_FIELD,
    KEYWORDS_FIELD,
    CRAWLED_FIELD,
]
OUTPUT_DIR = Path("output")
LOG_DIR = Path("logs")
ERROR_LOG = LOG_DIR / "errors.log"
CSV_NAME: Final[str] = "architect_free_bug_posts.csv"
XLSX_NAME: Final[str] = "architect_free_bug_posts.xlsx"
REQUEST_TIMEOUT: Final[tuple[int, int]] = (5, 15)
MAX_RETRIES: Final[int] = 3
HEADERS: Final[dict[str, str]] = {"User-Agent": USER_AGENT}
DEFAULT_PAGES: Final[range] = range(1, 11)

_current_base_url = DEFAULT_BASE_URL


class CrawlError(RuntimeError):
    pass


class PostLink(TypedDict):
    title: str
    url: str
    author: str
    date: str
    matched_keywords: list[str]


def get_page_url(page: int, start_url: str = START_URL) -> str:
    if page < 1 or page > 10:
        raise ValueError("page must be between 1 and 10")
    if page == 1:
        return start_url
    return f"{start_url}?pg={page}"


def fetch_html(url: str) -> BeautifulSoup:
    global _current_base_url
    last_error = "request failed"
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
            _current_base_url = _base_from_url(response.url)
            response.raise_for_status()
            return BeautifulSoup(response.text, "html.parser")
        except requests.RequestException as exc:
            last_error = str(exc)
            if attempt == MAX_RETRIES:
                raise CrawlError(last_error) from exc
        finally:
            time.sleep(random.uniform(1, 2))
    raise CrawlError(last_error)


def extract_post_links(soup: BeautifulSoup, base_url: str, include_unmatched: bool = False) -> list[PostLink]:
    rows: list[PostLink] = []
    seen_urls: set[str] = set()
    for item in soup.select("ul.post_list > li.post_item"):
        candidate = _post_link_from_item(item, base_url, include_unmatched)
        if candidate is None or candidate["url"] in seen_urls:
            continue
        seen_urls.add(candidate["url"])
        rows.append(candidate)
    return rows


def title_matches_keywords(title: str) -> list[str]:
    return [keyword for keyword in KEYWORDS if keyword in title]


def text_matches_keywords(text: str) -> list[str]:
    return [keyword for keyword in KEYWORDS if keyword in text]


def fetch_post_detail(url: str) -> dict[str, str]:
    return _row_from_detail(url, fetch_html(url), "", "")


def clean_text(text: str) -> str:
    removable = {"신고", "신고하기", "공유", "댓글", "푸터", "메뉴"}
    lines: list[str] = []
    for raw_line in re.split(r"[\r\n]+", text.replace("\xa0", " ")):
        line = re.sub(r"\s+", " ", raw_line).strip()
        if line and line not in removable:
            lines.append(line)
    return "\n".join(lines)


def save_results(rows: list[dict[str, str]]) -> tuple[Path, Path]:
    return report_writer.write_table(rows, FIELDNAMES, OUTPUT_DIR / CSV_NAME, OUTPUT_DIR / XLSX_NAME)


def crawl_rows(
    pages: Iterable[int] = DEFAULT_PAGES,
    include_body_keywords: bool = False,
    start_url: str = START_URL,
) -> tuple[list[dict[str, str]], int]:
    rows: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    failures = 0
    for page in pages:
        page_url = get_page_url(page, start_url)
        try:
            candidates = extract_post_links(fetch_html(page_url), _current_base_url, include_body_keywords)
        except (CrawlError, ValueError) as exc:
            failures += 1
            log_error("list", page_url, exc)
            continue
        for candidate in candidates:
            post_url = candidate["url"]
            if post_url in seen_urls:
                continue
            seen_urls.add(post_url)
            try:
                detail_soup = fetch_html(post_url)
                row = _row_from_detail(post_url, detail_soup, candidate["author"], candidate["date"])
            except CrawlError as exc:
                failures += 1
                log_error("detail", post_url, exc)
                continue
            matched_keywords = candidate["matched_keywords"]
            if include_body_keywords:
                matched_keywords = text_matches_keywords(f"{row[TITLE_FIELD]}\n{row[BODY_FIELD]}")
                if not matched_keywords:
                    continue
            row[KEYWORDS_FIELD] = "|".join(matched_keywords)
            rows.append(row)
    return rows, failures


def crawl_posts_for_monitoring(
    pages: Iterable[int] = DEFAULT_PAGES,
    include_body_keywords: bool = False,
    start_url: str = START_URL,
) -> tuple[list[db.PostRecord], int]:
    rows, failures = crawl_rows(pages, include_body_keywords, start_url)
    posts = [_post_from_row(row) for row in rows]
    return posts, failures


def main(pages: Iterable[int] = DEFAULT_PAGES) -> int:
    rows, failures = crawl_rows(pages)
    csv_path, xlsx_path = save_results(rows)
    print(f"Collected posts: {len(rows)}")
    print(f"Failures: {failures}")
    print(f"CSV saved: {csv_path}")
    print(f"XLSX saved: {xlsx_path}")
    return 0


def log_error(stage: str, url: str, error: BaseException, log_path: Path | None = None) -> None:
    target_path = log_path if log_path is not None else LOG_DIR / "errors.log"
    target_path.parent.mkdir(parents=True, exist_ok=True)
    line = f"{_now_iso()}\t{stage}\t{url}\t{error}\n"
    with target_path.open("a", encoding="utf-8") as handle:
        _ = handle.write(line)


def _post_link_from_item(item: Tag, base_url: str, include_unmatched: bool) -> PostLink | None:
    anchor = item.select_one(".post_title a[href]")
    title_node = item.select_one(".post_title_inner .text")
    if not isinstance(anchor, Tag) or title_node is None:
        return None
    href = anchor.get("href")
    if not isinstance(href, str):
        return None
    title = clean_text(title_node.get_text(" ", strip=True))
    matched_keywords = title_matches_keywords(title)
    if not title or (not matched_keywords and not include_unmatched):
        return None
    return {
        "title": title,
        "url": urljoin(base_url, href),
        "author": _select_text(item, ".profile_author_text"),
        "date": _select_text(item, ".post_date"),
        "matched_keywords": matched_keywords,
    }


def _row_from_detail(url: str, soup: BeautifulSoup, fallback_author: str, fallback_date: str) -> dict[str, str]:
    title = _select_text(soup, ".detail_title")
    editor = soup.select_one(".detail_editor")
    if editor is None:
        raise CrawlError("detail body not found")
    body = clean_text(editor.get_text("\n", strip=True))
    if not body:
        raise CrawlError("detail body is empty")
    return {
        AUTHOR_FIELD: _select_text(soup, ".user_info_text") or fallback_author,
        TITLE_FIELD: title,
        BODY_FIELD: body,
        URL_FIELD: url,
        CREATED_FIELD: _select_text(soup, ".user_info_time") or fallback_date,
        KEYWORDS_FIELD: "|".join(title_matches_keywords(title)),
        CRAWLED_FIELD: _now_iso(),
    }


def _post_from_row(row: dict[str, str]) -> db.PostRecord:
    content_hash = db.make_content_hash(row[TITLE_FIELD], row[BODY_FIELD])
    return db.PostRecord(
        post_url=row[URL_FIELD],
        title=row[TITLE_FIELD],
        author=row[AUTHOR_FIELD],
        body=row[BODY_FIELD],
        created_at=row[CREATED_FIELD],
        matched_keywords=row[KEYWORDS_FIELD],
        content_hash=content_hash,
        first_seen_at=row[CRAWLED_FIELD],
        last_seen_at=row[CRAWLED_FIELD],
        crawled_at=row[CRAWLED_FIELD],
    )


def _select_text(node: BeautifulSoup | Tag, selector: str) -> str:
    selected = node.select_one(selector)
    if selected is None:
        return ""
    return clean_text(selected.get_text(" ", strip=True))


def _base_from_url(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _now_iso() -> str:
    return datetime.now(UTC).astimezone().isoformat(timespec="seconds")


if __name__ == "__main__":
    raise SystemExit(main())
