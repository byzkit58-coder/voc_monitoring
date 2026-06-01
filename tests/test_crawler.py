from __future__ import annotations

import csv
import zipfile
from pathlib import Path
from typing import Final

import pytest
from bs4 import BeautifulSoup

import crawler


LIST_HTML: Final[str] = (
    '<ul class="post_list">'
    '<li class="post_item">'
    '<div class="post_title"><a href="/forum/free/101" class="link">'
    '<div class="post_title_inner">'
    '<span class="text">접속 문제 안됨</span><span class="post_number">[2]</span>'
    "</div></a></div>"
    '<div class="post_info">'
    '<span class="profile_author_text">작성자A</span>'
    '<span class="post_date">2026.05.31</span>'
    "</div></li>"
    '<li class="post_item">'
    '<div class="post_title"><a href="/forum/free/102" class="link">'
    '<div class="post_title_inner"><span class="text">잡담입니다</span></div>'
    "</a></div></li>"
    '<li class="post_item">'
    '<div class="post_title"><a href="/forum/free/101" class="link">'
    '<div class="post_title_inner"><span class="text">접속 문제 안됨</span></div>'
    "</a></div></li>"
    "</ul>"
)

DETAIL_HTML: Final[str] = (
    '<section class="section_post_detail">'
    '<h2 class="detail_title">접속 문제 안됨</h2>'
    '<span class="user_info_text">상세작성자</span>'
    '<span class="user_info_time">2026. 05. 31. 13:27</span>'
    '<div class="detail_editor">'
    "<p>첫 줄&nbsp;</p><p>신고하기</p><p>둘째 줄</p>"
    "</div></section>"
)


def soup(markup: str) -> BeautifulSoup:
    return BeautifulSoup(markup, "html.parser")


def test_page_url_and_keyword_matching_contract() -> None:
    assert crawler.get_page_url(1) == "https://architect.drimage.com/forum"
    assert crawler.get_page_url(10) == "https://architect.drimage.com/forum?pg=10"
    with pytest.raises(ValueError, match="page"):
        _ = crawler.get_page_url(0)

    assert crawler.title_matches_keywords("접속 문제 안됨") == ["안됨", "문제"]
    assert crawler.title_matches_keywords("정상 글") == []


def test_extract_post_links_filters_keywords_and_dedupes_urls() -> None:
    rows = crawler.extract_post_links(soup(LIST_HTML), "https://architect.drimage.com/forum/free")

    assert rows == [
        {
            "title": "접속 문제 안됨",
            "url": "https://architect.drimage.com/forum/free/101",
            "author": "작성자A",
            "date": "2026.05.31",
            "matched_keywords": ["안됨", "문제"],
        },
    ]


def test_fetch_post_detail_parses_live_selectors_and_cleans_body(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_fetch_html(_url: str) -> BeautifulSoup:
        return soup(DETAIL_HTML)

    monkeypatch.setattr(crawler, "fetch_html", fake_fetch_html)

    row = crawler.fetch_post_detail("https://architect.drimage.com/forum/free/101")

    assert row["작성자"] == "상세작성자"
    assert row["제목"] == "접속 문제 안됨"
    assert row["본문"] == "첫 줄\n둘째 줄"
    assert row["게시글 URL"] == "https://architect.drimage.com/forum/free/101"
    assert row["작성일"] == "2026. 05. 31. 13:27"


def test_save_results_writes_utf8_sig_csv_and_xlsx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(crawler, "OUTPUT_DIR", tmp_path)
    row = {
        "작성자": "상세작성자",
        "제목": "접속 문제 안됨",
        "본문": "첫 줄\n둘째 줄",
        "게시글 URL": "https://architect.drimage.com/forum/free/101",
        "작성일": "2026. 05. 31. 13:27",
        "매칭된 키워드": "안됨|문제",
        "크롤링 시각": "2026-06-01T09:00:00+09:00",
    }

    csv_path, xlsx_path = crawler.save_results([row])

    assert csv_path.read_bytes().startswith(b"\xef\xbb\xbf")
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        assert list(csv.DictReader(handle))[0]["제목"] == "접속 문제 안됨"
    with zipfile.ZipFile(xlsx_path) as archive:
        worksheet = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert "안됨|문제" in worksheet


def test_main_logs_failed_detail_and_continues(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls: list[str] = []

    def fake_fetch_html(url: str) -> BeautifulSoup:
        calls.append(url)
        if url.endswith("/101"):
            raise crawler.CrawlError("detail failed")
        if url.endswith("/103"):
            return soup(DETAIL_HTML.replace("접속 문제 안됨", "버그 잘못됨"))
        return soup(
            LIST_HTML.replace("/forum/free/101", "/forum/free/103", 1)
            if url.endswith("pg=2")
            else LIST_HTML
        )

    monkeypatch.setattr(crawler, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(crawler, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(crawler, "fetch_html", fake_fetch_html)
    exit_code = crawler.main(pages=range(1, 3))

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Collected posts: 1" in output
    assert "Failures: 1" in output
    assert (tmp_path / "logs" / "errors.log").read_text(encoding="utf-8")
    assert "https://architect.drimage.com/forum/free/101" in calls
    assert "https://architect.drimage.com/forum/free/102" not in calls
