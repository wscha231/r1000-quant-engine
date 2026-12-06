# WORKBOARD — R1000 시스템 완성 진행판

> **유일한 실행 계획/진행표.** 근거와 상세는 `docs/SYSTEM_COMPLETION_PROPOSAL_20261206.md`(계획)와 `docs/HYBRID_ENGINE_DESIGN_20261206.md`(설계: 엔진 결합, 누수 감사, A4, 자동 운용, 깨끗한 백테스트), 데이터 현황과 데이터 계층 계획은 `docs/DATA_AUDIT_20261206.md`.
> Codex 지시는 중장기 프롬프트 `docs/CODEX_LONGTERM_PROMPT_20261206.md` 하나로 한다 (세션마다 전체를 붙여 넣는다). 작업별 세부 지시는 `docs/CODEX_MASTER_PROMPT_20261206.md` 5~8절, 12/06 Claude 세션 인계 보고는 `docs/WORK_REPORT_20261206.md`.
>
> **현재 단계: H0 인계 정리** (단계 H0~H5와 종료 기준은 중장기 프롬프트 3절)
> `#670` 코멘트 스트림은 2026-12-06부로 동결(읽기 전용 이력)한다. 새 상태 보고는 이 파일과 자동 생성 `STATUS.md`로만 한다.
> 모든 PR은 아래 한 줄(M#-n)에 대응해야 하며, 머지 시 해당 줄의 상태와 근거(run URL/PR)를 갱신한다.
> 안전 경계(`AGENTS.md`): RESEARCH_ONLY · 실거래 금지 · 자동 승격 금지 · 사용자 승인 없는 fullrun 금지 — 변경 불가.

## 목표와 운영 방향 (고정, 재해석 금지)

- 목표: 비용 차감 후 장기 복리수익률 최대화. 제약: Main·Concentrated 각각 MDD 절대 25% 이내. CAGR 35%/50%는 참고치.
- 운영 방향 4축:
  1. 최고 수익률
  2. 위험 감지 시 A4로 현금 비중 조절과 종목 교체
  3. 자동 데이터 갱신에 의한 자동 운용
  4. 백테스트로 성과 검증
- 결합 원칙: 구 엔진의 실행 기계 + 신규 엔진의 검증 규율. 두 엔진의 백테스트 결과 중 좋은 쪽을 고르지 않는다.
- 운용: RESEARCH_ONLY 모의 장부. 실거래는 사용자 수동 결정.

## 사용자 결정 (M0)

| ID | 결정 | 권장 | 상태 |
|---|---|---|---|
| D1 | 모의 장부: 새 forward 장부 genesis(A) vs 92세션 catch-up(B) | A | APPROVED (12/06) |
| D2 | (a) 엔진 full rebuild 1회 승인 (M2 준비 후, 현재 master 챔피언 설정) (b) 이후 챔피언 월간 정기 재학습 상시 승인 (c) 깨끗한 백테스트(M2B)용 연구 rebuild 최대 2회 (각 실행 직전 SHA 확인) | 모두 승인 | APPROVED (12/06) |
| D3 | 연구용 가격 소스 = 무료 1차 + 교차검증 1개 (Alpaca SIP는 선택 보강) | 승인 | APPROVED (12/06) |
| D4 | 관문 3단계 체계 (A 하드 / B 강등+표기 / C 절차) + 새 장부 5세션 이하 자동 순차 복구 | 승인 | APPROVED (12/06) |
| D5 | 신규 레인·계약·레지스트리 동결 + 30일 이상 방치된 draft PR 정리 | 승인 | APPROVED (12/06) |
| D6 | 개인 이메일 하드코딩 제거, 저장소 private 전환 검토 | 승인 | APPROVED (12/06) |
| D7 | 공식 기준선을 깨끗한 백테스트 v2로 교체 (35%/50%는 역사 기록으로) | 승인 | APPROVED (12/06) |
| D8 | 상장폐지 종목 과거 가격: 보유 키로 무료 확인 후, 부족하면 유료 1회 구매 허용 여부 | 조사 후 결정 | APPROVED (12/06) |
| D9 | A4 데이터 장애(DEGRADED_DATA) 시: (A) 현재 노출 유지 + 신규 매수 차단 vs (B) 현행 정식 정책대로 주식 60%로 축소 | A | APPROVED (12/06) |
| D10 | 데이터 계층(M5-4 ~ M5-10)을 M1~M3 재개보다 먼저 한다 | 예 | APPROVED (12/06) |
| D11 | `docs/DATA_AUDIT_20261206.md` 7절의 매크로 시리즈(고용·은행·정부 현금흐름 등)를 수집·저장한다. 엔진 피처 채택은 별도 A/B | 예 | APPROVED (12/06) |
| D12 | Drive의 companyfacts.zip 중복 사본(10개 이상, 약 14GB)을 최신 + 직전 1개만 남기고 정리한다 | 예 | 질문 중 (12/06) |
| D13 | (12/06 다시 씀, 근거 `docs/M5_10_LONG_HISTORY_DIAGNOSIS_20261206.md`) 엔진이 읽는 `alfred/` 보관본이 13개 중 4개(M2SL·WALCL·CPIAUCSL·UNRATE)뿐이다. 나머지 9개(VIXCLS·DGS10·BAMLH0A0HYM2·DTWEXBGS·RRPTSYD·WDTGAL·CPILFESL·PPIFDG·SAHMREALTIME)는 `SCOPED_ALFRED_IDS`라 scoped ALFRED 요청으로만 수집된다. 이 9개 시리즈의 scoped 요청 1건을 만든다 (요청 파일·해시·예상 호출 수는 Claude/Codex, 실행 승인은 사용자). BAMLH0A0HYM2는 이용 조건상 과거 3년뿐이다 | 예 (요청 내용 확인 후) | 질문 중 (12/06) |
| D14 | `free_data_daily_update.yml`은 A1 관리형 가격 수집(Alpaca SIP)의 코드 고정 대상이다 (`tools/alpaca_sip_managed_refresh.py` `PIN_PATHS`: 이 YAML, `requirements_github.txt`, `tools/run_daily_market_session_gate.py` 등 10개). 바꾸면 소유자가 A1 control(`A1_MANAGED_OHLCV_CONTROL` secret + #448 OWNER 승인 코멘트)을 다시 발급할 때까지 A1 수집이 `MANAGED_CODE_DRIFT`로 멈춘다. M5-4·M5-5·M5-7의 YAML 변경을 (A) 이 파일에 묶어서 하고 머지 후 소유자가 A1 control을 1회 재발급 vs (B) 고정 파일은 두고 다른 기존 일일 잡에 넣기 (M4-2 통합 때 정리) | A (D3상 A1은 선택 보강이라 잠시 멈춰도 운용 영향 작음. M4-2 통합 때도 어차피 재발급 필요) | 질문 중 (12/06) |
| D15 | M1-5 복구: `earnings_estimates_daily`가 10/29 이후 매일 `missing_collector_transaction_marker`로 실패한다 (Drive 추정치 아카이브에 collector 거래 표식이 없음). 코드에 있는 복구 경로는 기존 소유자 복구 범위의 `source_only_forward`(MU·FMP 1회, 소유자가 작성하는 24시간 이내 단일 실행 정보 + SHA256, `docs/EARNINGS_CONSENSUS_SOURCE_V2.md` 2026-10-28 절) 하나다. 표식이나 실행 정보를 에이전트가 만들지 않는다. (A) 소유자가 실행 정보를 발행해 1회 복구 실행 vs (B) 새 아카이브 세대를 시작하는 설계 PR (D5 동결 예외 필요) | A | 질문 중 (12/06) |
| D16 | `long_history_research` 예약 실행이 데이터를 쓰고 검증까지 끝내도 실패로 끝난다 (품질 PARTIAL·PARTIAL_COVERAGE면 exit 2, SEC 발행사 2곳의 영구 공백 때문에 항상 해당). 120분 제한도 빠듯하다 (12/05 성공 경로 112분, 최근 7회 중 3회 취소). (1) 워크플로에서 `remote_verified`·연구 재계산이 참인 exit 2를 Tier B 성공으로 처리하고 품질을 잡 요약에 표시 (2) SEC 개별 다운로드 연결 끊김 2회 재시도 (3) 시간 제한 120→180분 + HYBRID_AUTO 구조 검사의 120분 조건 동시 수정. 셋 다 `AUTO_PINS` 파일 변경이라 HYBRID_AUTO 프로필을 나중에 쓰려면 다시 묶어야 한다 | 예 | 질문 중 (12/06) |

- 2026-12-06 사용자가 대화에서 D1~D9 권장안을 일괄 승인했다.
- 2026-12-06 데이터 점검 뒤 사용자가 "시스템에 필요한 데이터들을 파악후 업데이트되게 하고 codex에 아까꺼 까지 넘길 총괄 프롬포트작성"이라고 지시했다. 앞서 "우선 보류하고 … 데이터 수집과 저장 자동업데이트 등을 손보고싶다"는 지시와 함께 D10(데이터 계층 먼저)과 D11(시리즈 수집) 승인으로 기록한다. M5-10은 이 요청 범위(시스템에 필요한 데이터의 자동 갱신)에 들어가므로 TODO로 올렸고, 그중 저장소의 FRED·ALFRED 수집 범위 변경은 D13 승인 전에는 하지 않는다.
- 2026-12-06 사용자가 "여기서 너가 진행해바"로 데이터 계층 1단계를 Claude가 직접 진행하도록 했고, 작업별 새 브랜치(`claude/<작업>-…`)와 작업별 draft PR을 승인했다. 문서 PR #864는 문서만 유지한다.
- 2026-12-06 사용자가 사용량 문제로 오늘의 계획과 진행 중 작업을 Codex에 넘기도록 지시했다 ("작업보고서와 명령프롬포트 작성 단기적인 계획이 아닌 중장기"). Claude가 연 PR #864~#867은 Codex가 이어받는다 (중장기 프롬프트 H0). 실행 계획은 단계 H0~H5와 단계별 종료 기준으로 정리했다.
- D2의 각 실행은 Codex가 사전 검사 통과와 대상 커밋을 보고한 뒤 `FULLRUN_APPROVED <SHA>`로 확정한다 (`AGENTS.md`: 사전 검사 통과 후, 대상 하나에 대한 명시 승인).
- D8의 유료 데이터 구매와 D6의 저장소 private 전환은 조사·검토 결과를 본 뒤 따로 결정한다.

## 마일스톤

상태: `TODO` · `DOING` · `DONE(근거)` · `BLOCKED(원인 → 필요한 결정)`

| ID | 작업 | 수용 기준 | 상태 |
|---|---|---|---|
| M1-1 | 일일 `STATUS.md` 자동 생성 (기존 `run_agent_board.py` 재사용 우선) | 3거래일 연속 자동 갱신 | TODO |
| M1-2 | `docs/GATE_TIERS.md` + `AGENTS.md` 관문 절 수정 (D4 후) | 문서 머지, Tier A 목록 불변 | TODO |
| M1-3 | `after_close_daily` BLOCKED 보고 후 정상 종료 | 2회 연속 성공 | TODO |
| M1-4 | `daily_crisis_monitor`: 선택 입력(NATIVE/PRIMARY) 실패는 Tier B 표기, 상태(데이터 장애 포함)를 기록하고 잡은 성공. 모니터는 표시 전용 유지 | 2회 연속 성공 | TODO |
| M1-5 | `earnings_estimates_daily` `missing_collector_transaction_marker` 수정 | 2회 연속 성공 | BLOCKED(Drive 아카이브에 collector 거래 표식 없음 → D15 소유자 복구 결정) |
| M1-6 | `adr_candidate_monthly` 빈 결과 방어, `weekly_data_refresh` commit 단계 수정 | 각 1회 이상 성공 | TODO |
| M1-7 | 13F 2026Q3 파싱 커버리지(14.7%) 원인 수정 또는 partial 표기 진행 | 13F/smart money 성공 또는 PARTIAL 성공 | TODO |
| M1-8 | 교훈 원장 12.6k줄 → `docs/RULES.md`(≤300줄), 핸드오프 문서 포인터화, CLAUDE.md 기준선 "재현 안 됨" 표기 | 필독 문서 총량 ≤1,000줄 | TODO |
| M1-9 | 이메일 하드코딩 제거 → `SEC_USER_AGENT` 환경변수 (D6). 추가 제안: `r1000_config.py` `fred_api_key` 기본값의 FRED 키 제거 → `FRED_API_KEY` 환경변수만 (사용자가 키 재발급 후) | 저장소 내 개인 주소 0건 (+ 소스 내 키 0건) | TODO |
| M2-1 | 준비도 순환 의존 진단 (`universe breadth scoped evidence`, `SEC enriched source manifest`) | 원인 문서 + 수정 PR | TODO |
| M2-2 | full rebuild 실패 원인 재현·수정 (quick rescore로 선검증). 8/1 실행은 346분으로 제한 350분에 근접 → 시간 여유 확보 포함. 첫 데이터 단계 차단(`historical_macro_inputs_unbound`)은 M5-10 선행 | quick rescore 성공 run | TODO |
| M2-3 | 승인된 full rebuild 1회 (D2a) | `scored_latest` + target book + `official_metrics` | TODO |
| M2-4 | 고정 스냅샷 하네스 (입력 해시 고정, replay 2회 동일). 기존 빠른 replay 워크플로 `alphaops_replay_sidecars_manual` 복구 포함 (6/11 이후 성공 0회, push마다 job 0개로 실패) | 2회 동일 결과 + replay 워크플로 성공 run | TODO |
| M2-5 | 현행(편향 포함) 수치 귀속 분석 (6월 35.2% → 8월 21.2% → 이번), Concentrated MDD -51.5%·OOS -11.3% 해명 | 분석 문서 머지 | TODO |
| M2-6 | full rebuild 단계 분리·체크포인트: 데이터 → 피처 → 학습 → 스코어 → replay 단계별 산출물을 Drive에 저장하고 실패한 단계부터 재시작 | 단계별 실행 시간 기록 + 중간 실패 후 재시작 1회 성공 | PROPOSED |
| M2B-1 | PIT 유니버스: 상장·폐지 이력 + SEC 주식수 × 가격 → 월별 시총 상위 1,000. 상장폐지 종목 가격 확보 조사 (D8). 12/06 점검: AV 상장 목록의 폐지 항목 0건, 가격 캐시의 폐지 종목 0개 | 월별 유니버스 + 커버리지·누락 보고 | TODO |
| M2B-2 | 수동 리스트(themes/cycle play/ADR/하드웨어) 종목별 git 최초 추가일 → `available_from`, 이전 사용 금지 | 시점화 테이블 + 적용 테스트 | TODO |
| M2B-3 | 정책 선택 nested화: 전 구간 `best_by_cagr` → expanding-window 선택 | nested 결과 재현 | TODO |
| M2B-4 | 다중검정·재현성: trial 수, Deflated Sharpe/PBO, 스냅샷 2회 동일 | 보고서 | TODO |
| M2B-5 | ablation 결과표 (현행 / B1 수정 / B1~B3·B6 수정 / +B4 nested = Clean v2), 재학습 rebuild 2회 (D2c) → D7 시 기준선 교체 | 결과표 머지, `CURRENT_BASELINE` 갱신 | TODO |
| M3-1 | A4 v1 연결: 일일 피처(`run_crisis_signal_builder`) 매일 갱신 → 정식 정책(`run287_crisis_policy`) → `risk_state.json`, 채택 전에는 표시만. D9용 `degraded_data_mode` 옵션. 전제: M5-5·M5-6 (신호 빌더가 4/20에 멈춘 `cache_macro`를 읽음) | 매일 `risk_state` 산출 + STATUS 표시 | TODO |
| M3-2 | A4 사전 등록 비교: `build_crisis_governed_target_books --mode off / conservative / aggressive` (M2 하네스), 채택 안만 챔피언에 적용 | 비교표 + 채택 결정 (사용자) | TODO |
| M3-3 | `R1000_FORWARD_V2` 장부 genesis (D1=A), 7/27 장부 읽기 전용 보존 | genesis run + Drive readback | TODO |
| M3-4 | 일일 루프가 새 장부 frontier + `risk_state` 사용, 92세션 catch-up 기본 비활성, 5세션 이하 자동 복구 (D4) | 10거래일 연속 성공 + 1회 실패 후 자동 복구 | TODO |
| M4-1 | 업무 로직 → Python CLI (`daily-data`/`daily-paper`/`monthly-engine`/`status`) | 로컬과 CI가 같은 명령 | TODO |
| M4-2 | 워크플로 55 → ≤12 (나머지 `.github/workflows_archive/`) | 개수 ≤12, YAML 각 ≤200줄 | TODO |
| M4-3 | PR 빠른 CI(≤10분) / 야간 전체 검사 분리 | PR CI 중앙값 ≤10분 | TODO |
| M4-4 | `tools/` CORE/SUPPORT/RESEARCH/ARCHIVE manifest, ARCHIVE 이동 | manifest 머지 | TODO |
| M5-1 | 가격 교차검증 소스 1개 + 커버리지 리포트 (D3) | `daily_data` 10/10, 커버리지 ≥98% | TODO |
| M5-2 | companyfacts 정기 갱신, estimates/13F 정상화, A4용 FRED·ALFRED 자동 갱신. 12/06 D10 승인으로 M5-5·M5-7·M5-8·M5-10이 나눠 수행 (13F는 M1-7) | 나눈 줄이 모두 DONE이면 함께 DONE | TODO |
| M5-3 | 월간 정기 재학습 자동화 (D2b) | 월간 잡 1회 성공 | TODO |
| M5-4 | 전 종목 일일 가격 증분: `--price-mode universe` 추가 (유니버스 + 벤치마크·ETF), 10거래일 겹침 + 조정 변경 시 종목 전체 재다운로드, 종목별 manifest, Drive `cache_prices/` 되쓰기. 첫 실행으로 7/2 이후 공백 채우기 | 5거래일 연속 활성 종목 ≥98%가 직전 NYSE 세션 봉 보유 | DOING (PR #867 `claude/m5-4-universe-prices`: `--price-mode universe` + 분할·배당 겹침 검사, 일일 잡 연결과 첫 수동 실행은 D14 대기) |
| M5-5 | 매크로 저장소 통합: 단일 레지스트리, FRED/ALFRED 매일 갱신 → `data_pit/macro` PIT 표 → 엔진 호환 `cache_macro` 생성(DGS3MO 복구), A4 원천 표 변환, Daily Treasury Statement·MTS·입찰 수집 (D11) | 5거래일 연속 전 시리즈 신선도 충족, `cache_macro` 16개 파일 최신, `available_at` 누락 0 | TODO (YAML 위치는 D14 대기) |
| M5-6 | 일일 스냅샷 VIX 복구: `^VIX` 실패 시 FRED VIXCLS 대체 + source 표기, fail-closed 검사 유지 | 3거래일 연속 `regime_state` 산출 | DOING (PR #865 `claude/m5-6-vix-fallback`: 이력 실패 코드 기록 + FRED VIXCLS 대체, 머지 후 3거래일 확인) |
| M5-7 | 재무 신선도: companyfacts 주 1회 자동, FSDS 2026q2·q3 백필 + 분기 자동, `cache_sec_actual` 재생성, Drive 사본 정리 (D12 승인 시에만) | companyfacts 나이 ≤7일, FSDS 최신 분기 포함, 사본 ≤2개 | TODO |
| M5-8 | 이벤트: 추정치 커버리지 6% → ≥80% (M1-5 이후), 실적 발표일을 8-K Item 2.02 accepted 시각으로 수집 (FMP 대체), top manager 분기 갱신 | 추정치 ≥80% 5일 연속, 실적 발표일 최근 4분기 ≥95% | TODO |
| M5-9 | 데이터 신선도 보드: 카탈로그에 매크로·종목별 가격·A4 원천·long-history 저장소 추가, 준비도는 `common_coverage_end` 기준, `STATUS.md` 데이터 표, STALE 판정 테스트 | fixture STALE 테스트 통과 + STATUS 표 3일 연속 | DOING (PR #866 `claude/m5-9-freshness-board`: fixture 테스트 통과, 보드는 `sec_form4_daily_refresh` 진단 단계, 첫 CI의 카탈로그 해시 고정 실패는 해시 갱신 커밋으로 수정, 머지 후 3거래일 확인) |
| M5-10 | 엔진 매크로 체인 복구: `long_history_research` 실패 원인 수정과 FRED·ALFRED 수집 재개(범위 승인은 D13), 엔진 13개 시리즈의 저장소 커버리지 확인, collector와 파이프라인 호출부에 저장소 객체와 매크로 가격 이력을 넘기는 최소 수정 (대체 경로 없음) | `long_history_research` 예약 실행 3회 연속 성공, 13개 시리즈 as-of 투영이 최근 발표일까지 존재, 소형 설정 `build_feature_store`가 `historical_macro_inputs_unbound` 없이 통과 | DOING (진단 완료: `docs/M5_10_LONG_HISTORY_DIAGNOSIS_20261206.md`. 수정은 D16, 9개 시리즈 수집은 D13 대기) |
| M6-1 | 수익 극대화 연구 (Clean v2 위에서만): A4 노출 맵·재진입, 교체 규칙(A5 보유 vs 교체 + leader persistence), Concentrated 비중, V7 A/B/C | ship gate + 절대 MDD≤25% + 사용자 승인 | TODO |
| M7-1 | A3/ER/A5/A8 산출 → shadow 장부로 하네스·일일 루프에 연결 (성공 조건 아님) | shadow NAV가 STATUS에 표시 | TODO |

순서 (12/06 D10 승인. 단계 H0~H5와 종료 기준은 `docs/CODEX_LONGTERM_PROMPT_20261206.md` 3절):

- H0 인계 정리: PR #864~#867 CI 확인·Codex 리뷰, D13 요청 내용 보고.
- H1 데이터 계층: M5-9 + M5-6 → M1-5 → M5-4 → M5-10 → M5-5 → M5-7 → M5-8 (+M1-7) → M5-1. M1-9는 사용자가 FRED 키 재발급을 알린 뒤.
- H2 운영 정상화 + 엔진 복구: M1-4, M1-3 → M1-1 → M1-6 → M1-8 → M1-2 ‖ M2-1 → M2-2 → M2-4 → M2-3 (`FULLRUN_APPROVED <SHA>`) → M2-5
- H3 A4·forward 모의 장부 (M3-1 → M3-4) ‖ 깨끗한 백테스트 (M2B-1 → M2B-5)
- H4 단순화·정기 재학습: M4-1 ~ M4-4, M5-3
- H5 수익 극대화 M6-1 + 연구 레인 통합 M7-1 (분기 주기로 계속)

M2-6은 보류 상태로 두되, M5-4·M5-5·M5-7이 그 데이터 단계를 채운다. 다음 full rebuild의 첫 단계 차단(`historical_macro_inputs_unbound`)은 M5-10이 푼다.

## 막힘 / 사용자 질문 (예·아니오로)

- D12: Drive companyfacts.zip 중복 사본을 최신 + 직전 1개만 남기고 정리할까요? (권장: 예)
- D13: 엔진 9개 시리즈(VIXCLS·DGS10·BAMLH0A0HYM2·DTWEXBGS·RRPTSYD·WDTGAL·CPILFESL·PPIFDG·SAHMREALTIME)의 scoped ALFRED 요청 1건을 만들어 실행할까요? 요청 내용(범위, 호출 수, 해시, 이용 조건)을 보고하면 답한다 (권장: 예)
- D16: `long_history_research`의 exit 2(데이터는 검증 완료, 품질만 PARTIAL)를 Tier B 성공으로 처리하고, SEC 연결 끊김 재시도와 시간 제한 180분을 함께 넣을까요? (권장: 예)
- D14: M5-4·M5-5·M5-7의 YAML 변경을 `free_data_daily_update.yml`에 하고, 머지 후 A1 관리형 수집 control을 1회 다시 발급할까요? (권장: 예. 아니오면 다른 기존 일일 잡에 넣는다)
- D15: M1-5 복구를 위해 소유자가 `source_only_forward` 단일 실행 정보(MU·FMP 1회, 24시간 이내)를 발행해 1회 실행할까요? (권장: 예)
- FRED 키 재발급 + GitHub secret `FRED_API_KEY` 갱신 (사용자 작업, 권장: 즉시)
- M2-6 (rebuild 단계 분리): 사용자 요청으로 보류 중

## 갱신 규칙

1. 작업 시작 시 해당 줄을 `DOING`으로 바꾼다. 동시에 `DOING`은 마일스톤당 최대 2줄.
2. 완료는 수용 기준을 충족한 **실행 근거(run URL 또는 PR)** 와 함께만 `DONE`.
3. 하루 이상 막히면 `BLOCKED(원인 → 필요한 결정)`로 바꾸고 위 "막힘" 절에 예/아니오 질문을 적는다. 우회 장치를 만들지 않는다.
4. 새 작업이 필요하면 표에 `PROPOSED`로 추가하고 사용자 승인 후 `TODO`로 바꾼다.
