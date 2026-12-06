# 하이브리드 엔진 설계서 — 구 엔진 × 신규 엔진 결합, 누수 감사, A4 위험·현금, 자동 운용, 깨끗한 백테스트 (2026-12-06)

- 적용 권위: 사용자 V11과 #448→#670 최신 검증 재개점. 이 문서는 기존 경로를 비교한 연구 설계이며 새 엔진·운영정책 승인 문서가 아니다. 진행판: `WORKBOARD.md`.
- 아래 역사 수치·경로 진단은 Claude의 12/06 관측이며 전체 데이터·현재 투자성과로 확대하지 않는다. §3~§7은 V11 인계 검토에 맞춰 정정했다.
- 운영 방향 (사용자 지정):
  1. 가장 높은 수익률
  2. 위험 감지 시 A4로 일정 수준의 현금 보유와 종목 교체
  3. 자동 데이터 갱신에 의한 자동 운용
  4. 성과 검증을 위한 백테스트
- 근거는 2026-12-06 `master` `f25d8e3` 코드와 실행 기록이다. 파일:줄 번호는 그 커밋 기준이다.

---

## 1. 두 엔진 비교

| 항목 | 구 엔진 (Legacy ML + AlphaOps vNext) | 신규 엔진 (Run287 + A1~A8 레인) |
|---|---|---|
| 핵심 파일 | `r1000_pipeline.py` (20.6k줄), `r1000_features.py`, `r1000_signals.py`, `tools/run_alphaops_vnext_policy_replay.py`, `tools/run_broker_ledger_replay.py` | `tools/run_run287_expected_return_challenger.py` (ER), `tools/a4_*.py` 28개, `tools/crisis_state_engine.py`, `tools/a5_model_portfolio.py`, A1 수집기 (`alpaca_sip_*`) |
| 결정 방식 | 238개 피처 → 월간 walk-forward 앙상블 (Ridge, Logistic, CatBoost reg/cls/rank, 126일 embargo) → 점수 → sleeve (core/future/early) → vNext 정책 (선택, 비중, 현금, 보유/청산) | A3 기업 리서치 (thesis, moat, 가치) + ER 모델 (Ridge/Logistic, 21/63/126/252일, 순수익·하방 보정) → A5 배분 (위험조정 점수, 보유 vs 교체 비용 비교). A4는 노출만 조정하고 종목 비중은 정하지 않음 |
| 유니버스 | 현재 R1000 구성 + ADR, cycle play, 하드웨어 수동 리스트 + 월별 규모·유동성 필터 | 820 추적 종목 (606 + SPY/QQQ managed). PIT 원칙은 명시했지만 과거 구성 데이터는 미확보 |
| 가격 | yfinance 캐시 (무료, 자동, 12/03까지 최신) | Alpaca SIP·Twelve 원본, 권리·영수증·세션 검증. 수집마다 OWNER grant 필요 |
| 매크로 | 과거 피처는 11/19(PR #800)부터 long-history 저장소의 ALFRED as-of 투영만 사용(대체 경로 없음). 현재값은 FRED `cache_macro`. 저장소가 호출부에 연결되지 않아 rebuild가 첫 단계에서 멈춘다 (12/06 확인, `docs/DATA_AUDIT_20261206.md` 3.2) | ALFRED/RTDSM vintage, 금융여건, 신용, 유동성, 변동성 (A4) |
| 위험·현금 | `r1000_crisis_governor.py` (NORMAL/CAUTION/DEFENSE/CRISIS, 현금 0~5/5~10/10~25/25~50%, 재진입 사다리; 지금은 정식 정책을 부르는 facade), Phase 6 DD breaker/VIX guard | 정식 정책 `tools/run287_crisis_policy.py` (GREEN/WATCH/DEFENSE/CRISIS/재진입 3단계/DEGRADED_DATA, 선택 매도 순서), `crisis_state_engine.py` (장기 위기 관문 + hysteresis), A4 regime 연구 레인 |
| 교체·보유 | 순위 기반 EXIT_REPLACE. 6월 분석에서 조기 매도 누수 확인 (126일 초과수익 +8.4%를 놓침, 365일 이상 보유 0%) | A5의 보유 vs 교체 순비용 비교 (#847), leader persistence 제안 |
| 체결·회계 | next-close 체결, 25bps, broker-ledger replay | append-only 장부, 세션별 멱등, 정확한 종가 계약 |
| 검증 | 전 구간 백테스트 + ship gate (ΔCAGR 기준) + OOS 2024-07~ | purge/embargo, 라벨 성숙, 전체 분모, 독립 리뷰, 다중검정 관문 |
| 현재 산출 | 6/23 이후 재실행 불가 (fullrun 관문) | 현재 승인 ER 미완료. 기존 부분 연구·원본·정식 학습 결측은 #670 최신 분모와 evidence로 확인 |
| 강점 | 끝까지 연결됨, 빠름, 신호 폭이 넓음, 자동화된 무료 데이터 | PIT 규율, 출처 검증, 정직한 평가, 노출과 선택의 분리, 교체 경제성 |
| 약점 | 선택 편향 (§2), 재현성, 거대 단일 파일 | 적격 입력과 실제 소비 연결 미완료. 불필요한 반복 검증을 줄이되 필수 fail-closed·기존 승인 계약은 유지 |

---

## 2. 데이터 누수·편향 감사

| # | 유형 | 근거 | 영향 추정 | 상태 |
|---|---|---|---|---|
| B1 | **생존 편향 / 유니버스 사후선택** | `r1000_pipeline.py:3011-3060`: 멤버십 스냅샷이 실행 시점부터만 누적된다 (`historical_universe_membership_auto.csv`). `:3144-3158`: 스냅샷이 없는 과거 월은 모든 후보를 통과시킨다. 그래서 2019~2025 유니버스 = **현재 구성 종목**이다. yfinance에는 상장폐지 종목이 없다. 8/1 metrics `pit_universe_label_clean=false` | **높음.** 망한 종목이 빠지고, 나중에 커진 종목이 과거에 들어간다. 성장·모멘텀 전략일수록 과대평가된다 | 미해결 |
| B2 | **수동 리스트 사후선택** | `cycle_play_universe.yaml` (BE 메모: "+1000% in 12mo as of 2026-04", `manual_pin`), `adr_universe.yaml`, `strategic_global_hardware_universe.yaml`이 외부 유니버스로 **모든 과거 날짜에 주입**된다 (`r1000_pipeline.py:3266-3310`, `:3850`, 필터 예외 `:3138-3143`) | **높음.** 특히 Concentrated. 15-D의 +0.93pp 개선 자체가 이 편향의 산물일 수 있다 | 미해결 |
| B3 | **테마 분류 사후정의** | `themes.yaml` ("draft 2026-04-23", 종목별 날짜 없음)이 Phase 14 피처 `theme_phase_multiplier_*`로 2019년부터 사용된다 | 중~높음 | 미해결 |
| B4 | **평가 구간에서 정책 선택** | `tools/run_alphaops_policy_fusion.py:412,551,569` `best_by_cagr`로 crisis re-entry·cash drag sweep의 최고값을 채택한다. Phase ship gate가 전 구간 ΔCAGR이다. Concentrated N 그리드 | **높음.** 증거: 8/1 Concentrated **IS 51.9% vs OOS -11.3%** (전형적 과적합 신호) | 미해결 |
| B5 | **OOS 반복 사용** | `tools/run_broker_ledger_replay.py:1995` `DEFAULT_OOS_START=2024-07-01`. V10.1 기록: OOS 496일 사용, 미잠금 실험 56개, U0 인벤토리 trial 419개 | 중. 현재의 "OOS" 수치는 독립 증거가 아니다 | 미해결 |
| B6 | 매크로 개정치 | 과거 피처 조인은 long-history 저장소의 ALFRED as-of 투영(날짜 단위, 연구용)만 쓴다 (`r1000_pipeline.py:5680-5731` `load_macro_series`). 12/06 정정: 처음 감사 때 "일부 경로만"으로 적었으나 과거 피처 경로 전체가 이 방식이다. 대신 저장소 미연결·미수집으로 실행이 막혀 있다 (M5-10) | 낮음 (설계상) | 설계 해결, 운영 미연결 |
| B7 | 직접 look-ahead | 4/25 pattern miner 미래수익 누출 → advisor v4 폐기. FSDS 날짜 1970 파싱 → #718 수정. ML은 walk-forward + 126일 embargo | — | **해결됨** |

**판정**
- "치팅"이라 부를 직접 누수(B7)는 대부분 고쳐졌다.
- 그러나 선택 편향 B1~B5가 남아 있어, **6월의 35%/50%는 과대평가됐을 가능성이 높다.**
- 8/1 수치(21%/-40%)도 B1~B3을 포함하므로, 깨끗한 값은 측정해 봐야 안다.
- 반복 사용한 과거 구간을 새로운 독립 OOS로 부를 수 없다. **사전 동결한 cohort·모델·정책과 미소비 미래 구간의 Forward Test**를 별도로 보존한다. 새 Paper genesis만으로 독립성이 생기지 않으며 연구용 forward, Paper, Actual 성과를 구분한다.

---

## 3. 결합 원칙

1. **"구 엔진의 실행 기계 + 신규 엔진의 검증 규율"로 결합한다.** 두 엔진의 백테스트 결과 중 좋은 쪽을 고르는 방식은 B4를 반복할 뿐이다.
2. **측정이 먼저다.** 깨끗한 하네스(§7) 없이 모듈을 더하면 기여도를 알 수 없다.
3. **모듈을 하나씩 더하고, 각각 사전 등록된 비교(최대 3~5개 안)로 기여도를 잰다 (ablation).** 선택은 사전 고정한 nested walk-forward 규칙으로 연구하고, 별도로 동결한 Forward Test에서 검증한다. Paper 장부 사용 여부와 실제 실행 승인은 구분한다.
4. **실패한 입력에 의존하는 소비를 차단한다.** 독립적인 적격 연구·진단은 계속할 수 있다. 필수 데이터의 누락·stale·권리·PIT·hash 실패를 경고로 낮추거나 오래된 입력으로 Champion을 계속 실행하지 않는다.

---

## 4. 하이브리드 아키텍처

| 모듈 | 가져올 곳 | 재사용할 기존 코드 | 일일 산출물 | 입력이 없을 때 |
|---|---|---|---|---|
| DATA | 기존 무료 경로 + 적격 A1 원본/검증 | `free_data_daily_update.yml`, `tools/build_replay_price_cache.py`, FRED 수집 | `data_manifest.json` (기준일, 소스별 커버리지 %, quality_flags) | 원본 보존·결측 표시. 필수 소비는 차단 |
| UNIVERSE | 신 원칙 + 신규 구현 | `tools/collect_alphavantage_listing_status.py`, SEC companyfacts 주식수, `tools/build_pit_membership_by_month.py` | `universe_<date>.csv` | 당시 적격성·유효기간이 검증된 범위만 사용 |
| ALPHA | 구 ML 앙상블 | `r1000_pipeline.train_walkforward` / scoring | `scores_<date>.csv` | 기존 승인 만료·현재성 계약으로 판정. 임의 35일 허용 금지 |
| RISK (A4) | 신 정식 위기 정책 (상태 전이·노출·선택 매도) | `tools/run287_crisis_policy.py`, 일일 피처 `tools/run_crisis_signal_builder.py`, 적용 `tools/build_crisis_governed_target_books.py` | `risk_state.json` (§5) | 데이터 장애 처리는 D9 (제안: 현재 노출 유지, 신규 매수만 차단) |
| PORTFOLIO | 구 vNext 정책 | `tools/build_operating_target_books.py` | `target_main.csv`, `target_concentrated.csv` | 장부는 보존하고 승인된 기존 정책만 적용. 새 목표 생성 금지 |
| ROTATION | 신 A5 교체 경제성 + leader persistence | `tools/a5_model_portfolio.py`, `research/multi_asset_v1/decisions.py` (#847 보유 vs 자발적 교체 비교) | 교체 후보표 (보유 vs 교체 순기대효익) | 순위만으로 교체하지 않음. 검토 순효익이 없으면 제안 차단 |
| LEDGER | 구 회계 + 신 장부 규율 | `tools/run_daily_simulated_fill_ledger.py` | 장부 스냅샷 + NAV | accepted frontier·멱등성·명시 승인 범위의 기존 복구만 허용 |
| EVAL | 구 replay + 신 규율 | `tools/run_broker_ledger_replay.py` | 월간 공식 metrics | — |
| A3→ER→A5 / Context | 기존 기업평가·ER·배분 경로 | `run_run287_expected_return_challenger.py`, A3 packet, `a5_model_portfolio.py` | 검토 연구 제안·Context와 A6 근거 (P0/P1) | 공식 ER·비중은 null/차단, 독립 연구만 계속 |

---

## 5. A4 위험 감지 → 현금·종목 교체 (v1 사양)

**원칙: 새로 만들지 않고, 이미 있는 정식 정책을 일일 루프에 연결한다.** A4 부품은 코드에 이미 다 있다. 끊긴 것은 연결이다.

| 부품 | 기존 코드 | 역할 | 현재 문제 |
|---|---|---|---|
| 정식 위기 정책 | `tools/run287_crisis_policy.py` (`transition_state`, `exposure_policy`, `apply_selective_defense`, `sell_priority`) | 상태 전이·hysteresis·재진입 단계, 노출 목표, 선택 매도 순서. replay·모니터·목표 북이 함께 쓰도록 만든 순수 함수 | 없음. 그대로 쓴다 |
| 일일 피처 | `tools/run_crisis_signal_builder.py` (SPY/QQQ 이동평균·낙폭, VIX z, HY OAS, 10년물; PIT) | 매일 상태 판단 입력 | **정기 실행은 full rebuild의 sidecar 단계(`tools/run_full_rebuild_sidecars.py`)뿐이다.** 그래서 `outputs/crisis_signals/`는 rebuild가 멈춘 6/23 이후 갱신되지 않았다 |
| 목표 북 적용 | `tools/build_crisis_governed_target_books.py` (`--mode off/conservative/aggressive/learned`, `--run-broker-replay`) | 정식 정책을 목표 북에 적용하고 broker-ledger replay | 연구용으로만 실행됐다 |
| 일일 모니터 | `tools/run_daily_crisis_monitor.py` | 표시 전용 (목표 북·현금 불변) | NATIVE/PRIMARY 선택 입력(A1, EODHD 등) 실패로 잡 전체가 실패한다 |
| 호환 facade | `r1000_crisis_governor.py` | 구 파이프라인 호출용 | — |

**단일 출력** `risk_state.json` (매 거래일). 정식 정책 출력의 얇은 투영이며 새 계산을 넣지 않는다:
`{date, state, exposure_cap(=target_equity_weight), new_entry_mode(=block_new_buys), reentry_score, confidence, inputs_used[], inputs_missing[](=missing_components)}`

**입력 후보 (가격·권리·시점·사용 목적을 원본 계약으로 확인)**

| 축 | 시리즈 | 소스 |
|---|---|---|
| 추세·낙폭 | SPY, QQQ 종가 (50/200일선, 고점 대비 낙폭) | 기존 가격 캐시 |
| 변동성 | VIX (^VIX), 가능하면 VIX3M | yfinance |
| 신용 | HY OAS (`BAMLH0A0HYM2`), IG OAS (`BAMLC0A0CM`) | FRED 접근키와 별개로 시리즈 원권리자·용도·가용시각 검증 필요 |
| 금리 충격 | DGS10, DGS3MO | FRED |
| 유동성 | WALCL, RRPONTSYD, WDTGAL, DXY | FRED / yfinance |
| 폭 (breadth) | 유니버스 중 200일선 위 비율 | 가격 캐시에서 계산 |

과거 검증에는 용도별로 적격한 기존 ALFRED/원기관 vintage Reader를 재사용한다. 빈티지 존재만으로 모델 학습권·역사 PIT를 승인하지 않는다. 현재 FRED VIXCLS 대체 진단(#865)은 Native A4 적격 입력이나 공식 ER의 복구 증거가 아니다.

**상태와 노출 (정식 정책 값 그대로, 재최적화 전)**

| 상태 (설명용 이름 / 정식 이름) | 주식 노출 목표 | 신규 매수 | 축소 방식 |
|---|---|---|---|
| 정상 / GREEN | 정상 비중 | 허용 | — |
| 주의 / WATCH | 정상 비중 유지 | 차단 | 축소 없음 |
| 방어 / DEFENSE | 75% (바닥: Main 40%, Concentrated 30%) | 차단 | 선택 매도. thesis 훼손 → 추세·RS 붕괴 → 손실·고베타·고변동 → 중복 노출 → 낮은 확신 순으로 줄인다. 전 종목 일괄 축소가 아니다 |
| 위기 / CRISIS | 50% (같은 바닥) | 차단 | 같은 순서 |
| 재진입 1·2·3단계 / REENTRY_STAGE_1~3 | 정상 × 0.25 / 0.60 / 1.00 | 3단계부터 허용 | 새 위험이 없으면 단계를 유지하고, 올라가기만 한다 |
| 데이터 장애 / DEGRADED_DATA | **현행: 60%로 축소.** 제안(D9): 현재 노출 유지 | 차단 | 제안: 축소 없음 |

- **전이 규칙 (정식 정책)**: 정상에서 주의·방어로 갈 때는 2거래일 연속 확인이 필요하고, 위기는 즉시 들어간다. 방어·위기에서 풀릴 때는 재진입 점수 0.40 / 0.60 / 0.75를 따라 노출을 단계적으로 늘린다.
- **데이터 장애 (D9)**: 정식 정책은 핵심 입력이 없으면 시장 위험과 무관하게 주식을 60%로 줄인다 (현금 40%). 이 설계는 "데이터 장애는 위험 감지가 아니다"로 보고 현재 노출 유지 + 신규 매수 차단을 제안한다. 옵션 변경안은 연구로 비교하고, 원문 범위가 확인된 D9 및 해당 정책의 정확한 검토·승인 후에만 기본값을 변경한다. 데이터 장애를 정상 위험 상태로 만들지 않는다.
- **임계값**: v1은 고정 모드 임계값을 쓴다 (conservative 0.30/0.50/0.70, aggressive 0.20/0.40/0.60). `outputs/long_crisis_learning/best_thresholds.json`(learned 모드)은 전 구간에서 고른 값이면 B4 편향이므로, nested로 다시 학습하기 전에는 쓰지 않는다.
- **종목 교체**: v1의 교체는 "깨진 종목부터 줄이기"까지다. 줄인 자리를 더 강한 후보로 채우는 교체(현금 대신 교체)는 A5 보유 vs 교체 경제성과 함께 M6에서 사전 등록 실험으로 다룬다.
- **과거 실패 반영**: 고정 북에 일괄 방어를 적용한 오버레이는 CAGR 33.5% → 22.7%로 과잉 방어였다. 정식 정책의 선택 매도와 단계적 재진입이 그 대안이며, M3-2 비교에서 직접 확인한다.
- **평가 지표 (§7 하네스, PIT 입력)**:
  - MDD, CAGR
  - 보험 비용 = MDD 1%p 감소당 CAGR 손실
  - 방어 진입 횟수와 whipsaw 수
  - 바닥 후 60거래일 반등 포착률
  - 오경보율
  - 2020년(급락), 2022년(완만한 약세), 2025년 4월(관세 충격)을 따로 표시
- **채택 기준 (M3-2)**: 3개 안(`off` / `conservative` / `aggressive`, 모두 기존 모드)을 사전 등록하고 M2 하네스에서 비교한다. 두 북의 절대 MDD 개선 폭과 보험 비용 상한은 실행 전에 적는다. 채택은 사용자가 결정하고, 채택 전에는 `risk_state`를 표시만 한다 (shadow). Clean v2(M2B)가 완성되면 M6에서 다시 확인한다. 자동 승격은 금지한다.

---

## 6. 자동 운용 연결

기존 2시간 A2·일일 CIO·수요일 연구/A8 예약과 기존 Actions를 재사용한다.
이 문서의 시간표로 새 scheduler를 추가하거나 기존 Source·장부 소유자/한도를 변경하지 않는다.
적격 데이터 완료 이벤트→코드 precheck→기존 연구 재사용→판단→A5/A6→제안/승인→결과 저장을 연결한다.

- 동일 적격 입력은 `SKIP_UNCHANGED`; 만기·정정·촉매·source 실패는 해당 범위만 재검토한다.
- 필수 신선도·권리·시점·hash 실패는 의존 소비를 차단한다. 독립 진단의 정상 종료와 데이터 적격성은 다른 상태다.
- 오래된 장부는 accepted frontier를 보존한다. 새 genesis·자동 catch-up·월간 fullrun은 문서의 과거 승인 요약이 아닌 원문 범위와 실행 계약을 확인한다.
- 월간 학습 자동화는 기본적으로 challenger 제안 준비까지다. 학습 실행·Target·승격 권한을 새로 부여하지 않는다.
- 목표 북·장부·대외 발행은 기존 별도 승인 범위에서만 처리한다. 실제 source→decision→outcome과 다음 실행 소비 없이 운영 완료라고 표시하지 않는다.

---

## 7. 깨끗한 백테스트 v2 사양

1. **PIT 유니버스 (B1)**: 매월 그 시점에 상장된 미국 보통주 중 시가총액 상위 1,000.
   - 상장·폐지 이력: Alpha Vantage LISTING_STATUS (기존 수집기)
   - 주식수: SEC companyfacts `dei:EntityCommonStockSharesOutstanding` (공시 시각 기준)
   - 상장폐지 종목 가격: Alpaca 과거 데이터를 먼저 확인하고, 부족하면 EODHD (D8)
   - 대안: iShares IWB 과거 보유내역 조회가 가능한지 Codex가 먼저 확인하고, 더 싸고 정확한 쪽을 쓴다
   - 가격이 없는 종목 수와 그 비중을 보고하고, 민감도를 분석한다
2. **수동 리스트 (B2·B3)**: `themes.yaml`, `cycle_play_universe.yaml`, `adr_universe.yaml`, `strategic_global_hardware_universe.yaml`의 각 종목에 **git 최초 추가 커밋 날짜를 `available_from`으로 부여**한다. 그 이전 날짜에는 사용하지 않는다. 이렇게 하면 대부분 2026년 이후에만 유효해진다.
3. **매크로 (B6)**: ALFRED vintage as-of 값만 사용한다.
4. **재무**: SEC accepted 시각 + 1거래일부터 사용한다. FSDS 수정을 반영했는지 검증한다.
5. **모델**: 기존 월간 walk-forward + 126일 embargo를 유지한다.
6. **정책 파라미터 (B4)**: `best_by_cagr` 전 구간 선택을 폐지한다. 매년 그 이전 데이터만으로 고르는 **expanding-window nested 선택**으로 바꾼다.
7. **다중검정 (B5)**: 실행한 trial 수를 기록하고 Deflated Sharpe Ratio, 백테스트 과적합 확률(PBO)을 보고한다.
8. **비용**: 25bps + 슬리피지 민감도 (50/100bps), next-close 체결, 현금 이자.
9. **재현성**: 입력 스냅샷 해시를 고정한다. 2회 실행 결과가 같아야 한다.
10. **결과 표**: `현행(편향 포함)` / `B1 수정` / `B1~B3·B6 수정 (Clean 데이터)` / `+ B4 nested = Clean v2`. Main·Concentrated 각각 CAGR, MDD, Sharpe, 회전율, SPY 대비를 적고, Clean v2에는 DSR·PBO·trial 수를 더한다. 재학습이 필요한 열은 rebuild 2회로 묶는다 (D2c). **Clean v2는 검증할 연구 기준선 후보이며 결과 기록, 공식 보고 기준선 교체, Champion 승격은 각각 분리한다. 정확한 결과·검토·원문 승인 없이 자동 변경하지 않는다.**
11. **검증 분리**: 역사 replay의 개발·선택·holdout 사용 이력을 기록하고, AI 사전지식 편향과 반복 최적화 위험을 표시한다. 사전 동결 Forward Test는 별도로 평가한다. 새로운 장부만 만들었다고 독립 OOS가 성립하지 않는다.

---

## 8. 현실적 기대치

- 편향(B1~B5)을 제거하면 **35%/50%보다 상당히 낮아질 가능성이 높다.** 얼마나 낮아질지는 측정 전에는 모른다.
- 집중형 성장 포트폴리오로 MDD 25%를 지키면서 높은 CAGR을 내기는 어렵다. 2020년(급락)과 2022년(장기 약세)을 모두 견디는 A4가 필수이고, 그 보험 비용은 CAGR에서 나간다.
- 판단 규칙: Clean v2에서 Main이 비용 차감 후 SPY를 의미 있게 이기지 못하면, A4 튜닝보다 **알파 코어 재점검이 먼저**다.
