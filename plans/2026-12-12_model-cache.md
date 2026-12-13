# 어떤 모델이든 그 모델 방식의 프롬프트 캐시

- 작성: 2026-12-12, Claude (EC2). 기준: pia-harness main `50f0fb3` (v0.8.0). 12/13 Codex 계획 검토 반영(고정 앞부분 지점).
- 함께 바뀌는 PIA 쪽: pia-agent 계획 "모델 표(문맥 한도·압축 기준)와 Haiku 5.5로 전환"(이 릴리스를 핀으로 씀).

## 계기

- 사용자 결정(2026-12-12): OpenAI 모델과 언제든 설정 하나로 오갈 수 있는 범용 구조로, 어떤 모델을 쓰든 캐시가 반영되어야 한다.
- 사용자 결정(2026-12-13): 하네스를 쓰는 PIA(대화, 포트폴리오 작업·토론)만 `anthropic/claude-haiku-5.5`로 바꾸고 캐시를 켠다.
  Market Daily는 luna 그대로다. 컨텍스트 줄이기는 나중에 다시 본다.
- 지금 코드: 대화 요청(`generate_reply`)에만 `prompt_cache_key`(회원 키 해시)를 보낸다(`_add_cache_key`). OpenAI 방식이다.
  Anthropic 모델은 요청에 `cache_control`이 있어야 캐시한다(OpenRouter 문서: 요청 맨 위 `"cache_control": {"type": "ephemeral"}`는
  마지막 캐시 가능 블록에 지점을 두고 대화가 길어지면 앞으로 옮긴다; 지원 제공처 Anthropic·Vertex·Azure·Bedrock·Claude Platform on
  AWS). `prompt_cache_key`는 Anthropic에는 같은 서버로 보내는 데만 쓰인다. 그래서 지금 Haiku로 바꾸면 캐시가 없다.
- `read_json`(PIA 포트폴리오 작업·토론), `summarize`, `review_memory`는 캐시 칸을 보내지 않는다. OpenAI는 키 없이도 1024토큰 넘는
  같은 앞부분을 자동 캐시하지만, Anthropic은 칸이 없으면 캐시하지 않는다.
- 가격(OpenRouter 엔드포인트, 2026-12-12 확인): 두 모델 기본 입력 $0.10/M·캐시 읽기 $0.01/M. Haiku는 입력 10만 토큰부터 모든 단가
  5배, luna는 27만 2천부터 약 2배.

## 바꾸는 것

### 1. 캐시는 한 규칙, 모델 이름의 제공사로 (권고대로)

- 공개 함수 `apply_cache(payload, model_id, key) -> None`: 보내기 직전 요청에 그 모델 방식의 캐시를 넣는다.
  - `openai/…`: `prompt_cache_key`와 `session_id`에 key(지금 대화 요청과 같은 방식). OpenAI는 1024토큰 넘는 같은 앞부분을 자동
    캐시하므로 지점이 필요 없다.
  - `anthropic/…`: 지점 두 개.
    1. **고정 앞부분 끝**: 첫 메시지가 system이면 그 내용을 글 블록 하나로 바꾸고 `"cache_control": {"type": "ephemeral"}`을 단다
       (`{"role": "system", "content": [{"type": "text", "text": …, "cache_control": {…}}]}`, OpenRouter 문서의 형태). Anthropic은
       tools → system → messages 순으로 캐시하므로 여기까지가 도구 정의와 지시문이다. 본문만 다른 요청(섹터별·회원별 판단, 페이지
       요약, 요약·Memory)이 이 앞부분을 다시 읽는다.
    2. **요청 끝**: 요청 맨 위 `"cache_control": {"type": "ephemeral"}`(자동: 마지막 블록에 지점). 같은 Turn 안에서 도구를 부른 뒤
       다음 요청이 앞 요청 전체를 다시 읽는다.
    - Turn 사이의 대화 이력은 재사용되지 않는다(지금 하네스 구조): 요청의 마지막 사용자 메시지에는 `[Received …]` 줄이 붙지만 저장된
      Turn에는 없고, 도구 결과도 다음 Turn에는 짧은 사본으로 바뀐다. 그래서 다음 Turn 요청은 앞 요청을 앞부분으로 포함하지 않는다.
      Turn 사이에 재사용되는 것은 고정 앞부분(도구 정의 + 지시문)뿐이다. luna(OpenAI)는 가장 긴 공통 앞부분을 자동으로 찾아 앞 Turn들까지
      재사용하므로, Haiku는 긴 대화에서 이 부분이 캐시 없는 단가다. 이력 재사용은 컨텍스트 재검토(사용자가 2026-12-13
      나중으로 미룸) 때 같이 본다(권고대로).
    - 두 지점은 함께 쓸 수 있다(Anthropic 문서: 자동 지점은 4칸 중 1칸을 쓴다). Haiku 5.5 최소 캐시 길이는 512토큰이라 그보다 짧은
      앞부분은 오류 없이 캐시되지 않을 뿐이다.
    - `session_id`에 key(같은 서버로 보내는 힌트; 캐시 적중을 보장하지는 않음). `prompt_cache_key`는 보내지 않는다.
  - 그 밖의 제공사: `session_id`만. 어떤 모델을 쓸지 정하는 쪽(PIA)이 지원하는 제공사만 쓰게 막는다(PIA 계획).
  - `key`는 그대로 보내지 않고 지금처럼 해시 32자(회원 키 등 원문이 OpenRouter에 가지 않게).
- 쓰는 곳: 모든 요청(`_base_payload`를 지나는 대화·`read_json`·`summarize`·`review_memory`). 키는 대화가 회원 키(지금과 같음),
  나머지는 요청 종류 이름(`read_json`의 schema 이름, `pia_rolling_summary`, `pia_memory_review`).
- `_add_cache_key`는 이 함수로 바뀐다(luna 대화 요청은 지금과 같고 `session_id`만 더함).
- `provider.require_parameters: true`는 그대로(구현 뒤 아래 확인 호출로 도구·strict JSON과 함께 받아지는지 확인).
- 모델을 바꾸는 쪽은 모델 이름 하나만 바꾼다: 캐시 방식은 이 함수가 이름으로 정한다.

### 2. 토큰 계산

- `_count_payload`는 messages·tools·response_format만 센다. 캐시는 토큰을 센 뒤 보내기 직전에 넣으므로 세는 글은 변화 없다(권고대로).

## 확인 (구현 뒤, 사용자 허락을 받은 유료 호출 몇 번)

- Haiku, 고정 앞부분: 같은 지시문(512토큰 넘게)·같은 schema에 **본문만 다른** `read_json` 두 번 → 둘째 응답
  `usage.prompt_tokens_details.cached_tokens > 0`(첫째는 `cache_write_tokens`).
- Haiku, 대화: 실제 오케스트레이터로 두 Turn(첫 Turn은 도구를 한 번 부름) → 첫 Turn의 도구 뒤 요청이 앞 요청을 캐시에서 읽고,
  둘째 Turn은 고정 앞부분을 캐시에서 읽음(`cached_tokens`가 고정 앞부분 크기 이상).
- 두 경우 모두 `require_parameters: true`·도구·strict JSON과 함께 400 없이 받아지는지.
- luna: 같은 두 경우가 지금처럼 캐시되는지.
- 하나라도 안 되면 PIA 전환 전에 이 계획을 고친다.

## 하지 않는 것

- Turn 사이 대화 이력 재사용(`[Received …]` 줄·짧은 사본의 위치 바꾸기), 지점 3~4개 정책, 1시간 TTL, 사용량 기록 추가, 제공사별 캐시
  정책 세분화.

## 테스트

- `apply_cache`: openai는 `prompt_cache_key`·`session_id`(지점 없음), anthropic은 첫 system 메시지의 글 블록 지점 + 맨 위
  `cache_control` + `session_id`(`prompt_cache_key` 없음), 그 밖은 `session_id`만. 키는 해시(원문 없음).
- 대화·`read_json`·`summarize`·`review_memory` 요청 모두에 같은 규칙, 키는 회원 키 또는 종류 이름의 해시.
- 토큰 수는 캐시를 넣기 전 요청으로 센다(지금 값과 같음).
- 기존 테스트 전체, ruff, mypy(있는 대로). README(OpenRouter 요청 절: 캐시).

## 릴리스

- 버전 0.8.1(`pyproject.toml`과 태그 `v0.8.1`), Actions가 wheel을 Release에 올림. PIA는 PIA 계획에서 핀을 올린다.
