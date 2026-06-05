# 테스트 케이스 초안 템플릿

업데이트 공지 기반 테스트 케이스는 실제 실행 결과가 아니라 QA 리뷰와 보완이 필요한 설계 초안입니다. 생성기는 패치노트를 그대로 확인하는 문장을 만들지 않고, 테스트 가능한 변경 사항만 사용자 행동 기반 시나리오로 변환합니다.

## 출력 컬럼

| 컬럼 | 설명 |
|---|---|
| test_case_id | 테스트 케이스 식별자 |
| source_update_id | 원본 업데이트 항목 ID |
| source_text | 테스트 케이스 생성에 사용한 원문 |
| test_target | 검증 대상 기능/로직 |
| scenario_type | Feature, Regression, UI, Reward/Event, Balance, Item/Shop, Login/Access |
| test_objective | 사용자 행동 기준 테스트 목적 |
| precondition | 테스트 전 준비 조건 |
| test_steps | 번호형 테스트 절차 |
| expected_result | 관찰 가능한 기대 결과 |
| priority | High, Medium, Low |
| test_type | Functional 또는 Regression |
| automation_candidate | 자동화 적합, 부분 자동화 가능, 수동 테스트 권장 |
| quality_score | 0-100 품질 점수 |
| needs_review | 70점 미만이면 true |
| excluded_reason | 제외/검토 사유 |

## 테스트 불가능 항목

- 인사말
- 점검 안내
- 단순 공지 문구
- 날짜 안내
- 버전 안내
- 이벤트 소개만 있고 검증 대상이 없는 문장
- “확인해주세요”, “안내드립니다” 같은 안내 문장

## 금지 표현

- 패치노트 내용이 반영되었는지 확인
- 업데이트 내용 확인
- 정상적으로 반영되었는지 확인
- 공지 내용 확인
- 안내 문구 확인

## 품질 점수

- 테스트 대상 명확성: 20점
- 사용자 행동 기반 절차: 25점
- 기대결과 구체성: 25점
- 사전조건 명확성: 15점
- 예외/회귀 관점 포함: 15점

70점 미만은 `needs_review=true`로 표시하고, 50점 미만은 기본 리포트에서 제외합니다.
