# 안 쓰는 값·전달만 하는 층·중복 검사 정리 (0.8.5)

- 브랜치: `pia-harness` `claude/harness-unused-cleanup`(main `179b20f`에서). PIA 쪽은 버전 고정 때 `pia-agent` 브랜치에서.
- 구현: Claude Code. 검토: Codex. 상태: 계획, 검토 전.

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
  `AssembledPromptContext.estimated_input_tokens`·`input_budget` 지움. 크기 추정은 `_reply_once`의 사용량 없는 경우에만 남는다.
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
- README: 4절의 `ModelTokenBudget`·입력 예산 문장 지움, 고친 이름 반영. 버전 0.8.5.

**pia-agent (0.8.5 고정 때)**

- `app/main.py`·`app/portfolio_lambda.py`·`app/conversation.py`·`tests/manual/replay.py`: `ModelTokenBudget` 대신 `response_tokens`,
  `PromptContextAssembler()`, `ConversationService`의 `token_budget` 인자 지움.
- `app/model_profiles.py`: `context_limit` 지움(`compaction_tokens`만). `app/config.py`의 "답변 상한 < 한도" 검사 지움.
- `requirements.txt`·`requirements.lock`을 0.8.5 wheel로.
- 테스트: `test_main`(한도 확인), `test_model_profiles`, `test_conversation`, `test_portfolio_lambda`(아래 5절).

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

- 하네스: `test_context`의 추정·예산 확인 지움, `test_compaction`의 판단 테스트를 `TokenCompactor`로, `test_orchestrator`의 가짜
  압축기를 새 인자로, 생성자에서 `token_budget` 지움. 지우는 검사만 보던 테스트가 있으면 지운다.
- 요청이 같다는 확인: 모델에 가는 payload를 보는 기존 테스트(`test_openrouter_model`)는 `token_budget` → `response_tokens` 인자만 바꾸고
  기대값은 그대로 통과해야 한다.
- 전체 Python suite, ruff, mypy, 공백 검사. PIA는 0.8.5 wheel로 전체 테스트.

## 8. 배포 순서

1. 하네스 main 병합 → 태그 `v0.8.5`(Actions가 wheel 릴리스).
2. PIA 브랜치에서 0.8.5 고정과 3절 PIA 변경 → 검토 → 병합 → `bot-only`·`portfolio` 배포(둘 다 바뀌는 이름을 씀). Market Daily 코드는
   바뀌는 이름을 쓰지 않아 배포하지 않는다.
