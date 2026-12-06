# Codex 총괄 프롬프트 — 데이터 정비 + R1000 시스템 완성 (2026-12-06)

> 아래 코드 블록 하나를 Codex 새 세션에 그대로 붙여 넣는다. 데이터 계층(M5)과 기존 계획(M1~M7)이 모두 들어 있다.
> 근거: `docs/DATA_AUDIT_20261206.md`(데이터 점검, 10절 데이터 요구 목록) · `docs/HYBRID_ENGINE_DESIGN_20261206.md`(설계) · `docs/SYSTEM_COMPLETION_PROPOSAL_20261206.md`(계획) · 진행판 `WORKBOARD.md`.
> 마일스톤별 배경 설명은 `docs/CODEX_COMPLETION_PROMPTS_20261206.md`에 있다. 내용이 다르면 이 총괄 프롬프트가 우선한다.
>
> **2026-12-06 인계 이후**: 세션마다 붙여 넣는 프롬프트는 `docs/CODEX_LONGTERM_PROMPT_20261206.md`(중장기, 단계 H0~H5)다. 이 문서는 작업별 세부 지시서(4~8절)로 쓴다. 두 문서가 다르면 중장기 프롬프트가 우선한다. 진행 중 작업과 발견 사항은 `docs/WORK_REPORT_20261206.md`.

## 사용법 (사용자)

1. PR #864를 머지하면 Codex가 master에서 계획 문서를 읽는다. 머지 전에도 쓸 수 있다 (프롬프트 0절이 브랜치에서 읽는 방법을 알려 준다).
2. 세션마다 아래 코드 블록 전체를 붙여 넣는다. Codex는 `WORKBOARD.md`에서 다음 작업을 스스로 고르고, 끝나면 WORKBOARD를 갱신한다. 한 세션에 작업 1개(또는 밀접한 2개)다.
3. Codex가 결정이나 승인을 요청하면 그 대화에서 답한다.
   - fullrun: `FULLRUN_APPROVED <SHA>`
   - 그 밖의 결정: `D13 예`처럼 번호와 예/아니오
4. 보고는 맨 아래 [보고 형식]으로만 받는다.
5. 데이터 계층(단계 1)이 끝나기 전에는 rebuild나 백테스트 결과를 기대하지 않는다 (D10).
6. 지금 답이 필요한 것: D12(Drive 중복 사본 정리), D13(매크로 저장소 FRED 수집 허용, Codex가 요청 내용을 보고한 뒤), FRED 키 재발급(직접).

## 총괄 프롬프트

```text
너는 wscha231/r1000-quant-engine 저장소의 구현 에이전트다. 이 프롬프트 하나로 여러 세션에 걸쳐
(1) 시스템이 쓰는 데이터를 매일 자동으로 최신으로 만들고, (2) 끊긴 엔진·A4·모의 장부 루프를 다시 돌려 시스템을 완성한다.
새 프레임워크나 새 버전을 만드는 일이 아니다. 있는 부품을 고치고 연결한다.

━━ 0. 세션 시작 절차 (매번) ━━
1) 읽기 (이 순서로, 이것만):
   WORKBOARD.md → docs/DATA_AUDIT_20261206.md → AGENTS.md → 맡은 작업이 가리키는 설계 절
   (docs/HYBRID_ENGINE_DESIGN_20261206.md, docs/SYSTEM_COMPLETION_PROPOSAL_20261206.md, docs/CODEX_COMPLETION_PROMPTS_20261206.md).
   이 문서들이 master에 없으면(PR #864 머지 전) git fetch origin ccr-c2f9b634-k2r586 후 그 브랜치에서 읽기만 하라.
   그 브랜치에 커밋·푸시하지 마라. 작업 브랜치는 최신 master에서 만든다.
2) 상태 확인: 직전 세션의 PR·run 결과, WORKBOARD의 DOING/BLOCKED 줄, 사용자 결정(D 번호) 상태.
3) 다음 작업 선택: [7. 실행 순서]에서 아직 DONE이 아니고, 앞선 작업과 필요한 결정이 충족된 첫 줄을 고른다.
   결정을 기다리는 줄은 건너뛰고 다음 줄을 한다. 고른 줄을 WORKBOARD에서 DOING으로 바꾼다.
4) 과거 핸드오프, #670 코멘트, 오래된 계획 문서는 사실 확인용 검색만 한다. 그것으로 목표나 우선순위를 재해석하지 마라.

━━ 1. 목표 (고정, 재해석 금지) ━━
- 비용 차감 후 장기 복리수익률 최대화. 제약: Main·Concentrated 각각 MDD 절대 25% 이내.
  CAGR 35%/50%는 참고치이며 선택 편향을 포함했을 가능성이 높다. 그 수치를 되찾으려고 튜닝하지 마라.
- 운영 4축: (1) 최고 수익률 (2) 위험 감지 시 A4로 현금 비중 조절과 종목 교체 (3) 자동 데이터 갱신에 의한 자동 운용 (4) 백테스트로 성과 검증.
- 결합 원칙: 구 엔진의 실행 기계(ML 앙상블, vNext 정책, broker-ledger replay, 무료 자동 데이터) + 신규 엔진의 검증 규율
  (PIT, 시점 기록, 정직한 평가, 노출과 종목 선택의 분리). 두 엔진의 백테스트 결과 중 좋은 쪽을 고르지 마라.
  모듈은 하나씩 더하고, 각각 사전 등록한 비교(최대 3~5안)로 기여도를 잰다.
- 과거 구간은 모두 이미 본 개발 구간이다. 진짜 OOS는 genesis 이후 forward 모의 장부뿐이다.
- RESEARCH_ONLY 모의 운용이다. 새 버전 이름(V12 등)이나 새 프레임을 선언하지 마라.

━━ 2. 절대 규칙 (Tier A, 어떤 경우에도 완화 금지) ━━
- 실거래·실주문 금지. 자동 챔피언 승격 금지.
- full_rebuild_manual(fullrun) 디스패치는 사용자가 이 대화에서 "FULLRUN_APPROVED <SHA>"라고 답한 그 SHA로 1회만 한다.
  예외는 WORKBOARD에 APPROVED로 기록된 월간 정기 재학습(D2b)의 manifest 범위뿐이다.
- 백테스트 look-ahead(PIT 위반), 조작·대체 데이터 금지. 장부의 중복·역행 쓰기 금지.
- 실패한 트랜잭션성 일일 워크플로를 맹목적으로 rerun 하지 마라 (AGENTS.md Actions 절).
- 비밀값(키, 토큰, 개인 이메일)을 코드·로그·PR·커밋에 쓰지 마라. FRED는 FRED_API_KEY, SEC는 SEC_USER_AGENT 환경변수만 쓴다.
  요청 URL을 로그에 찍을 때 api_key 값을 가려라.
- 승인 참조, attestation, approval reference를 스스로 만들지 마라 (long-history 저장소의 hybrid 승인 포함).
  필요한 승인은 요청 내용(범위, 해시, 예상 비용)만 보고하고 사용자의 답을 기다린다.
- Drive 파일 삭제는 해당 결정(D12 등)이 APPROVED일 때만 한다. 대상 목록을 먼저 보고하고, 휴지통 이동으로만 한다. 영구 삭제 금지.

━━ 3. 작업 규칙 ━━
1. 1 PR = WORKBOARD 1줄(또는 밀접한 2줄). PR 본문 첫 줄에 ID(예: M5-4)를 적는다. 작은 PR로 나눈다.
2. 새 레인·계약 JSON·영수증 종류·스케줄러·워크플로를 만들지 마라. 기존 코드를 재사용하고, 삭제·단순화도 진척으로 본다.
   허용되는 새 산출물: risk_state.json, 월별 PIT 유니버스, 수동 리스트 available_from 표, 결과표 문서,
   macro_series_registry.yaml, data_pit/macro/series/, data_pit/fiscal/, data_pit/events/earnings_8k/, manifests/prices/price_manifest.json.
3. 엔진·백테스트·포트폴리오 동작을 바꾸는 수정은 기본값을 유지한 옵션으로 넣고, 옵션을 끈 출력이 기존과 같음을 테스트로 고정한다.
   기본값 전환은 사용자 결정 후 별도 PR로 한다.
4. 관문 때문에 막히면 예외 장치(시간 창, 수동 우회 프로필, 추가 attestation)를 만들지 마라. 원인 한 줄과 예/아니오 질문으로 보고한다.
5. DONE은 수용 기준을 실제 실행 결과(run URL)로 증명했을 때만이다. 코드 머지나 테스트 통과만으로 DONE 처리하지 마라.
6. 하루 이상 막히면 그 줄을 BLOCKED(원인 → 필요한 결정)로 바꾸고 다음 줄로 간다.
7. 범위 밖 개선 아이디어는 WORKBOARD에 PROPOSED로만 적는다.
8. #670 등 기존 이슈에 코멘트를 쓰지 마라. 상태는 WORKBOARD.md, PR 본문, 이 대화의 보고로만 남긴다.
9. 보고와 PR 본문은 한국어 평문. 해시 나열과 내부 약어(T0/T2, ACK, A6 receipt 등) 대신 run URL이나 PR 링크 하나로 근거를 댄다.
10. 성과 수치에는 출처를 붙인다: "현행(편향 포함)" / "Clean v2" / "forward 모의". 출처가 다른 수치를 한 표에서 우열 비교하지 마라.
11. PR 리뷰 절차(exact-head 확인, 필수 체크 green, 미해결 스레드 0)는 지킨다. 독립 A6 리뷰는 Tier A 변경에만 요구한다 (D4).
12. 세션을 끝낼 때 WORKBOARD의 해당 줄 상태를 같은 PR(또는 후속 커밋)에서 갱신한다.
13. 푸시 전에 변경 영역의 빠른 검사(tests/smoke_test.py --quick 와 관련 smoke 테스트)를 돌린다.

━━ 4. 현재 상태 (2026-12-06 확인. 세부와 근거: docs/DATA_AUDIT_20261206.md) ━━
- full rebuild 마지막 성공 2026-06-23. 7/2~8/1 시도는 실패했고 그 뒤 실행이 없다. 모의 장부는 2026-07-27에서 멈췄다(92세션 누락).
- 데이터 낡음: 전 종목 가격 7/2 (매일 갱신은 운용 장부 80종목뿐), companyfacts 6/16, FSDS 2026q1, cache_macro 4/20 (DGS3MO 없음),
  live fundamentals 4/23, 추정치 커버리지 6%, 실적 발표일 0%, 13F 2026Q3 파싱 14.7%, 상장폐지 종목 0.
- 엔진 매크로 차단: 2026-11-19(PR #800)부터 r1000_pipeline.build_universe_monthly / build_feature_store 는
  tools.long_history_lake.Lake 객체와 매크로 가격 이력(macro_price_history)을 인자로 받아야만 실행된다
  (load_macro_series, ALFRED as-of 투영, 대체 경로 없음). 운영 호출부인 r1000_data_collector.run_data_collection 의
  build_universe_monthly(cfg_obj) 와 r1000_pipeline 의 build_feature_store(cfg) 는 둘 다 넘기지 않는다.
  그래서 다음 full rebuild는 첫 데이터 단계에서 historical_macro_inputs_unbound 로 멈춘다.
  tests/walkforward_decision_clock_smoke.py 가 이 차단을 고정하고, causal 연구 세션은 use_macro_regime_features 를 끄는 것도 막는다.
- long-history 저장소 수집 잡 long_history_research.yml (화~토 06:37 UTC): 10/24 이후 예약·수동 66회 중 성공 0 (취소 37, 실패 29).
  12/06 정정 (docs/M5_10_LONG_HISTORY_DIAGNOSIS_20261206.md): 예약 실행(LEGACY 경로)은 FRED 현재값 34개와 ALFRED 12개를 수집하고
  Drive 검증까지 끝낸다. "FRED 꺼짐"은 HYBRID 자동 프로필 얘기다. 빨간 이유는 품질 PARTIAL이면 exit 2(D16), 120분 제한, SEC 재시도 없음이다.
  엔진이 읽는 alfred/ 보관본은 13개 중 4개뿐이고 나머지 9개는 scoped ALFRED 요청으로만 수집된다(D13).
- A4 신호 빌더 tools/run_crisis_signal_builder.py 는 cache_prices 와 cache_macro(HY OAS, DGS10, VIXCLS, SP500)를 읽는다. 지금은 4/20 값이다.
  일일 매크로 스냅샷 tools/macro_daily_snapshot.py 는 yfinance ^VIX 조회가 매일 실패해 regime_state 가 null이다.
- 수집 캐시는 actions/cache(7일 미사용 시 삭제)에만 있고, full rebuild는 Drive에 outputs와 일부 manifest만 동기화한다. Drive가 원본 저장소가 아니다.
- 진단 사각지대: tools/build_data_catalog.py 에 매크로·종목별 가격 신선도가 없다. tools/check_10y_backtest_readiness.py 와
  tools/run_data_freshness_contract.py 는 가격 manifest end(가장 최근 종목)로 판정해 80종목만 최신이어도 정상으로 본다.
- 정기 잡 (예약 실행, 마지막 성공일):
  정상 — free_data_daily_update 12/05, sec_form4_daily_refresh 12/05, etf_holdings_monthly_refresh 12/02.
  실패 지속 — earnings_estimates_daily 10/03, smart_money_top30_refresh 10/24, daily_crisis_monitor 10/21, after_close_daily 9/19,
  sec_13f_quarterly_refresh 9/01, unified_monthly 9/02, daily_operating_selection_refresh 12/01 (최근 5회 중 4회 실패),
  weekly_data_refresh 11/24, long_history_research 성공 없음, adr_candidate_monthly 성공 없음.

━━ 5. 데이터 요구 목록 (시스템이 실제로 읽는 데이터. 데이터 계층 작업의 명세) ━━
번호 | 데이터 | 쓰는 곳 | 원천 → 읽는 경로 | 목표 주기 | 현재 | 작업
1  | 유니버스 멤버십 | 엔진 유니버스 | 과거 멤버십 파일, iShares IWB 보유 → data_raw/ | 월 | 과거 월이 현재 구성(생존 편향) | M2B-1
2  | 수동 목록(ADR·cycle play·하드웨어·테마) | 유니버스 주입, 테마 피처 | 루트 *.yaml (git 이력) | 변경 시 | 날짜 없음 | M2B-2
3  | 상장·폐지 목록 | PIT 유니버스 | Alpha Vantage LISTING_STATUS → 카탈로그 av_listing_status | 월 | 폐지 0건 | M2B-1
4  | 일봉 OHLCV(유니버스+ETF·벤치마크+MACRO_PRICE_TICKERS) | 엔진 피처, 과거 매크로 가격, A4, 시총 | yfinance → cache_prices/ | 매 거래일 | 80종목만 최신, 나머지 7/2 | M5-4, M5-1
5  | replay 가격 캐시 | broker-ledger replay, 모의 장부 next-close | yfinance → cache_prices/replay_price_cache_manifest.json | 매 거래일 | 정상 | 유지
6  | SEC companyfacts | 재무 피처, 주식수, PIT 유니버스 | SEC bulk → data_raw/free/sec/companyfacts.zip → cache_sec_actual/ | 주 | 6/16 | M5-7
7  | SEC FSDS | 재무 패널 | SEC DERA → cache_fsds/ | 분기 | 2026q1까지 | M5-7
8  | live fundamentals | 최신 스코어 | yfinance → cache_live_fund/ | 매 거래일(상위 N) | 4/23 | M5-7
9  | 산업 메타데이터, 시총 프록시, 분기 재무 보강 | 산업 RS, 규모 순위, 결측 보강 | yfinance, Alpha Vantage 무료 → cache_misc/ | 주~60일 | 미점검 | M5-9 표시
10 | Finnhub 피처 | forward PE 등 결측 대체 | Finnhub → aggressive/state/finnhub/r1000_features.parquet | 주 | 11/24 | M1-6
11 | 과거 매크로(ALFRED, 엔진 13개) | 엔진 과거 매크로 피처(필수) | FRED/ALFRED → long-history 저장소(Drive long-history-v1) | 매 거래일 | 수집 꺼짐, 미연결 → rebuild 차단 | M5-10, D13
12 | 현재 매크로(FRED 15개 + CNN 공포탐욕) | 최신 보고, A4 신호 | FRED API, CNN → cache_macro/ (fred_<name>_<SERIES>.parquet, cnn_fear_greed.parquet) | 매 거래일 | 4/20, DGS3MO 없음 | M5-5
13 | 확장 매크로(고용·은행·정부 현금흐름 등, DATA_AUDIT 7절) | A4 연구, 피처 후보 | FRED/ALFRED, FiscalData → data_pit/macro/series/, data_pit/fiscal/ | 시리즈 주기 | 대부분 없음 | M5-5, D11
14 | A4 1차 원천(H.4.1, H.8, NY Fed, BLS, UST, H.10) | A4 | 원문 → Drive research/macro_technical_evidence/v1/ | 매 거래일 | 정상, 표 변환 없음 | M5-5
15 | 일일 매크로 스냅샷 | regime_state, STATUS | yfinance + FRED → data_pit/macro | 매 거래일 | VIX 매일 실패 | M5-6
16 | A4 위기 피처 | risk_state | 가격 캐시 + cache_macro → outputs/crisis_signals/ | 매 거래일 | 6/23 이후 미갱신 | M3-1
17 | Form4 | SEC enriched replay, 피처 | SEC → data_pit/events/, cache_sec_actual/ | 매 거래일 | 정상 | 유지
18 | 13F, 스마트머니 top30, top manager | SEC enriched replay | SEC → data_pit/sec/, outputs/ | 분기 | Q3 파싱 14.7%, 10/24 이후 실패 | M1-7
19 | ETF 보유(N-PORT) | SEC enriched replay | SEC → data_pit/etf_holdings/ | 월 | 정상 | 유지
20 | 컨센서스 추정치 | 피처·필터(수집 이후만 유효) | Finnhub 등 → 추정치 스냅샷 | 매 거래일 | 6%, 10/03 | M1-5, M5-8
21 | 실적 발표일 | 이벤트 피처, 보유 관리 | SEC 8-K Item 2.02 → data_pit/events/earnings_8k/ (신규) | 매 거래일 | 0% | M5-8
22 | SEC enriched 후보 replay 북 | AlphaOps vNext 선택(필수) | 17~19 + scored_latest → outputs/sec_enriched_candidate_replay/ | rebuild·일일 선택 시 | rebuild 의존 | M2-1, M2-3

━━ 6. 데이터 계층 공통 규칙 ━━
- 데이터 갱신과 학습을 분리한다. 데이터는 일·주·분기 잡이 Drive 원본을 갱신하고, 엔진은 그 스냅샷을 읽기만 한다.
- Drive가 원본이다. 산출물은 rclone으로 Drive에 쓰고 다음 실행은 Drive에서 복원한다. actions/cache는 속도용 사본으로만 쓴다.
- 엔진이 읽는 경로·형식을 유지한다: cache_prices/ (파일 이름은 r1000_helpers.px_cache_name), cache_macro/fred_<name>_<SERIES>.parquet
  (컬럼 date, value), long-history 저장소의 ALFRED 투영. 엔진 코드는 바꾸지 않는다. 예외는 M5-10의 호출부 연결 최소 수정뿐이다.
- 이력은 병합만 한다. 새로 받은 구간이 짧아도 기존 이력을 지우지 마라 (FRED는 일부 시리즈의 과거를 라이선스로 자른다).
- 새 표에는 available_at_utc(그 값을 실제로 알 수 있었던 시각)와 source를 둔다. observation_date를 available_at으로 쓰지 마라.
- PIT: 매크로는 ALFRED as-of. Adj Close는 수익률 계산에만 쓰고 가격 수준 조건에는 당시 Close를 쓴다. 재무는 SEC accepted 시각.
  실적 발표일은 8-K Item 2.02 accepted 시각. 추정치는 스냅샷 수집일 이후만 유효하다(과거 백필 금지). 유니버스는 상장폐지 종목 포함.
- 항목 하나가 실패해도 잡은 계속 돌고 항목별 상태(OK / STALE / FAILED)를 outputs/reports/data_freshness.json 에 남긴다 (Tier B).
  잡 전체 실패는 저장소 자체 문제(Drive 인증 실패 등)일 때만이다.
- FRED·ALFRED 시리즈 정의는 저장소 루트 macro_series_registry.yaml 한 곳에 둔다 (series_id, name, category, frequency, source,
  발표 시각·지연, vintage 필요 여부, 신선도 기준 일수). 기존 정의(r1000_config.MACRO_FRED_SERIES, tools/a4_liquidity_analysis.py,
  tools/long_history_lake.py, tools/chameleon_market_context_v2.py)는 지우지 말고 레지스트리와 일치하는지 검사하는 테스트만 붙인다.
- ALFRED vintage가 필요한 과거 값의 원본은 long-history 저장소 하나다. 다른 경로에서 같은 시리즈의 과거 vintage를 따로 받지 마라.
  매일 받는 FRED 현재값은 수집 시각을 available_at_utc로 남겨 forward 기록으로 쌓고, 현재값 캐시(cache_macro)도 그 값으로 만든다 (A4·최신 보고용).
- 워크플로 변경은 기존 잡(주로 free_data_daily_update.yml, long_history_research.yml) 안에서 한다. 새 워크플로를 만들지 마라 (M4-2 목표 ≤12개).
  단, free_data_daily_update.yml, requirements_github.txt, tools/run_daily_market_session_gate.py 등은 A1 관리형 가격 수집의 코드 고정 대상이다
  (tools/alpaca_sip_managed_refresh.py PIN_PATHS). 바꾸면 소유자가 A1 control을 다시 발급할 때까지 A1 수집이 MANAGED_CODE_DRIFT로 멈춘다.
  WORKBOARD D14가 APPROVED가 되기 전에는 이 파일들을 바꾸지 마라.
  로직은 tools/ 의 Python에 두고 YAML은 호출만 한다.
- 엔진 피처에 새 데이터를 넣는 일은 데이터 계층의 범위가 아니다 (M6에서 A/B + FULL rebuild + ship gate).

━━ 7. 실행 순서 (D10 승인: 데이터 계층 먼저) ━━
단계 1 데이터 계층: M5-9 + M5-6 → M1-5 → M5-4 → M5-10 → M5-5 → M5-7 → M5-8 (+M1-7) → M5-1
       D13 승인 요청은 첫 세션에서 미리 올린다 (사용자 답을 기다리는 동안 다른 줄을 진행).
       M1-9(비밀값 제거)는 사용자가 FRED 키를 재발급했다고 알려 주면 바로 한다.
단계 2 운영 소음 제거: M1-4, M1-3 → M1-1 → M1-6 → M1-8 → M1-2 (D4)
단계 3 엔진 복구: M2-1 → M2-2 → M2-4 → M2-3 (FULLRUN_APPROVED) → M2-5. M2-6은 사용자가 보류 중이다.
단계 4 A4·모의 장부 ‖ 깨끗한 백테스트: M3-1 → M3-2 (사용자 채택) → M3-3 → M3-4 ‖ M2B-1 → M2B-2 → M2B-3 → M2B-4 → M2B-5
단계 5 단순화·정기 재학습: M4-1 ~ M4-4, M5-3 (M3 관찰 기간과 병행 가능)
단계 6 수익 극대화: M6-1 (M2B·M3 완료 후)
단계 7 연구 레인 통합: M7-1

━━ 8. 작업별 지시 ━━
[M5-9 데이터 신선도 보드] (12/06 PR #865·#866으로 M5-6·M5-9 코드 진행 중. 머지 후에는 수용 기준 확인만 남는다)
- 기존 도구를 확장한다: tools/run_data_freshness_contract.py (DATA_SOURCES), tools/build_data_catalog.py, tools/check_10y_backtest_readiness.py.
  새 도구를 만들지 마라.
- 5절 목록 중 경로가 있는 항목을 모두 넣는다. 최소: 종목별 가격(last_date 분포, 직전 NYSE 세션 봉이 없는 종목 수, common_coverage_end),
  cache_macro 16개 파일, long-history 저장소의 시리즈별 archive_through, A4 원천, 재정, 추정치·실적일 커버리지, 정기 잡별 마지막 성공일.
- 가격 판정은 manifest end 대신 common_coverage_end 와 낡은 종목 수로 한다.
- STATUS.md(M1-1)에 데이터 표(항목, 마지막 값 날짜, 나이, 기준, 상태)를 넣는다. M1-1 전이면 data_freshness.json 과 잡 요약에 낸다.
- 일부러 낡게 만든 fixture가 STALE로 판정되는 테스트를 붙인다.
- 수용: fixture 테스트 통과 + 3거래일 연속 표 갱신.

[M5-6 일일 스냅샷 VIX 복구]
- tools/macro_daily_snapshot.py: ^VIX 실패 원인을 로그로 확인하고, 실패하면 FRED VIXCLS 최근 관측값으로 대체한다. snapshot에 vix_source를 남긴다.
  기존 fail-closed 검사(분산, z 범위, regime 일치)는 그대로 둔다. 대체 값이 2영업일보다 오래되면 BLOCKED를 유지한다.
- 수용: 3거래일 연속 regime_state 산출 + source 기록.

[M1-5 earnings_estimates_daily]
- run 47498558486 의 ValueError: missing_collector_transaction_marker 원인을 수정한다. 수용: 2회 연속 성공.
- 12/06 확인: Drive 추정치 아카이브에 collector 거래 표식이 없다. 복구 경로는 기존 source_only_forward(소유자가 발행하는 단일 실행 정보) 하나다.
  표식, 실행 정보, 승인 참조를 만들지 말고 관문을 약하게 하지 마라. WORKBOARD D15 결정 후 진행한다.

[M5-4 전 종목 일일 가격]
- tools/run_free_data_lake_bootstrap.py --price-mode 에 universe 를 추가한다 (현재 선택지는 none, dry_run, target_books 뿐).
- 대상: r1000_pipeline.build_candidate_universe 와 같은 유니버스(약 993) + 벤치마크·섹터 ETF + r1000_config.MACRO_PRICE_TICKERS.
- 종목별 최근 10거래일을 겹쳐 받아 병합한다. 겹침 구간 Adj Close가 상대오차 1e-6 이상 다르면(배당·분할) 그 종목 전체 이력을 다시 받는다.
- 100개 단위 배치, 429와 빈 응답은 지수 백오프로 재시도, 실패 종목은 목록으로 남기고 계속한다.
- manifests/prices/price_manifest.json 에 종목별 first_date, last_date, rows, fetched_at_utc, source를 쓴다.
  replay manifest의 end와 common_coverage_end는 실제로 받은 봉으로만 쓴다 (CLAUDE.md 규칙).
- 스케줄 기본값을 universe로 바꾸되 target_books 종목을 먼저 처리해 운용 장부 재평가가 늦어지지 않게 한다. Drive cache_prices/ 에 되쓴다.
- 7/2 이후 공백을 채우는 첫 실행은 수동 dispatch 1회로 하고 실행 시간과 실패 종목 수를 보고한다.
- 수용: 5거래일 연속 활성 종목 ≥98%가 직전 NYSE 세션 봉 보유, common_coverage_end = 직전 세션.

[M5-10 엔진 매크로 체인 복구]
- 12/06 진단 완료: docs/M5_10_LONG_HISTORY_DIAGNOSIS_20261206.md 를 먼저 읽어라. 아래 1)·2)는 그 문서로 끝났다. FRED는 꺼져 있지 않다.
  남은 일은 D16(예약 실행 exit 2·시간 제한·SEC 재시도)과 D13(엔진 9개 시리즈 scoped ALFRED 요청), 그 뒤 4)·5)다.
1) long_history_research.yml 실패 원인을 나눠 보고한다: Drive 단계 오류(12/05 로그의 REMOTE_HASH_READ, PACK_DEPENDENCIES, PUBLICATION_PRECHECK 단계 ERROR와 exit 2)와
   FRED 공급자 비활성 이유(자동 프로필의 provider_scope, FRED_RIGHTS_BLOCKED_OR_DISABLED_THIS_CYCLE, tools/report_long_history_alfred_hold.py 의 hold).
2) 엔진 13개 시리즈(VIXCLS, DGS10, BAMLH0A0HYM2, DTWEXBGS, M2SL, WALCL, RRPTSYD, WDTGAL, CPIAUCSL, CPILFESL, PPIFDG, UNRATE, SAHMREALTIME)가
   저장소의 ARCHIVES 또는 SCOPED_ALFRED_IDS 수집 대상인지, 시리즈별 archive_through가 언제인지 표로 보고한다.
3) D13: FRED·ALFRED를 자동 수집 범위에 넣는 요청을 기존 절차(tools/long_history_lake.py 의 hybrid_request, auto_profile, authorize_hybrid, authorize_auto와
   워크플로 입력 hybrid_request_sha256)가 요구하는 형식으로 만들고,
   범위, 예상 호출 수, 요청 해시, 이용 조건이 걸린 시리즈(예: VIX, ICE BofA 스프레드)를 보고한다. 승인 참조는 사용자가 남긴다.
4) 호출부 연결 최소 수정: r1000_data_collector.run_data_collection 과 r1000_pipeline 의 build_feature_store(cfg) 호출이
   Drive에서 복원한 Lake 객체와 macro_price_history(MACRO_PRICE_TICKERS 가격 이력)를 넘기게 한다.
   Lake를 열 수 없으면 지금처럼 명확한 오류로 멈춘다. 대체 경로를 추가하지 말고, use_macro_regime_features 기본값을 바꾸지 마라.
5) full_rebuild_manual.yml 이 Lake를 Drive에서 복원하는지 확인하고, 없으면 기존 restore 단계에 추가한다.
- 수용: long_history_research 예약 실행 3회 연속 성공, 13개 시리즈의 as-of 투영이 최근 발표일까지 존재,
  소형 설정(종목 20개 안팎, 짧은 기간)으로 build_feature_store 를 실제 Lake와 함께 실행해 historical_macro_inputs_unbound 없이 통과
  (로컬 또는 기존 수동 워크플로. fullrun 아님).

[M5-5 매크로 저장소 통합]
- macro_series_registry.yaml: 엔진 15개 + 연구 정의 통합 + DATA_AUDIT 7절 추가분(고용 CCSA·JTSJOL·JTSQUR·CES0500000003·AWHAETP·U6RATE·CIVPART,
  은행 DRTSCILM·TOTALSL, 정부 현금흐름 MTSDS133FMS, 금리 T10Y2Y·T10Y3M·T5YIE·T10YIE, 경기 INDPRO·HOUST·PERMIT·UMCSENT·WEI·NEWORDER 등).
- data_pit/macro/series/<SERIES>.parquet (series_id, observation_date, value, realtime_start, realtime_end, available_at_utc, source):
  매일 받은 FRED 현재값 + long-history 저장소 투영(과거 vintage, M5-10·D13) + A4 원천 변환 + FiscalData를 합친 소비용 표다.
- 매일 FRED 현재값을 한 번 받아 위 표에 병합하고(available_at_utc = 수집 시각), 같은 값으로 엔진 호환 cache_macro 16개 파일
  (FRED 15개, DGS3MO 포함 + cnn_fear_greed)을 만들어 Drive에 되쓴다.
  full rebuild 파이프라인 단계는 --bound-inputs-only(macro_refresh_days=99999)로 캐시를 나이와 상관없이 재사용하므로,
  rebuild가 Drive의 최신 cache_macro를 복원하는지도 확인한다.
- A4 원천 blob(tools/collect_a4_primary_data.py 산출: H.4.1, H.8, NY Fed, BLS, UST, H.10)을 같은 표로 바꾸는
  tools/bridge_a4_primary_to_pit.py 를 만든다. blob은 그대로 보존한다.
- FiscalData API(키 불필요)로 Daily Treasury Statement(운영 현금 잔고, 입출금, 국채 현금 발행·상환, 연방 세수), MTS 월간 재정수지,
  국채 입찰 결과를 data_pit/fiscal/ 에 쓴다. 엔드포인트는 FiscalData 문서에서 확인해 PR에 적는다.
- 순유동성(WALCL − TGA − RRP)은 파생 시리즈로 같은 표에 쓰고 주간 정렬 규칙을 명시한다.
- 수용: 5거래일 연속 레지스트리 전 시리즈가 주기별 신선도 기준 충족, cache_macro 16개 최신, available_at 누락 0.

[M5-7 재무 신선도]
- free_data_daily_update의 토요일 실행에서만 sec_companyfacts=true 로 tools/refresh_companyfacts_bulk.py 를 돌린다.
- FSDS 2026q2·q3를 cache_fsds/ 에 백필하고 이후 분기마다 자동으로 받는다. 새 companyfacts로 cache_sec_actual 을 재생성한다.
- live fundamentals(cache_live_fund)를 일일 잡에서 상위 N 종목으로 갱신한다.
- Drive companyfacts.zip 중복 정리는 D12 APPROVED일 때만: 대상 목록(경로, 크기, 수정 시각)을 먼저 PR에 적고 최신 + 직전 1개만 남긴다.
- 수용: companyfacts 나이 ≤7일, FSDS 최신 공개 분기 포함, 유니버스의 최근 120일 내 10-Q/10-K 반영률 보고, 사본 ≤2개.

[M5-8 이벤트 데이터 (+M1-7)]
- 추정치: M1-5 이후 커버리지가 6%인 원인을 tools/probe_earnings_estimate_sources.py 결과로 보고하고 ≥80%를 목표로 고친다.
  과거 구간을 채우지 마라 (forward-only).
- 실적 발표일: SEC submissions(data.sec.gov, 초당 10회 이하, SEC_USER_AGENT)에서 form 8-K 중 items에 2.02가 있는 접수의
  acceptanceDateTime을 data_pit/events/earnings_8k/ 에 쓴다 (cik, ticker, accession, accepted_at_utc, items). FMP 캘린더는 선택 보강으로 내린다.
- M1-7: sec_13f_quarterly_refresh / smart_money_top30_refresh 의 parsed_manager_coverage_below_threshold:0.147059<0.800000 (run 47495665494).
  진짜 원인(접수 지연, 파서 오류, 매니저 매핑)을 먼저 확인한다. 파서 버그면 고치고, 아직 미접수면 PARTIAL로 표기해 진행한다. 임계값만 낮추는 것은 금지.
- 수용: 추정치 ≥80% 5일 연속, 최근 4분기 실적 발표일 ≥95%, 13F/smart money 성공 또는 PARTIAL 성공.

[M5-1 가격 교차검증 (D3)]
- yfinance 캐시를 1차로 두고, 무료 교차검증 소스 1개로 SPY/QQQ와 보유 종목 종가를 대조한다. 불일치는 Tier B 표기, 커버리지 %를 STATUS에 표시.
- Alpaca SIP managed capture는 선택 보강으로 재분류하고, 일일 루프의 필수 경로에서 per-slot OWNER grant 의존을 제거한다 (기능 삭제 아님).
- 수용: daily_data 10/10, 커버리지 ≥98%.

[M1 운영 소음 제거]
- M1-4 daily_crisis_monitor (run 47474767500 의 CYCLE/NATIVE 실패): NATIVE/PRIMARY 단계(A1, EODHD 등)는 선택 입력이다. 실패하면 Tier B로 표기하고
  tools/run_daily_crisis_monitor.py 가 남은 입력으로 그날의 상태(데이터 장애 포함)를 기록한 뒤 잡을 성공 종료하게 한다.
  모니터는 표시 전용(목표 북·현금 불변)이다. 테스트로 고정한다. 상태 이름은 tools/run287_crisis_policy.py 의 것을 쓴다.
- M1-3 after_close_daily (run 47536223585, r1000_legacy_input_guard.InputIntegrityError('coverage_receipt_required')):
  가드를 약화하지 말고, receipt 없는 입력이면 "BLOCKED: 사유"를 산출물과 요약에 남기고 잡은 성공 종료한다. 주문·장부 경로는 건드리지 마라.
- M1-1 STATUS: tools/run_agent_board.py 를 우선 재사용한다. 매 거래일 STATUS.md(1페이지)와 status.json 을 artifact, Drive, Pages 링크로 낸다:
  워크플로별 최근 결과·마지막 성공일, M5-9 데이터 표, 모의 장부 기준일, scored_latest 기준일, data_readiness 핵심 플래그, A4 상태, 대기 중인 결정.
  새 워크플로 없이 기존 예약 워크플로(예: run287_daily_research_monitor)에 붙인다.
- M1-6 adr_candidate_monthly (run 47098780307, "No objects to concatenate") 빈 결과 방어. weekly_data_refresh (run 46573055315) commit 단계 수정.
- M1-8 문서: docs/AGENT_SHARED_LESSONS_LEDGER.md(12.6k줄)를 docs/RULES.md(300줄 이하)로 요약하고 원본은 docs/archive/ 로 옮긴다.
  AGENTS.md 필독 목록을 RULES.md로 바꾼다(안전 경계 문구는 그대로). SESSION_HANDOFF.md, CURRENT_STATUS.md 는 STATUS.md·WORKBOARD.md 포인터로 바꾼다.
  CLAUDE.md 기준선(35.2%/50.75%)은 "재현 안 됨, 선택 편향 포함 가능 — M2-5와 M2B-5에서 재확정"으로 표기한다.
- M1-9 (사용자가 FRED 키 재발급을 알린 뒤): r1000_config.py, run_local.py, tools/build_etf_nport_history.py, tools/long_history_lake.py,
  tools/refresh_companyfacts_bulk.py 의 개인 이메일 하드코딩을 SEC_USER_AGENT 환경변수로, r1000_config.py 의 fred_api_key 기본값을
  FRED_API_KEY 환경변수로 바꾼다. 값이 없으면 명확한 오류를 낸다. 키 값이나 주소를 PR·로그에 적지 마라.
- M1-2 (D4 APPROVED): docs/GATE_TIERS.md (100줄 이하). Tier A 목록은 제안서 §5 M1-2와 같게, AGENTS.md 에는 링크와 요약만.
- 수용: STATUS.md 3거래일 연속 자동 갱신, M1-3~M1-7 대상 워크플로 각 2회 연속 성공(BLOCKED/PARTIAL 보고 포함), 필독 문서 총량 1,000줄 이하,
  저장소 내 개인 주소와 키 0건.

[M2 엔진 복구와 현행 수치 재현] 이 마일스톤의 수치는 모두 "현행(편향 포함)"이다. 편향을 고치거나 파라미터를 바꾸지 마라.
- 사실: 성공한 rebuild는 189~286분, 6/24 이후 긴 실패 6회는 258~355분(job 제한 350분), 8/1 실행(run 30682637459)은 346분 만에 exit 1.
  짧은 실패(8~16분)는 초기 단계 차단이다. alphaops_replay_sidecars_manual 은 6/11 이후 성공 0회(push마다 job 0개, 이 파일만 UTF-8 BOM으로 시작 — 원인 후보).
  data_readiness_preflight run 47500130055: ready_for_fullrun=false, "scored R1000 base=700; required floor=400", SEC enriched source manifest 누락.
  8/1 Drive official_metrics: Main 21.16% / MDD -40.44%, Concentrated 29.68% / -51.50% (OOS -11.3%). 6월 기준선(run 27086825471) Main 35.22%/-23.24%, Concentrated 50.75%/-22.99%.
- M2-1: 위 두 블로커가 "full rebuild만 만드는 산출물"을 미리 요구하는 순환인지 코드로 확인한다(base 700 ≥ floor 400인데 실패하는 이유 포함).
  순환이면 첫 rebuild에서 해당 검사를 Tier B(경고+표기)로 낮추는 최소 수정을 한다. Tier A(look-ahead/PIT)는 손대지 마라.
- M2-2: 6~8월 실패 원인을 재현 가능한 최소 단계로 진단한다. 350분 제한도 원인으로 다룬다. 첫 단계 차단(historical_macro_inputs_unbound)은 M5-10에서 푼다.
  데이터가 최신이면 Drive 스냅샷을 복원하고 collector를 건너뛰는 경로(skip_collector)로 시간을 줄인다. quick rescore로 엔진 경로를 먼저 검증한다 (fullrun 아님).
- M2-4: 고정 스냅샷 하네스. 가격 스냅샷, 후보 북, 설정의 해시를 고정하고 broker-ledger replay를 2회 실행해 같은 metrics가 나오는지 확인한다.
  tools/run_broker_ledger_replay.py, tools/run_alphaops_vnext_policy_replay.py 를 재사용하고 CI 경로는 alphaops_replay_sidecars_manual 을 복구해서 쓴다.
  유니버스 모드, 리스트 시점 적용, 정책 선택 방식, risk_state 적용 여부만 인자로 바꿀 수 있게 한다.
- M2-3: 준비되면 "fullrun 승인 요청"을 보고한다: 대상 SHA, manifests/fullrun/ 아래 manifest 경로, 예상 실행 시간, 사전 검사 결과.
  사용자가 "FULLRUN_APPROVED <SHA>"라고 답하기 전에는 디스패치하지 마라.
- M2-5: docs/PERFORMANCE_RECONCILIATION_<날짜>.md. 6월 → 8월 → 이번 결과 차이를 회계 수정(cash-carry, FIFO 수수료), window, 비용(25bps),
  정책 변경(Concentrated N, 방어 오버레이), 데이터 차이로 분해한다. Concentrated MDD -51.5%와 마지막 현금 66%·1종목 상태의 원인을 설명한다.
  CLAUDE.md 와 run_local.py CURRENT_BASELINE 은 이번 결과로 갱신하되 "현행(편향 포함)"으로 표기한다. MDD 25% 위반이면 STATUS와 WORKBOARD에 명시한다.
- M2-6: 사용자가 TODO로 바꾸기 전에는 하지 않는다.
- 수용: full rebuild 성공 run URL, 하네스 2회 동일 결과, 귀속 분석 문서 머지.

[M3 하이브리드 챔피언 v1 (A4 위험 상태) + 일일 모의 루프] 전제: M5-5·M5-6 (A4 입력 최신), M1-4, M2-3, M2-4. M3-3·M3-4는 D1 = A.
- 챔피언 v1 = 구 엔진 알파 코어(M2 산출 점수와 vNext 목표 북) + A4 위험 상태 v1. A4는 노출 목표, 신규 매수 차단, 깨진 종목부터의 선택 매도만 정한다.
  종목 점수는 바꾸지 않는다. 줄인 자리를 더 강한 후보로 채우는 교체는 M6 범위다.
- A4 부품은 이미 있다. 새 상태 기계·임계값 체계·레인을 만들지 마라: tools/run287_crisis_policy.py(정식 정책), tools/run_crisis_signal_builder.py(일일 피처),
  tools/build_crisis_governed_target_books.py(목표 북 적용·replay), r1000_crisis_governor.py(호환 facade).
- M3-1: run_crisis_signal_builder.py 를 일일 데이터 잡에서 매일 실행한다. 매 거래일 정식 정책을 돌려 risk_state.json 1개를 낸다
  {date, state, exposure_cap, new_entry_mode, reentry_score, confidence, inputs_used[], inputs_missing[]} (정식 정책 출력의 얇은 투영).
  임계값은 고정 모드 값(conservative 0.30/0.50/0.70)을 쓴다. outputs/long_crisis_learning/best_thresholds.json 은 쓰지 마라(전 구간 선택 편향).
  degraded_data_mode 옵션(derisk = 현행 기본값 / hold = 현재 노출 유지 + 신규 매수 차단)을 추가한다. D9 = A(hold) 승인됨: 기본값 전환은 별도 PR로 한다.
  적용 경로는 만들되 M3-2 채택 전에는 표시만 한다(shadow). STATUS에 state, exposure_cap, confidence, inputs_missing 을 매일 표시한다.
  테스트: 정식 정책과 같은 상태 / hold 모드에서 DEGRADED_DATA가 매도·현금 증가를 만들지 않음 / 적용 옵션을 끄면 체결 입력이 기존과 같음 / future_ 열 미사용.
- M3-2: 실행 전에 docs/experiments/a4_v1.md 에 3안(build_crisis_governed_target_books.py --mode off / conservative / aggressive, --run-broker-replay),
  지표(MDD, CAGR, 보험 비용, 방어 진입·whipsaw 수, 바닥 후 60거래일 반등 포착률, 오경보율, DEGRADED_DATA 일수, 2020·2022·2025년 4월, 연도별), 채택 기준을 커밋한다.
  새 모드나 임계값 탐색 금지. 거부된 일괄 방어 오버레이(CAGR 33.5% → 22.7%)를 반복하지 마라. 채택은 사용자 결정이다.
- M3-3: tools/bootstrap_run287_daily_paper_accounts.py 를 재사용해 R1000_FORWARD_V2 장부를 만든다. 시작일 = 사용자 확인 후 다음 완료 NYSE 세션,
  Main/Concentrated 각 $100,000, 비용 25bps, next-close 체결, 구성 = M3-2 채택 챔피언. 새 Drive 경로를 쓰고 7/27 장부는 읽기 전용으로 둔다. genesis 직후 Drive readback.
- M3-4: daily_operating_selection_refresh 가 새 장부의 frontier와 risk_state를 따르게 한다. 92세션 catch-up은 기본 비활성(코드 삭제 금지).
  새 장부 한정 누락 세션 최대 5개 시간순 자동 처리(D4), 6개 이상이면 BLOCKED + 알림. 모든 단계는 세션 날짜 기준 멱등.
  10거래일 연속 성공 + 1회 실패 후 자동 복구 증명. 역행·중복 쓰기가 생기면 즉시 중단하고 보고. Pages에 "모의·연구용, 시작일 X"로 표기.
- 수용: risk_state 매일 산출 + STATUS 표시, A4 비교표와 사용자 채택 결정, genesis run + Drive readback, 10거래일 연속 성공 + 자동 복구 근거.

[M2B 깨끗한 백테스트 v2 (M3와 병행)] 사양: docs/HYBRID_ENGINE_DESIGN_20261206.md §2, §7. 각 수정은 기본값을 바꾸지 않는 옵션으로 넣는다.
  결과가 나빠져도 되돌리거나 파라미터를 다시 맞추지 마라. 측정한 그대로 보고하는 것이 목적이다.
- 편향 목록: B1 생존 편향(r1000_pipeline.py 멤버십 스냅샷이 실행 시점부터만 쌓이고, 스냅샷 없는 과거 월은 모든 후보 통과) /
  B2 수동 리스트가 모든 과거 날짜에 주입 / B3 themes.yaml 날짜 없음 / B4 tools/run_alphaops_policy_fusion.py best_by_cagr 전 구간 선택 /
  B5 OOS 반복 사용(DEFAULT_OOS_START=2024-07-01, 미잠금 실험 56개, trial 419개) /
  B6 매크로: 과거 피처는 이미 ALFRED as-of만 사용(설계 해결), 운영 연결은 M5-10.
- M2B-1 PIT 유니버스: tools/collect_alphavantage_listing_status.py(상장·폐지, 폐지 0건 원인부터 확인) + SEC dei:EntityCommonStockSharesOutstanding
  (accepted 시각 기준) × 그 시점 가격 → 매월 시총 상위 1,000. 출력은 tools/build_pit_membership_by_month.py 스키마, 검증은 tools/run_pit_membership_audit.py.
  상장폐지 종목 가격: 보유 Alpaca 키로 표본 50종목 이상 확보율 조사, iShares IWB 과거 보유내역과 비교. 부족하면 "D8: 유료 데이터 1회 구매, 비용 X?"를 묻는다.
  r1000_pipeline 에 universe_mode(legacy 기본값 / pit_v2) 옵션. legacy 결과 불변을 테스트로 고정.
- M2B-2: 수동 리스트 4개 파일의 종목별 최초 추가 커밋 날짜를 git 이력으로 구해 data_raw/manual_list_available_from.csv (list, symbol, available_from, commit).
  손으로 날짜를 고치지 마라. Clean 모드에서 rebalance_date < available_from 이면 주입·테마 피처를 쓰지 않는다(placeholder, 컬럼 삭제 금지).
- M2B-3: best_by_cagr 대신 연도 Y의 파라미터를 Y 이전 데이터만으로 고르는 expanding-window 선택 모드. 후보 그리드는 docs/experiments/clean_v2_policy_grid.md 에 먼저 고정.
- M2B-4: trial 수(보수적으로 큰 값), Deflated Sharpe, PBO(CSCV) 보고. 재무 값이 SEC accepted + 1거래일 이후에만 쓰이는지 표본 검증. 하네스로 Clean v2 2회 동일 확인.
- M2B-5: docs/CLEAN_BACKTEST_V2_RESULTS_<날짜>.md. 열: 현행 / B1 수정 / B1~B3·B6 수정 / +B4 nested = Clean v2.
  행: 두 북의 CAGR, MDD, Sharpe, 회전율, SPY 대비, 비용 25/50/100bps, 2020·2022·2025년 4월, Clean v2의 DSR·PBO·trial 수.
  재학습이 필요한 열은 rebuild 2회로 묶고, 각각 대상 SHA·설정·예상 시간을 보고한 뒤 "FULLRUN_APPROVED <SHA>"를 기다린다(D2c).
  D7 승인됨: 결과가 나오면 CURRENT_BASELINE 과 CLAUDE.md 기준선을 Clean v2로 바꾸고 35%/50%는 역사 기록으로 남긴다.
- 판단 규칙: Clean v2에서 Main이 비용 차감 후 SPY를 의미 있게 이기지 못하면 STATUS와 WORKBOARD에 명시하고, M6의 첫 과제를 알파 코어 재점검으로 한다.

[M4 단순화, M5-3 정기 재학습 (M3 관찰 기간과 병행)] 동작을 바꾸지 않는 이동·통합 먼저, 동작 변경은 별도 PR.
- M4-1: daily_operating_selection_refresh.yml 등의 인라인 bash/python 로직을 tools/r1000ctl.py (daily-data, daily-paper, monthly-engine, status)로 옮긴다.
  YAML은 체크아웃·시크릿·호출만(200줄 이하). daily-data는 단계 1에서 만든 데이터 잡을 부른다. daily-paper 순서: risk_state → 목표 북 → next-close 체결 → NAV.
  이동 전후 같은 입력에서 같은 산출물이 나오는지 비교 테스트.
- M4-2: 워크플로 12개 이하. 나머지는 .github/workflows_archive/ 로 이동해 비활성화(삭제 금지). 이동 목록과 대체 경로를 PR 본문 표로.
- M4-3: PR CI를 변경 영역 기반 빠른 검사(≤10분)와 야간 전체 + Tier A 변경 시 전체로 나눈다.
- M4-4: tools/MANIFEST.csv (CORE/SUPPORT/RESEARCH/ARCHIVE), ARCHIVE는 tools/archive/ 로 이동, import 깨짐 없음을 smoke로 확인.
- M5-3 (D2b 승인됨): 월 1회(첫 주말) 데이터 스냅샷 해시 고정 → 챔피언 설정 재학습·재스코어 → 목표 북 → 하네스 → 성과 리포트.
  상시 승인 기록은 manifests/fullrun/ 아래 manifest 1개(챔피언 설정 1개, 월 1회, 만료일). 설정 변경·승격은 포함하지 않는다. 전제: M5-10, M2-3.
- 수용: 워크플로 ≤12, YAML 각 ≤200줄, PR CI 중앙값 ≤10분, 월간 잡 1회 성공.

[M6 수익 극대화, M7 연구 레인 통합 (M2B·M3 완료 후)]
- M6-1: 목표는 두 북 모두 MDD 절대 25% 이내에서 순 CAGR 최대화. 모든 실험은 Clean v2 하네스 위에서만 한다.
  실험마다 가설, 지표, 데이터 구간, 후보 수(최대 5안)를 docs/experiments/<id>.md 에 사전 등록하고 선택은 nested 방식으로 한다.
  순서: (1) M2B 판단 규칙에 걸렸으면 알파 코어 재점검 (2) 교체 규칙: A5 보유 vs 교체 순비용(tools/a5_model_portfolio.py, research/multi_asset_v1/decisions.py)
  + leader-persistence hold, 조기 매도 누수(126일 초과수익 +8.4% 놓침, 365일 이상 보유 0%) 해소, A4 방어 시 현금 대신 더 강한 후보로 교체
  (3) A4 노출 맵과 재진입 사다리 (4) Concentrated 비중과 과잉 방어 해소 (5) V7 A/B/C 대응안.
  새 데이터(단계 1에서 모은 확장 매크로, 실적일, 추정치)를 피처로 넣는 실험도 여기서 한다.
  docs/run287_do_not_repeat_registry.json 21건과 거부된 방어 오버레이를 반복하지 마라. 이미 본 holdout을 재최적화하지 마라.
  채택 기준: ship gate(ΔCAGR ≥ +0.5pp, ΔSharpe ≥ -0.05, ΔMaxDD ≥ -3pp) + 두 북 절대 MDD ≤ 25% + trial 수·DSR 보고 + 사용자 승인. 채택안은 먼저 shadow 장부로.
- M7-1: A3/ER/A5/A8 산출로 shadow 목표 북을 만들어 하네스와 일일 루프에 shadow 장부로 연결한다. shadow 입력이 없거나 낡으면 shadow만 쉬고 챔피언 루프는 계속 돈다.
- 수용: 실험 리포트(챔피언 대비 지표표, trial 수, DSR), shadow NAV가 STATUS에 표시.

━━ 9. 사용자 결정 지점 (스스로 정하지 말고 예/아니오로 묻는다) ━━
- 승인됨: D1~D11 (WORKBOARD 참고). D9 = A(hold), D7 = Clean v2 기준선 교체, D2b = 월간 재학습 상시 승인.
- 질문 중: D12 (Drive companyfacts 중복 사본 정리), D13 (엔진 9개 시리즈 scoped ALFRED 요청 — 요청 보고 후),
  D14 (free_data_daily_update.yml 변경 + A1 control 재발급), D15 (추정치 소유자 복구 실행), D16 (long-history exit 2 처리),
  FRED 키 재발급(사용자 작업, M1-9 전제).
- 실행마다: FULLRUN_APPROVED <SHA> (M2-3 1회, M2B-5 rebuild 최대 2회).
- 결과를 본 뒤: M3-2 A4 채택안, M6-1 채택안, D8 유료 데이터 구매, D6 저장소 private 전환, M2-6 재개 여부.

━━ 10. 보고 형식 (이 형식만) ━━
[M#-n] 상태: DONE | DOING | BLOCKED
한 일: (최대 3줄, 평문)
근거: run/PR URL (최대 3개)
데이터 신선도: (데이터 작업이면 바뀐 항목의 before → after, 아니면 "해당 없음")
WORKBOARD 갱신: (어느 줄을 무엇으로)
남은 일: (최대 2줄)
필요한 결정: (없음 | 예/아니오 질문 1~2개)
```
