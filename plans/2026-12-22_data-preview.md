# run_python: 읽기 결과에 그 데이터의 모양을 자동으로 붙임 (0.8.7)

상태: 계획(2026-12-22 저녁), 계획 검토 전. 구현 Claude(EC2, Claude-B), 검토 EC2 Codex. PIA 쪽은 pia-agent `claude/data-preview` 계획.

## 1. 계기

- 12/22 18:42 사용자 채팅("삼성전자랑 SK하이닉스 수익률 1년 차트로 비교해줄래?", NH 테스트 회원): 모델이 run_python을 두 번 불렀고, 첫 번은
  데이터 모양만 출력(키 목록, 첫 줄)했다. 같은 날 실제 모델 시나리오에서도 2~6번 중 대부분이 같은 확인이었다(최대 33초).
- 원인: 모델은 run_python에 넘어가는 `data`를 보지 못하고, 각 도구 설명에 손으로 적은 모양만 본다. 손으로 적은 설명은 빠지거나 다르다
  (예: `name`이 "삼성전자(005930)" 모양인 것, 값이 숫자인지 글자인지 — run_python 설명은 "exact decimals come as strings"라고 일반으로 말함).
  긴 결과(65줄 넘음)는 글에 줄이 없어 더 그렇다.
- 사용자(12/22): 줄을 다 보여 주는 대신(조회 하나에 수천~수만 토큰), 데이터가 자기 모양을 스스로 보여 주게 한다. 도구마다 손으로 적지 않는
  일반적인 방법으로.

## 2. 사용자 결정 (12/22)

- 읽기 결과가 run_python용 `data`를 넘기면, harness가 그 데이터에서 **모양 요약을 자동으로 만들어 결과 글 끝에 붙인다**(어느 도구든 같게).
- 도구마다 손으로 적은 데이터 모양 설명은 필요 없어지면 정리한다(PIA 계획).

## 3. 변경 (`orchestrator.py`, `code_tool.py`)

- 읽기 결과에 `data`가 있고 이 Turn에 run_python이 있으면(runner가 있을 때), 결과 글 끝에 한 줄(권고대로):
  `run_python: results[N]["data"] = <요약>` — N은 이번 Turn의 `results`에서 이 결과의 자리(지금 `turn_data`에 쌓이는 순서 그대로).
- 요약(`code_tool.data_preview`, 권고대로): 값에서 바로 만든다. 사전은 `{키: 요약}`, 목록은 `[개수 items, first: 첫 원소의 요약]`, 글은 따옴표
  그대로(40자 넘으면 자름), 숫자·참거짓·없음은 그대로. 깊이 제한은 두지 않음(목록은 첫 원소만이라 저절로 짧음; market_view
  `etfs → ETF → closes → 종가 줄`까지 보이도록, Codex 계획 검토 P3), 전체 600자 안(넘으면 뒤를 "…"로). 예:
  `{"name": "삼성전자(005930)", "code": "005930", "bars": "day", "rows": [245 items, first: {"date": "2025-12-22", "open": 109700, "high": 110500, ..., "trading_value_eok_krw": 27330.31}]}`.
- 이 줄은 이번 Turn의 모델에게만 보인다. Turn에 남기는 결과(kept)에는 붙이지 않는다(다음 Turn에는 data가 없음).
- `RUN_PYTHON_DESCRIPTION`: "each tool's description says what its data holds" → "each read result ends with a preview of its data and
  its place in `results`". "Exact decimals come as strings"는 그대로(미리 보기가 실제 형태를 보여 줌).
- `past_financials` 설명의 손으로 적은 data 모양 문장은 지운다(권고대로; 미리 보기가 같은 것을 보여 줌). 뜻이 데이터에 안 보이는 것
  ("oldest period first", value가 정확한 소수 글자)은 남긴다.
- 버전 0.8.7, README(run_python 절), CHANGELOG가 있으면 그곳.

## 4. 하지 않는 것

- 줄을 다 보여 주기, 도구마다 다른 미리 보기 규칙, run_python 출력 한도(4,000자) 바꾸기, 차트 전용 장치.

## 5. 테스트

- `data_preview`: 사전·목록·긴 글·600자 자르기, 예시 모양(broker history, market_view의 etfs·closes 다섯 단계 안쪽 줄까지).
- orchestrator: data 있는 결과의 글 끝에 `results[N]` 줄(두 결과면 0, 1 순서), kept에는 없음, runner가 없으면 붙이지 않음.
- 전체 테스트, ruff, mypy.
- 실제 모델(사용자 허락 뒤, PIA 쪽에서): 같은 차트·계산 질문에서 데이터 확인용 run_python이 줄어드는지(12/22 기준: 차트 질문 5개 × 2에서
  run_python 1~6번).

## 6. 배포

harness 0.8.7 릴리스(EC2 Codex) → PIA가 의존성을 올려 함께 배포(PIA 계획).

## Codex 계획 검토 1차 (93091b9): P3 2건

- 깊이 4면 market_view의 안쪽 종가 줄이 가려짐 → 깊이 제한 없앰(600자 한도만), 그 구조를 테스트에.
- (PIA) 정렬 순서는 미리 보기로 알 수 없음 → "oldest first"를 설명에 남김.

## 구현 (2026-12-22 저녁)

- `code_tool.data_preview`(사전 모든 키, 목록 개수+첫 원소, 글 40자, 깊이 제한 없음, 600자), `RUN_PYTHON_DESCRIPTION` 문장.
- `orchestrator._run_round`: data가 있고 runner가 있으면 결과 글 끝에 `run_python: results[N]["data"] = …`, N = 앞 round까지의 data 수 + 이번
  round에서 앞서 쌓인 수. kept에는 붙이지 않음(저장된 결과는 원래 글).
- `past_financials` 설명의 손으로 적은 rows 모양을 "same values, oldest period first, each value an exact decimal string"으로.
- 버전 0.8.7, README 6.3. 테스트 206 OK(새: 미리 보기 모양 3개 — broker history, market_view 다섯 단계, 자르기; 결과 넷 중 data 셋에
  results[0]·[1]·[2], data 없는 결과엔 없음, 저장엔 없음; runner 없으면 없음). mypy OK.

## 실제 모델 확인 (2026-12-22 저녁, 사용자 허락; gpt-6-luna, harness `claude/data-preview` 00e1f8f + PIA ebce4c215, 실제 AgentCore, 가짜 Broker)

7질문 × 2(1년 차트, 두 종목 1년 비교, 3년 차트, 1년+20일선, 코스피 6개월 차트, 6개월 변동성, 2024년 3~6월 최고·최저): 14/14 답, 차트 실패 0,
숫자는 앞서 직접 계산한 값과 같음.
- run_python 횟수: 12/14가 1번, 1번이 2번(3년 차트: 첫 출력이 pandas JSON이라 읽기 좋게 다시 출력, 모양 확인 아님), 구간 최고·최저는 0번(요약으로 답).
  첫 코드는 모두 바로 `results[i]['data']['rows']`로 계산 — 데이터 모양만 출력하는 호출 없음. 미리 보기 전(같은 날, 차트 문장 뺀 상태)은
  차트 질문 5개 × 2에서 1~6번, 최대 33초 → 지금 7~14초.
- 점 수는 모델이 고름(1년 54·53, 두 종목 22·13, 3년 37, 20일선 13·54, 코스피 6개월 7·23).
