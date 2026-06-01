# Ultrabook crawler MVP notepad

## Skills
- omo:ulw-loop: user explicitly requested systematic evidence-bound work.
- omo:programming: Python files are being created; user-mandated requests+BeautifulSoup overrides default httpx2 guidance.

## Scope
Surfaces: live website HTTP, CLI output, CSV/XLSX files, errors.log.
Files expected: crawler.py, requirements.txt, README.md, tests/test_crawler.py, output/, logs/.

## Success Criteria
1. Happy path: extract only keyword-matched list items, fetch details, dedupe by URL, save CSV/XLSX. Test: tests/test_crawler.py::test_main_collects_matching_posts_and_saves_outputs. Manual QA: tmux `python crawler.py` transcript contains collected/failed/save paths.
2. Empty/edge path: no matching titles avoids detail requests and still writes empty output files. Test: tests/test_crawler.py::test_main_skips_detail_fetch_when_no_titles_match. Manual QA: CLI fixture command outputs collected 0.
3. Malformed/failing URL path: detail failures are logged to logs/errors.log and crawl continues. Test: tests/test_crawler.py::test_main_logs_failed_detail_and_continues. Manual QA: CLI fixture command produces errors.log with failing URL.
4. Live selector validation: observed real HTML supports selectors. Test: tests/test_crawler.py::test_extract_post_links_from_live_like_html. Manual QA: HTTP/curl artifact for live page status and extracted anchors.

## Evidence Log
