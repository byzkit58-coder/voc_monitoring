# QA 업데이트 기반 테스트 설계 및 커뮤니티 버그 모니터링 시스템

업데이트 공지를 구조화해 QA 테스트 케이스 초안을 만들고, 커뮤니티 게시판의 버그 의심 신호를 수집해 분석/알림/리포트/대시보드까지 연결하는 포트폴리오 프로젝트입니다.

이 프로젝트는 실제 버그를 자동 확정하지 않습니다. 커뮤니티 게시글은 “버그 의심 후보”, 생성 문서는 “QA 초안”으로 다루며 QA 담당자의 재현 검증을 전제로 합니다.

## 프로젝트 개요

- 업데이트 공지 URL: `https://architect.drimage.com/news/update/11195`
- 커뮤니티 게시판 URL: `https://architect.drimage.com/forum`
- 저장소: SQLite, CSV, XLSX
- 대시보드: Streamlit
- AI 사용: `OPENAI_API_KEY`가 있으면 OpenAI API 사용, 없으면 rule-based fallback
- 자동 실행: Windows Task Scheduler, cron, GitHub Actions 대응

## 문제 정의

QA 실무에서는 업데이트 공지, 커뮤니티 VOC, 버그 리포트, 자동화 후보 분류가 서로 분리되어 관리되는 경우가 많습니다.

- 업데이트 항목을 테스트 케이스로 빠르게 변환해야 한다.
- 커뮤니티 게시글 중 버그 의심 글을 놓치지 않아야 한다.
- 게시글을 바로 확정 버그로 보지 않고 리포트 초안으로 정리해야 한다.
- 자동화 가능한 테스트와 수동 검증이 필요한 테스트를 구분해야 한다.
- 포트폴리오 제출 시 결과물이 CSV/XLSX/DB/대시보드/문서로 확인되어야 한다.

## 해결 접근

1. 업데이트 공지를 파싱해 구조화된 업데이트 항목으로 저장
2. 업데이트 항목을 QA 테스트 케이스 초안으로 변환
3. 테스트 케이스별 자동화 가능성 및 구축 아이디어 분류
4. 게시판에서 버그 키워드 기반 후보 글 수집
5. 새 글만 분석하고 Webhook 알림
6. 버그 의심 글을 QA 버그 리포트 후보로 변환
7. 결과를 SQLite, CSV, XLSX, Streamlit 대시보드로 제공

## 주요 기능

- 게시판 1-10페이지 크롤링, 제목 기준 키워드 필터링
- `--include-body-keywords` 옵션으로 본문 키워드 필터링 확장
- `post_url` 기준 중복 제거
- `title + body` 기반 `content_hash`로 수정 감지
- SQLite 누적 저장
- 신규/수정 글만 분석
- Slack/Discord Webhook 선택 알림
- 업데이트 공지 기반 테스트 케이스 생성
- 자동화 적합/부분 자동화/수동 권장 분류
- QA 버그 리포트 후보 생성
- Streamlit 대시보드 제공

## 시스템 구조

```text
main.py
config.py
crawlers/
  forum_crawler.py
  update_crawler.py
generators/
  test_case_generator.py
  bug_report_generator.py
analyzers/
  automation_classifier.py
  bug_signal_analyzer.py
notifiers/
  messenger.py
storage/
  db.py
  notification_logs.py
reporters/
  report_writer.py
  dashboard.py
docs/
tests/
output/sample_reports/
```

자세한 설계는 [docs/system_architecture.md](docs/system_architecture.md)를 참고하세요.

## 전체 파이프라인

```text
업데이트 공지
  -> 업데이트 항목 파싱
  -> 테스트 케이스 초안 생성
  -> 자동화 가능성 분류
  -> CSV/XLSX 저장

커뮤니티 게시판
  -> 키워드 필터링
  -> SQLite 누적 저장
  -> 신규/수정 감지
  -> 분석 및 알림
  -> 버그 리포트 후보 생성
  -> CSV/XLSX/대시보드 확인
```

## 업데이트 공지 기반 테스트 케이스 생성 예시

개선 전 나쁜 TC:

```text
패치노트: 특정 아이템의 구매 제한 수량이 변경됨
test_objective: 업데이트 내용이 정상적으로 반영되었는지 확인
test_steps:
1. 패치노트를 확인한다.
expected_result: 정상적으로 반영된다.
```

개선 후 좋은 TC:

```text
source_text: 특정 아이템의 구매 제한 수량이 변경됨
test_target: 상점 구매 제한 로직
scenario_type: Item/Shop
test_objective: 상점 구매 제한 로직의 정상 흐름과 예외/회귀 조건을 사용자 행동 기준으로 검증한다.
precondition: 테스트 계정이 상점 진입 가능 상태이며 충분한 재화를 보유한다.
test_steps:
1. 상점에 진입한다.
2. 대상 아이템을 변경된 제한 수량까지 구매한다.
3. 제한 수량을 초과하여 추가 구매를 시도한다.
4. 재접속 후 구매 가능 수량과 보유 수량을 확인한다.
expected_result:
- 변경된 제한 수량까지 구매 가능하다.
- 제한 초과 구매는 차단된다.
- 재화 차감과 보유 수량이 일치한다.
- 재접속 후에도 구매 제한 상태가 유지된다.
quality_score: 100
needs_review: false
```

생성기는 인사말, 점검 안내, 날짜/버전 안내, 단순 공지 문구, 검증 대상 없는 이벤트 소개를 테스트 불가능 항목으로 분류하고 TC를 생성하지 않습니다.

## 자동화 후보 분류 예시

```text
automation_feasibility: 자동화 적합
automation_reason: PDF 출력 결과 존재와 텍스트 포함 여부를 자동 확인할 수 있다.
suggested_automation_method: Playwright + OCR
automation_scope: 출력 버튼 클릭, 파일 생성 확인, 핵심 텍스트 OCR 확인
```

## 버그 모니터링 알림 예시

```text
Architect 신규 버그 의심 글 1건
- 제목: 최근 프로젝트가 안 열림
  작성자: sample_user_02
  매칭 키워드: 안 열림, 불가
  심각도 후보: 높음
  게시글 URL: https://example.test/forum/1002
  수집 시각: 2026-06-01T11:30:00+09:00
```

## 버그 리포트 생성 예시

```text
bug_report_id: BR-SAMPLE-002
summary: 최근 프로젝트가 안 열림
report_status: 버그 의심 후보
environment: 정보 없음
steps_to_reproduce: 본문에 재현 절차 없음
severity: High
priority: High
missing_info: 버전; OS/기기; 서버; 캐릭터/계정 상태; 스크린샷; 에러 메시지; 재현 절차
```

## 대시보드 실행 방법

```powershell
streamlit run reporters/dashboard.py
```

대시보드는 실제 DB/출력 파일이 없어도 `output/sample_reports/` 샘플 데이터로 실행할 수 있습니다.

표시 항목:

- 생성된 테스트 케이스 수
- 자동화 적합/부분 자동화/수동 권장 TC 수
- 버그 의심 게시글 수
- 버그 리포트 후보 수
- 심각도별 분포
- 기능/증상 분포
- 최근 신규 버그 의심 글
- 최근 생성 버그 리포트 후보

## 설치 방법

```powershell
python -m pip install -r requirements.txt
```

`.env.example`을 복사해 `.env`를 만들고 필요한 값을 입력합니다.

```powershell
copy .env.example .env
```

## 실행 방법

업데이트 항목 파싱:

```powershell
python main.py --mode update --url https://architect.drimage.com/news/update/11195
```

테스트 케이스 생성:

```powershell
python main.py --mode testcases --url https://architect.drimage.com/news/update/11195
```

자동화 후보 분류:

```powershell
python main.py --mode automation
```

게시판 버그 의심 글 모니터링:

```powershell
python main.py --mode forum --pages 10
```

신규 글 알림 포함:

```powershell
python main.py --mode forum --pages 10 --notify
```

버그 리포트 후보 생성:

```powershell
python main.py --mode bugreports
```

OpenAI 없이 rule-based로 실행:

```powershell
python main.py --mode forum --pages 10 --no-ai
```

전체 파이프라인 실행:

```powershell
python main.py --mode all --url https://architect.drimage.com/news/update/11195 --pages 10
```

## 테스트 방법

```powershell
pytest
python -m basedpyright
python -m ruff check .
```

테스트는 실제 사이트 접속 없이 샘플 HTML/샘플 데이터로 동작합니다.

## 자동 실행 방법

Windows 작업 스케줄러:

```powershell
run_windows_task.bat
```

cron 예시:

```cron
0 */3 * * * cd /path/to/qa-update-bug-monitor && python main.py --mode forum --pages 10
```

GitHub Actions:

- `.github/workflows/qa-monitor.yml`
- `workflow_dispatch` 수동 실행 지원
- 3시간마다 실행하는 schedule 예시 포함
- `pytest` 후 `python main.py --mode forum --pages 10` 실행

## 주요 출력 파일

```text
data/architect_bug_monitor.db
output/update_items.csv
output/update_items.xlsx
output/test_cases/update_test_cases.csv
output/test_cases/update_test_cases.xlsx
output/test_cases/update_test_cases_with_automation.csv
output/test_cases/update_test_cases_with_automation.xlsx
output/bug_reports/bug_report_candidates.csv
output/bug_reports/bug_report_candidates.xlsx
output/sample_reports/
logs/run.log
logs/errors.log
```

## 한계점

- 게시글만으로 실제 버그를 확정하지 않는다.
- 이미지/첨부 파일 기반 정보 추출은 1차 범위에서 제외한다.
- 사이트 HTML 구조가 크게 바뀌면 선택자 보완이 필요하다.
- OpenAI API가 없거나 응답이 불완전하면 rule-based fallback을 사용한다.
- 자동화 분류는 구축 방안 아이디어이며 실제 자동화 코드는 생성하지 않는다.

자세한 한계는 [docs/limitations.md](docs/limitations.md)를 참고하세요.

## 개선 방향

- 이미지 OCR 기반 공지/게시글 분석
- 실제 Playwright 자동화 코드 생성
- Slack/Discord 알림 템플릿 고도화
- Streamlit 필터/다운로드 UI 개선
- DB migration 관리 도입
- CI에서 샘플 리포트 artifact 업로드

## 포트폴리오 어필 포인트

- QA 업무 흐름을 업데이트 분석, 테스트 설계, 자동화 후보 분류, VOC 모니터링, 버그 리포트 후보화까지 end-to-end로 연결
- 실제 사이트 실패에도 샘플 데이터로 테스트/대시보드가 동작하는 안정성 설계
- OpenAI API와 rule-based fallback을 함께 둔 현실적인 운영 구조
- SQLite, CSV, XLSX, Streamlit, GitHub Actions까지 제출자가 직접 확인 가능한 산출물 제공
- 중복 수집, 수정 감지, 알림 중복 방지 등 운영성 요구사항 반영

## 크롤링 윤리

대상 사이트의 `robots.txt`, 이용 약관, 게시판 정책을 존중해야 합니다. 기본 요청 간격은 1-2초 랜덤 sleep이며, 사이트 응답 실패 시 최대 3회 재시도합니다. 과도한 요청이나 개인정보 수집 목적의 사용을 금지합니다.
