# 시스템 아키텍처

이 프로젝트는 업데이트 공지 분석과 커뮤니티 버그 모니터링을 하나의 QA 포트폴리오 파이프라인으로 연결한다.

## 구성 요소

```text
main.py
  -> 실행 모드 분기

config.py
  -> CLI 옵션, .env, 기본 경로 관리

crawlers/
  -> 외부 HTML 수집 및 텍스트 구조화

generators/
  -> 업데이트 항목과 게시글을 QA 문서 초안으로 변환

analyzers/
  -> 자동화 가능성, 버그 신호, 증상/심각도 분류

storage/
  -> SQLite 저장, 중복 제거, 알림 이력 관리

reporters/
  -> CSV/XLSX 리포트와 Streamlit 대시보드

notifiers/
  -> Slack/Discord Webhook 전송
```

## 데이터 흐름

```mermaid
flowchart TD
    A["Update notice URL"] --> B["update_crawler"]
    B --> C["update_items table / output/update_items"]
    C --> D["test_case_generator"]
    D --> E["update_test_cases.csv/xlsx"]
    E --> F["automation_classifier"]
    F --> G["update_test_cases_with_automation.csv/xlsx"]

    H["Forum pages"] --> I["forum_crawler"]
    I --> J["posts table"]
    J --> K["bug signal / analysis"]
    K --> L["analysis table"]
    J --> M["messenger webhook"]
    J --> N["bug_report_generator"]
    N --> O["bug_report_candidates.csv/xlsx"]

    E --> P["dashboard"]
    G --> P
    J --> P
    L --> P
    O --> P
```

## 저장 전략

- `posts.post_url`을 고유 키로 사용한다.
- `title + body`로 `content_hash`를 만들고 수정 여부를 판단한다.
- 기존 글의 hash가 같으면 분석을 건너뛴다.
- 기존 글의 hash가 바뀌면 게시글을 업데이트하고 다시 분석한다.
- `notification_logs.post_url`로 Webhook 중복 발송을 방지한다.

## 실패 대응

- 네트워크 요청은 최대 3회 재시도한다.
- 요청 간 1-2초 랜덤 sleep을 둔다.
- 사이트 접속 또는 파싱 실패 시 샘플 데이터 fallback 경로를 둔다.
- 분석 또는 알림 실패는 `logs/errors.log`에 기록하고 전체 실행은 계속한다.

## AI와 fallback

- `OPENAI_API_KEY`가 있으면 OpenAI API 기반 생성을 우선 시도한다.
- API 키가 없거나 응답이 불완전하면 rule-based fallback으로 전환한다.
- 테스트와 대시보드는 외부 API 없이 동작하도록 설계했다.

## 주요 산출물

- SQLite DB: `data/architect_bug_monitor.db`
- 업데이트 항목: `output/update_items.csv/xlsx`
- 테스트 케이스: `output/test_cases/update_test_cases.csv/xlsx`
- 자동화 후보 분류: `output/test_cases/update_test_cases_with_automation.csv/xlsx`
- 버그 리포트 후보: `output/bug_reports/bug_report_candidates.csv/xlsx`
- 샘플 리포트: `output/sample_reports/`
- 대시보드: `streamlit run reporters/dashboard.py`
