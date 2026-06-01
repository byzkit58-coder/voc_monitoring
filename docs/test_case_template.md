# 테스트 케이스 초안 템플릿

이 문서는 업데이트 공지 항목을 기반으로 생성하는 QA 테스트 케이스 초안의 필드 정의입니다. 생성된 테스트 케이스는 실제 테스트 실행 결과가 아니라 리뷰와 보완이 필요한 설계 초안입니다.

## 출력 컬럼

| 컬럼 | 설명 |
|---|---|
| test_case_id | 업데이트 항목 기반 테스트 케이스 식별자 |
| update_id | 원본 업데이트 항목 식별자 |
| update_section | 업데이트 공지 내 섹션 |
| test_target | 검증 대상 기능 또는 영역 |
| test_objective | 테스트 목적 |
| precondition | 테스트 전제 조건 |
| test_steps | 번호형 테스트 절차 |
| expected_result | 검증 가능한 기대 결과 |
| priority | High, Medium, Low |
| test_type | Functional, Regression 등 테스트 유형 |
| source_update | 테스트 케이스 생성에 사용한 원문 업데이트 내용 |
| source_url | 업데이트 공지 URL |

## 생성 기준

- 업데이트 항목 1개당 최소 1개의 테스트 케이스를 생성한다.
- 신규 콘텐츠 또는 기능 추가는 High 또는 Medium 우선순위를 부여한다.
- UI, 문구, 이벤트성 항목은 Medium 또는 Low 우선순위를 부여한다.
- 버그 수정 또는 오류 개선 항목은 회귀 테스트 관점으로 작성한다.
- 테스트 절차는 `1.`, `2.`, `3.` 형식의 번호형 단계로 작성한다.
- 기대 결과는 관찰 가능한 동작, 화면, 파일, 메시지, 데이터 상태로 검증 가능한 문장이어야 한다.

## 템플릿 매핑

첨부된 `TestCase_Template.xlsx`는 단계 상세형 테스트 케이스 템플릿입니다. 본 프로젝트의 12개 컬럼은 다음과 같이 대응합니다.

| 프로젝트 컬럼 | 템플릿 유사 컬럼 |
|---|---|
| test_case_id | Test_Key_Local |
| update_section | Folder_L1 또는 Folder_L2 |
| test_target | Component |
| test_objective | Objective |
| precondition | Precondition |
| priority | Priority |
| test_type | Labels_Tags |
| test_steps | Test_Step |
| expected_result | Expected_Result |
| source_update | Requirement_Link 또는 Comment |
| source_url | Requirement_Link |

## 주의

이 산출물은 업데이트 공지 텍스트를 기반으로 한 테스트 설계 초안입니다. 실제 QA 수행 전에는 담당자가 요구사항, 화면, 정책, 테스트 데이터, 영향 범위를 확인하고 보완해야 합니다.
