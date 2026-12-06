# 데이터 점검 보고서와 수정 계획 (2026-12-06)

> 요청: 학습과 종목 선정에 필요한 데이터(매크로: 고용·은행·정부 현금흐름, 800~900종목 OHLCV 과거 기록, 재무제표 등)가 Google Drive에 있는지, 무엇이 빠졌는지 점검하고 수집·저장·자동 갱신을 고친다.
> 범위: 점검과 계획 문서. 워크플로 실행·fullrun·Drive 파일 삭제는 하지 않았다. 키 값과 개인 주소는 적지 않는다.
> 실행 계획은 `WORKBOARD.md`의 M5-4 ~ M5-9 (PROPOSED), Codex 지시문은 `docs/CODEX_COMPLETION_PROMPTS_20261206.md`의 [M5 데이터 계층 프롬프트].

## 1. 요약

- 데이터는 대부분 **있다**. 문제는 **낡음**과 **연결 끊김**이다.
- **가격**: 유니버스 993종목의 OHLCV는 2016-01-04부터 있다. 그러나 매일 갱신되는 것은 운용 장부 80종목뿐이고, 나머지 약 967개 파일은 7월 초에서 멈췄다 (공통 커버리지 끝 2026-07-02, 약 5개월 공백). 상장폐지 종목은 0개다.
- **매크로**: 엔진이 쓰는 FRED 15개 중 14개와 CNN 공포탐욕 지수의 Drive 사본이 2026-04-20에서 멈췄고, DGS3MO는 파일이 없다. 고용·은행·정부 현금흐름의 상당 부분은 A4 연구 저장소에 매일 쌓이지만 엔진과 연결되어 있지 않다. 고용 세부(계속 청구, JOLTS), 은행 대출 태도(SLOOS), 일일 재정 흐름(Daily Treasury Statement)은 어디에도 없다.
- **재무·이벤트**: companyfacts.zip이 2026-06-16 판이라 2분기·3분기 10-Q가 빠졌다. FSDS는 2026q1까지다. 추정치 커버리지 6%, 실적 발표일 0%다. Form4와 ETF 보유는 최신이다.
- **근본 원인**: 전 종목 데이터 갱신이 6/23 이후 성공하지 못한 full rebuild에 묶여 있다. 일일 잡은 운용 장부 재평가용으로만 설계되었다. 진단 도구가 낡음을 잡지 못해 아무도 몰랐다.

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

### 3.2 엔진 매크로 (`cache_macro/`)

엔진은 `cache_macro/fred_<name>_<SERIES>.parquet`(`date`, `value`)를 읽는다 (`r1000_pipeline.py` `load_fred_series`, `build_macro_regime_table`).

| 항목 | 현재 | 판정 |
|---|---|---|
| 정의 (`r1000_config.py` `MACRO_FRED_SERIES`) | VIXCLS, DGS3MO, DGS10, DTWEXBGS, M2SL, WALCL, RRPTSYD, WDTGAL, SP500, BAMLH0A0HYM2, CPIAUCSL, CPILFESL, PPIFDG, UNRATE, SAHMREALTIME + CNN 공포탐욕 | — |
| Drive 사본 | 14개 + CNN 모두 2026-04-20 기록. DGS3MO 파일 없음 | 🔴 |
| 갱신 경로 | collector는 매크로를 갱신하지 않는다. full rebuild의 파이프라인 단계는 `--bound-inputs-only`로 실행되어 `macro_refresh_days=99999`(`r1000_data_collector.py` `BOUND_INPUT_NO_REFRESH_OVERRIDES`)가 걸리므로 캐시가 있으면 나이와 상관없이 그대로 쓴다. full rebuild는 `cache_macro/`를 Drive에 되쓰지 않는다 → CI에서 엔진이 실제로 쓴 매크로의 신선도는 `actions/cache` 상태에 따라 달라지고 기록도 남지 않는다 | 🔴 |
| 시점 처리 | FRED 최신 수정치를 받아 `macro_slow_release_lag_months=1`로 발표 지연을 근사한다. 수정 폭이 큰 시리즈(PAYEMS 등)는 과거 시점에 알 수 없던 값을 쓰게 된다 → 누수 위험 (Clean v2 B 목록 추가 후보) | 🟠 |
| 시리즈 정의 분산 | 엔진 15개 외에 `tools/a4_liquidity_analysis.py`(약 30개), `tools/long_history_lake.py`(ALFRED 12개), `tools/chameleon_market_context_v2.py`(약 20개)에 따로 정의되어 있고, `tools/run_macro_policy_engine.py`에도 설명으로 나온다 | 🟠 |
| 일일 스냅샷 VIX | `tools/macro_daily_snapshot.py`가 yfinance `^VIX`를 받는데 매일 실패 → `regime_state`가 null. FRED VIXCLS 대체가 없다 | 🔴 |

### 3.3 요청 분야별: 고용 · 은행 · 정부 현금흐름 (+ 유동성·금리·신용·물가·경기)

열 설명: **A4 원천** = A4 1차 원천 저장소(Fed·NY Fed·BLS·Treasury 원문, Drive `research/macro_technical_evidence/v1/`, 12/05까지 매일 갱신, 해시 blob 형식). **연구 정의** = 연구 도구(`a4_liquidity_analysis`, `long_history_lake`, `chameleon_market_context_v2`)에 수집 대상으로 정의됨(정기 자동 갱신은 확인되지 않음). **엔진** = 엔진 피처 입력.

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

## 4. 근본 원인

1. **전 종목 데이터 갱신이 full rebuild에 묶여 있다.** collector는 rebuild 안에서만 전 종목을 받는다. 마지막 성공은 6/23이고 7/2~8/1 시도는 실패했다. 그래서 가격·재무가 7월 초에서 멈췄다.
2. **일일 잡은 운용 장부 재평가용으로 설계되었다.** 가격 80종목, FRED 3개 값, companyfacts는 기본 off다. 전 종목 모드가 코드에 없다.
3. **엔진 매크로에는 갱신 경로가 없다.** collector는 매크로를 받지 않고, rebuild 파이프라인은 캐시를 나이와 상관없이 재사용하며, 결과를 Drive에 되쓰지 않는다.
4. **A4 원천과 엔진 사이에 다리가 없다.** 매일 쌓이는 Fed·BLS·Treasury 원문이 엔진 피처로 이어지지 않는다. 시리즈 정의도 5곳에 흩어져 있다.
5. **Drive가 원본 저장소가 아니다.** 수집 캐시가 7일이면 사라지는 `actions/cache`에 있다.
6. **진단 사각지대.** 카탈로그와 준비도 검사가 낡은 데이터를 "정상"으로 보고, 실패하는 잡이 상태판에 나오지 않는다.

## 5. 목표 구조

### 5.1 원칙

1. **데이터 갱신과 학습을 분리한다.** 데이터는 일·주·분기 잡이 Drive 원본을 갱신하고, 엔진(full rebuild, 월간 재학습)은 그 스냅샷을 읽기만 한다. M2-6(단계 분리)의 데이터 단계이자 M4-1 `daily-data` 명령이 된다.
2. **Drive가 원본이다.** `actions/cache`는 속도용 사본일 뿐이다. full rebuild는 Drive에서 수집 캐시를 복원하고, 데이터가 최신이면 collector를 건너뛴다 (M2-2 시간 확보).
3. **엔진이 읽는 경로와 형식은 그대로 둔다.** `cache_prices/<TICKER>.parquet`, `cache_macro/fred_<name>_<SERIES>.parquet`를 새 저장소에서 생성한다. 엔진 코드는 바꾸지 않는다.
4. **모든 값에 `available_at`을 붙인다.** 그 값을 실제로 알 수 있었던 시각이다. 백테스트는 `available_at ≤ 결정 시각`인 값만 쓴다.
5. **이력을 덮어써서 줄이지 않는다.** FRED는 라이선스 때문에 일부 시리즈의 과거 구간을 짧게만 준다 (SP500은 최근 10년, ICE BofA 스프레드도 제한될 수 있다). 갱신은 기존 이력과 병합만 한다.
6. **항목 하나가 실패해도 잡 전체를 멈추지 않는다.** 항목별 상태(OK / STALE / FAILED)를 기록하고 STATUS에 표시한다 (Tier B).
7. **시리즈 정의는 한 곳**(저장소 루트 `macro_series_registry.yaml`, 기존 `themes.yaml`과 같은 위치)에 둔다. 연구 도구들은 그 레지스트리를 읽도록 점진적으로 옮긴다.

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
| 가격 | `cache_prices/<TICKER>.parquet` | `manifests/prices/price_manifest.json`: 종목별 first_date, last_date, rows, fetched_at, source, 조정계수 해시 | 최신 |
| 매크로 | `cache_macro/fred_<name>_<SERIES>.parquet` (PIT 표에서 생성) | `data_pit/macro/series/<SERIES>.parquet`: series_id, observation_date, value, realtime_start, realtime_end, available_at_utc, source + `macro_series_registry.yaml` | 전체 vintage |
| 재정 | — | `data_pit/fiscal/dts/<table>.parquet`, `data_pit/fiscal/mts.parquet`, `data_pit/fiscal/auctions.parquet` | 전체 |
| A4 원천 | — | `research/macro_technical_evidence/v1/` blob은 유지하고, 표 변환 결과를 `data_pit/macro/series/`에 같은 형식으로 쓴다 (source = fed_h41, fed_h8, nyfed, bls, ust, fed_h10) | 전체 |
| 재무 | `data_raw/free/sec/companyfacts.zip`, `cache_fsds/`, `cache_sec_actual/` | 사본은 최신 + 직전 1개만 (`data_raw/free/sec/previous/`) | 최신 + 직전 |
| 이벤트 | `data_pit/events/` (Form4 등 기존 유지) | `data_pit/events/earnings_8k/`: cik, ticker, accession, accepted_at_utc, items | 전체 |
| 추정치 | 기존 경로 | 일자별 스냅샷 추가만 (과거 백필 금지) | 전체 |
| 신선도 | — | `outputs/reports/data_freshness.json` + `STATUS.md` 데이터 표 | 최신 |

### 5.4 시점(PIT) 규칙

- 매크로: `observation_date`가 아니라 `available_at`(발표 일시) 기준. 수정이 있는 시리즈는 ALFRED vintage를 쓴다. 엔진의 "최신 수정치 + 1개월 지연" 근사를 vintage로 바꾸는 것은 피처 변경이므로 M2B·M6에서 A/B로 한다.
- 가격: `Adj Close`는 사후 배당·분할 조정값이다. 수익률 계산에만 쓰고, 가격 수준 조건(최소 주가 등)에는 당시 `Close`를 쓴다.
- 재무: SEC accepted 시각 (현행 유지).
- 실적 발표일: 8-K Item 2.02의 accepted 시각.
- 추정치: 스냅샷 수집일 이후만 유효하다. 수집 시작 이전 구간을 채우지 않는다.
- 유니버스: 상장폐지 종목 포함 (M2B-1).

## 6. 마일스톤 (WORKBOARD에 PROPOSED로 추가)

| ID | 작업 | 수용 기준 |
|---|---|---|
| M5-4 | 전 종목 일일 가격 증분: `run_free_data_lake_bootstrap.py`에 `--price-mode universe` 추가 (유니버스 + 벤치마크·섹터 ETF + `MACRO_PRICE_TICKERS`). 최근 10거래일 겹침 다운로드, 겹침 구간 `Adj Close`가 다르면(배당·분할) 해당 종목 전체 이력 재다운로드, 100개 단위 배치 + 재시도, 종목별 manifest, Drive `cache_prices/` 되쓰기. 첫 실행은 7/2 이후 공백 채우기 | 5거래일 연속: 활성 종목 ≥98%가 직전 NYSE 세션 봉 보유, `common_coverage_end` = 직전 세션 |
| M5-5 | 매크로 저장소 통합: 단일 레지스트리(엔진 15개 + 연구 정의 통합 + D11 추가분), FRED/ALFRED 매일 갱신 → `data_pit/macro` PIT 표 → 엔진 호환 `cache_macro` 생성(DGS3MO 복구). A4 원천 → 같은 표로 변환. FiscalData의 Daily Treasury Statement·MTS·입찰 수집. 순유동성 파생 | 5거래일 연속: 레지스트리 전 시리즈가 주기별 신선도 기준 충족, `cache_macro` 16개 파일 최신, `available_at` 누락 0 |
| M5-6 | 일일 스냅샷 VIX 복구: `^VIX` 실패 원인 확인, 실패 시 FRED VIXCLS로 대체하고 source 표기. 기존 fail-closed 검사는 유지 | 3거래일 연속 `regime_state` 산출 + source 기록 |
| M5-7 | 재무 신선도: companyfacts 주 1회 자동 갱신, FSDS 2026q2·q3 백필 + 분기 자동, `cache_sec_actual` 재생성, Drive companyfacts 사본 정리 (D12) | companyfacts 나이 ≤7일, FSDS 최신 공개 분기 포함, 유니버스의 최근 120일 내 10-Q/10-K 반영률 보고, 사본 ≤2개 |
| M5-8 | 이벤트 데이터: 추정치 잡 정상화(M1-5 이후) + 커버리지 6% → ≥80%, 실적 발표일을 SEC submissions의 8-K Item 2.02 accepted 시각으로 수집(FMP 대체, 무료·PIT), top manager 분기 갱신 | 추정치 커버리지 ≥80% 5일 연속, 최근 4분기 실적 발표일 커버리지 ≥95% |
| M5-9 | 데이터 신선도 보드: 카탈로그에 매크로·종목별 가격·A4 원천·재정 추가, 준비도는 `common_coverage_end`와 낡은 종목 수로 판정, `STATUS.md` 데이터 표(항목, 마지막 값 날짜, 나이, 기준, 상태), 낡은 데이터를 STALE로 판정하는 테스트 | 일부러 낡게 만든 fixture에서 STALE 판정 테스트 통과 + STATUS에 표 3일 연속 표시 |

기존 줄과의 관계:

- M5-2는 D10 승인 시 M5-5·M5-7·M5-8로 나눠 대체한다 (13F는 M1-7에 남는다).
- M5-1(가격 교차검증)은 M5-4 이후에 한다.
- M5-4·M5-5·M5-7이 끝나면 M2-6(단계 분리)의 데이터 단계가 이미 완성된다. M2-2에서 full rebuild가 Drive 캐시를 복원하고 collector를 건너뛰게 연결하면 rebuild 시간이 줄어든다.
- 엔진 피처에 새 매크로를 넣는 것은 이 마일스톤의 범위가 아니다. 피처 변경은 FULL rebuild와 ship gate가 필요하므로 M6에서 A/B로 한다.

권장 순서: **M5-9 + M5-6** (작고, 이후 작업의 효과를 측정할 수 있다) → **M5-4** (가장 큰 공백) → **M5-5** → **M5-7** → **M5-8** → M5-1.

## 7. 추가 매크로 시리즈 목록 (D11)

모두 무료다. FRED는 키 1개(분당 120회 제한, 하루 수십 회면 충분), FiscalData는 키가 필요 없다.

| 분야 | 이미 연구 도구에 정의됨 (레지스트리로 통합) | 새로 추가 |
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
| D10 | 데이터 계층(M5-4 ~ M5-9)을 M1~M3 재개보다 먼저 한다 | 예 | 지금 rebuild·백테스트·A4를 돌려도 7/2 가격과 6/16 재무로 돈다. 데이터가 최신이면 rebuild 시간도 줄어든다 |
| D11 | 7절의 매크로 시리즈를 수집·저장한다 (엔진 피처 채택은 별도 A/B) | 예 | 무료이고, 수집만으로는 엔진 동작이 바뀌지 않는다 |
| D12 | Drive의 companyfacts.zip 중복 사본을 최신 + 직전 1개만 남기고 정리한다 | 예 | 약 11GB 이상 확보. Drive 휴지통에서 30일간 복구 가능 |
| — | FRED 키를 재발급하고 GitHub secret `FRED_API_KEY`를 갱신한다 (사용자 작업) | 즉시 | 공개 저장소에 노출된 키 |

## 9. Codex 지시문

`docs/CODEX_COMPLETION_PROMPTS_20261206.md`의 **[M5 데이터 계층 프롬프트]** 절을 쓴다. 공통 마스터 프롬프트와 함께 붙여 넣는다.
