from __future__ import annotations

import sys

from crawlers import forum_crawler
from crawlers.forum_crawler import (
    LOG_DIR,
    OUTPUT_DIR,
    CrawlError,
    clean_text,
    crawl_posts_for_monitoring,
    extract_post_links,
    fetch_html,
    fetch_post_detail,
    get_page_url,
    main,
    save_results,
    text_matches_keywords,
    title_matches_keywords,
)

__all__ = [
    "LOG_DIR",
    "OUTPUT_DIR",
    "CrawlError",
    "clean_text",
    "crawl_posts_for_monitoring",
    "extract_post_links",
    "fetch_html",
    "fetch_post_detail",
    "get_page_url",
    "main",
    "save_results",
    "text_matches_keywords",
    "title_matches_keywords",
]

sys.modules[__name__] = forum_crawler
