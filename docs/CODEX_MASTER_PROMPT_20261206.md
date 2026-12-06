# Codex 총괄 프롬프트 — 기존 R1000 V11 데이터·소비 연결 복구 (2026-12-06)

> 이 문서는 PR #864의 작업별 구현안이다. 사용자 V11, 검증된 `#448→#670` 재개점, 현재 master와 작업 소유자가 우선한다.
> 문서 병합은 실행·데이터 권리·정책·장부·승격 승인을 만들지 않는다. WORKBOARD와 STATUS는 기존 상태의 파생 진행표다.
> 다음 세션은 기존 SESSION_HANDOFF와 #670 포인터에서 스스로 재개한다. 사용자에게 프롬프트 복사나 채팅방 간 수동 인계를 요구하지 않는다.
> 중장기 순서는 `docs/CODEX_LONGTERM_PROMPT_20261206.md`, 작업 목록·결정 이력은 `WORKBOARD.md`를 참조한다.

## 0. 시작·권한·협업

1. 사용자 V11, AGENTS.md, 공유 교훈 원장, GitHub 운영표준, 대상 데이터/워크플로 계약을 읽는다. #670의 최신 검증 포인터에서 master SHA, 현재 owner, 미완료 작업과 dependency를 확인한다.
2. 원천 권위는 Actual Broker Book → Approved Target → 검증 SYSTEM_STATE/PROJECT_HANDOFF → merged code/config → 검증 artifact → 승인 thesis → 채팅 요약 순이다. WORKBOARD는 이 계층을 대체하지 않는다.
3. 현재 작업 트리의 status/diff와 열린 PR의 exact head를 확인한다. 동일 경로의 활성 작성자와 충돌하지 않게 기존 owner 범위 또는 격리된 승인 작업 범위에서 수정한다. 다른 작성자의 브랜치에 자동으로 커밋하지 않는다.
4. task_key, owner, base/head SHA, scope, dependency, status, evidence, blocker, next_action, stop_condition을 기존 상태 기록에 남긴다. 결과는 #670에 간결한 delta로 저장하고 readback한다. 실제 소비가 있으면 consumer ACK를 확인한다.
5. 코드·artifact 재사용 → ChatGPT/Python → 필요한 Work → 필요한 Codex 순으로 진행한다. 반복 CI 조회는 코드로 하고 변화 없는 상태는 SKIP_UNCHANGED로 처리한다. 유료 API·새 서비스·추가 비용은 기존 승인 없이 도입하지 않는다.

## 1. 목표와 현재 우선순위

- 기존 위험 제약(MDD 25%) 아래 비용 차감 후 장기 복리수익률을 최대화한다. CAGR 35%/50%는 상한이나 되찾아야 할 튜닝 목표가 아니다.
- **P0:** 기존 A1→A4, A3→ER→A5 적격 입력 복구와 AI Context/Shared Research Reader 연결을 함께 진행한다.
- **P1:** 실제 원본 → AI 판단 → A5 제안 → 독립 A6 → Decision Archive/A8 저장 → 다음 실행 소비·ACK를 증명한다.
- P0/P1의 좁은 실행 가능한 연결을 전체 universe 갱신, full rebuild, Clean v2 또는 특정 분기까지 미루지 않는다. 준비된 적격 입력과 기존 artifact로 먼저 확인한다.
- P2는 데이터·재현성·PIT 백테스트·경제성 개선, P3는 승인된 A7 발행이다. 역사 replay와 사전 동결 Forward Test를 구분한다.
- 정상 조정·단기 RS 약화만으로 winner 전량매도·교체하지 않는다. A4의 위험 상태와 A5의 기업·교체 판단을 분리하고 기존 정책을 유지한다.

## 2. 실행 경계

- T0_READ/T1_COMPUTE/T2_PREPARE와 이미 명시 허용된 T3만 수행한다. RESEARCH_ONLY, Simulated, Paper, Approved Target, Actual Broker를 혼합하지 않는다.
- Fullrun은 현재 preflight를 통과한 정확한 대상 SHA·config·입력·범위에 대한 유효한 기존 승인으로만 실행한다. 실제 계약이 요구하는 승인 형식을 따른다. 다른 채팅에 유효한 승인이 있으면 증거와 범위를 확인해 재사용하며, 문서의 D2b 표기만으로 월간 상시 실행권을 만들지 않는다.
- Approved Target, Paper/Broker 장부, live, Champion, 위험한도·보호 gate 변경은 각각의 명시 승인과 기존 계약이 필요하다. 제안서 채택·문서 병합·CI 성공은 그 승인을 대신하지 않는다.
- missing/stale/future/conflicting/synthetic/ineligible, 권리 불확실, provenance 불일치는 해당 공식 ER·순위·성과·경제적 판단과 목표/장부 소비에서 fail closed한다.
- 독립적인 수집·읽기 전용 진단은 결함 범위를 격리한 뒤 계속할 수 있다. 잡 종료 코드, 연구자료 PARTIAL, 실제 소비 적격성을 구분한다. 실패를 성공으로 재표시하거나 첫 fullrun의 필수 gate를 낮추지 않는다.
- 실패한 트랜잭션 잡을 맹목적으로 rerun하지 않는다. 날짜·표식·승인 참조·owner grant·attestation을 위조·소급·임의 생성해 복구나 승인을 가장하지 않는다. 유효한 기존 계약과 승인에 따른 실제 실행 산출은 보존한다. 승인되지 않은 거래·승격을 자동화하지 않는다.
- 비밀값을 출력하지 않는다. FRED_API_KEY·SEC_USER_AGENT 환경변수 사용과 로그 마스킹을 검증한다. 코드 수정과 소유자의 키 회전은 별도 작업이다.
- 보호된 파일을 수정하기 전 PIN_PATHS, AUTO_PINS, pr_reuse_catalog.json의 dependency_hashes와 실제 소비자를 확인한다. 카탈로그 해시 갱신은 의미·회귀 검증을 동반하며 owner 승인 pin의 재발급을 대신하지 않는다.

## 3. 완료와 증거

기존 완료 단계를 그대로 사용한다:

CODE_INTEGRATED → REAL_INPUT_VERIFIED → RESEARCH_PATH_COMPLETE → ECONOMICALLY_VALIDATED → AUTOMATED_OPERATION_VERIFIED → PUBLICATION_APPROVED → PRODUCTION_APPROVED

- 문서·코드·로컬 fixture·CI 통과만으로 데이터 회복, 경제성, 지속운용, 승인 상태를 선언하지 않는다.
- 현재 head의 비례 검증, 독립 리뷰, 미해결 스레드 0, 필수 체크와 기존 review_complete 절차를 지킨다. 리뷰를 위해 보호 gate를 고치거나 관리자 확인을 대신 작성하지 않는다.
- 가능한 다음 작업을 진행한 뒤 실제 차단 항목만 기록한다. 소유자 결정을 기다리는 한 항목 때문에 독립적인 P0/P1 전체를 멈추지 않는다.
- WORKBOARD의 기존 TODO/DOING/DONE/BLOCKED 상태와 위 완료 단계, 원천→소비 근거를 함께 기록한다.
- 워크플로 12개·YAML 200줄·CI 10분·문서 1,000줄은 원안의 개선 목표다. 수집·소비·검증·권한·재개 경로를 해치면서 숫자를 맞추지 않는다. 신선도는 각 소비자의 기존 관측 세션·공개시각 계약을 따른다.

## 4. Claude 진단을 재사용하는 방법

원안 `docs/WORK_REPORT_20261206.md`, DATA_AUDIT, M5_10_LONG_HISTORY_DIAGNOSIS는 당시 조사 범위의 기록이다. 다음 사항은 현재 원본과 대조할 체크리스트다.

- 기존 엔진 cache_prices의 일부 종목만 최신일 수 있다. manifest end만 보지 말고 대상 universe 분모, 종목별 관측 종료일·가용시각·출처를 확인한다. 이 캐시의 결함을 별도 A1 accepted 원본 전체의 결함으로 확대하지 않는다.
- cache_macro, companyfacts, FSDS, estimates, 13F의 기록 날짜와 커버리지는 경로·run·SHA·기준시각을 붙인다. 오래된 실행 로그나 workflow success만으로 현재성을 판단하지 않는다.
- FRED 전체가 꺼졌다는 진단은 정정됐다. 인용된 LEGACY 실행은 FRED 현재값과 ALFRED 일부를 수집했다. HYBRID 프로필의 공급자 제한, 엔진에 필요한 9개 scoped 시리즈의 결측, Lake 호출부 미연결은 서로 다른 문제다.
- historical_macro_inputs_unbound는 기존 Lake와 macro_price_history 전달 경로의 확인 대상이다. 이미 반영된 수정은 반복하지 않는다.
- #866 신선도/readiness의 미래 날짜·결측 관련 검토와 #867 과거 이력 보존·stale skip 관련 검토는 별도 코드 검증 대상이다. 이 문서 수정으로 해결됐다고 기록하지 않는다.
- 과거 CAGR/MDD의 차이는 입력·기간·비용·정책·회계·OOS 정의를 맞춰 설명한다. 재현되지 않은 채팅 수치를 현재 공식 성과로 사용하지 않는다.

## 5. 데이터 요구 목록과 기존 소비 경로

아래 경로는 원안의 조사 출발점이다. 현재 master와 accepted 원본을 확인하고, 같은 데이터의 새 수집기·Registry를 만들지 않는다.

| 데이터 | 기존 경로·소비자 | 확인·복구 작업 |
|---|---|---|
| 당시 universe·상장/폐지·수동 목록 | data_raw, 기존 membership/listing 도구, 루트 목록·git 이력 | M2B-1/2: 당시 가용성·상폐·정체성·분모 |
| OHLCV·벤치마크·ETF·매크로 가격 | cache_prices, 기존 A1 원본/Reader, replay 가격 manifest | M5-4/1: 종목별 coverage, 조정·이력·가용시각 |
| SEC companyfacts·FSDS·재무 | data_raw/free/sec, cache_fsds, cache_sec_actual | M5-7: 최신 공시 반영·기간·단위·accepted 시각 |
| 최신 재무·산업·시총·Finnhub 보강 | cache_live_fund, cache_misc, 기존 Finnhub 경로 | M5-9/7: 원천·용도·주기·결측 명시 |
| 과거 매크로 ALFRED | 기존 long-history Lake, as-of 투영 | M5-10/D13: 13개 시리즈 중 적격 보관본·호출부 |
| FRED 현재값·CNN·A4 원천 | cache_macro, data_pit/macro, 기존 A4 Reader | M5-5/6: 현재값과 역사 vintage 구분 |
| 확장 고용·은행·재정 데이터 | 기존 시리즈 정의, A4 수집·분석 경로 | M5-5: 보유 원본 우선, 부족한 데이터만 권리 범위 내 준비 |
| Form4·13F·ETF·smart money | data_pit/events/sec/etf_holdings, SEC enriched replay | M1-7/M5-8: 실제 파싱·coverage·가용시각 |
| 추정치 | 기존 source_only_forward 아카이브 | M1-5/M5-8/D15: 거래 표식·허용 실행 정보·forward-only |
| 실적 관련 8-K | 기존 SEC Reader, Item 2.02 접수 | M5-8: filing accepted 시각과 실제 발표시각 분리 |
| A4 위기 피처·정책 | run_crisis_signal_builder, run287_crisis_policy | M3-1: 적격 입력과 표시·정책 적용 구분 |
| A3/ER/A5·Context | Shared Research Reader, Candidate Registry, Decision Archive, A8 | M7-1/P0/P1: 같은 기준시점 원본·검토·소비·ACK |

## 6. 데이터 공통 규칙

- 기존 Drive accepted 원본·manifest·receipt를 복원해 재사용하고 source→input→code/model/config→output hash→receipt를 연결한다. actions/cache는 보조 캐시다.
- 데이터 갱신과 학습을 분리한다. 새 경로가 필요하다는 판단 전에 기존 카탈로그·Reader·시리즈 정의·수집기에서 재사용 가능한 것을 확인한다.
- 관측일, 원문 공개시각, 수집시각, 판단시각, 체결시각을 별도 보존한다. 보수적 수집시각을 사용하면 그 의미를 표기하고 최초 공개시각으로 바꾸지 않는다.
- ALFRED vintage는 기존 long-history 저장소를 이용한다. 지금 받은 FRED 현재값·추정치·수정된 가격을 과거 PIT 값으로 소급하지 않는다.
- Adj Close의 사후 조정과 당시 Close/거래가능성, split·배당·상폐·ADR·FX·거래일을 구분한다. 새 다운로드 구간이 짧으면 기존 적격 이력을 버리지 않는다.
- 부분 실패는 데이터별 상태와 영향을 받는 소비자에 전달한다. 독립 진단을 계속하더라도 공식 소비의 G0·freshness·권리 gate는 유지한다.
- 기존 주기·owner·권한을 재사용한다. PIN_PATHS/AUTO_PINS 변경으로 활성 Source를 중단시키거나 다른 workflow로 옮겨 owner 승인을 우회하지 않는다.
- 원본 read/write/readback과 다음 실행 소비·ACK까지 확인한다. 경로 이름이나 파일 수는 완료 증거가 아니다.

## 7. 실행 순서

1. #670에서 현재 owner와 실제 미완료 dependency를 확인하고 #864~#867의 현재 head·review·검증을 인계받는다.
2. P0를 병행한다: M5-9/6/4/10/5의 필요한 최소 입력 복구와 M7-1의 A3→ER→A5·Context 연결. 이미 적격인 원본을 우선 소비한다.
3. P1의 다음 실행 소비·독립 A6·A8 저장을 확인한다. M1 상태·실패 진단도 해당 소비 경로와 함께 개선한다.
4. M5-7/8/1과 M2/M2B 경제성·재현성 개선은 준비된 의존성별로 진행한다. protected 실행은 해당 승인이 확보된 뒤에만 한다.
5. M4 단순화는 기존 동작과 권한의 동등성을 입증하며 진행한다. M5-3 예약 변경·월간 fullrun, M3 장부 변경, M6 승격은 별도 승인 계약을 따른다.
6. 달력이나 H 단계 전체 완료를 독립적인 적격 연구·소비 연결의 선행조건으로 만들지 않는다.

## 8. 작업별 지시

### M5-9 데이터 신선도 보드
기존 tools/run_data_freshness_contract.py, build_data_catalog.py, check_10y_backtest_readiness.py를 확장한다.
종목별 last_date 분포·공통 coverage·대상 분모, 매크로 관측·발표시각, long-history archive_through, A4 원천, 추정치/이벤트, 잡의 실패와 accepted 상태를 표시한다.
미래 날짜·결측·부분 coverage가 정상으로 통과하지 않는 회귀 사례를 검증한다. #866 검토 결함을 별도 수정·검증하고, fixture 통과와 실제 3거래일 자동 갱신을 구분한다.

### M5-6 일일 VIX
tools/macro_daily_snapshot.py의 ^VIX 실패 원인과 FRED VIXCLS 대체 경로를 확인한다.
대체값 출처·관측 세션·실제 가용시각을 남기고 기존 분산·z 범위·regime·신선도 검사와 권리 제약을 유지한다.
원안의 2영업일 기준은 실제 소비 계약과 대조한다. 단위검사와 3거래일 실제 소비 증거를 구분한다.

### M1-5 추정치 복구 / D15
missing_collector_transaction_marker의 실제 실패 transaction과 accepted frontier를 읽는다.
기존 source_only_forward 계약에서 현재 유효한 소유자 발행 실행 정보가 있으면 범위·SHA·만료·멱등성을 확인해 사용한다.
표식·grant·아카이브 세대를 새로 만들어 복구를 가장하지 않는다. 없으면 정확한 실행안까지만 준비하고 독립 작업을 진행한다.

### M5-4 전 종목 일일 가격
기존 --price-mode universe 구현(#867)과 소비자를 재사용한다. 대상은 기존 universe와 필요한 벤치마크·ETF·MACRO_PRICE_TICKERS다.
10거래일 겹침 비교, 배당·분할 조정 변경, 전체 재다운로드의 시작일·완전성, stale skip의 세션 경계를 검증한다.
새 전체 다운로드가 짧거나 불완전하면 보존된 적격 이력을 교체하지 않는다. 종목 실패를 목록으로 남기고 해당 소비자만 차단한다.
기존 manifest에 first/last 관측일·가용시각·source·rows·coverage를 결속한다. 미래 request end를 관측 종료일로 쓰지 않는다.
일일 잡 연결·Drive 쓰기·첫 dispatch는 기존 Source owner와 D14의 유효한 권한·pin 전환을 확인한 뒤 수행한다. 현재 문서로 기본값을 자동 변경하지 않는다.
활성 종목 98%는 진단 목표이며 필수 보유·벤치마크의 결측을 가리는 허용치가 아니다.

### M5-10 엔진 매크로 체인 / D13·D16
기존 M5_10_LONG_HISTORY_DIAGNOSIS의 근거를 재사용하고 최신 delta만 확인한다.
엔진 13개 시리즈(VIXCLS, DGS10, BAMLH0A0HYM2, DTWEXBGS, M2SL, WALCL, RRPTSYD, WDTGAL, CPIAUCSL, CPILFESL, PPIFDG, UNRATE, SAHMREALTIME)의 기존 보관본·rights·as-of coverage를 대조한다.
D13은 결측 9개 시리즈의 scoped 요청 준비다. 실제 SCOPED_ALFRED_IDS 계약과 scoped_alfred_request_sha256 형식을 확인하고 시리즈·vintage 기간·요청 해시·예상 호출 수·비용·권리를 보고한다. 기존 원본·승인 범위를 먼저 재사용한다. hybrid/auto 공급자 범위를 포괄 확대하거나 승인 참조를 만들지 않는다.
D16의 PARTIAL/exit 2는 유지한다. 네트워크 재시도, 실행시간·예산, pin 영향, consumer admission을 각각 분석한다. remote_verified와 연구 재계산 성공만으로 품질·권리·PIT 적격성을 선언하지 않는다.
r1000_data_collector.run_data_collection과 r1000_pipeline.build_feature_store 호출이 기존 restore의 Lake 및 macro_price_history를 전달하도록 최소 수정안을 준비한다. 원본이 없으면 historical_macro_inputs_unbound를 정직하게 유지하고 매크로 피처를 꺼서 통과시키지 않는다.
허용된 작은 계산으로 실제 Lake 소비·해시·시점을 검증하고 다음 실행 ACK를 확인한다. Fullrun은 별도 권한이다.

### M5-5 매크로·A4 소비
r1000_config.MACRO_FRED_SERIES, long_history_lake, 기존 A4 Reader·분석 도구·카탈로그의 정의를 재사용한다. 별도 macro_series_registry.yaml이나 새로운 bridge를 기본 해법으로 만들지 않는다.
엔진 현재 cache_macro와 역사 ALFRED 투영의 용도를 구분하고 DGS3MO 등 결측만 보완한다. 이미 수집한 H.4.1/H.8/NY Fed/BLS/UST/H.10 원문은 기존 Reader로 변환·소비한다.
확장 고용·은행·정부 현금흐름·금리·경기 시리즈와 FiscalData는 필요 소비자·기존 보유량·허용 범위를 확인한 뒤 기존 경로의 delta만 준비한다.
순유동성 WALCL−TGA−RRP는 단위·주기·발표시각을 맞춘 파생 연구로 표기한다. 임의 forward fill이나 발표 전 소비를 금지한다.
실제 소비 세션의 신선도·available_at·권리를 확인한 뒤 A4와 Context ACK를 얻는다.

### M5-7 재무 / D12
기존 companyfacts/FSDS 수집과 cache_sec_actual 재생성 경로를 재사용한다. 과거 승인된 공개 분기와 최신 공시의 period·unit·accepted 시각을 보존한다.
companyfacts 주간 갱신, 공개 FSDS 분기 delta, 상위 후보 live fundamentals의 주기를 owner와 맞춘다.
D12는 파일 ID·경로·크기·해시·PIT/receipt/재현 참조·복구 경로 조사부터 한다. 이름이 같아도 바이트·관측/수집시점이 다르면 별도 증거다. 최신 두 사본만 남기는 삭제를 실행하지 않는다.
실제 중복이며 참조가 없는 대상으로 좁힌 후 기존 승인을 확인하고 구체적 보존·복구 계획을 제시한다. 삭제는 데이터 최신성 복구의 선행조건이 아니다.

### M5-8 이벤트 / M1-7
추정치 커버리지는 기존 probe와 소유자 복구 결과에서 결측 원인을 확인하고 forward-only로 보완한다.
8-K Item 2.02 acceptanceDateTime은 공시 접수·가용시각이다. 실제 실적 발표일로 바꾸어 부르지 않는다. 실제 발표시각은 별도 보도자료·공시 증거로 연결하고 없으면 unknown으로 둔다.
기존 SEC Reader의 CIK·ticker·accession·accepted_at_utc·items를 재사용한다. 수집 한도와 SEC_USER_AGENT를 따른다.
13F/smart-money는 접수 지연·파서·매니저 매핑을 분리해 수정하고 미접수는 PARTIAL로 남긴다. 단일 13F/Form4로 BUY·공식 ER을 승인하지 않는다.
커버리지 목표와 실제 적격 분모를 함께 보고하고 기준 미달 consumer의 admission을 유지한다.

### M5-1 가격 교차검증
기존 허용된 가격 원본 두 경로를 재사용하고 SPY/QQQ·보유종목·후보의 동일 세션·조정 기준을 비교한다.
충돌은 해당 판단·체결 consumer를 차단한 채 원인을 확인한다. A1 관리형 Source를 임의로 선택 보강으로 격하하거나 OWNER grant를 제거하지 않는다.

### M1 운영 진단
- M1-1: run_agent_board/System State Materializer를 재사용해 STATUS에 실제 accepted state, 데이터, 잡, 장부, A4, 결정·결측을 투영하고 #670 포인터를 유지한다.
- M1-2: 진단·운영 상태를 구분하는 설명을 보완한다. 기존 보호 gate와 AGENTS 권한을 Tier B 분류로 완화하지 않는다.
- M1-3/4: after_close_daily와 daily_crisis_monitor의 실제 실패 단계·입력·consumer를 확인하고 BLOCKED/PARTIAL을 정직하게 표시한다. 해당 장부/목표 소비는 중단하며 별도 표시 전용 진단은 허용된 범위에서 계속한다. 실패를 단지 녹색 잡으로 바꾸지 않는다.
- M1-6: ADR 빈 결과·weekly commit 단계의 실제 원인을 좁혀 고친다. 빈 결과를 정상 universe로 대체하지 않는다.
- M1-8: 교훈·handoff를 기존 경로의 짧은 색인으로 개선한다. 원본 ledger와 consumer 링크를 보존하며 #670 재개점을 가리킨다. 분량 목표 때문에 계약을 제거하지 않는다.
- M1-9: hardcoded 자격정보를 값 노출 없이 조사하고 환경변수 경로로 수정·검증한다. pin 영향은 사전 확인하고 소유자의 실제 credential 회전은 별도 추적한다.
수용은 코드·실제 상태·다음 실행 소비를 구분한다. BLOCKED 표시 성공은 투자운용 성공이 아니다.

### M2 재현성·기존 엔진 복구
- M2-1: readiness의 universe breadth 및 SEC enriched source/hash dependency를 코드로 추적한다. 순환이면 생산·소비 순서를 고치며 첫 rebuild의 검사를 경고로 낮추지 않는다.
- M2-2: 과거 실패 run은 원인 조사 출발점으로만 사용한다. 현재 입력으로 최소 재현하고 Lake 연결·시간·메모리 결함을 분리한다. 소형 quick 계산도 입력 적격성과 T1 범위를 지킨다.
- M2-4: 기존 run_broker_ledger_replay·run_alphaops_vnext_policy_replay와 허용된 동일 입력 하네스를 재사용한다. 가격·universe·후보·정책·비용·체결·code SHA를 고정해 반복 일치와 경제성을 구분한다.
- M2-3: 정확한 SHA·설정·입력 manifest·예상 비용/시간·preflight를 구체화한 뒤 유효한 기존 scoped 승인으로만 Fullrun한다. 문서 merge나 D2의 과거 주장으로 실행하지 않는다.
- M2-5: 6월·8월·최근 결과는 같은 기준으로 window·비용·정책·회계·데이터 차이를 귀속한다. CURRENT_BASELINE·Champion·공식 성과를 자동 대체하지 않는다.
- M2-6: 기존 보류 상태를 유지하고 독립적 코드 분석만 필요한 범위에서 재사용한다.

### M3 A4·Forward Test
기존 run287_crisis_policy, run_crisis_signal_builder, build_crisis_governed_target_books, r1000_crisis_governor를 재사용한다.
M3-1 표시용 실제 A4 소비는 P0에서 준비된 적격 입력으로 진행한다. 위험 상태 이름·임계값·기본 정책은 기존 것을 따른다.
M3-2는 off/conservative/aggressive의 비용·MDD·회복·whipsaw 비교를 실행 전에 고정하고 독립 검토한다. D9 hold 전환은 과거 승인 주장만으로 수행하지 않는다.
M3-3/4는 현재 accepted 장부·승인된 Target·일자·자본·비용·체결·idempotency·복구 계약을 확인한 뒤 구체적 genesis/재개안을 준비한다.
원안 R1000_FORWARD_V2, $100,000, 25bps, 5세션 catch-up은 검토 후보이며 실행 명령이 아니다. 새 장부·기존 장부 변경·자동 복구 범위는 명시 승인 없이 수행하지 않는다.
원본 readback, 다음 실행 소비, 실패 복구의 실제 증거를 각각 남긴다. 새 Forward Test가 역사 OOS를 소급 생성하지 않는다.

### M2B 편향을 통제한 역사 replay
- M2B-1: 기존 PIT membership/listing audit를 재사용한다. 상폐·가용 주식수·가격·ADR·기업행동으로 당시 universe를 검증한다. 유료 결측 구매는 구체적 비용과 기존 승인 확인 후 별도 결정이다.
- M2B-2: 수동 목록·theme의 git 최초 추가일을 가용성의 보수적 근거로 보존한다. 원문 발표시각과 구분하며 임의 소급하지 않는다.
- M2B-3: 전 구간 best_by_cagr 선택을 검증용 기본값으로 쓰지 않고 사전 고정된 nested/expanding-window 대안을 연구한다. 현재 운영 기본값을 자동 변경하지 않는다.
- M2B-4: trial 수·Deflated Sharpe·PBO의 가정, holdout 재사용·AI 사전지식 편향을 명시한다. 두 번 일치는 무결성 증거이며 alpha 증거와 분리한다.
- M2B-5: 동일 PIT·universe·자본·비용·체결·평가기의 Control/A/B/C 증분 결과를 보존한다. 과거 원안의 Clean v2는 후보 연구 결과다. 결과표·독립 A6·채택 승인 없이 CURRENT_BASELINE·Champion을 교체하지 않는다.
Fullrun이 필요한 각 실험은 기존 named scope 승인 경계를 따른다. P0/P1 연결을 이 연구 완료까지 기다리게 하지 않는다.

### M4 단순화 / M5-3 월간 재학습
기존 CLI와 workflow를 먼저 재사용한다. 작업별 owner·호출·권한·pin·필수 검증·자동화 consumer의 동등성을 입증한 범위만 통합한다.
M4-1 로직 정리, M4-2 중복 workflow, M4-3 CI 비용, M4-4 도구 색인은 기존 경로 보존을 우선한다. 개수·줄수 목표로 자동 비활성화·대량 archive하지 않는다.
M5-3은 현재 예약과 승인된 범위·정확한 모델/설정/기간/횟수·만료를 확인하는 준비 작업이다. D2b 문구에서 상시 fullrun·새 scheduler·Champion 전환권을 만들지 않는다.
현재 사용자의 2시간 A2·일일 CIO·수요일 연구/A8와 타 프로젝트 예약을 보존한다.

### M6 경제성 연구 / M7-1 P0·P1 소비 연결
M6은 기존 적격 Control에서 A(기업평가/종목경쟁) → B(거시배분) → C(보유/교체)를 증분 비교한다. 실험 가설·후보·구간·비용·판정 기준을 사전 동결한다.
교체의 순효익은 세금·수수료·spread·slippage·재진입위험·불확실성 여유를 넘는지 확인한다. winner 조기매도·미선정·실패 후보도 동결 cohort에 남긴다.
기존 do-not-repeat와 holdout을 재사용하되 반복 최적화하지 않는다. 모델 제안·경제성 검증·승격은 구분한다.
M7-1은 지금 수행하는 핵심 연결이다: 기존 A3 thesis/ER evidence와 같은 기준시점의 적격 가격/비용/하방 → A5 제안 → 독립 A6 → Decision Archive/A8 → AI Context → 다음 실행 consumer ACK.
적격 기업 한 곳에서라도 실제 연결을 완성하고 결측만 owner에게 보낸다. 공식 ER이 막히면 허용된 비정본 공개연구로 구분한다.
새 레인·장부·엔진을 만들지 않는다. 장부 없이 연구 소비를 확인할 수 있으며 Paper/Target mutation은 별도 승인까지 보류한다.

## 9. 결정 이력과 다음 실행

WORKBOARD의 D1~D11은 HISTORICAL_APPROVAL_REPORTED다. 실제 유효한 기존 승인은 원문·scope를 확인해 재사용하고, 없거나 현재 V11과 충돌하는 범위에는 새 실행권을 추정하지 않는다.
D12는 보존·참조 조사, D13은 scoped 요청 준비, D14는 관리형 Source를 보존하는 조정된 전환 준비, D15는 실제 owner grant 확인, D16은 PARTIAL 보존과 retry/budget 분석이다.
가능한 준비·분석·수정은 먼저 완성하고 보호된 실제 실행이 남을 때에만 구체적인 결과·범위·근거를 제시해 필요한 결정을 요청한다. 모든 항목의 포괄적 예/아니오를 요구하지 않는다.

## 10. 보고

현재 결과, 바뀐 이유, exact base/head·검증 근거, 실제 완료 단계, 미검증 항목, 영향을 받는 consumer, 다음 행동을 간결하게 기록한다.
#670 delta와 readback, 실제 소비 ACK를 연결한다. WORKBOARD와 STATUS는 같은 증거에서 갱신한다.
실제 source→decision→outcome 없이 backend 완료, 수익률 개선, 자동운용 성공을 선언하지 않는다.
