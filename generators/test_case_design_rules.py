from __future__ import annotations

import re
from typing import Final

CASE_FIELDS: Final[list[str]] = [
    "test_case_id",
    "source_update_id",
    "source_text",
    "test_target",
    "scenario_type",
    "test_objective",
    "precondition",
    "test_steps",
    "expected_result",
    "priority",
    "test_type",
    "automation_candidate",
    "quality_score",
    "needs_review",
    "excluded_reason",
]


def classify_testability(item: dict[str, str]) -> tuple[bool, str]:
    text = source_text(item)
    compact = text.replace("\n", " ").strip()
    if compact in {"신규 콘텐츠", "콘텐츠", "개선 사항", "수정 사항", "안내 사항"}:
        return False, "섹션 헤더"
    if contains(text, ["안녕하세요", "감사합니다", "확인해주세요", "안내드립니다"]):
        return False, "인사말 또는 안내 문장"
    if contains(text, ["새로운 기회의 땅", "즐거운 경험", "자세한 사항", "아래의 내용"]):
        return False, "인사말 또는 안내 문장"
    if contains(text, ["점검 안내", "정기 점검", "점검 시간", "점검 일정"]):
        return False, "점검 안내"
    if contains(text, ["업데이트 일시", "날짜 안내", "버전 안내", "버전 정보"]):
        return False, "날짜 또는 버전 안내"
    if contains(text, ["공지사항", "참고 부탁", "많은 관심", "이용에 참고"]):
        return False, "단순 공지 문구"
    if "이벤트" in text and not contains(text, ["보상", "지급", "수령", "조건", "참여", "교환", "만료"]):
        return False, "검증 대상 없는 이벤트 소개"
    if not contains(text, signal_terms()):
        return False, "검증 가능한 변경 신호 없음"
    return True, ""


def build_case(item: dict[str, str], index: int) -> dict[str, str]:
    text = source_text(item)
    scenario = scenario_type(text)
    target = target_for(scenario, text)
    case = {
        "test_case_id": f"TC-{item['update_id']}-{index:03d}",
        "source_update_id": item["update_id"],
        "source_text": text,
        "test_target": target,
        "scenario_type": scenario,
        "test_objective": f"{target}의 정상 흐름과 예외/회귀 조건을 사용자 행동 기준으로 검증한다.",
        "precondition": precondition_for(scenario, target),
        "test_steps": steps_for(scenario, target),
        "expected_result": expected_for(scenario, target),
        "priority": priority_for(scenario, text),
        "test_type": "Regression" if scenario == "Regression" else "Functional",
        "automation_candidate": "부분 자동화 가능" if scenario in {"Reward/Event", "Balance"} else "자동화 적합",
        "quality_score": "0",
        "needs_review": "false",
        "excluded_reason": "",
    }
    score = quality_score(case)
    return {**case, "quality_score": str(score), "needs_review": str(score < 70).lower()}


def filter_cases_by_quality(cases: list[dict[str, str]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for case in cases:
        normalized = normalize_case(case)
        score = quality_score(normalized)
        if score < 50:
            continue
        rows.append({**normalized, "quality_score": str(score), "needs_review": str(score < 70).lower()})
    return rows


def normalize_case(value: dict[str, str]) -> dict[str, str]:
    row = {field: str(value.get(field, "")) for field in CASE_FIELDS}
    row["needs_review"] = row["needs_review"] or "false"
    return row


def quality_score(test_case: dict[str, str]) -> int:
    score = 0
    if test_case["test_target"] not in {"업데이트 기능", "기타"} and len(test_case["test_target"]) >= 4:
        score += 20
    if step_count(test_case["test_steps"]) >= 3 and contains(test_case["test_steps"], ["진입", "클릭", "구매", "시도", "확인", "실행", "수령"]):
        score += 25
    if not contains(test_case["expected_result"], forbidden_phrases()) and contains(test_case["expected_result"], ["차단", "지급", "유지", "생성", "표시", "적용", "차감", "열린다"]):
        score += 25
    if len(test_case["precondition"]) >= 12 and test_case["precondition"] != "정보 없음":
        score += 15
    if contains(f"{test_case['test_steps']}\n{test_case['expected_result']}", ["초과", "실패", "재접속", "회귀", "중복", "만료", "예외"]):
        score += 15
    return score


def scenario_type(text: str) -> str:
    if contains(text, ["보상", "이벤트", "지급", "수령"]):
        return "Reward/Event"
    if contains(text, ["상점", "아이템", "구매", "재화", "차감", "제한 수량"]):
        return "Item/Shop"
    if contains(text, ["로그인", "접속", "세션", "재시도"]):
        return "Login/Access"
    if contains(text, ["수정", "오류", "버그", "문제", "개선"]):
        return "Regression"
    if contains(text, ["UI", "화면", "표시", "버튼", "문구"]):
        return "UI"
    if contains(text, ["밸런스", "수치", "효과", "적용 범위"]):
        return "Balance"
    return "Feature"


def target_for(scenario: str, text: str) -> str:
    targets = {
        "Item/Shop": "상점 구매 제한 로직",
        "Reward/Event": "이벤트 보상 지급 로직",
        "Login/Access": "로그인/접속 세션 처리",
        "UI": "화면 진입 및 UI 표시",
        "Balance": "밸런스 수치 적용 범위",
    }
    if scenario in targets:
        return targets[scenario]
    if "PDF" in text or "출력" in text:
        return "출력/PDF 회귀 동작"
    if "파일" in text or "열기" in text:
        return "파일 열기 회귀 동작"
    if contains(text, ["콘텐츠", "지역", "퀘스트", "던전", "미션"]):
        return "콘텐츠 진입 및 진행 시나리오"
    return "기능 변경 사용자 시나리오"


def steps_for(scenario: str, target: str) -> str:
    scenario_steps = {
        "Item/Shop": ["상점에 진입한다.", "대상 아이템을 변경된 제한 수량까지 구매한다.", "제한 수량을 초과하여 추가 구매를 시도한다.", "재접속 후 구매 가능 수량과 보유 수량을 확인한다."],
        "Reward/Event": ["이벤트 참여 조건을 충족한 계정으로 접속한다.", "보상 수령 동선을 진행한다.", "동일 보상을 다시 수령 시도한다.", "이벤트 만료 또는 조건 미충족 계정에서 수령을 시도한다."],
        "Login/Access": ["정상 계정으로 로그인한다.", "잘못된 인증 정보로 로그인을 시도한다.", "네트워크 재시도 또는 재접속을 수행한다.", "세션 유지 상태에서 주요 화면에 진입한다."],
        "UI": ["관련 메뉴 또는 화면에 진입한다.", "변경된 UI 요소가 노출되는 위치로 이동한다.", "버튼 클릭 또는 화면 전환을 수행한다.", "해상도 또는 새로고침 후 표시 상태를 확인한다."],
        "Balance": ["변경 대상 캐릭터 또는 아이템을 준비한다.", "변경 전후 기준 수치와 적용 범위를 확인한다.", "대상 효과가 적용되는 행동을 수행한다.", "대상 외 조건에서는 변경 효과가 적용되지 않는지 확인한다."],
    }
    return join_steps(scenario_steps.get(scenario, [f"최신 빌드에서 '{target}' 관련 화면에 진입한다.", "패치노트에 언급된 사용자 행동을 수행한다.", "기존 실패 또는 예외 조건을 함께 재시도한다.", "재접속 후 결과 상태가 유지되는지 확인한다."]))


def expected_for(scenario: str, target: str) -> str:
    expected = {
        "Item/Shop": "- 변경된 제한 수량까지 구매 가능하다.\n- 제한 초과 구매는 차단된다.\n- 재화 차감과 보유 수량이 일치한다.\n- 재접속 후에도 구매 제한 상태가 유지된다.",
        "Reward/Event": "- 조건 충족 계정은 보상을 지급받는다.\n- 중복 지급은 차단된다.\n- 조건 미충족 또는 만료 상태에서는 수령이 차단된다.\n- 지급 기록이 유지된다.",
        "Login/Access": "- 정상 계정은 접속에 성공한다.\n- 실패 케이스는 명확한 오류로 차단된다.\n- 재시도 후 세션 상태가 일관되게 유지된다.",
        "UI": "- 변경된 UI 요소가 지정 화면에 표시된다.\n- 화면 전환과 클릭 후 상태가 관찰 가능하다.\n- 새로고침 후에도 표시 상태가 유지된다.",
        "Balance": "- 변경 수치와 효과가 대상 범위에 적용된다.\n- 대상 외 범위에는 적용되지 않는다.\n- 변경 전후 비교 결과가 기록된다.",
    }
    return expected.get(scenario, f"- {target} 동작이 사용자 행동 후 관찰 가능하게 완료된다.\n- 기존 오류 또는 회귀 조건이 재현되지 않는다.\n- 재접속 후 결과 상태가 유지된다.")


def precondition_for(scenario: str, target: str) -> str:
    if scenario == "Item/Shop":
        return "테스트 계정이 상점 진입 가능 상태이며 충분한 재화를 보유한다."
    if scenario == "Reward/Event":
        return "조건 충족 계정과 조건 미충족 계정, 이벤트 기간 설정이 준비되어 있다."
    if scenario == "Login/Access":
        return "정상 계정, 실패 계정, 네트워크 재시도 조건이 준비되어 있다."
    return f"최신 빌드가 설치되어 있고 '{target}' 검증에 필요한 테스트 데이터가 준비되어 있다."


def priority_for(scenario: str, text: str) -> str:
    if scenario in {"Regression", "Login/Access", "Item/Shop", "Reward/Event"}:
        return "High"
    return "High" if contains(text, ["신규", "추가", "변경", "제한"]) else "Medium"


def source_text(item: dict[str, str]) -> str:
    title = item.get("item_title", "")
    body = item.get("item_body", "")
    if title == body:
        return title
    return "\n".join(value for value in [title, body] if value)


def join_steps(steps: list[str]) -> str:
    return "\n".join(f"{index}. {step}" for index, step in enumerate(steps, start=1))


def step_count(steps: str) -> int:
    return len([line for line in steps.splitlines() if re.match(r"^\d+\.", line.strip())])


def contains(text: str, keywords: list[str]) -> bool:
    lowered = text.lower()
    return any(keyword.lower() in lowered for keyword in keywords)


def forbidden_phrases() -> list[str]:
    return ["패치노트 내용이 반영되었는지 확인", "업데이트 내용 확인", "정상적으로 반영되었는지 확인", "공지 내용 확인", "안내 문구 확인"]


def signal_terms() -> list[str]:
    return [
        "추가",
        "변경",
        "개선",
        "수정",
        "지급",
        "보상",
        "구매",
        "사용",
        "로그인",
        "접속",
        "표시",
        "오류",
        "문제",
        "제한",
        "밸런스",
        "수치",
        "효과",
        "상점",
        "아이템",
        "출력",
        "파일",
        "열기",
        "생성",
        "차단",
        "콘텐츠",
        "지역",
        "퀘스트",
    ]
