# 안 쓰는 값·전달만 하는 층·중복 검사 정리 (0.8.5)

- 브랜치: `pia-harness` `claude/harness-unused-cleanup`(main `179b20f`에서). PIA 쪽은 버전 고정 때 `pia-agent` 브랜치에서.
- 구현: Claude Code. 검토: Codex. 상태: 계획 재검토 통과(62dfccf), 구현 중.

## 1. 문제

0.8.3에서 테스트·방어 검사를 정리한 뒤에도, 읽는 곳이 없는 값과 받아서 넘기기만 하는 코드가 남아 있다(12/19 읽기 검토).

- 토큰 예산: `ModelTokenBudget.context_limit`·`input_tokens`, `AssembledPromptContext.estimated_input_tokens`·`input_budget`을 코드에서
  읽는 곳이 없다(테스트만 읽음). 그런데도 조립기가 모델 호출마다 요청 전체를 JSON으로 만들어 크기를 센다. `CompactionPolicy.should_compact`는
  `token_budget`을 받고 쓰지 않는다. 압축 기준이 모델 한도의 비율에서 고정 크기(`trigger_tokens`)로 바뀐 뒤 남은 흐름이다. 실제로 쓰는 것은
  답변 길이 상한(`response_tokens` → `max_tokens`)과, 모델이 사용량을 안 알려 줄 때의 크기 추정(`_reply_once`)뿐이다.
- 실패 표시: `_run_generation`의 `memory_failed`·`compaction_failed`는 늘 False인데 `_execute_and_commit`·`_commit_response`로 넘겨진다.
  실제 값은 `_commit_response` 안에서만 정해진다. `explicit_memory_failed`는 그 안에서 `memory_failed`와 늘 같다.
- 전달만 하는 층: `_assemble`(부르는 곳 하나). 압축 판단은 `TokenCompactor.should_compact` → `CompactionPolicy.should_compact`로 넘기고,
  `compact`가 같은 판단을 한 번 더 한다(같은 commit 잠금 안에서 바로 앞에 판단함).
- 같은 함수 두 벌: `_label`(`openrouter.py`, `web_extract.py`).
- 모듈끼리의 약속을 다시 검사(0.8.3 규칙 "밖에서 오는 것만 검사"에 어긋남):
  - `orchestrator._validate_reply`·`_validate_generated_answer`: 타입, 빈 답, `model_id`, 추정 크기, 호출 ID 중복. 모두
    `OpenRouterModelAdapter._reply_result`가 이미 검사한다.
  - `memory._validated_output`: 출력 타입, `action` 다시 읽기, 변경 요약 타입·개수·길이, REPLACE 길이. 모두
    `_review_memory_once`가 이미 검사한다(`request.max_characters`는 `MEMORY_MAX_CHARS`).

## 2. 사용자 결정 (2026-12-19)

- 구조 변경(파일 나누기, 동기·비동기 통일, 조립을 하네스 안으로)은 나중에. 이번은 지워도 되는 것·중복만, 동작은 그대로.
- 모델 한도(`context_limit`)는 지운다: 압축 기준이 한도보다 훨씬 작은 고정 크기라 쓰는 판단이 없다.
- PIA FIXES 테스트 `test_both_model_clients_take_the_models_context_limit`에서 한도 확인 두 줄을 빼고, 두 연결이 각자 모델을 쓴다는 뜻의
  이름으로 바꾼다(FIXES 항목의 테스트 이름도 같이).
- 저장소를 Turn마다 한 번만 읽기(처리 중 들어온 알림이 보이는 때가 바뀜)와, 기억 변경 중 알림 Turn이 들어오면 기억 변경이 실패하는 문제는
  이번에 넣지 않는다(따로).

## 3. 바꾸는 것

**pia-harness**

- `budget.py` 지움. `OpenRouterModelAdapter(token_budget=…)` → `response_tokens: int = DEFAULT_MAX_RESPONSE_TOKENS`(상수는
  `openrouter.py`로, 공개 이름 유지). `ModelTokenBudget` 공개 이름 지움.
- `context.py`: `PromptContextAssembler`는 인자 없이 만든다(`count_input_tokens` 주입 지움), `assemble`의 `token_budget` 인자와
  `AssembledPromptContext.estimated_input_tokens`·`input_budget` 지움. 크기 추정은 `_reply_once`의 사용량 없는 경우에만 남고, 지금처럼
  캐시 표시를 붙이기 전의 메시지·도구로 센다(`count_input_tokens(context.parts, context.tools)`).
- `orchestrator.py`:
  - 생성자 `token_budget` 지움. `_assemble`을 `_assemble_context`에 합침.
  - `memory_failed`·`compaction_failed`를 `_run_generation`·`_execute_and_commit` 인자에서 지우고 `_commit_response` 안에서만 정함.
    `explicit_memory_failed` 지움. 실패 결과(`ABANDONED`·`GENERATION_FAILED`)는 기본값 False 그대로.
  - `_validate_reply`는 "답만 하라고 했는데 도구를 부름"만 남긴다(모델 동작이라 밖에서 오는 것). `_validate_generated_answer` 지움.
  - 압축: `should_compact(model_id=…, estimated_context_tokens=…, usage=…)` 판단 뒤 `compact(user_key=…, session_id=…, now=…)`.
- `compaction.py`: 판단 규칙을 `TokenCompactor.should_compact` 한 곳에(`token_budget` 인자 없음). `CompactionPolicy`는 숫자 셋만
  두는 값(PIA가 기준값을 읽음). `compact`는 다시 판단하지 않고 크기 인자를 받지 않는다.
- `memory._validated_output`: 행동 규칙만 남긴다(UNCHANGED에 내용 없음, REPLACE 빈 내용 아님, CLEAR는 허락될 때만·내용 없음).
- `_label`은 `context.py` 한 곳에 두고 두 파일이 가져다 쓴다.
- README: 4절의 `ModelTokenBudget`·입력 예산 문장 지움, 답변 출력 상한 설명을 `response_tokens`로, 고친 이름 반영. 버전 0.8.5.

**pia-agent (0.8.5 고정 때)**

- `app/main.py`·`app/portfolio_lambda.py`·`app/conversation.py`·`tests/manual/replay.py`: `ModelTokenBudget` 대신 `response_tokens`,
  `PromptContextAssembler()`, `ConversationService`의 `token_budget` 인자 지움.
- `app/model_profiles.py`: `context_limit` 지움(`compaction_tokens`만). `app/config.py`의 "답변 상한 < 한도" 검사 지움.
- `app/portfolio_lambda.py`: 판단·토론 모델의 `model_profile(...)` 호출은 표 등록 확인으로 남긴다(값은 읽지 않음). 표에 없는 모델로
  OpenRouter를 부르지 않게 하는 기존 확인이다.
- 문서: PIA README의 AI 대화·모델 바꾸기와 `model_profiles.py` 머리말에서 문맥 한도 표기 지움.
- `requirements.txt`·`requirements.lock`을 0.8.5 wheel로.
- 테스트: `test_main`(한도 확인), `test_model_profiles`, `test_conversation`, `test_portfolio_lambda`(아래 5절), `test_config`
  `test_bounded_settings_fail_closed`의 `OPENROUTER_RESPONSE_TOKENS=1050000` 경우 한 줄(한도 비교가 없어짐, 나머지 거절 경우는 그대로).

## 4. 불변식

- 대화·도구·확인·기억·압축 동작은 그대로다. 모델에 가는 요청(메시지, 도구, `max_tokens`, 캐시 표시)이 바이트 단위로 같다.
- 압축 판단과 기준(모델이 알려 준 사용량, 없으면 추정)은 같다. 결과의 `memory_failed`·`compaction_failed`·`context_tokens`도 같다.
- 밖에서 오는 것(모델 응답, 외부 API 응답)과 실행 도구 이름 검사는 남는다.

## 5. FIXES와 부딪힘 (PIA)

- `test_both_model_clients_take_the_models_context_limit`(2026-12-14 토론 항목의 테스트): 한도 확인 두 줄을 빼고
  `test_both_model_clients_take_their_own_model`로 이름을 바꾼다(사용자 허락 12/19). 판단은 Haiku, 토론은 luna라는 의도와 확인은 그대로.
  FIXES 항목의 테스트 이름도 바꾼다.
- 다른 FIXES 테스트는 바뀌지 않는다.

## 6. 하지 않는 것

- `orchestrator.py` 나누기, 동기·비동기 호출 통일, 조립을 하네스 안으로(구조 변경, 나중).
- 저장소를 Turn마다 한 번만 읽기, 알림 Turn과 기억 변경이 겹칠 때의 실패(따로).
- 공개 이름 중 PIA가 안 쓰는 것 정리(구조 변경 때).

## 7. 테스트

- 하네스: 사용량 없는 답의 추정값을 정확한 값으로 비교(캐시 표시 전 요청 기준). 기억 테스트는 중복 검사만 보던 경우만 덜고 빈 REPLACE·
  내용이 붙은 UNCHANGED·실패 시 저장 경계 보존은 남긴다. `test_context`의 추정·예산 확인 지움, `test_compaction`의 판단 테스트를 `TokenCompactor`로, `test_orchestrator`의 가짜
  압축기를 새 인자로, 생성자에서 `token_budget` 지움. 지우는 검사만 보던 테스트가 있으면 지운다.
- 요청이 같다는 확인: 모델에 가는 payload를 보는 기존 테스트(`test_openrouter_model`)는 `token_budget` → `response_tokens` 인자만 바꾸고
  기대값은 그대로 통과해야 한다.
- 전체 Python suite, ruff, mypy, 공백 검사. PIA는 0.8.5 wheel로 전체 테스트.

## 8. 배포 순서

1. 하네스 main 병합 → 태그 `v0.8.5`(Actions가 wheel 릴리스).
2. PIA 브랜치에서 0.8.5 고정과 3절 PIA 변경 → 검토 → 병합 → `bot-only`·`portfolio` 배포(둘 다 바뀌는 이름을 씀). Market Daily 코드는
   바뀌는 이름을 쓰지 않아 배포하지 않는다.

## Codex 계획 검토 (2026-12-19, 215b2c1)

- 하네스 정리 방향은 맞음. 1절의 "읽는 곳 없음"·"이미 검사함"은 코드와 맞고(빈 답·모델 ID·호출 ID는 `_reply_result`, 기억의 액션·요약
  형식·길이는 `_review_memory_once`), 실패 표시 정리와 `_label` 합치기도 동작 차이 없음. `should_compact`를 한 번만 부르는 것도 안전(같은
  commit 잠금 안, 같은 입력·고정 기준). `ops`·Market Daily에 다른 사용처 없음.
- [P2] Portfolio Lambda의 `model_profile(...)` 두 호출은 한도 값을 가져오면서 표에 없는 모델을 거절한다. 같이 빼면 형식만 맞는 미등록
  모델이 스택 설정에 들어갔을 때 다음 예약 실행이 그 이름으로 OpenRouter를 부른다. `context_limit`은 지우되 두 모델의 등록 확인은 남길 것.
- [P2] `tests/test_config.py` `test_bounded_settings_fail_closed`의 `OPENROUTER_RESPONSE_TOKENS=1050000` 경우는 한도 비교를 지우면
  실패한다. 그 경우만 빼고 미등록 모델 거절 등 나머지는 유지(FIXES 테스트 아님).
- 주의: 사용량이 없을 때 `_reply_once`의 추정은 지금처럼 캐시 표시를 붙이기 전의 메시지·도구로 세야 한다(가짜 Anthropic 메시지로 전후
  109 / 171바이트). 전송용 payload를 세면 압축 판단이 달라질 수 있으니, 무사용량 테스트에서 추정값을 정확히 비교할 것.
- 기억 테스트는 중복 검사만 보던 경우를 덜고, 빈 REPLACE·내용이 붙은 UNCHANGED·실패 시 저장 경계 보존은 남길 것.
- 문서: 하네스 README의 답변 출력 상한 설명(`ModelTokenBudget.response_tokens`), PIA README의 AI 대화·모델 바꾸기와
  `model_profiles.py` 머리말의 문맥 한도 표기.
- 처리(사용자 12/19, 위대로 받아들임): 두 P2 받아들임. Portfolio Lambda는 `model_profile(model_id)`·`model_profile(debate_id)` 호출을 등록 확인으로
  남기고, 설정 테스트는 한도 경우 한 줄만 뺀다. 추정은 `count_input_tokens(context.parts, context.tools)`(캐시 전) 그대로 두고 무사용량
  테스트에 정확한 값 비교를 더한다. 기억 테스트·문서는 위대로. 근본 해결: 기존 확인을 그대로 두는 것이라 새 장치 없음.

## Codex 계획 재검토 (2026-12-19, 62dfccf)

통과, 차단 사항 없음. 지난 P2 두 건 해결(Portfolio Lambda·Bot 설정의 모델 등록 확인 유지, 설정 테스트는 `1050000` 경우만 뺌). 캐시 표시 전
추정 경로 유지로 압축 판단 그대로. 구현 때 무사용량 테스트에 Anthropic 모델 ID를 써서 캐시가 붙은 요청을 잘못 세는 경우까지 잡을 것(기본
`vendor/exact-model`에는 메시지 안 캐시 표시가 없음). PIA `ops`·수동 도구·Market Daily까지 빠진 사용처 없음.

## Codex 구현 검토 (2026-12-19, 3700f3e)

- [P2] `MemoryReviewer`는 공개 계약으로 문자열 액션(`MemoryReviewAction | str`)을 받아 enum으로 바꿔 왔다. 3700f3e가 이 변환을 함께
  지워, 문자열 `"UNCHANGED"`가 `is` 분기를 지나 CLEAR로 처리된다(`allow_clear=True`면 기억이 비고 결과는 UNCHANGED). PIA는 어댑터가 만든
  enum을 넘기므로 지금 연결에서는 일어나지 않는다.
- 나머지(응답 검사 위치, `answer_only`, 압축 시점·실패 표시, 캐시 전 추정)는 계획대로. PIA 고정 범위에 더할 사용처 없음.
- 처리(사용자 12/19, 제안대로): 타입 `MemoryReviewAction | str`와 enum 변환(잘못된 값은 `MemoryReviewValidationError`)을 되살린다. 변환은 형식
  검사가 아니라 공개 입력을 규칙이 쓰는 값으로 바꾸는 일이라 중복이 아니다. 문자열 `"UNCHANGED"`를 `allow_clear=True`로 넘겨도 기억이
  남는 테스트를 더한다.
- 다시 확인(2026-12-19, 사용자 요청): 3700f3e에서 지운 줄을 179b20f·PIA main 649859418과 하나씩 대조. 지우면 안 되는 것은 문자열 액션 변환
  하나. 나머지는 다른 곳이 이미 막는다: 응답 형식·도구 호출 ID·빈 답(어댑터 `_reply_result`), 기억 길이(어댑터 + 저장소 `replace_memory`, PIA
  DynamoDB 저장소도 확인), 변경 요약 개수(어댑터 + `_add_changes`). 실패 표시는 `_run_generation`에서 True가 된 적이 없었다. 바뀐 생성자·인자는
  옛 호출이 TypeError로 바로 드러난다. `AssembledPromptContext`의 위치 인자 순서가 바뀌었지만 하네스 밖에서 만드는 곳이 없다(PIA 없음).
