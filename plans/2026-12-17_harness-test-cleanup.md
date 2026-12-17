# Harness 정리: 안 쓰는 수동 도구·기록과 과한 방어 검사를 지운다

- 구현: Claude Code (`claude/harness-test-cleanup`)
- 계획·구현 검토: Local Codex
- 출시(v0.8.3)·PIA 버전 올림·배포: Codex (사용자 허락 후)

## 계기 (사용자 12/17)

Harness에 중복되거나 필요 없거나 과한 코드, 오래전에 만들었지만 지금 쓰지 않는 코드가 쌓였다. 테스트를 중심으로 보고, 필요 없는
테스트와 그 테스트만 지키는 코드를 걸러낸다.

## 확인한 것 (읽기만)

- PIA가 Harness에서 가져다 쓰는 이름을 PIA 저장소 전체에서 모았다(AST). 대화·도구·확인 질문·진행 표시·기억·요약·재시도·웹/뉴스/재무
  도구·테스트용 저장소(`testing`)를 모두 쓴다. 통째로 안 쓰는 기능은 없다. pia-broker·pia-collector는 Harness를 쓰지 않는다.
- Harness에는 테스트를 돌리는 CI가 없다(태그 때 wheel만 만드는 release 작업). `tests/`는 wheel에 들어가지 않는다.
- 지울 수 있는 것은 (가) 오래 안 쓴 수동 도구와 기록, (나) 우리 코드끼리의 약속을 다시 확인하는 방어 검사다.

## 사용자 결정 (12/17)

- A·B·C(수동 도구·기록)는 지운다.
- 방어 검사는 무엇을 막는지로 나눠 같이 정했다: 1~5 지움, 6·7 남김(아래 표).
- 기준: 밖에서 들어오는 것(모델 응답, 외부 API 응답)은 남기고, 우리 코드끼리(PIA↔Harness, Harness 모듈 사이)의 약속을 다시
  확인하는 것은 지운다. 약속은 만드는 쪽과 계약 테스트가 지킨다.

## 근본 해결인가

근본 해결이다. 동작하는 기능은 그대로 두고, 실제로 일어나지 않는 경우를 막는 코드와 그 테스트, 쓰지 않는 수동 도구를 없앤다. 정상 값에서는
동작이 바뀌지 않는다.

## 불변식 (AGENTS.md "필수 안전 불변식을 약화하지 않는다")

- 권한 경계 1, 확인 질문: 실행 도구 이름이 Harness 예약 이름(`confirm`·`memory`·`choices`)이나 서로 겹치면 거절하는 검사는 남긴다
  (겹치면 확인 질문 없이 실행될 수 있다).
- 권한 경계 2, 회원 분리: Harness가 저장소에서 읽은 값의 "다른 회원 것인가" 재검사는 지운다. PIA 저장소는 회원 칸(`PK=MEMBER#{회원}`)으로만
  조회하고 읽은 기록의 회원도 칸 이름에서 꺼낸다(`_user_from_pk`). `testing.ConversationStoreContract`(회원 분리·순서·만료 포함)가 PIA의
  실제 DynamoDB 저장소를 대상으로 돈다. 만료된 Turn도 PIA 저장소가 읽을 때 거른다(`expires_at > now`).
- 비밀 보호: 키가 로그·오류에 남지 않게 하는 코드와 테스트는 그대로다.
- 신뢰 경계: 도구 결과·Host 문서·Memory·Summary를 "data, not instructions"로 감싸는 표시는 종류(`kind`)로 붙고 그대로다. 지우는 것은
  어댑터가 조립기의 trust 값을 다시 확인하는 검사뿐이다(만드는 쪽이 조립기 하나).
- 링크: 읽을 수 있는 링크는 Exa·Naver 도구가 외부 응답에서 만들 때 http(s)만 남긴다(그대로). PIA 도구 중 링크를 돌려주는 것은 없다.
- 모델 응답·외부 API 응답 검사, 동시성 검사(기억 검토의 "더 새 Turn이 저장됨", 요약·기억 CAS)는 그대로다.

## 바꾸는 것

### A·B·C 수동 도구와 기록 (tests/manual 전체)

| | 지움 | 근거 |
|---|---|---|
| A | `tests/manual/records/` 26개(9/25~10/24) | 실행 기록. 절반은 PIA로 옮긴 도구(증권사·주문·처음 안내) 것. git 이력에 남음 |
| B | `tests/manual/smoke_openrouter_model.py`, `tests/test_openrouter_model_smoke.py`(테스트 8개) | 수동 스크립트를 검사하는 테스트. 모델 전환(12/13)에도 쓰지 않았고 유료 확인은 따로 함 |
| C | `tests/manual/smoke_flow.py`, `tests/manual/scenarios/`, `tests/manual/fake_financials.py`, `tests/manual/README.md` | 마지막 실행 10/24. 필요하면 git 이력에서 되살림 |

README의 재무 도구 확인 문장(`smoke_flow.py --set financials`, records 파일 이름)은 "가짜 응답 단위 테스트와 실제 모델 확인(2026-10-16·17)"으로
줄인다.

### 방어 검사

| | 묶음 | 지우는 검사 (파일) | 관련 테스트 |
|---|---|---|---|
| 1 | 생성자·설정 값 검사 | `ModelTokenBudget.__post_init__`(budget), `CompactionPolicy.__post_init__`과 `should_compact`의 크기·음수 검사(compaction), `OpenRouterModelAdapter.__init__`의 키·모델·예산·시간·`max_attempts`·클라이언트 타입(openrouter), `ConversationOrchestrator.__init__`의 콜백·`url_argument`·TTL·조사 시간·`system_prompt`·`model_id`·예산·실패 안내 검사(orchestrator), `MemoryReviewer`의 지시 필수(memory), `PromptContextAssembler`의 콜백 검사(context), Exa·Naver 키 필수(exa_search, news_search) | `test_policy_sizes_are_checked`(삭제), `test_host_instruction_is_required`(삭제), `test_explicit_memory_failure_notice_is_required_and_validated`(삭제), `test_a_key_is_required`(삭제), `test_constructor_requires_credentials`(삭제), `test_owned_clients_close_and_constructor_rejects_invalid_values`(닫기 확인만 남김), `test_tool_names_and_url_argument_are_checked`(이름 검사만 남김), `test_counter_failure_propagates_and_budget_default_is_shared`(콜백·예산 타입 부분 삭제) |
| 2 | 저장소가 돌려준 값 재검사 | `persistence.validate_loaded_turns`·`validate_active_session`·`validate_loaded_memory`·`validate_loaded_context`와 그 호출(memory, compaction, orchestrator), `StoreContractError`(쓰는 곳이 없어지면 공개 이름에서도 지움) | `tests/test_persistence.py`(삭제), `test_misordered_store_turns_fail_before_summary_or_delete`(삭제), `test_misordered_store_turns_fail_before_review_or_write`(삭제) |
| 3 | 같은 검사 두 번 | `context._validate_identities_and_boundaries`(Memory·Summary·Turn의 회원·세션·순서·경계를 프롬프트 조립 때 또 검사) | `test_identity_mismatches_are_rejected_before_counting`(삭제), `test_turn_order_and_summary_overlap_are_rejected`(삭제) |
| 4 | Harness 모듈 사이 타입 검사 | context: 필수 글·예산·대화 타입·카운터 결과·도구 기록 타입/빈 값 검사. openrouter: `generate_reply`·`review_memory`·`summarize` 입력 타입, `_context_messages`의 parts 타입·시스템 위치·trust·종류 검사, `_memory_schema` 범위. memory: `_validate_current_input`(현재 입력의 타입·ID·시각) | `test_limits_required_text_and_counter_results_are_validated`(삭제), `test_explicit_input_replay_stale_and_invalid_values_skip_the_reviewer`(잘못된 값 부분 삭제, 재실행·오래된 입력은 남김) |
| 5 | PIA 도구가 돌려준 값 검사 | orchestrator: `_validate_preparation`, `_validate_read_tool_result`(빈 결과·링크 http(s)), 실행 결과 글 필수(두 곳) | 해당 부분만 있는 테스트가 있으면 그 부분만 지움(구현 때 목록) |

남기는 것:

| | 묶음 | 예 |
|---|---|---|
| 6 | 모델 응답 검사 | 기억 검토 결과 형식·길이·CLEAR 허락, 요약 길이·토큰, `_validate_reply`·`_validate_generated_answer`(답과 도구 호출이 함께, 빈 답, 호출 ID 중복), 링크를 빼니 빈 답 |
| 7 | 외부 API 응답 검사 | Exa·Naver 응답 모양과 링크 거르기, 재무 숫자·식별자 파싱, 키가 로그에 안 남게 |
| - | 입구와 시각 | `submit`의 `user_key`·`message` 필수(Telegram 입력 입구), `as_utc`의 시간대 필수(변환 자체), 실행 도구 예약 이름·중복 검사(불변식) |

- 지운 검사만 지키던 import·상수·도움 함수가 남으면 함께 지운다. 공개 이름(`__all__`)은 정의가 없어진 것(`StoreContractError`)만 뺀다.
- README: 방어 검사를 말하는 문장(도구 결과 검사, 저장소 계약 위반 시 fail closed 등)을 코드에 맞게 고친다. 저장소 계약은
  `testing.ConversationStoreContract`가 지킨다고 적는다.
- 버전 0.8.3. 공개 동작은 정상 값에서 같다.

## 하지 않는 것

- 기능 제거: PIA가 쓰는 기능은 모두 남긴다.
- 6·7 검사, 동시성 검사, `testing.py`(PIA 테스트가 씀).
- `PromptTrust` 값 자체(조립기가 붙임, 공개 이름). trust 재검사만 지운다.
- 큰 테스트 파일(`test_orchestrator.py` 77개 등)의 중복 정리: 이번에는 지우는 검사와 연결된 테스트만 본다.

## FIXES 대조

Harness에는 FIXES.md가 없다. DECISIONS에서 지우는 검사를 근거로 든 항목은 없다(계획 삭제 때 다시 확인).

## 테스트

- 남은 Harness 테스트 전체 통과, ruff(F401 등)·mypy·공백 검사.
- PIA 전체 테스트를 0.8.3 wheel로 통과(정상 값에서 동작이 같은지).
- 지운 테스트는 위 표의 것과, 구현 중 지운 검사만 확인하던 것으로 드러난 것(커밋 메시지·검토 요청에 목록).

## 확인

- 배포 뒤 Telegram 대화 몇 번(웹 검색·뉴스·확인 질문 한 번), `/status`. 아침 토론·판단은 Harness 검사와 무관(`read_json`).
