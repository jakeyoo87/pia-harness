# 어떤 모델이든 그 모델 방식의 프롬프트 캐시

- 작성: 2026-12-12, Claude (EC2). 기준: pia-harness main `50f0fb3` (v0.8.0).
- 함께 바뀌는 PIA 쪽: pia-agent 계획 "모델 표(문맥 한도·압축 기준)와 Haiku 5.5로 전환"(이 릴리스를 핀으로 씀).

## 계기

- 사용자 결정(2026-12-12): PIA 전체를 `anthropic/claude-haiku-5.5`로 바꾸되, OpenAI 모델과 언제든 설정 하나로 오갈 수 있는 범용
  구조로, 어떤 모델을 쓰든 캐시가 반영되어야 한다.
- 지금 코드: 대화 요청(`generate_reply`)에만 `prompt_cache_key`(회원 키 해시)를 보낸다(`_add_cache_key`). OpenAI 방식이다.
  Anthropic 모델은 요청에 `cache_control`이 있어야 캐시한다(OpenRouter 문서: 요청 맨 위 `"cache_control": {"type": "ephemeral"}`는
  마지막 캐시 가능 블록에 지점을 두고 대화가 길어지면 앞으로 옮긴다; 지원 제공처 Anthropic·Vertex·Azure·Bedrock·Claude Platform on
  AWS). `prompt_cache_key`는 Anthropic에는 같은 서버로 보내는 데만 쓰인다. 그래서 지금 Haiku로 바꾸면 캐시가 없다.
- `read_json`(PIA 포트폴리오 작업·토론), `summarize`, `review_memory`는 캐시 칸을 보내지 않는다. OpenAI는 키 없이도 1024토큰 넘는
  같은 앞부분을 자동 캐시하지만, Anthropic은 칸이 없으면 캐시하지 않는다.
- 가격(OpenRouter 엔드포인트, 2026-12-12 확인): 두 모델 기본 입력 $0.10/M·캐시 읽기 $0.01/M. Haiku는 입력 10만 토큰부터 모든 단가
  5배, luna는 27만 2천부터 약 2배.

## 바꾸는 것

### 1. 캐시 칸은 한 규칙, 모델 이름의 제공사로 (권고대로)

- 공개 함수 `cache_fields(model_id, key) -> dict`: 요청에 더할 칸.
  - `openai/…`: `{"prompt_cache_key": key, "session_id": key}`(지금 대화 요청과 같은 키 방식).
  - `anthropic/…`: `{"cache_control": {"type": "ephemeral"}, "session_id": key}`.
  - 그 밖의 제공사: `{"session_id": key}`(OpenRouter 공통의 같은 서버 보내기; 자동 캐시가 있는 제공사는 그대로 캐시). 어떤 모델을 쓸지
    정하는 쪽(PIA)이 지원하는 제공사만 쓰게 막는다(PIA 계획).
  - `key`는 그대로 보내지 않고 지금처럼 해시 32자(회원 키 등 원문이 OpenRouter에 가지 않게).
- 쓰는 곳: 모든 요청(`_base_payload`를 지나는 대화·`read_json`·`summarize`·`review_memory`). 키는 대화가 회원 키(지금과 같음),
  나머지는 호출이 주는 키가 없으면 요청 종류 이름(`read_json`의 schema 이름, `pia_rolling_summary`, `pia_memory_review`): 같은 종류의
  같은 앞부분(지시문·도구)이 한 캐시에 모인다.
- `_add_cache_key`는 이 함수로 바뀐다(대화 요청의 OpenAI 칸은 그대로 → luna 동작 변화 없음, `session_id`만 더함).
- `provider.require_parameters: true`는 그대로: 위 칸은 해당 제공사들이 받는 칸이다(구현 때 아래 확인 호출로 확인).

### 2. 토큰 계산

- `_count_payload`는 messages·tools·response_format만 센다. 캐시 칸은 모델이 읽는 글이 아니라 세지 않는다(변화 없음).

## 확인 (구현 뒤, 사용자 허락을 받은 유료 호출 몇 번)

- Haiku: 도구가 있는 대화 요청 두 번 연속, 구조화 출력(`read_json`) 두 번 연속에서 둘째 응답 `usage.prompt_tokens_details.cached_tokens > 0`
  (첫째는 `cache_write_tokens`). luna: 같은 요청에서 지금처럼 캐시되는지.
- 둘 중 하나라도 캐시가 안 되면 PIA 전환 전에 이 계획을 고친다.

## 하지 않는 것

- 명시적 블록별 `cache_control`(지점 4개), 1시간 TTL, 사용량 기록 추가, 제공사별 캐시 정책 세분화.

## 테스트

- `cache_fields`: openai·anthropic·그 밖의 모델의 칸, 키는 해시(원문 없음).
- 대화 요청: luna면 지금과 같은 `prompt_cache_key` + `session_id`, Haiku면 `cache_control` + `session_id`(`prompt_cache_key` 없음).
- `read_json`·`summarize`·`review_memory` 요청에도 같은 규칙, 키는 종류 이름의 해시.
- 기존 테스트 전체, ruff, mypy(있는 대로). README(OpenRouter 요청 절: 캐시 칸).

## 릴리스

- 버전 0.8.1(`pyproject.toml`과 태그 `v0.8.1`), Actions가 wheel을 Release에 올림. PIA는 PIA 계획에서 핀을 올린다.
