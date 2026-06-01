# Architect Free Board Bug-Post Crawler MVP

## TL;DR
> Summary:      Build a greenfield Python crawler that scans pages 1-10 of `https://architect.drimage.com/forum/free`, filters by the requested Korean issue keywords in list titles, fetches details only for matches, and writes CSV/XLSX outputs while logging recoverable failures.
> Deliverables:
> - `crawler.py` with testable crawler functions and CLI entrypoint
> - `requirements.txt` with runtime and test dependencies
> - `tests/test_crawler.py` with isolated pytest coverage using mocked HTTP and saved HTML evidence
> - `README.md` with install/run/output schema notes
> - `output/architect_free_bug_posts.csv`, `output/architect_free_bug_posts.xlsx`, `logs/errors.log` created by execution
> Effort:       Medium
> Risk:         Medium - live HTML selectors may drift, so parser tests must lock current evidence and runtime must log parse/fetch failures without stopping

## Scope
### Must have
- Use Python with `requests` and `BeautifulSoup`; do not use Selenium or a browser automation crawler.
- Crawl exactly pages 1-10 of the free board. Use `https://architect.drimage.com/forum/free` for page 1 and `https://architect.drimage.com/forum/free?pg=N` for pages 2-10.
- Inspect list titles first and fetch detail pages only when a title contains one or more of these exact substrings: `버그`, `안 됨`, `안됨`, `문제`, `안 되`, `안되`, `안돼`, `잘못`.
- Use simple substring keyword matching over the list-page title. No body matching, stemming, tokenization, fuzzy matching, or translation.
- Record fields in this exact order: `작성자`, `제목`, `본문`, `게시글 URL`, `작성일`, `매칭된 키워드`, `크롤링 시각`.
- For multiple keyword hits, store all matched keywords in configured order joined with `|`, for example `문제|안됨`.
- For `작성일`, prefer the detail-page absolute timestamp from `.user_info_time`; fall back to the list-page `.post_date` value only if the detail timestamp is unavailable.
- For `본문`, write plain text extracted from `.detail_editor`, preserving paragraph separation with normalized `\n` line breaks and decoding HTML entities.
- Normalize relative detail URLs with `urllib.parse.urljoin("https://architect.drimage.com", href)`.
- Deduplicate by normalized `게시글 URL`, preserving the first successful record.
- Save `output/architect_free_bug_posts.csv` using `utf-8-sig`, newline-safe CSV writing, and the exact field order.
- Save `output/architect_free_bug_posts.xlsx` using pandas with the `openpyxl` engine and the exact field order.
- Overwrite the CSV/XLSX outputs on every run, including empty-result runs with headers.
- Sleep 1-2 seconds after every HTTP request, list and detail, using an injectable sleep/rand function in tests.
- Send an explicit `User-Agent` header on every request.
- Set a finite HTTP timeout, count and log request/status/parse failures, and continue crawling remaining pages/posts.
- Log recoverable failures to `logs/errors.log` with timestamp, stage, URL, and exception/status text.
- Print collected count, failure count, CSV path, and XLSX path on CLI completion.

### Must NOT have (guardrails, anti-slop, scope boundaries)
- Do not crawl outside the free-board pages 1-10.
- Do not fetch detail pages for titles that do not match the keyword list.
- Do not append to previous CSV/XLSX outputs.
- Do not stop the whole crawl because one page or detail request fails.
- Do not add a database, scheduler, web UI, async framework, browser driver, or package directory structure.
- Do not run automated tests against the live site; tests must use mocked responses and saved fixture HTML.
- Do not store raw HTML in outputs.
- Do not modify `.omo/ulw-loop/evidence/*`; treat those files as read-only selector evidence.

## Verification strategy
> Zero human intervention - all verification is agent-executed.
- Test decision: TDD + pytest. Write failing tests first, then implement.
- QA policy: every task has agent-executed scenarios
- Evidence: `evidence/task-<N>-<slug>.<ext>`

## Execution strategy
### Parallel execution waves
> Target 5-8 tasks per wave. <3 per wave (except final) = under-splitting.
> Extract shared dependencies as Wave-1 tasks to maximize parallelism.

Wave 1 (no dependencies):
- Task 1: Create project skeleton, dependency list, and initial import tests

Wave 2 (after Wave 1):
- Task 2: depends [1] - URL building, constants, keyword matching, and URL dedupe helpers
- Task 3: depends [1] - HTTP session, timeout, rate limiting, and failure logging
- Task 4: depends [1, 2] - list-page parser using saved selector evidence
- Task 5: depends [1, 2] - detail-page parser and body normalization
- Task 6: depends [1] - CSV/XLSX persistence

Wave 3 (after Wave 2):
- Task 7: depends [2, 3, 4, 5, 6] - crawl orchestration and integration tests
- Task 8: depends [7] - CLI output contract and README

Critical path: Task 1 -> Task 2 -> Task 4 -> Task 7 -> Task 8

### Dependency matrix
| Task | Depends on | Blocks | Can parallelize with |
|------|------------|--------|----------------------|
| 1    | none       | 2, 3, 4, 5, 6 | none |
| 2    | 1          | 4, 5, 7 | 3, 6 |
| 3    | 1          | 7 | 2, 4, 5, 6 |
| 4    | 1, 2       | 7 | 3, 5, 6 |
| 5    | 1, 2       | 7 | 3, 4, 6 |
| 6    | 1          | 7 | 2, 3, 4, 5 |
| 7    | 2, 3, 4, 5, 6 | 8 | none |
| 8    | 7          | final verification | none |

## Todos
> Implementation + Test = ONE task. Never separate.
> Every task MUST have: References + Acceptance Criteria + QA Scenarios + Commit.

- [ ] 1. Create project skeleton and importable test harness

  What to do: Create `crawler.py`, `requirements.txt`, and `tests/test_crawler.py`. In `crawler.py`, define only stable public contracts needed by later tasks: constants for base URLs, output/log paths, field names, keyword list, default page range, and placeholder function names that raise `NotImplementedError` until their owning task fills them. In `requirements.txt`, include `requests>=2.32,<3`, `beautifulsoup4>=4.12,<5`, `pandas>=2.2,<3`, `openpyxl>=3.1,<4`, and `pytest>=8,<9`. In `tests/test_crawler.py`, add import/smoke tests that verify the constants, field order, keyword list, and default page range.
  Must NOT do: Do not implement HTTP fetching, parsing, persistence, orchestration, or CLI behavior in this task.

  Parallelization: Can parallel: NO | Wave 1 | Blocks: [2, 3, 4, 5, 6] | Blocked by: []

  References (executor has NO interview context - be exhaustive):
  - Pattern:  `.omo/ulw-loop/notepad.md:7` - confirms crawler surfaces include live HTTP, CLI output, CSV/XLSX files, and `errors.log`.
  - Pattern:  `.omo/ulw-loop/notepad.md:8-9` - confirms expected files: `crawler.py`, `requirements.txt`, `README.md`, `tests/test_crawler.py`, `output/`, `logs/`.
  - Pattern:  `.omo/ulw-loop/notepad.md:11-15` - confirms planned pytest test names and high-level success criteria.
  - Test:     `tests/` - directory exists but is empty; create `tests/test_crawler.py`.
  - External: `https://docs.pytest.org/en/stable/reference/fixtures.html` - pytest fixtures reference for later `tmp_path`, `monkeypatch`, and `capsys` tests.

  Acceptance criteria (agent-executable only):
  - [ ] `python -m pip install -r requirements.txt` exits 0.
  - [ ] `python -m pytest tests/test_crawler.py::test_project_contracts_are_importable -q` exits 0.
  - [ ] `python -m py_compile crawler.py` exits 0.

  QA scenarios (MANDATORY - task incomplete without these):
  ```
  Scenario: import contract is stable
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_project_contracts_are_importable -q 2>&1 | Tee-Object -FilePath evidence/task-1-scaffold.txt
    Expected: pytest reports 1 passed; constants include exactly the seven Korean output fields and eight Korean keywords.
    Evidence: evidence/task-1-scaffold.txt

  Scenario: dependency install catches missing packages
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pip install -r requirements.txt 2>&1 | Tee-Object -FilePath evidence/task-1-scaffold-error.txt
    Expected: command exits 0 and output shows all packages resolved; if it exits nonzero, the missing package/version is visible in the evidence.
    Evidence: evidence/task-1-scaffold-error.txt
  ```

  Commit: NO | Message: `chore(scaffold): add crawler project skeleton` | Files: [`crawler.py`, `requirements.txt`, `tests/test_crawler.py`]

- [ ] 2. Implement URL building, keyword matching, and dedupe helpers

  What to do: Implement `build_list_url(page: int) -> str`, `normalize_post_url(href: str) -> str`, `matched_keywords(title: str) -> list[str]`, and URL-dedupe helpers used by orchestration. `build_list_url(1)` must return `https://architect.drimage.com/forum/free`; pages 2-10 must return `https://architect.drimage.com/forum/free?pg=N`; invalid pages must raise `ValueError`. `normalize_post_url` must convert `/forum/free/11290` to `https://architect.drimage.com/forum/free/11290`. `matched_keywords` must perform exact substring matching in configured keyword order and return all matches.
  Must NOT do: Do not fetch network content or parse HTML here. Do not use regex/fuzzy matching for keywords.

  Parallelization: Can parallel: YES | Wave 2 | Blocks: [4, 5, 7] | Blocked by: [1]

  References (executor has NO interview context - be exhaustive):
  - Pattern:  `.omo/ulw-loop/evidence/live-free.html:493-503` - list page contains post links as relative hrefs under `.post_title a` and title text under `.post_title_inner .text`.
  - Pattern:  `.omo/ulw-loop/evidence/live-free-pg2.html:493-546` - page 2 uses the same list structure and relative `/forum/free/<id>` hrefs.
  - Pattern:  `.omo/ulw-loop/notepad.md:11-15` - success criteria require matched-only extraction, detail fetches, and dedupe by URL.
  - API/Type: `crawler.py:KEYWORDS` - exact keyword ordering contract.
  - External: `https://docs.python.org/3/library/urllib.parse.html#urllib.parse.urljoin` - standard URL joining API.

  Acceptance criteria (agent-executable only):
  - [ ] `python -m pytest tests/test_crawler.py::test_build_list_url_pages_1_to_10 -q` exits 0.
  - [ ] `python -m pytest tests/test_crawler.py::test_keyword_matching_returns_all_hits_in_config_order -q` exits 0.
  - [ ] `python -m pytest tests/test_crawler.py::test_url_normalization_and_dedupe_preserve_first_seen -q` exits 0.

  QA scenarios (MANDATORY - task incomplete without these):
  ```
  Scenario: valid page and keyword helpers
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_build_list_url_pages_1_to_10 tests/test_crawler.py::test_keyword_matching_returns_all_hits_in_config_order -q 2>&1 | Tee-Object -FilePath evidence/task-2-helpers.txt
    Expected: pytest reports both tests passed; page 1 has no query string, page 10 has ?pg=10, and title "접속 문제 안됨" returns "안됨" and "문제" according to configured order.
    Evidence: evidence/task-2-helpers.txt

  Scenario: invalid page and duplicate URL handling
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_invalid_page_number_raises_value_error tests/test_crawler.py::test_url_normalization_and_dedupe_preserve_first_seen -q 2>&1 | Tee-Object -FilePath evidence/task-2-helpers-error.txt
    Expected: pytest reports both tests passed; page 0 and 11 raise ValueError, duplicate normalized URLs keep the first record.
    Evidence: evidence/task-2-helpers-error.txt
  ```

  Commit: NO | Message: `feat(crawler): add URL and keyword helpers` | Files: [`crawler.py`, `tests/test_crawler.py`]

- [ ] 3. Implement HTTP fetching, rate limiting, and failure logging

  What to do: Implement `make_session()`, `fetch_html(session, url, *, stage, logger, sleeper, random_between)`, and `log_failure(log_path, stage, url, error)`. `make_session` must set an explicit `User-Agent` such as `architect-voc-monitoring/0.1 (+contact: local-script)`. `fetch_html` must call `session.get(url, timeout=(5, 15))`, raise/count/log non-200 statuses, return response text for successful HTML, and call `sleeper(random_between(1, 2))` after every HTTP attempt. Logging must create `logs/` as needed and append one line per failure with ISO crawl timestamp, stage, URL, and error text.
  Must NOT do: Do not swallow failures silently. Do not omit timeout. Do not sleep in unit tests; tests must inject a fake sleeper.

  Parallelization: Can parallel: YES | Wave 2 | Blocks: [7] | Blocked by: [1]

  References (executor has NO interview context - be exhaustive):
  - Pattern:  `.omo/ulw-loop/evidence/live-http-head.txt:1-18` - live page responds as `HTTP/1.1 200 OK`, `Content-Type: text/html;charset=UTF-8`, and `Content-Language: ko`.
  - Pattern:  `.omo/ulw-loop/notepad.md:12-15` - success criteria require failures to log and crawl to continue.
  - External: `https://requests.readthedocs.io/en/latest/user/quickstart/?highlight=timeout#custom-headers` - Requests header passing docs.
  - External: `https://requests.readthedocs.io/en/latest/user/quickstart/?highlight=timeout#timeouts` - Requests timeout docs.
  - External: `https://requests.readthedocs.io/en/latest/user/quickstart/?highlight=timeout#errors-and-exceptions` - Requests exception and `raise_for_status` behavior.

  Acceptance criteria (agent-executable only):
  - [ ] `python -m pytest tests/test_crawler.py::test_make_session_sets_user_agent -q` exits 0.
  - [ ] `python -m pytest tests/test_crawler.py::test_fetch_html_uses_timeout_and_rate_limits_every_attempt -q` exits 0.
  - [ ] `python -m pytest tests/test_crawler.py::test_fetch_html_logs_http_and_request_failures -q` exits 0.

  QA scenarios (MANDATORY - task incomplete without these):
  ```
  Scenario: successful fetch uses headers, timeout, and sleeper
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_make_session_sets_user_agent tests/test_crawler.py::test_fetch_html_uses_timeout_and_rate_limits_every_attempt -q 2>&1 | Tee-Object -FilePath evidence/task-3-http.txt
    Expected: pytest reports both tests passed; fake session observes User-Agent, timeout=(5, 15), and exactly one fake sleep between 1 and 2 seconds.
    Evidence: evidence/task-3-http.txt

  Scenario: HTTP/request failure is logged and counted
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_fetch_html_logs_http_and_request_failures -q 2>&1 | Tee-Object -FilePath evidence/task-3-http-error.txt
    Expected: pytest reports 1 passed; temporary errors.log contains stage, failing URL, and status/exception text.
    Evidence: evidence/task-3-http-error.txt
  ```

  Commit: NO | Message: `feat(crawler): add resilient HTTP fetching` | Files: [`crawler.py`, `tests/test_crawler.py`]

- [ ] 4. Implement list-page parsing from live selector evidence

  What to do: Implement `extract_post_links(html: str, page_url: str) -> list[PostCandidate]`. The parser must select `ul.post_list > li.post_item`, find the detail anchor in `.post_title a`, extract title from `.post_title_inner .text` with fallback to anchor text cleaned of comment count, extract list author from `.profile_author_text`, extract list date from `.post_date`, normalize the detail URL, compute matched keywords from the list title, and return only candidates with at least one matched keyword. Add a parser test against `.omo/ulw-loop/evidence/live-free.html` or a minimal fixture copied from that structure.
  Must NOT do: Do not fetch detail pages here. Do not include unmatched list titles in the returned candidates.

  Parallelization: Can parallel: YES | Wave 2 | Blocks: [7] | Blocked by: [1, 2]

  References (executor has NO interview context - be exhaustive):
  - Pattern:  `.omo/ulw-loop/evidence/live-free.html:493-548` - primary list structure: `.post_list`, `.post_item`, `.post_title a`, `.post_title_inner .text`, `.profile_author_text`, `.post_date`.
  - Pattern:  `.omo/ulw-loop/evidence/live-free-pg2.html:493-546` - confirms the same selectors on page 2.
  - Pattern:  `.omo/ulw-loop/notepad.md:15` - requires live selector validation.
  - API/Type: `crawler.py:PostCandidate` - candidate should carry title, URL, list author/date, and matched keywords for later detail parsing.
  - External: `https://www.crummy.com/software/BeautifulSoup/bs4/doc/index.html?highlight=select` - BeautifulSoup `select()` and `select_one()` CSS selector support.

  Acceptance criteria (agent-executable only):
  - [ ] `python -m pytest tests/test_crawler.py::test_extract_post_links_from_live_like_html -q` exits 0.
  - [ ] `python -m pytest tests/test_crawler.py::test_extract_post_links_returns_only_keyword_matches -q` exits 0.

  QA scenarios (MANDATORY - task incomplete without these):
  ```
  Scenario: live-like list HTML extracts matching candidates
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_extract_post_links_from_live_like_html -q 2>&1 | Tee-Object -FilePath evidence/task-4-list-parser.txt
    Expected: pytest reports 1 passed; candidates have normalized architect.drimage.com detail URLs and non-empty matched keyword lists.
    Evidence: evidence/task-4-list-parser.txt

  Scenario: unmatched and malformed list items are ignored
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_extract_post_links_returns_only_keyword_matches tests/test_crawler.py::test_extract_post_links_skips_items_without_href_or_title -q 2>&1 | Tee-Object -FilePath evidence/task-4-list-parser-error.txt
    Expected: pytest reports both tests passed; unmatched titles and malformed items produce no candidate and no exception.
    Evidence: evidence/task-4-list-parser-error.txt
  ```

  Commit: NO | Message: `feat(crawler): parse free board list pages` | Files: [`crawler.py`, `tests/test_crawler.py`]

- [ ] 5. Implement detail-page parsing and body normalization

  What to do: Implement `extract_post_detail(html: str, candidate: PostCandidate, crawled_at: str) -> dict[str, str]`. Extract `제목` from `.detail_title`, `작성자` from `.user_info_text`, `작성일` from `.user_info_time`, and `본문` from `.detail_editor`. Fall back to candidate title/author/list date when optional detail fields are missing, but treat missing `.detail_editor` as a parse failure that orchestration will log/count. Normalize body text by collecting stripped strings or paragraphs, joining meaningful blocks with `\n`, converting `&nbsp;` to spaces, and removing empty lines. Fill `게시글 URL`, `매칭된 키워드` joined with `|`, and `크롤링 시각`.
  Must NOT do: Do not return HTML tags in `본문`. Do not change the field order defined in Task 1.

  Parallelization: Can parallel: YES | Wave 2 | Blocks: [7] | Blocked by: [1, 2]

  References (executor has NO interview context - be exhaustive):
  - Pattern:  `.omo/ulw-loop/evidence/live-detail-11290.html:363-369` - detail category and `.detail_title` selector.
  - Pattern:  `.omo/ulw-loop/evidence/live-detail-11290.html:371-400` - `.user_info_text` author and `.user_info_time` absolute timestamp.
  - Pattern:  `.omo/ulw-loop/evidence/live-detail-11290.html:417-424` - `.detail_editor` body content as paragraphs with HTML entities.
  - Pattern:  `.omo/ulw-loop/notepad.md:11-15` - required fields and detail success/failure behavior.
  - API/Type: `crawler.py:FIELDNAMES` - output dictionary must match exact Korean columns.
  - External: `https://www.crummy.com/software/BeautifulSoup/bs4/doc/index.html?highlight=select` - BeautifulSoup text extraction and selector support.

  Acceptance criteria (agent-executable only):
  - [ ] `python -m pytest tests/test_crawler.py::test_extract_post_detail_from_live_like_html -q` exits 0.
  - [ ] `python -m pytest tests/test_crawler.py::test_extract_post_detail_requires_body_and_falls_back_optional_fields -q` exits 0.

  QA scenarios (MANDATORY - task incomplete without these):
  ```
  Scenario: live-like detail HTML creates output row
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_extract_post_detail_from_live_like_html -q 2>&1 | Tee-Object -FilePath evidence/task-5-detail-parser.txt
    Expected: pytest reports 1 passed; row has all seven fields, plain-text body, absolute 작성일, normalized URL, and joined matched keywords.
    Evidence: evidence/task-5-detail-parser.txt

  Scenario: missing body is a parse failure
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_extract_post_detail_requires_body_and_falls_back_optional_fields -q 2>&1 | Tee-Object -FilePath evidence/task-5-detail-parser-error.txt
    Expected: pytest reports 1 passed; missing .detail_editor raises the crawler parse exception while missing optional author/date uses candidate fallback.
    Evidence: evidence/task-5-detail-parser-error.txt
  ```

  Commit: NO | Message: `feat(crawler): parse post detail pages` | Files: [`crawler.py`, `tests/test_crawler.py`]

- [ ] 6. Implement CSV and XLSX persistence

  What to do: Implement `save_outputs(records: list[dict[str, str]], output_dir: Path) -> tuple[Path, Path]`. Ensure `output/` exists. Overwrite `architect_free_bug_posts.csv` and `architect_free_bug_posts.xlsx` every run. CSV must use `encoding="utf-8-sig"` and `newline=""`, write headers even for empty records, and preserve exact `FIELDNAMES`. XLSX must use `pandas.DataFrame(records, columns=FIELDNAMES).to_excel(path, index=False, engine="openpyxl")`, preserving headers for empty records.
  Must NOT do: Do not append to existing files. Do not reorder fields. Do not skip XLSX when there are zero records.

  Parallelization: Can parallel: YES | Wave 2 | Blocks: [7] | Blocked by: [1]

  References (executor has NO interview context - be exhaustive):
  - Pattern:  `.omo/ulw-loop/notepad.md:8-14` - expected output directory/files and empty/edge output behavior.
  - API/Type: `crawler.py:FIELDNAMES` - exact column ordering contract.
  - External: `https://docs.python.org/3/library/csv.html` - CSV module writer docs, `newline=""`, and explicit encoding guidance.
  - External: `https://docs.python.org/3/library/codecs.html#encodings.utf_8_sig` - Python `utf-8-sig` BOM behavior.
  - External: `https://pandas.pydata.org/pandas-docs/dev/reference/api/pandas.DataFrame.to_excel.html` - pandas `DataFrame.to_excel` API and engine parameter.

  Acceptance criteria (agent-executable only):
  - [ ] `python -m pytest tests/test_crawler.py::test_save_outputs_writes_utf8_sig_csv_and_xlsx -q` exits 0.
  - [ ] `python -m pytest tests/test_crawler.py::test_save_outputs_writes_empty_files_with_headers -q` exits 0.

  QA scenarios (MANDATORY - task incomplete without these):
  ```
  Scenario: non-empty records are saved in both formats
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_save_outputs_writes_utf8_sig_csv_and_xlsx -q 2>&1 | Tee-Object -FilePath evidence/task-6-persistence.txt
    Expected: pytest reports 1 passed; CSV starts with UTF-8 BOM bytes, pandas can read XLSX, and both files contain the exact Korean headers and sample record.
    Evidence: evidence/task-6-persistence.txt

  Scenario: empty result still writes headers
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_save_outputs_writes_empty_files_with_headers -q 2>&1 | Tee-Object -FilePath evidence/task-6-persistence-error.txt
    Expected: pytest reports 1 passed; CSV/XLSX exist with headers and zero data rows.
    Evidence: evidence/task-6-persistence-error.txt
  ```

  Commit: NO | Message: `feat(crawler): write CSV and Excel outputs` | Files: [`crawler.py`, `tests/test_crawler.py`]

- [ ] 7. Implement crawl orchestration and integration behavior

  What to do: Implement `crawl(session=None, pages=range(1, 11), output_dir=Path("output"), log_path=Path("logs/errors.log"), now_fn=None, sleeper=time.sleep, random_between=random.uniform) -> CrawlResult`. The orchestration must fetch list pages in order, parse matching candidates, skip detail fetches when no title matches, fetch details only for candidates not already seen by normalized URL, parse details, log/count list fetch failures, detail fetch failures, parse failures, and save failures, continue after recoverable failures, save outputs at the end, and return collected count, failure count, and save paths. Add integration tests with fake session responses covering happy path, empty/no-match path, failed detail continuation, dedupe, and list-page failure continuation.
  Must NOT do: Do not make tests hit the live site. Do not call real `sleep` in tests. Do not fetch details for unmatched titles.

  Parallelization: Can parallel: NO | Wave 3 | Blocks: [8] | Blocked by: [2, 3, 4, 5, 6]

  References (executor has NO interview context - be exhaustive):
  - Pattern:  `.omo/ulw-loop/notepad.md:11-15` - names required integration behaviors: happy path, empty path, failed detail continuation, live selector validation.
  - Pattern:  `.omo/ulw-loop/evidence/live-free.html:493-548` - list fixture structure to reuse in fake responses.
  - Pattern:  `.omo/ulw-loop/evidence/live-detail-11290.html:363-424` - detail fixture structure to reuse in fake responses.
  - API/Type: `crawler.py:fetch_html` - HTTP and rate-limit behavior from Task 3.
  - API/Type: `crawler.py:extract_post_links` - matched candidate extraction from Task 4.
  - API/Type: `crawler.py:extract_post_detail` - row extraction from Task 5.
  - API/Type: `crawler.py:save_outputs` - output writing from Task 6.
  - External: `https://docs.pytest.org/en/stable/reference/fixtures.html` - pytest `tmp_path`, `monkeypatch`, and output capture fixtures.

  Acceptance criteria (agent-executable only):
  - [ ] `python -m pytest tests/test_crawler.py::test_main_collects_matching_posts_and_saves_outputs -q` exits 0.
  - [ ] `python -m pytest tests/test_crawler.py::test_main_skips_detail_fetch_when_no_titles_match -q` exits 0.
  - [ ] `python -m pytest tests/test_crawler.py::test_main_logs_failed_detail_and_continues -q` exits 0.
  - [ ] `python -m pytest tests/test_crawler.py::test_crawl_dedupes_by_url_and_continues_after_list_failure -q` exits 0.

  QA scenarios (MANDATORY - task incomplete without these):
  ```
  Scenario: mocked happy path writes outputs and counts records
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_main_collects_matching_posts_and_saves_outputs -q 2>&1 | Tee-Object -FilePath evidence/task-7-orchestration.txt
    Expected: pytest reports 1 passed; fake session receives list page requests, detail requests only for matched titles, output files exist, and collected count equals expected unique records.
    Evidence: evidence/task-7-orchestration.txt

  Scenario: no matches and failed detail are handled without stopping
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_main_skips_detail_fetch_when_no_titles_match tests/test_crawler.py::test_main_logs_failed_detail_and_continues tests/test_crawler.py::test_crawl_dedupes_by_url_and_continues_after_list_failure -q 2>&1 | Tee-Object -FilePath evidence/task-7-orchestration-error.txt
    Expected: pytest reports all selected tests passed; no-match run makes zero detail calls, failed detail URL appears in errors.log, list failure increments failure count, and duplicate URL is saved once.
    Evidence: evidence/task-7-orchestration-error.txt
  ```

  Commit: NO | Message: `feat(crawler): orchestrate resilient crawl flow` | Files: [`crawler.py`, `tests/test_crawler.py`]

- [ ] 8. Implement CLI output contract and README documentation

  What to do: Implement `main()` and `if __name__ == "__main__": raise SystemExit(main())`. CLI completion must print these exact labels, one per line: `Collected posts: <N>`, `Failures: <M>`, `CSV saved: <path>`, `XLSX saved: <path>`. Use default live settings when invoked as `python crawler.py`. Add tests with mocked crawl dependencies and `capsys` to verify stdout and exit code. Create `README.md` documenting setup, run command, output schema, keyword list, page range, rate limit, logs, test command, and known limitation that live selectors may change.
  Must NOT do: Do not add command-line options unless needed for tests. Do not print stack traces for recoverable crawl failures.

  Parallelization: Can parallel: NO | Wave 3 | Blocks: [final verification] | Blocked by: [7]

  References (executor has NO interview context - be exhaustive):
  - Pattern:  `.omo/ulw-loop/notepad.md:11-15` - CLI transcript must contain collected/failed/save paths.
  - Pattern:  `.omo/ulw-loop/notepad.md:8-9` - README must describe expected files and directories.
  - API/Type: `crawler.py:CrawlResult` - result object from Task 7 must supply counts and paths for CLI printing.
  - Test:     `tests/test_crawler.py` - use pytest `capsys` and fake crawl result for stdout assertions.
  - External: `https://docs.pytest.org/en/stable/reference/fixtures.html` - pytest `capsys` fixture reference.

  Acceptance criteria (agent-executable only):
  - [ ] `python -m pytest tests/test_crawler.py::test_cli_prints_summary_and_save_paths -q` exits 0.
  - [ ] `python -m pytest -q` exits 0.
  - [ ] `python -m py_compile crawler.py` exits 0.
  - [ ] `Get-Content README.md` includes `python crawler.py`, `output/architect_free_bug_posts.csv`, `output/architect_free_bug_posts.xlsx`, `logs/errors.log`, and all eight keywords.

  QA scenarios (MANDATORY - task incomplete without these):
  ```
  Scenario: CLI summary is stable under mocked crawl
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest tests/test_crawler.py::test_cli_prints_summary_and_save_paths -q 2>&1 | Tee-Object -FilePath evidence/task-8-cli-readme.txt
    Expected: pytest reports 1 passed; captured stdout contains the four exact labels and paths.
    Evidence: evidence/task-8-cli-readme.txt

  Scenario: documentation and full suite catch missing final pieces
    Tool:     powershell
    Steps:    New-Item -Force -ItemType Directory evidence | Out-Null; python -m pytest -q 2>&1 | Tee-Object -FilePath evidence/task-8-cli-readme-error.txt; Select-String -Path README.md -Pattern 'python crawler.py|architect_free_bug_posts.csv|architect_free_bug_posts.xlsx|logs/errors.log|버그|안 됨|안됨|문제|안 되|안되|안돼|잘못' | Out-File -Encoding utf8 evidence/task-8-readme-grep.txt
    Expected: pytest exits 0; README grep evidence contains every required command/path/keyword pattern.
    Evidence: evidence/task-8-cli-readme-error.txt and evidence/task-8-readme-grep.txt
  ```

  Commit: NO | Message: `docs(crawler): document CLI crawler usage` | Files: [`crawler.py`, `tests/test_crawler.py`, `README.md`]

## Final verification wave (MANDATORY - after all implementation tasks)
> Runs in PARALLEL. ALL must APPROVE. Surface results to the caller and wait for an explicit "okay" before declaring complete.
- [ ] F1. Plan compliance audit - every task done, every acceptance criterion met
- [ ] F2. Code quality review - diagnostics clean, idioms match, no dead code
- [ ] F3. Real manual QA - every QA scenario executed with evidence captured
- [ ] F4. Scope fidelity - nothing extra shipped beyond Must-Have, nothing Must-NOT-Have introduced

## Commit strategy
- Current exploration found this workspace is not a Git repository (`git rev-parse --show-toplevel` fails), so task-level `Commit` is set to `NO` for this workspace.
- If the executor runs inside a Git repo later, use the task messages listed above and keep one logical change per commit. Conventional Commits (`<type>(<scope>): <subject>` body + footer).
- Atomic: every commit builds and passes tests on its own.
- No "WIP" / "fix typo squash later" commits on the final branch - clean up before merge.
- Reference the plan file path in the final commit footer: `Plan: plans/crawler_mvp.md`.

## Success criteria
- All Must-Have shipped; all QA scenarios pass with captured evidence; F1-F4 approved; commit history clean where Git is available.
