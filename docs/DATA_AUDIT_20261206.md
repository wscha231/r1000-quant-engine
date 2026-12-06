# 데이터 점검 보고서와 수정 계획 (2026-12-06)

> 요청: 학습과 종목 선정에 필요한 데이터(매크로: 고용·은행·정부 현금흐름, 800~900종목 OHLCV 과거 기록, 재무제표 등)가 Google Drive에 있는지, 무엇이 빠졌는지 점검하고 수집·저장·자동 갱신을 고친다.
> 범위: 점검과 계획 문서. 워크플로 실행·fullrun·Drive 파일 삭제는 하지 않았다. 키 값과 개인 주소는 적지 않는다.
> 실행 재개점은 #448→#670이며 WORKBOARD M5-4~M5-10은 보조 목록이다. 기존 Source·A4·MCK 원본은 최신 #670에서 재사용한다. 이 표의 legacy 캐시 관측을 전체 시스템의 데이터 부재로 해석하지 않는다.
> 12/06 V11 재검토: 실제 원문 승인·권리·PIT·신선도·hash 실패는 영향받는 소비를 차단한다. 아래 관측값은 Claude의 경로별 진단을 보존한 것이며 이 문서 수정만으로 현재 Drive 재검증이나 수집 승인이 생기지 않는다.
> 12/06 3차 정정: 예약 `long_history_research`는 LEGACY 경로로 FRED 현재값 34개와 ALFRED 12개를 수집하고 있다. "FRED 공급자가 꺼져 있다"는 3.2·3.8절 서술은 HYBRID 자동 프로필에만 맞는다. 엔진이 못 읽는 것은 scoped 요청 전용 9개 시리즈다. 상세는 `docs/M5_10_LONG_HISTORY_DIAGNOSIS_20261206.md`.
> 12/06 2차 보강: 엔진 매크로 경로를 코드로 다시 추적해 3.2를 고쳤고(과거 피처는 long-history 저장소 필수, 현재 미연결), 정기 잡 상태(3.8)와 시스템 데이터 요구 목록(10절)을 더했다.

## 1. 요약

- 데이터는 대부분 **있다**. 문제는 **낡음**과 **연결 끊김**이다.
- **가격**: 유니버스 993종목의 OHLCV는 2016-01-04부터 있다. 그러나 매일 갱신되는 것은 운용 장부 80종목뿐이고, 나머지 약 967개 파일은 7월 초에서 멈췄다 (공통 커버리지 끝 2026-07-02, 약 5개월 공백). 상장폐지 종목은 0개다.
- **엔진 매크로 (차단)**: 엔진의 과거 매크로 피처는 2026-11-19(PR #800)부터 ALFRED 기반 long-history 저장소를 필수로 요구한다. 그런데 엔진 호출부는 그 저장소를 넘기지 않고, 저장소를 채우는 잡은 10/24 이후 한 번도 성공하지 못했다(LEGACY 수집은 진행되지만 PARTIAL/취소, scoped 9개 부족과 호출부 미연결). 그래서 **다음 full rebuild는 첫 데이터 단계에서 멈춘다.**
- **매크로 현재값**: 최신 보고와 A4 신호가 읽는 현재값 캐시(`cache_macro`)의 Drive 사본은 2026-04-20에서 멈췄고, DGS3MO는 파일이 없다. 고용·은행·정부 현금흐름의 상당 부분은 A4 연구 저장소에 매일 쌓이지만 엔진과 연결되어 있지 않다. 고용 세부(계속 청구, JOLTS), 은행 대출 태도(SLOOS), 일일 재정 흐름(Daily Treasury Statement)은 이번 legacy 경로 점검에서 확인되지 않았다. 기존 Reader 범위를 확인하기 전 전체 원본 부재로 확정하지 않는다.
- **재무·이벤트**: companyfacts.zip이 2026-06-16 판이라 2분기·3분기 10-Q가 빠졌다. FSDS는 2026q1까지다. 추정치 커버리지 6%, 실적 발표일 0%다. Form4와 ETF 보유는 최신이다.
- **근본 원인**: 전 종목 데이터 갱신이 6/23 이후 성공하지 못한 full rebuild에 묶여 있다. 점검한 legacy 일일 가격 경로는 장부 재평가용이었다. 기존 A1 수집·개별 원본 경로와 분리해 누락된 소비 연결과 진단을 보강한다.

## 2. 점검 방법과 한계

- Drive: Drive API 검색으로 폴더별 파일 수와 최종 수정 시각을 확인했다. 파일 내용은 표본만 열었다 (가격 파일 300개 표본, manifest, 카탈로그·커버리지 보고서).
- 저장소: 수집 코드, 엔진의 데이터 읽기 경로, 워크플로 정의와 기본값.
- Actions: 실행 이력과 job 로그.
- 한계: Actions 아티팩트 zip과 `actions/cache` 목록은 이 세션의 프록시에서 막혀 직접 보지 못했다. 캐시 만료는 GitHub 정책(7일 미사용 시 삭제)에서 추정한 것이다. Drive 파일 수는 검색 결과 기준 근사치다.

## 3. 현황

판정: ✅ 정상 · 🟠 부분/주의 · 🔴 누락 또는 낡음

### 3.1 가격 (OHLCV)

| 항목 | 현재 | 필요 | 판정 |
|---|---|---|---|
| 유니버스 | 993종목 (커버리지 감사 기준) | 800~900+ | ✅ |
| 이력 | `cache_prices/` 약 1,050개 parquet, Open·High·Low·Close·Adj Close·Volume, 2016-01-04부터 | 10년 이상 | ✅ |
| 갱신 | 8월 이후 갱신된 파일 81개 (운용 장부 80종목, 매일). 나머지 약 967개는 8/1 이전 (표본 300개 모두 7/6~7/11 기록). manifest `common_coverage_end` = 2026-07-02 | 매 거래일 전 종목 | 🔴 |
| 일일 잡 가격 모드 | `tools/run_free_data_lake_bootstrap.py --price-mode`의 선택지가 `none`·`dry_run`·`target_books`뿐. 전 종목 모드가 없다. 스케줄 실행은 `target_books` 80종목 고정 (`.github/workflows/free_data_daily_update.yml:280`) | 전 종목 모드 | 🔴 |
| 상장폐지 종목 | 0개. AV 상장 목록의 폐지 항목도 0건 | 생존 편향 제거용 | 🔴 (M2B-1) |
| 교차검증 소스 | 없음 | 1개 (D3) | 🔴 (M5-1) |
| 준비도 판정 | `tools/check_10y_backtest_readiness.py`가 manifest `end`(가장 최근 종목 기준)로 판단 → 80종목만 최신이어도 "ready" | 공통 커버리지 끝 기준 | 🔴 |

### 3.2 엔진 매크로

엔진의 매크로 입력은 두 갈래다.

| 경로 | 쓰는 곳 | 저장 | 현재 | 판정 |
|---|---|---|---|---|
| 과거 피처 (학습·백테스트) | `build_universe_monthly` → `merge_macro_regime_features` → `load_macro_series` (`r1000_pipeline.py`) | long-history 저장소(`tools/long_history_lake.py`의 `Lake`, Drive `long-history-v1`)의 ALFRED as-of 투영. 엔진 13개 시리즈(`_NATIVE_MACRO_FRED_NAMES`) | 2026-11-19(PR #800)부터 저장소 객체와 매크로 가격 이력을 인자로 받아야만 실행된다. 다른 경로로 대신하는 장치는 없다. 운영 호출부(`r1000_data_collector.py`의 `build_universe_monthly(cfg_obj)`, `r1000_pipeline.py`의 `build_feature_store(cfg)`)는 둘 다 넘기지 않는다 → 다음 full rebuild는 collector 첫 단계에서 `historical_macro_inputs_unbound`로 멈춘다. `tests/walkforward_decision_clock_smoke.py`가 이 차단을 의도된 동작으로 고정하고 있다. causal 연구 세션에서는 `use_macro_regime_features`를 끄는 것도 금지된다(`causal_c0_policy_override`) | 🔴 |
| 저장소 수집 잡 | `long_history_research.yml` (기존 예약 유지) | Drive | LEGACY 경로에서 current 34개·ALFRED 12개 수집 관측. HYBRID_AUTO 제한과 구분한다. 엔진 13개 중 alfred 4개·scoped 9개 부족, PARTIAL/취소 및 호출부 미연결은 별도 문제 (`M5_10_LONG_HISTORY_DIAGNOSIS_20261206.md`) | 🔴 |
| 현재값 캐시 | 최신 보고(`build_macro_regime_table`), A4 신호 빌더(`tools/run_crisis_signal_builder.py`: HY OAS, DGS10, VIXCLS, SP500) | `cache_macro/fred_<name>_<SERIES>.parquet` (`date`, `value`) | Drive 사본 14개 + CNN 모두 2026-04-20, DGS3MO 없음. 엔진 실행 중에만 갱신되고 Drive에 되쓰이지 않는다. full rebuild 파이프라인 단계는 `--bound-inputs-only`(`macro_refresh_days=99999`)로 캐시를 나이와 상관없이 재사용한다 | 🔴 |

| 항목 | 현재 | 판정 |
|---|---|---|
| 시리즈 정의 (`MACRO_FRED_SERIES`) | VIXCLS, DGS3MO, DGS10, DTWEXBGS, M2SL, WALCL, RRPTSYD, WDTGAL, SP500, BAMLH0A0HYM2, CPIAUCSL, CPILFESL, PPIFDG, UNRATE, SAHMREALTIME + CNN 공포탐욕. 과거 피처는 이 중 13개(DGS3MO, SP500 제외)를 저장소에서 읽는다 | — |
| 시점 처리 | 과거 피처는 ALFRED as-of(날짜 단위, 연구용)로 바뀌어 수정치 누수 위험은 설계상 해결됐다. 남은 문제는 저장소가 채워지지 않고 연결되지 않은 것이다 | 🟠 |
| 시리즈 정의 분산 | 엔진 15개 외에 `tools/a4_liquidity_analysis.py`(약 30개), `tools/long_history_lake.py`(ALFRED 12개), `tools/chameleon_market_context_v2.py`(약 20개)에 따로 정의되어 있고, `tools/run_macro_policy_engine.py`에도 설명으로 나온다 | 🟠 |
| 일일 스냅샷 VIX | `tools/macro_daily_snapshot.py`가 yfinance `^VIX`를 받는데 매일 실패 → `regime_state`가 null. FRED VIXCLS 대체가 없다 | 🔴 |

### 3.3 요청 분야별: 고용 · 은행 · 정부 현금흐름 (+ 유동성·금리·신용·물가·경기)

열 설명: **A4 원천** = A4 1차 원천 저장소(Fed·NY Fed·BLS·Treasury 원문, Drive `research/macro_technical_evidence/v1/`, 12/05까지 매일 갱신, 해시 blob 형식). **연구 정의** = 연구 도구(`a4_liquidity_analysis`, `long_history_lake`, `chameleon_market_context_v2`)에 수집 대상으로 정의됨(정기 자동 갱신은 확인되지 않음). **엔진** = 엔진 현재값 캐시(`cache_macro`) 기준이다. 과거 피처는 같은 시리즈의 ALFRED 값을 long-history 저장소(3.2)에서 읽는다.

| 분야 | 시리즈 | A4 원천 | 연구 정의 | 엔진 | 판정 |
|---|---|---|---|---|---|
| 고용 | 실업률 UNRATE | ✅ BLS | ✅ | 4/20에 멈춤 | 🟠 |
| 고용 | 비농업 고용 PAYEMS | ✅ BLS | ✅ (ALFRED 포함) | ❌ | 🟠 |
| 고용 | 신규 실업수당 ICSA (주간) | ❌ | ✅ | ❌ | 🟠 |
| 고용 | 계속 청구 CCSA, 구인 JTSJOL, 퇴직률 JTSQUR, 시간당 임금, 근로시간, U6, 경제활동참가율 | ❌ | ❌ | ❌ | 🔴 |
| 고용 | Sahm 지표 SAHMREALTIME | ❌ | ❌ | 4/20에 멈춤 | 🟠 |
| 은행 | H.8 예금(전체·국내·대형·소형), 대출·리스, C&I 대출, 현금자산, 총자산 | ✅ Fed H.8 | ✅ | ❌ | 🟠 |
| 은행 | 지준 WRESBAL | ✅ H.4.1 | ✅ | ❌ | 🟠 |
| 은행 | 대출 태도 SLOOS (DRTSCILM), 소비자신용 TOTALSL | ❌ | ❌ | ❌ | 🔴 |
| 정부 현금흐름 | TGA 주간 WDTGAL / WTREGEN | ✅ H.4.1 | ✅ | WDTGAL 4/20에 멈춤 | 🟠 |
| 정부 현금흐름 | Daily Treasury Statement: 일일 TGA 잔고, 세수(원천징수·법인세), 총 입출금, 국채 현금 발행·상환(순발행) | ❌ | ❌ | ❌ | 🔴 |
| 정부 현금흐름 | 월간 재정수지 (MTS, MTSDS133FMS), 국채 입찰 결과 | ❌ | ❌ | ❌ | 🔴 |
| 유동성 | 연준 자산 WALCL, 역레포 RRP, M2 | ✅ H.4.1 (WALCL·RRP) | ✅ | 4/20에 멈춤 | 🟠 |
| 유동성 | 순유동성 = WALCL − TGA − RRP | — | 일부 계산 | ❌ | 🟠 |
| 금리 | DGS10 | ✅ Treasury | ✅ | 4/20에 멈춤 | 🟠 |
| 금리 | DGS3MO | ❌ | ✅ | 파일 없음 | 🔴 |
| 금리 | DGS2, 실질 10년 DFII10 | ✅ Treasury | ✅ | ❌ | 🟠 |
| 금리 | SOFR, TGCR, EFFR, IORB | ✅ NY Fed·Fed | ✅ | ❌ | 🟠 |
| 금리 | 기대인플레이션 T5YIE·T10YIE, 커브 T10Y2Y·T10Y3M | ❌ | ❌ | ❌ | 🔴 (커브는 계산 가능) |
| 신용 | HY 스프레드 BAMLH0A0HYM2 | ❌ | ✅ | 4/20에 멈춤 | 🟠 |
| 신용 | IG 스프레드 BAMLC0A0CM, 금융여건 NFCI·ANFCI·STLFSI4 | ❌ | ✅ | ❌ | 🟠 |
| 물가 | CPI, 근원 CPI | ✅ BLS | ✅ | 4/20에 멈춤 | 🟠 |
| 물가 | PPI | ❌ | ❌ | 4/20에 멈춤 | 🟠 |
| 물가 | 근원 PCE PCEPILFE | ❌ | ✅ (ALFRED 포함) | ❌ | 🟠 |
| 경기 | 소매판매 RSAFS, 실질가처분소득 DSPIC96, 저축률 PSAVERT | ❌ | ✅ | ❌ | 🟠 |
| 경기 | 산업생산 INDPRO, 주택착공·허가, 소비심리, 주간 경제지수 WEI, 자본재 신규주문 | ❌ | ❌ | ❌ | 🔴 |
| 달러 | 달러 지수 DTWEXBGS | ✅ H.10 | ✅ | 4/20에 멈춤 | 🟠 |

### 3.4 재무제표 · 이벤트

| 항목 | 현재 | 판정 |
|---|---|---|
| SEC companyfacts.zip | 2026-06-16 판, 993종목 중 987개 커버. 2분기(7~8월)·3분기(10~11월) 10-Q 미반영. 일일 잡의 `sec_companyfacts`는 스케줄 실행에서 항상 `false` | 🔴 |
| SEC FSDS 분기 파일 | 2026q1까지. 2026q2·q3 없음 | 🔴 |
| `cache_sec_actual` / live fundamentals | 7/11 / 4/23 | 🟠 |
| 컨센서스 추정치 | 마지막 파일 10/03, `earnings_estimates_daily` 10/29 이후 실패 (M1-5), `has_estimate` 60/993 = 6%. 과거 이력이 없어 수집 시작 이전 구간은 학습·백테스트에 쓸 수 없다 | 🔴 |
| 실적 발표일 (FMP 캘린더) | 커버리지 0% | 🔴 |
| 내부자 거래 Form4 | 12/05 | ✅ |
| 13F | 12/01 파일. 2026Q3 파싱 커버리지 14.7%, 분기 갱신 잡 11/26~12/01 매일 실패 (M1-7) | 🟠 |
| top manager 이벤트 | 10/24 | 🟠 |
| ETF 보유 (N-PORT) | 12/02 | ✅ |
| AV 상장 목록 | 활성 14,140, 상장폐지 0건 (카탈로그 STALE) | 🔴 (M2B-1) |

### 3.5 저장

| 항목 | 현재 | 판정 |
|---|---|---|
| 원본 저장 위치 | full rebuild는 수집 캐시(`cache_prices` 전체, `cache_macro`, `cache_fsds`, `cache_sec_actual` 등)를 `actions/cache`에만 두고, Drive에는 `outputs/`와 일부 manifest만 동기화한다. `actions/cache`는 7일 미사용 시 삭제되고 저장소당 10GB 한도다. 8/1 이후 rebuild가 없었으므로 캐시는 사라졌을 가능성이 높다 (직접 확인 불가). 다음 rebuild는 전 종목 가격과 FSDS를 처음부터 받아야 해서 시간 제한(M2-2) 위험이 커진다 | 🔴 |
| 중복 | companyfacts.zip 사본이 여러 경로에 10개 이상 (각 약 1.38GB, 합계 약 14GB 이상) | 🟠 |
| A4 원천 형식 | 내용 주소(해시) blob. 출처 추적에는 좋지만 엔진이 읽을 표가 없다 | 🟠 |

### 3.6 진단

| 항목 | 현재 | 판정 |
|---|---|---|
| 데이터 카탈로그 (`tools/build_data_catalog.py`) | 매크로, 종목별 가격 신선도, A4 원천 항목이 없다 | 🔴 |
| 10년 준비도 | 3.1의 판정 오류 | 🔴 |
| 실패 노출 | 추정치·13F 분기·VIX 실패가 상태판에 드러나지 않는다 | 🔴 |

### 3.7 보안

| 항목 | 조치 |
|---|---|
| `r1000_config.py`의 `fred_api_key` 기본값에 FRED 키가 하드코딩되어 공개 저장소에 있다 | 사용자: FRED 계정에서 키 재발급 → GitHub secret `FRED_API_KEY` 갱신. 코드: 환경변수만 읽도록 변경 (M1-9에 포함). git 이력에 남으므로 교체가 핵심이다 |
| 워크플로의 SEC User-Agent에 개인 주소 | M1-9 (D6) 그대로 |

### 3.8 데이터 관련 정기 잡 상태 (2026-12-06, 예약 실행 기준)

| 잡 | 만드는 데이터 | 마지막 성공 | 최근 5회 | 판정 | 담당 |
|---|---|---|---|---|---|
| `free_data_daily_update` | 운용 장부 80종목 가격, 무료 데이터 레이크, 카탈로그 | 12/05 | 성공 4 / 실패 1 | ✅ | M5-4가 전 종목으로 확장 |
| `sec_form4_daily_refresh` | Form4 | 12/05 | 성공 5 | ✅ | — |
| `etf_holdings_monthly_refresh` | ETF 보유 | 12/02 | 성공 5 | ✅ | — |
| `run287_daily_research_monitor` / `a4_firstrate_sample_direction` | 연구 모니터 | 12/05 | 성공 5 | ✅ | — |
| `layer4_monthly_swap` / `monthly_research` | 월간 연구 | 12/06 / 11/16 | 대부분 성공 | ✅ | — |
| `daily_operating_selection_refresh` | 운용 선택·장부 | 12/01 | 실패 4 / 성공 1 | 🔴 | M3-4 |
| `weekly_data_refresh` | Finnhub 피처(`aggressive/state/finnhub`), 테마 | 11/24 | 최근 1회 실패 | 🟠 | M1-6 |
| `earnings_estimates_daily` | 컨센서스 추정치 | 10/03 | 실패 5 | 🔴 | M1-5, M5-8 |
| `smart_money_top30_refresh` | 스마트머니 top30 | 10/24 | 실패 5 | 🔴 | M1-7 |
| `daily_crisis_monitor` | A4 1차 원천 수집(이 단계는 성공), 위기 모니터 | 10/21 | 실패 5 | 🔴 | M1-4 |
| `after_close_daily` | 장 마감 후 모의 실행 | 9/19 | 실패 5 | 🔴 | M1-3 |
| `sec_13f_quarterly_refresh` | 13F | 9/01 | 실패 5 | 🔴 | M1-7 |
| `unified_monthly` | 월간 통합 | 9/02 | 실패 5 | 🔴 | M4-2에서 정리 |
| `long_history_research` | 엔진 과거 매크로 저장소 (ALFRED) | 없음 (10/24 이후) | 실패·취소 5 | 🔴 | M5-10 |
| `adr_candidate_monthly` | ADR 후보 | 없음 | 실패 5 | 🔴 | M1-6 |

## 4. 근본 원인

1. **전 종목 데이터 갱신이 full rebuild에 묶여 있다.** collector는 rebuild 안에서만 전 종목을 받는다. 마지막 성공은 6/23이고 7/2~8/1 시도는 실패했다. 그래서 가격·재무가 7월 초에서 멈췄다.
2. **일일 잡은 운용 장부 재평가용으로 설계되었다.** 가격 80종목, FRED 3개 값, companyfacts는 기본 off다. 전 종목 모드가 코드에 없다.
3. **엔진 매크로 체인이 끊겼다.** 과거 피처는 11/19부터 long-history 저장소 연결이 필수인데 호출부가 연결되지 않았고, LEGACY 수집은 진행되지만 PARTIAL·취소와 엔진용 scoped vintage 부족이 구분되어 있다. 현재값 캐시는 엔진 실행 중에만 갱신되고 Drive에 되쓰이지 않는다.
4. **A4 원천과 엔진 사이에 다리가 없다.** 매일 쌓이는 Fed·BLS·Treasury 원문이 엔진 피처로 이어지지 않는다. 시리즈 정의도 5곳에 흩어져 있다.
5. **legacy 캐시의 durable 연결을 확인해야 한다.** 일부 캐시의 Actions 보관과 기존 Drive 원본·검증 Reader를 구분한다. 캐시 부재만으로 원본 부재나 전체 재수집 필요를 단정하지 않는다.
6. **진단 사각지대.** 카탈로그와 준비도 검사가 낡은 데이터를 "정상"으로 보고, 실패하는 잡이 상태판에 나오지 않는다.

## 5. 목표 구조

### 5.1 원칙

1. **데이터 갱신과 학습을 분리한다.** 데이터는 일·주·분기 잡이 Drive 원본을 갱신하고, 엔진(full rebuild, 월간 재학습)은 그 스냅샷을 읽기만 한다. M2-6(단계 분리)의 데이터 단계이자 M4-1 `daily-data` 명령이 된다.
2. **Drive가 원본이다.** `actions/cache`는 속도용 사본일 뿐이다. full rebuild는 Drive에서 수집 캐시를 복원하고, 데이터가 최신이면 collector를 건너뛴다 (M2-2 시간 확보).
3. **엔진이 읽는 경로와 형식은 그대로 둔다.** `cache_prices/`(파일 이름은 `r1000_helpers.px_cache_name` 규칙), `cache_macro/fred_<name>_<SERIES>.parquet`, long-history 저장소의 ALFRED 투영. 엔진 코드는 바꾸지 않는다. 예외는 저장소를 호출부에 연결하는 최소 수정(M5-10)뿐이다.
4. **모든 값에 `available_at`을 붙인다.** 그 값을 실제로 알 수 있었던 시각이다. 백테스트는 `available_at ≤ 결정 시각`인 값만 쓴다.
5. **이력을 덮어써서 줄이지 않는다.** FRED는 라이선스 때문에 일부 시리즈의 과거 구간을 짧게만 준다 (SP500은 최근 10년, ICE BofA 스프레드도 제한될 수 있다). 갱신은 기존 이력과 병합만 한다.
6. **실패 범위를 분리한다.** 독립 진단은 계속하고 항목별 상태를 표시한다. 필수 자료·권리·PIT·hash·현재성 실패는 의존 소비와 기존 실패 상태를 유지한다. PARTIAL·exit 2를 데이터 적격 성공으로 바꾸지 않는다.
7. **기존 정의·Registry·Reader를 재사용한다.** `r1000_config.MACRO_FRED_SERIES`, 기존 Lake/Source 정의, `research_dataset_registry_v1.json`, `research_data_access.json`의 책임과 mapping을 대조한다. 별도 `macro_series_registry.yaml`을 만들지 않는다. 누락 mapping은 기존 경로에 최소 추가한다.

### 5.2 갱신 주기

| 주기 | 시각 | 작업 |
|---|---|---|
| 매 거래일 | 현행 `free_data_daily_update` 시각 (00:30 UTC = 09:30 KST, 화~토, 미국 장 마감 후) | 전 종목 + ETF·벤치마크 가격 증분, 레지스트리의 FRED/ALFRED 매크로, Daily Treasury Statement, A4 원천 → 표 변환, Form4, 8-K 실적 발표(Item 2.02), 추정치 스냅샷, 신선도 보고 |
| 매주 (토) | 같은 잡의 주간 분기 | companyfacts.zip 갱신 + 종목별 추출, `cache_sec_actual` 갱신 |
| 매월 | 첫 영업일 | AV 상장·폐지 목록, MTS 월간 재정수지 |
| 분기 | 공개 직후 | FSDS 분기 파일, 13F, SLOOS |
| 매월 첫 주말 | 월간 재학습 (M5-3, D2b) | 위 스냅샷의 해시를 입력으로 고정하고 학습·스코어·replay |

### 5.3 저장 배치 (Drive `r1000_top30_institutional/`)

| 데이터 | 엔진이 읽는 경로 (유지) | 원본 / PIT 저장 (신규·정리) | 보존 |
|---|---|---|---|
| 가격 | `cache_prices/<px_cache_name(TICKER)>` | `manifests/prices/price_manifest.json`: 종목별 first_date, last_date, rows, fetched_at, source, 조정계수 해시 | 최신 |
| 매크로 | `cache_macro/fred_<name>_<SERIES>.parquet` (PIT 표에서 생성) | `data_pit/macro/series/<SERIES>.parquet`: series_id, observation_date, value, realtime_start, realtime_end, available_at_utc, source + 기존 시리즈 정의 참조 | 전체 vintage |
| 엔진 과거 매크로 | long-history 저장소의 ALFRED as-of 투영 (`project_alfred_asof`) | Drive `long-history-v1` (기존 유지, 수집 정상화와 호출부 연결만 M5-10) | 전체 vintage |
| 재정 | — | `data_pit/fiscal/dts/<table>.parquet`, `data_pit/fiscal/mts.parquet`, `data_pit/fiscal/auctions.parquet` | 전체 |
| A4 원천 | — | `research/macro_technical_evidence/v1/` blob은 유지하고, 표 변환 결과를 `data_pit/macro/series/`에 같은 형식으로 쓴다 (source = fed_h41, fed_h8, nyfed, bls, ust, fed_h10) | 전체 |
| 재무 | `data_raw/free/sec/companyfacts.zip`, `cache_fsds/`, `cache_sec_actual/` | 서로 다른 원본·vintage·참조 receipt 보존; byte 동일 미참조 사본만 D12 검토 | 원본 계약에 따른 보존 |
| 이벤트 | `data_pit/events/` (Form4 등 기존 유지) | `data_pit/events/earnings_8k/`: cik, ticker, accession, accepted_at_utc, items | 전체 |
| 추정치 | 기존 경로 | 일자별 스냅샷 추가만 (과거 백필 금지) | 전체 |
| 신선도 | — | `outputs/reports/data_freshness.json` + `STATUS.md` 데이터 표 | 최신 |

### 5.4 시점(PIT) 규칙

- 매크로: `observation_date`가 아니라 `available_at`(발표 일시) 기준. 수정이 있는 시리즈는 ALFRED vintage를 쓴다. 엔진 과거 피처는 이미 long-history 저장소의 ALFRED as-of(날짜 단위)를 쓰므로 그 방식을 유지하고, 새 시리즈도 같은 방식으로 저장한다.
- 가격: `Adj Close`는 사후 배당·분할 조정값이다. 수익률 계산에만 쓰고, 가격 수준 조건(최소 주가 등)에는 당시 `Close`를 쓴다.
- 재무: SEC accepted 시각 (현행 유지).
- 8-K Item 2.02의 accepted 시각은 **SEC 접수 가용시각**이다. 실제 실적 발표시각과 구분하며 기업 IR 원문과 대조하기 전 earnings announcement로 라벨링하지 않는다. 8-K 비대상·6-K 등은 별도 결측으로 남긴다.
- 추정치: 스냅샷 수집일 이후만 유효하다. 수집 시작 이전 구간을 채우지 않는다.
- 유니버스: 상장폐지 종목 포함 (M2B-1).

## 6. 마일스톤 (WORKBOARD M5-4 ~ M5-10, P0/P1 결측에 필요한 범위부터)

| ID | 작업 | 수용 기준 |
|---|---|---|
| M5-10 | 엔진 매크로 체인 복구: `long_history_research` 실패 원인 수정과 FRED·ALFRED 수집 재개(범위 승인은 D13), 엔진 13개 시리즈의 저장소 커버리지 확인, collector와 파이프라인 호출부에 저장소 객체와 매크로 가격 이력을 넘기는 최소 수정 | `long_history_research` 예약 실행 3회 연속 성공, 13개 시리즈 as-of 투영이 최근 발표일까지 존재, 빠른 경로(quick rescore 또는 collector 단계 단독 실행)에서 `historical_macro_inputs_unbound` 없이 통과 |
| M5-4 | 전 종목 일일 가격 증분: `run_free_data_lake_bootstrap.py`에 `--price-mode universe` 추가 (유니버스 + 벤치마크·섹터 ETF + `MACRO_PRICE_TICKERS`). 최근 10거래일 겹침 다운로드, 겹침 구간 `Adj Close`가 다르면(배당·분할) 해당 종목 전체 이력 재다운로드, 100개 단위 배치 + 재시도, 종목별 manifest, Drive `cache_prices/` 되쓰기. 첫 실행은 7/2 이후 공백 채우기 | 5거래일 연속: 활성 종목 ≥98%가 직전 NYSE 세션 봉 보유, `common_coverage_end` = 직전 세션 |
| M5-5 | 매크로 저장소 통합: 기존 시리즈 정의와 Reader mapping 재사용(엔진 15개 + 연구 정의 + 검토된 추가분), FRED/ALFRED 매일 갱신 → `data_pit/macro` PIT 표 → 엔진 호환 `cache_macro` 생성(DGS3MO 복구). A4 원천 → 같은 표로 변환. FiscalData의 Daily Treasury Statement·MTS·입찰 수집. 순유동성 파생 | 5거래일 연속: 검토 범위의 기존 정의 시리즈가 주기별 신선도 기준 충족, `cache_macro` 16개 파일 최신, `available_at` 누락 0 |
| M5-6 | 일일 스냅샷 VIX 복구: `^VIX` 실패 원인 확인, 실패 시 FRED VIXCLS로 대체하고 source 표기. 기존 fail-closed 검사는 유지 | 3거래일 연속 `regime_state` 산출 + source 기록 |
| M5-7 | 재무 신선도: companyfacts 주 1회 자동 갱신, FSDS 2026q2·q3 백필 + 분기 자동, `cache_sec_actual` 재생성, Drive companyfacts 사본 정리 (D12) | companyfacts 나이 ≤7일, FSDS 최신 공개 분기 포함, 유니버스의 최근 120일 내 10-Q/10-K 반영률 보고, 참조·PIT 원본 보존과 승인된 동일 사본 정리 여부 기록 |
| M5-8 | 이벤트 데이터: 추정치 잡 정상화(M1-5 이후) + 커버리지 6% → ≥80%, 실적 관련 SEC 접수 이벤트를 기존 submissions Reader로 수집(실제 발표시각과 별도), top manager 분기 갱신 | 추정치 커버리지 ≥80% 5일 연속, 최근 4분기 실적 발표일 커버리지 ≥95% |
| M5-9 | 데이터 신선도 보드: 카탈로그에 매크로·종목별 가격·A4 원천·재정 추가, 준비도는 `common_coverage_end`와 낡은 종목 수로 판정, `STATUS.md` 데이터 표(항목, 마지막 값 날짜, 나이, 기준, 상태), 낡은 데이터를 STALE로 판정하는 테스트 | 일부러 낡게 만든 fixture에서 STALE 판정 테스트 통과 + STATUS에 표 3일 연속 표시 |

기존 줄과의 관계:

- M5-2는 M5-5·M5-7·M5-8로 나눠 대체한다 (13F는 M1-7에 남는다).
- M2-2(full rebuild 복구)와 M5-3(월간 재학습)은 M5-10이 끝나야 가능하다. 그 전에는 rebuild가 첫 데이터 단계에서 멈춘다.
- 기존 Native A4·가격 ACK 및 A3→ER→A5는 #670의 적격 원본 경로에서 P0/P1로 계속한다. legacy cache_macro 개선 전체를 모든 A4/Context 작업의 선행조건으로 만들지 않는다.
- M5-1(가격 교차검증)은 M5-4 이후에 한다.
- M5-4·M5-5·M5-7이 끝나면 M2-6(단계 분리)의 데이터 단계가 이미 완성된다. M2-2에서 full rebuild가 Drive 캐시를 복원하고 collector를 건너뛰게 연결하면 rebuild 시간이 줄어든다.
- 엔진 피처에 새 매크로를 넣는 것은 이 마일스톤의 범위가 아니다. 피처 변경은 FULL rebuild와 ship gate가 필요하므로 M6에서 A/B로 한다.

권장 순서: **M5-9 + M5-6** (작고, 이후 작업의 효과를 측정할 수 있다) → **M5-4** (가장 큰 공백) → **M5-10** (rebuild 차단 해소) → **M5-5** → **M5-7** → **M5-8** → M5-1. M5-10의 D13 승인 요청은 첫 세션에서 미리 올린다 (사용자 응답을 기다리는 동안 다른 줄을 진행).

## 7. 추가 매크로 시리즈 목록 (D11)

접근 비용·현재 한도·원권리자의 수집/보관/연구/모델 사용 조건을 시리즈별로 확인한다. API 키나 무료 접근은 용도별 권리 승인이 아니다. 기존 허용 원문과 Reader를 먼저 재사용하고 새 비용은 별도 승인한다.

| 분야 | 이미 연구 도구에 정의됨 (기존 정의와 매핑 대조) | 새로 추가 |
|---|---|---|
| 고용 | PAYEMS, ICSA | CCSA(계속 청구), JTSJOL(구인), JTSQUR(퇴직률), CES0500000003(시간당 임금), AWHAETP(주당 근로시간), U6RATE, CIVPART |
| 은행 | H.8 8개 (DPSACBW027SBOG, DPSDCBW027SBOG, DPSLCBW027SBOG, DPSSCBW027SBOG, TOTLL, TOTCI, CASACBW027SBOG, TLAACBW027SBOG), WRESBAL | DRTSCILM(SLOOS C&I 대출 기준 강화, 분기), TOTALSL(소비자신용) |
| 정부 현금흐름 | WTREGEN | Daily Treasury Statement (일일 TGA 잔고, 세수, 입출금, 국채 순발행), MTSDS133FMS(월간 재정수지), 국채 입찰 결과 |
| 유동성 | RRPONTSYD, SOFR, TGCR, EFFR, IORB | 순유동성 파생 (WALCL − TGA − RRP) |
| 금리 | DGS2, DFII10 | T10Y2Y, T10Y3M, T5YIE, T10YIE |
| 신용·금융여건 | BAMLC0A0CM, NFCI, ANFCI, STLFSI4, VXVCLS | — |
| 물가 | PCEPILFE | — |
| 경기 | RSAFS, DSPIC96, PSAVERT | INDPRO, HOUST, PERMIT, UMCSENT, WEI, NEWORDER |

엔진 15개(3.2)는 그대로 유지하고, DGS3MO는 파일을 복구한다.

## 8. 사용자 결정 (예/아니오)

| ID | 질문 | 권장 | 이유 |
|---|---|---|---|
| D10 | 데이터 계층(M5-4 ~ M5-10)을 M1~M3 재개보다 먼저 한다 | 예 | **과거 승인 보고 (원문 범위 대조 필요)** — 사용자: "시스템에 필요한 데이터들을 파악 후 업데이트되게 하고 Codex에 넘길 총괄 프롬프트 작성" |
| D11 | 7절의 매크로 시리즈를 수집·저장한다 (엔진 피처 채택은 별도 A/B) | 예 | **과거 승인 보고 (원문 범위 대조 필요)** — 같은 지시 |
| D12 | companyfacts 원본·사본의 hash/참조/receipt/복구 목록 작성 | 목록 작성 | 삭제 승인 아님. PIT·서로 다른 vintage 및 참조 원본 보존, byte 동일 미참조 사본만 대상 검토 |
| D13 | 기존 scoped ALFRED 경로의 엔진 결측 9개 요청 준비 | 용도별 원본·권리·기간·호출 수·hash 확인 | 수집 실행·보호 scope 확대는 기존 승인 계약 필요 |
| — | FRED 키를 재발급하고 GitHub secret `FRED_API_KEY`를 갱신한다 (사용자 작업) | 즉시 | 공개 저장소에 노출된 키 |

## 9. Codex 지시문

**`docs/CODEX_MASTER_PROMPT_20261206.md`(총괄 프롬프트)** 하나를 넘긴다. 데이터 계층(M5)과 기존 계획(M1~M7)을 모두 포함한다. `docs/CODEX_COMPLETION_PROMPTS_20261206.md`는 마일스톤별 상세 참고용이다.

## 10. 시스템 데이터 요구 목록 (쓰는 곳 기준, 12/06 코드 추적)

엔진(collector·파이프라인), AlphaOps vNext, broker-ledger replay, A4, 모의 장부가 실제로 읽는 데이터 전체다. "미점검"은 이번에 Drive 신선도를 보지 못한 항목이며, M5-9 신선도 보드가 처음으로 표시한다.

| # | 데이터 | 쓰는 곳 | 원천 | 읽는 경로 | 목표 주기 | 현재 | 담당 |
|---|---|---|---|---|---|---|---|
| 1 | 유니버스 멤버십 | 엔진 유니버스 | 과거 멤버십 파일, iShares IWB 보유 (`aggressive/cache/universe/iwb_holdings.parquet`) | `data_raw/` 멤버십 스냅샷 | 월 | 과거 월이 현재 구성 (생존 편향 B1) | M2B-1 |
| 2 | 수동 목록 (ADR·cycle play·하드웨어·테마) | 유니버스 주입, 테마 피처 | 저장소 yaml (git 이력) | 루트 `*.yaml` | 변경 시 | 날짜 없음 (B2·B3) | M2B-2 |
| 3 | 상장·폐지 목록 | PIT 유니버스 | Alpha Vantage LISTING_STATUS | 카탈로그 `av_listing_status` | 월 | 활성 14,140 / 폐지 0 | M2B-1 |
| 4 | 일봉 OHLCV (유니버스 + ETF·벤치마크 + 매크로 가격 티커) | 엔진 피처, 과거 매크로 가격, A4 신호, 시총 | yfinance (+교차검증 1개) | `cache_prices/` | 매 거래일 | 80종목만 최신, 나머지 7/2 | M5-4, M5-1 |
| 5 | replay 가격 캐시 | broker-ledger replay, 모의 장부 next-close | yfinance | `cache_prices/replay_price_cache_manifest.json` | 매 거래일 | 정상 (80종목) | 유지 |
| 6 | SEC companyfacts | 재무 피처, 주식수, PIT 유니버스 | SEC bulk zip | `data_raw/free/sec/companyfacts.zip` → `cache_sec_actual/` | 주 | 6/16 | M5-7 |
| 7 | SEC FSDS | 재무 패널 | SEC DERA | `cache_fsds/` | 분기 | 2026q1까지 | M5-7 |
| 8 | live fundamentals | 최신 스코어 (밸류에이션·시총) | yfinance | `cache_live_fund/` | 매 거래일 (상위 N) | 4/23 | M5-7 |
| 9 | 산업 메타데이터 | Phase 2 산업 RS | yfinance | `cache_misc/` | 60일 | 미점검 | M5-9 표시 |
| 10 | 시총 프록시 | 유니버스 규모 순위 | 주식수 × 가격 | `cache_misc/` | 월 | 미점검 | M5-9 표시 |
| 11 | 분기 재무 보강 | 결측 보강 | yfinance quarterly, Alpha Vantage 무료 (하루 25회) | `cache_misc/` | 주 | 미점검 | M5-9 표시 |
| 12 | Finnhub 피처 | forward PE 등 결측 대체 | Finnhub | `aggressive/state/finnhub/r1000_features.parquet` | 주 | 11/24 | M1-6 |
| 13 | 과거 매크로 (ALFRED, 13개) | 엔진 과거 매크로 피처 (필수) | FRED/ALFRED | long-history 저장소 (Drive `long-history-v1`) | 매 거래일 | LEGACY 수집 진행; 엔진용 4/13 관측·scoped 9개 부족, 호출부 미연결 | M5-10, D13 |
| 14 | 현재 매크로 (FRED 15개 + CNN) | 최신 보고, A4 신호 | FRED API, CNN | `cache_macro/` | 매 거래일 | 4/20, DGS3MO 없음 | M5-5 |
| 15 | 확장 매크로 (고용·은행·정부 현금흐름 등, 7절) | A4 연구, 피처 후보 | FRED/ALFRED, FiscalData | `data_pit/macro/series/`, `data_pit/fiscal/` | 시리즈 주기 | 대부분 없음 | M5-5, D11 |
| 16 | A4 1차 원천 (H.4.1, H.8, NY Fed, BLS, UST, H.10) | A4 | 연준·NY Fed·BLS·재무부 원문 | Drive `research/macro_technical_evidence/v1/` | 매 거래일 | 12/05 정상, 표 변환 없음 | M5-5 |
| 17 | 일일 매크로 스냅샷 | regime_state, STATUS | yfinance + FRED | `data_pit/macro` | 매 거래일 | VIX 매일 실패 | M5-6 |
| 18 | A4 위기 피처 | risk_state | 가격 캐시 + `cache_macro` | `outputs/crisis_signals/` | 매 거래일 | 6/23 이후 미갱신 | M3-1 |
| 19 | Form4 | SEC enriched replay, 피처 | SEC | `data_pit/events/`, `cache_sec_actual/` | 매 거래일 | 12/05 정상 | 유지 |
| 20 | 13F | SEC enriched replay | SEC | `data_pit/sec/` | 분기 | 2026Q3 파싱 14.7% | M1-7 |
| 21 | 스마트머니 top30·top manager | SEC enriched replay | 13F 파생 | `outputs/` | 분기 | 10/24 | M1-7 |
| 22 | ETF 보유 (N-PORT) | SEC enriched replay | SEC N-PORT | `data_pit/etf_holdings/` | 월 | 12/02 정상 | 유지 |
| 23 | 컨센서스 추정치 | 피처·필터 (수집 이후만 유효) | Finnhub 등 | 추정치 스냅샷 (기존 경로) | 매 거래일 | 6%, 10/03 | M1-5, M5-8 |
| 24 | 실적 발표일 | 이벤트 피처, 보유 관리 | SEC 8-K Item 2.02 (FMP 대체) | `data_pit/events/earnings_8k/` (신규) | 매 거래일 | 0% | M5-8 |
| 25 | SEC enriched 후보 replay 북 | AlphaOps vNext 선택 (필수) | 19~22 + `scored_latest` | `outputs/sec_enriched_candidate_replay/` | rebuild·일일 선택 시 | rebuild 의존 (6/23) | M2-1, M2-3 |

기존 신선도 계약 도구 `tools/run_data_freshness_contract.py`는 이 중 가격(manifest `end` 기준), 일일 스냅샷, `data_pit/macro` 폴더, companyfacts(선택 필수 아님), Form4, 13F, ETF 보유만 본다. 13번 long-history 저장소와 14번 `cache_macro`는 보지 않는다. M5-9는 이 도구를 확장한다 (새로 만들지 않는다).

## 적용 검토에서 추가한 경계

- #866 신선도 보드는 진단 전용이다. common_coverage_end의 명시적 null·잘못된 날짜를 manifest end로 대체해 준비 완료로 만들지 않고, 미래 관측을 OK로 표시하지 않는다.
- #867 universe 일일 갱신은 최신 완료 거래일을 기준으로 검증한다. 분할·배당 전체 교체 응답에서 기존 날짜가 하나라도 빠지면 기존 파일을 보존하고 해당 종목을 실패로 남긴다.
- 전체 universe 신규 수집·Drive 쓰기·관리형 Source YAML 변경은 이 문서 수정으로 실행되지 않는다. 기존 owner·권리·한도·pin 전환 계약을 따른다.
- 기존 검증된 입력의 필수/선택 구분을 이 문서의 목표 커버리지(98%/80%)로 바꾸지 않는다. 수치 목표는 진단이며 공식 적격성 관문은 기존 계약이다.
