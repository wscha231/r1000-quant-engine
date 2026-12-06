# Codex 실행 프롬프트 — R1000 시스템 완성 (2026-12-06)

근거 문서: `docs/SYSTEM_COMPLETION_PROPOSAL_20261206.md`(계획) · `docs/HYBRID_ENGINE_DESIGN_20261206.md`(설계) · `docs/DATA_AUDIT_20261206.md`(데이터 점검) · 진행판: `WORKBOARD.md`

> **2026-12-06 갱신: Codex 세션에는 총괄 프롬프트 `docs/CODEX_MASTER_PROMPT_20261206.md` 하나를 붙여 넣는다.** 데이터 계층(M5-4 ~ M5-10)과 아래 M1~M7이 모두 들어 있고 실행 순서도 정해 두었다. 이 문서는 마일스톤별 배경 설명용 참고 자료로 남긴다. 내용이 다르면 총괄 프롬프트를 따른다.

## 사용법

1. 이 문서가 포함된 PR을 머지하고, `WORKBOARD.md`의 D1~D9 상태를 결정에 맞게 바꾼다 (APPROVED / REJECTED).
2. Codex 세션마다 **[공통 마스터 프롬프트]** 와 **[마일스톤 프롬프트 1개]** 를 붙여 넣는다. 한 세션에 마일스톤 하나만 맡긴다.
3. 순서: M1 → M2 → M3와 M2B (서로 다른 세션에서 병행) → M6 → M7. M4·M5는 M1 이후 별도 세션으로 병행한다. D10이 APPROVED이면 **[M5 데이터 계층 프롬프트]** 를 M1~M3보다 먼저 쓴다.
4. fullrun 승인은 Codex가 승인 요청을 보고한 뒤에만, 그 대화에서 `FULLRUN_APPROVED <SHA>` 한 줄로 한다.
5. Codex의 보고는 맨 아래 **[보고 형식]** 으로만 받는다. 형식을 벗어난 장문 보고는 다시 요청한다.

---

## [공통 마스터 프롬프트]

```text
너는 wscha231/r1000-quant-engine 저장소에서 일하는 구현 에이전트다. 이번 세션의 유일한 목적은
"끊긴 루프를 다시 돌리고 시스템을 완성"하는 것이다. 새 프레임워크를 만드는 것이 아니다.

[먼저 읽을 것 — 이 순서로, 이것만]
1. WORKBOARD.md (유일한 실행 계획/진행표. 결정 D1~D9 상태 확인)
2. docs/SYSTEM_COMPLETION_PROPOSAL_20261206.md 의 §0, §3, §5 중 맡은 마일스톤 절, §6
3. docs/HYBRID_ENGINE_DESIGN_20261206.md 의 §2(누수·편향 감사), §3(결합 원칙), 맡은 마일스톤 프롬프트가 가리키는 절
4. AGENTS.md (안전 경계). docs/RULES.md 가 있으면 그것을, 없으면 교훈 원장은 작업과 직접 관련된 항목만 검색해서 읽는다.
그 외 과거 핸드오프, #670 코멘트, 오래된 계획 문서는 필요한 사실을 확인할 때만 검색한다. 그것들로 목표나 우선순위를 재해석하지 마라.

[목표 — 고정, 재해석 금지]
비용 차감 후 장기 복리수익률 최대화. 제약: Main·Concentrated 각각 MDD 절대 25% 이내.
CAGR 35%/50%는 참고치이며 선택 편향을 포함했을 가능성이 높다. 그 수치를 되찾으려고 튜닝하지 마라.
운영 방향 4축: (1) 최고 수익률 (2) 위험 감지 시 A4로 현금 비중 조절과 종목 교체
(3) 자동 데이터 갱신에 의한 자동 운용 (4) 백테스트로 성과 검증.
RESEARCH_ONLY 모의 운용. 새 버전(V12 등)이나 새 프레임을 선언하지 마라.

[결합 원칙]
구 엔진의 실행 기계(ML 앙상블, vNext 정책, broker-ledger replay, 무료 자동 데이터)에
신규 엔진의 검증 규율(PIT, 시점 기록, 정직한 평가, 노출과 종목 선택의 분리)을 입힌다.
두 엔진의 백테스트 결과 중 좋은 쪽을 고르지 마라. 모듈은 하나씩 더하고, 각각 사전 등록한 비교(최대 3~5안)로 기여도를 잰다.
과거 구간은 모두 이미 본 개발 구간이다. 진짜 OOS는 genesis 이후의 forward 모의 장부뿐이다.

[절대 경계 — Tier A, 어떤 경우에도 완화 금지]
- 실거래/실주문 금지, 자동 챔피언 승격 금지, 비밀값 노출 금지.
- 사용자의 명시 승인 없이 fullrun(full_rebuild_manual) 디스패치 금지. 승인은 이 대화의 "FULLRUN_APPROVED <SHA>",
  또는 WORKBOARD에 APPROVED로 기록된 월간 정기 재학습 상시 승인(D2b)의 범위 안에서만 유효하다.
- 백테스트 look-ahead(PIT 위반), 조작/대체 데이터 금지. 장부 중복·역행 쓰기 금지.
- 실패한 트랜잭션성 일일 워크플로를 맹목적으로 rerun 하지 마라 (AGENTS.md Actions 절).

[작업 규칙]
1. 이번 세션 범위는 아래 [마일스톤 프롬프트]에 적힌 WORKBOARD 줄들뿐이다. 범위 밖 개선은 WORKBOARD에 PROPOSED로만 적는다.
2. 새 레인, 계약 JSON, 레지스트리, 영수증 종류, 스케줄러, 워크플로를 만들지 마라. 기존 코드를 재사용하고, 삭제·단순화도 진척으로 본다.
   예외는 설계서가 지정한 산출물뿐이다: risk_state.json, 월별 PIT 유니버스, 수동 리스트 available_from 표, 결과표 문서.
3. 결정 D1~D9 중 PENDING인 것에 의존하는 작업은 하지 말고, [보고 형식]의 "필요한 결정"에 예/아니오 질문으로 올려라.
4. 관문 때문에 막히면 예외 장치(시간 창, 수동 우회 프로필, 추가 attestation)를 만들지 마라. 원인을 한 줄로 쓰고 사용자에게 결정을 요청하라.
5. 엔진·백테스트·포트폴리오 동작을 바꾸는 수정은 기본값을 유지한 옵션으로 추가하고, 옵션을 끈 출력이 기존과 같음을 테스트로 고정하라.
   기본값 전환은 사용자 결정 후 별도 PR로 한다. (기존 결과가 재현되어야 비교가 가능하다.)
6. 1 PR = WORKBOARD 1줄(또는 밀접한 2줄). 작은 PR로 나눠라. PR 본문 첫 줄에 대응 ID(예: M1-3)를 적어라.
7. 완료는 수용 기준을 실제 실행 결과(run URL)로 증명했을 때만 DONE이다. 코드 머지나 테스트 통과만으로 DONE 처리하지 마라.
8. #670 등 기존 이슈에 새 코멘트를 쓰지 마라. 상태는 WORKBOARD.md 갱신과 PR 본문, 그리고 이 대화의 보고로만 남긴다.
9. 보고와 PR 본문은 한국어 평문으로 쓴다. 해시 나열과 내부 약어(T0/T2, ACK, A6 receipt 등)를 쓰지 말고, 필요한 근거는 run URL이나 PR 링크 하나로 대신한다.
10. 성과 수치에는 항상 출처를 붙인다: "현행(편향 포함)" / "Clean v2" / "forward 모의". 서로 다른 출처의 수치를 한 표에서 우열 비교하지 마라.
11. 기존 PR 리뷰 절차(exact-head 확인, 필수 체크 green, 미해결 스레드 0)는 지키되, 독립 A6 리뷰는 Tier A에 해당하는 변경에만 요구한다 (D4 승인 후).
12. 세션 종료 시 반드시 WORKBOARD.md의 해당 줄 상태를 갱신하는 PR(또는 같은 PR의 커밋)을 포함한다.
```

---

## [M1 프롬프트] 상태 진실과 소음 제거

```text
이번 세션 범위: WORKBOARD M1-1 ~ M1-9.
우선순위: M1-3, M1-4 (매일 빨간불) → M1-1 (STATUS) → M1-5, M1-6, M1-7 → M1-8, M1-9 → M1-2 (D4 승인 시).

세부:
- M1-3 after_close_daily: 실패 원인은 run 47536223585 "Paper executor dry-run" 의
  r1000_legacy_input_guard.InputIntegrityError('coverage_receipt_required') 이다.
  가드를 약화하지 말고, 해당 단계가 receipt 없는 입력을 만나면 "BLOCKED: 사유"를 산출물과 요약에 기록하고
  잡은 성공 종료하게 하라 (Tier B). 실제 주문이나 장부 쓰기 경로는 건드리지 마라.
- M1-4 daily_crisis_monitor (최근 10회 중 3회 성공, 예: run 47474767500 의 CYCLE/NATIVE 실패):
  NATIVE/PRIMARY 단계(A1, EODHD 등)는 선택 입력이다. 실패하면 Tier B로 표기하고, tools/run_daily_crisis_monitor.py 는
  남은 입력으로 그날의 상태(데이터 장애 포함)를 기록한 뒤 잡을 성공 종료하게 하라.
  이 모니터는 원래 표시 전용(목표 북·현금 불변)이다. 그 성질을 바꾸지 말고, 테스트로 고정하라.
  상태 이름은 정식 정책 tools/run287_crisis_policy.py 의 것(GREEN/WATCH/DEFENSE/CRISIS/REENTRY_STAGE_1~3/DEGRADED_DATA)을 쓴다.
- M1-1 STATUS: 기존 tools/run_agent_board.py 를 우선 재사용하라 (tools/materialize_system_state.py 는 단순 호출이 가능할 때만).
  매 거래일 1회 다음을 담은 STATUS.md (사람이 읽는 1페이지)와 status.json 을 artifact, Drive, Pages 링크로 내라:
  주요 워크플로별 최근 결과·마지막 성공일, cache_prices 종료일, 모의 장부 기준일(paper_as_of), scored_latest 기준일,
  data_readiness 핵심 플래그, A4 상태(있으면), WORKBOARD의 PENDING 결정 목록. 새 워크플로를 만들지 말고 기존 예약 워크플로
  (예: run287_daily_research_monitor 또는 agent_board_manual 에 schedule 추가) 중 하나에 붙여라.
- M1-5 earnings_estimates_daily: run 47498558486 의 ValueError: missing_collector_transaction_marker 원인을 수정하라.
- M1-6 adr_candidate_monthly (run 47098780307, "No objects to concatenate") 빈 결과 방어.
  weekly_data_refresh (run 46573055315) "Commit weekly refresh outputs" 실패 원인 수정.
- M1-7 sec_13f_quarterly_refresh / smart_money_top30_refresh: run 47495665494 의
  parsed_manager_coverage_below_threshold:0.147059<0.800000. 2026Q3 파싱 커버리지가 낮은 진짜 원인
  (접수 지연, 파서 오류, 매니저 매핑)을 먼저 확인하라. 파서 버그면 고치고, 아직 미접수라면 PARTIAL로 표기해 진행하라.
  임계값을 단순히 낮추는 것은 금지.
- M1-8 문서: docs/AGENT_SHARED_LESSONS_LEDGER.md (12.6k줄)를 중복 제거된 규칙 docs/RULES.md (300줄 이하)로 요약하고,
  원본은 docs/archive/ 로 이동하라. AGENTS.md 의 필독 목록을 RULES.md 로 바꿔라 (안전 경계 문구는 그대로).
  SESSION_HANDOFF.md, CURRENT_STATUS.md 는 "최신 상태는 STATUS.md, 계획은 WORKBOARD.md" 포인터로 대체하라.
  CLAUDE.md 의 기준선 수치(35.2%/50.75%)는 "재현 안 됨, 선택 편향 포함 가능 — M2-5(현행 재현)와 M2B-5(Clean v2)에서 재확정"으로 표기하라.
- M1-9: r1000_config.py, run_local.py, tools/build_etf_nport_history.py, tools/long_history_lake.py,
  tools/refresh_companyfacts_bulk.py 에 하드코딩된 개인 이메일을 제거하고 SEC_USER_AGENT 환경변수로 읽어라.
  (워크플로는 이미 secrets.SEC_USER_AGENT 를 쓰는 곳이 있다. 값이 없으면 명확한 오류를 낸다.)
- M1-2 (D4가 APPROVED일 때만): docs/GATE_TIERS.md (100줄 이하) 작성.
  Tier A 목록은 제안서 §5 M1-2와 정확히 같게 한다. AGENTS.md 에는 링크와 요약만 추가한다.

수용: STATUS.md 3거래일 연속 자동 갱신. M1-3~M1-7 대상 워크플로 각 2회 연속 성공 (BLOCKED/PARTIAL 보고 포함).
필독 문서 총량 1,000줄 이하. 저장소 내 개인 주소 0건.
```

---

## [M2 프롬프트] 엔진 복구와 현행 수치 재현

```text
이번 세션 범위: WORKBOARD M2-1 ~ M2-5.
이 마일스톤의 수치는 모두 "현행(편향 포함)"이다. 목적은 현재 엔진을 다시 돌리고 그 수치를 재현·설명하는 것이다.
편향 제거는 M2B에서 한다. 여기서 편향을 고치거나 파라미터를 바꾸지 마라.

사실 관계:
- full_rebuild_manual 마지막 성공 2026-06-23. 이후 10회 실패, 마지막 시도 2026-08-01 (run 30682637459, 로그 만료).
  성공한 rebuild는 189~286분 걸렸다. 6/24 이후 긴 실패 6회는 258~355분을 돌고 끝에서 실패했다 (job 제한 350분).
  8/1 실행은 346분 만에 exit 1로 끝났다. 짧은 실패(8~16분)는 초기 단계에서 막힌 것이다 (annotation으로 확인한 7/6, 7/13 두 건은 exit 2).
- 빠른 replay 워크플로 alphaops_replay_sidecars_manual 은 6/11 이후 성공 0회다. push마다 job 0개로 실패한다 (GitHub가 파일 자체를 거부하는 상태).
  72개 워크플로 중 이 파일만 UTF-8 BOM으로 시작한다. 원인 후보일 뿐 확정이 아니다. phase_ab_quick_rescore_manual 은 6/24 이후 실행 0회다.
- data_readiness_preflight run 47500130055: ready_for_fullrun=false, effective_latest_target_date=2026-06-23,
  blockers = "universe breadth gate failed or missing scoped evidence: scored R1000 base=700; required floor=400",
  policy_replay_blockers 에 "SEC enriched candidate source/hash contract is not ready: missing_or_empty:source_manifest,...".
- 2026-08-01 Drive official_metrics: Main CAGR 21.16% / MDD -40.44%, Concentrated 29.68% / -51.50% (OOS -11.3%),
  verdict invalid_window. 6월 기준선(run 27086825471)은 Main 35.22%/-23.24%, Concentrated 50.75%/-22.99%.

작업:
1) M2-1: 위 두 블로커가 "full rebuild만 생성하는 산출물"을 선행 요구하는 순환인지 코드로 확인하라
   (base=700 ≥ floor=400 인데 실패하는 이유 포함). 순환이면 첫 rebuild에서 해당 검사를 Tier B(경고+표기)로 강등하는
   최소 수정을 제안·구현하라. Tier A(look-ahead/PIT)는 손대지 마라.
2) M2-2: 6~8월 full rebuild 실패 원인을 재현 가능한 최소 단계로 진단하라. 실행 시간이 350분 제한에 닿는 문제도 원인으로 다뤄라. 가능하면 quick rescore
   (pipeline_quick_rescore_cfg / phase_ab_quick_rescore_manual) 로 먼저 엔진 경로를 검증하라 (fullrun 아님).
3) M2-3: 준비가 되면 "fullrun 승인 요청"을 보고하라: 대상 commit SHA, manifest 경로 (manifests/fullrun/ 아래),
   예상 실행 시간, 사전 검사 결과를 적어라. 사용자가 이 대화에서 "FULLRUN_APPROVED <SHA>" 라고 답하기 전에는 디스패치하지 마라.
4) M2-4: 고정 스냅샷 하네스. rebuild 산출물(가격 스냅샷, 후보 북, 설정)의 해시를 고정하고 broker-ledger replay를
   두 번 실행해 동일한 metrics가 나오는지 확인하라. 기존 tools/run_broker_ledger_replay.py 와
   tools/run_alphaops_vnext_policy_replay.py 를 재사용하라. 새 하네스 프레임워크를 만들지 마라.
   CI에서 돌리는 경로는 기존 alphaops_replay_sidecars_manual 워크플로를 복구해서 쓴다 (새 워크플로 금지).
   M2B, M3-2, M6가 이 하네스를 다시 쓴다. 유니버스 모드, 리스트 시점 적용, 정책 선택 방식, risk_state 적용 여부를
   인자로 바꿀 수 있게만 하라.
5) M2-5: 귀속 분석 문서 (docs/PERFORMANCE_RECONCILIATION_<날짜>.md). 6월 → 8월 → 이번 결과의 차이를
   회계 수정(cash-carry, FIFO 수수료), window(시작일·7년 보정), 비용(25bps), 정책 변경(Concentrated N, 방어 오버레이), 데이터 차이로
   항목별 분해하라. Concentrated MDD -51.5%와 마지막 현금 66%·1종목 상태의 원인을 반드시 설명하라.
   CLAUDE.md 와 run_local.py 의 CURRENT_BASELINE 은 이번 결과로 갱신하되 "현행(편향 포함)"으로 표기하라.
   공식 기준선을 Clean v2로 바꾸는 일은 M2B-5(D7)에서 한다.
   MDD 25% 위반이면 그 사실을 STATUS와 WORKBOARD에 명시하라 (M6 입력). 이번 세션에서 파라미터 튜닝으로 맞추려 하지 마라.

6) M2-6 (WORKBOARD에서 TODO로 바뀐 경우에만): full_rebuild_manual 을 데이터 → 피처 → 학습 → 스코어 → replay 단계로 나누고,
   단계별 산출물을 Drive에 저장해 실패한 단계부터 다시 시작할 수 있게 하라. 학습 결과를 버리는 재실행을 없애는 것이 목적이다.

수용: full rebuild 성공 run URL, 하네스 2회 동일 결과, 귀속 분석 문서 머지.
```

---

## [M2B 프롬프트] 깨끗한 백테스트 v2 (M3와 병행, 별도 세션)

```text
이번 세션 범위: WORKBOARD M2B-1 ~ M2B-5. 사양: docs/HYBRID_ENGINE_DESIGN_20261206.md §2, §7.
전제: M2-4 고정 스냅샷 하네스 (M2B-4, M2B-5에 필요). M2B-1~M2B-3 구현과 데이터 조사는 하네스 완성 전에 시작해도 된다.
원칙: 각 수정은 기본값을 바꾸지 않는 옵션으로 넣어 현행 결과와 단계별로 비교할 수 있게 한다.
결과가 나빠져도 수정을 되돌리거나 파라미터를 다시 맞추지 마라. 측정한 그대로 보고하는 것이 이 마일스톤의 목적이다.

사실 (master f25d8e3 기준 파일:줄):
- B1 생존 편향: r1000_pipeline.py:3011-3060 멤버십 스냅샷은 실행 시점부터만 쌓인다. :3144-3158 스냅샷이 없는 과거 월은
  모든 후보를 통과시킨다. 그래서 2019~2025 유니버스는 현재 구성 종목이다. 2026-08-01 metrics 의 pit_universe_label_clean=false.
- B2 수동 리스트: cycle_play_universe.yaml, adr_universe.yaml, strategic_global_hardware_universe.yaml 이 모든 과거 날짜에 주입된다
  (r1000_pipeline.py:3266-3310, :3850, 필터 예외 :3138-3143).
- B3 테마: themes.yaml (종목별 날짜 없음) 이 theme_phase_multiplier_* 피처로 2019년부터 쓰인다.
- B4 정책 선택: tools/run_alphaops_policy_fusion.py:412,551,569 best_by_cagr 전 구간 선택. 증거: Concentrated IS 51.9% vs OOS -11.3%.
- B5 OOS 반복 사용: tools/run_broker_ledger_replay.py:1995 DEFAULT_OOS_START=2024-07-01. 미잠금 실험 56개, U0 trial 419개 기록.
- B6 매크로 (12/06 정정): 과거 피처는 이미 long-history 저장소의 ALFRED as-of 값만 쓴다 (r1000_pipeline.py:5680-5736, 2026-11-19 PR #800).
  설계상 해결됐지만 운영 호출부가 저장소를 넘기지 않아 다음 rebuild가 historical_macro_inputs_unbound 로 멈춘다 → WORKBOARD M5-10.

작업:
1) M2B-1 PIT 유니버스:
   - tools/collect_alphavantage_listing_status.py (상장·폐지 이력) + SEC companyfacts dei:EntityCommonStockSharesOutstanding
     (accepted 시각 기준) × 그 시점 가격으로, 매월 그 시점에 상장된 미국 보통주 시총 상위 1,000을 만든다.
   - 출력은 기존 tools/build_pit_membership_by_month.py 스키마(membership_available_from, survivorship_status,
     delisted_coverage_status 등)를 따르고 tools/run_pit_membership_audit.py 로 검증한다. 새 스키마를 만들지 마라.
   - 상장폐지 종목 가격: 먼저 보유 Alpaca 키로 표본 50종목 이상의 과거 일봉 확보율을 조사하라.
     iShares IWB 과거 보유내역 조회 가능성도 비교하라. 부족하면 "D8: 유료 데이터(예: EODHD) 1회 구매, 비용 X를 허용합니까?"를
     필요한 결정으로 올려라. 결정 전에는 확보 가능한 범위로 진행하고, 가격 없는 종목 수와 시총 비중을 월별로 보고하라.
   - r1000_pipeline 에 universe_mode 옵션(legacy 기본값 / pit_v2)을 추가하라. legacy 결과가 바뀌지 않음을 테스트로 고정하라.
2) M2B-2 수동 리스트 시점화:
   - themes.yaml, cycle_play_universe.yaml, adr_universe.yaml, strategic_global_hardware_universe.yaml 의 각 종목이 처음 들어간
     커밋 날짜를 git 이력(해당 파일의 커밋들을 시간순으로 파싱)으로 구해 data_raw/manual_list_available_from.csv
     (list, symbol, available_from, commit) 를 만든다. 날짜를 손으로 고치지 마라. git 이력이 유일한 근거다.
   - Clean 모드에서는 rebalance_date < available_from 이면 그 종목의 리스트 주입과 테마 피처를 쓰지 않는다.
     테마 피처는 기존 phase 비활성 규칙과 같은 placeholder 값으로 채운다 (컬럼 삭제 금지, keep_cols 규칙 유지).
3) M2B-3 정책 선택 nested화:
   - best_by_cagr 전 구간 선택 대신, 연도 Y의 정책 파라미터를 Y 이전 데이터만으로 고르는 expanding-window 선택 모드를 추가하라.
   - 후보 그리드는 실행 전에 docs/experiments/clean_v2_policy_grid.md 에 고정한다. 대상: crisis re-entry, cash drag sweep, Concentrated N.
   - 연도별로 어떤 파라미터가 골라졌는지 표로 남긴다.
4) M2B-4 다중검정·재현성·시점 검증:
   - 지금까지의 trial 수(위 56개·419개 포함, 보수적으로 큰 값)를 기록하고 Deflated Sharpe Ratio 와 PBO(CSCV)를 보고하라.
   - 재무 값이 SEC accepted 시각 + 1거래일 이후에만 쓰이는지 표본 검증하라 (B7 재발 방지).
   - 매크로는 ALFRED vintage가 있는 시리즈는 as-of 값을 쓰고, 없는 시리즈는 목록으로 보고하라.
   - M2-4 하네스로 Clean v2 를 2회 실행해 결과가 동일함을 확인하라.
5) M2B-5 ablation 결과표 (docs/CLEAN_BACKTEST_V2_RESULTS_<날짜>.md):
   - 열: 현행(편향 포함, M2-3 산출) / B1 수정 / B1~B3·B6 수정 (Clean 데이터) / + B4 nested = Clean v2.
   - 행: Main·Concentrated 각각 CAGR, MDD, Sharpe, 회전율, SPY 대비 초과수익, 비용 25/50/100bps,
     2020·2022·2025년 4월 구간, Clean v2 열에는 DSR·PBO·trial 수.
   - 모델 재학습이 필요한 열은 rebuild 2회(B1 수정 / Clean 데이터)로 묶는다. B4는 replay 단계라 재학습이 필요 없다.
     각 rebuild 전에 대상 SHA, 설정, 예상 시간을 보고하고 사용자의 "FULLRUN_APPROVED <SHA>" 를 기다려라 (D2c).
   - D7이 APPROVED이면 run_local.py CURRENT_BASELINE 과 CLAUDE.md 기준선을 Clean v2로 바꾸고, 35%/50%는 역사 기록으로 남겨라.

판단 규칙: Clean v2에서 Main이 비용 차감 후 SPY를 의미 있게 이기지 못하면 그 사실을 STATUS와 WORKBOARD에 명시하라.
그 경우 M6의 첫 과제는 A4 튜닝이 아니라 알파 코어 재점검이다.

수용: 결과표 문서 머지, Clean v2 하네스 2회 동일, PIT 유니버스 커버리지·누락 보고.
```

---

## [M3 프롬프트] 하이브리드 챔피언 v1 (A4 위험 상태) + 일일 모의 루프 재가동

```text
이번 세션 범위: WORKBOARD M3-1 ~ M3-4. 사양: docs/HYBRID_ENGINE_DESIGN_20261206.md §4, §5, §6.
전제: M1-4 완료 (모니터 잡 안정), M2-3 완료 (현재 target book 존재), M2-4 하네스 존재.
M3-3·M3-4는 D1 = APPROVED(A)가 필요하다. 순서: M3-1 → M3-2 (사용자 채택 결정) → M3-3 genesis → M3-4 관찰.

챔피언 v1 = 구 엔진 알파 코어(M2 산출 점수와 vNext 목표 북) + A4 위험 상태 v1.
A4는 노출 목표, 신규 매수 차단, 깨진 종목부터의 선택 매도만 정한다. 종목 점수는 바꾸지 않는다.
줄인 자리를 더 강한 후보로 채우는 교체는 이번 범위가 아니다 (M6).

핵심 사실: A4 부품은 이미 다 있다. 새 상태 기계, 새 임계값 체계, 새 A4 레인을 만들지 마라.
- 정식 정책: tools/run287_crisis_policy.py (transition_state = 상태 전이·hysteresis·재진입 단계,
  exposure_policy = 노출 목표, apply_selective_defense + sell_priority = 선택 매도 순서). replay·모니터·목표 북 공용 순수 함수다.
- 일일 피처: tools/run_crisis_signal_builder.py (SPY/QQQ 이동평균·낙폭, VIX z, HY OAS, 10년물; PIT).
  지금은 full rebuild 의 sidecar 단계(tools/run_full_rebuild_sidecars.py)에서만 정기 실행된다.
  그래서 rebuild가 멈춘 6/23 이후 outputs/crisis_signals/ 가 갱신되지 않았다. 이것이 일일 A4가 멈춘 직접 원인이다.
- 목표 북 적용과 replay: tools/build_crisis_governed_target_books.py (--mode off/conservative/aggressive/learned, --run-broker-replay).
- r1000_crisis_governor.py 는 구 파이프라인용 호환 facade 다.

1) M3-1 A4 v1 연결:
   - run_crisis_signal_builder.py 를 일일 데이터 갱신 단계(기존 잡)에서 매일 실행해 피처를 갱신하라. 입력은 가격 캐시와 FRED(기존 FRED_API_KEY)뿐이다.
     ALFRED vintage 가 있는 시리즈는 과거 구간 계산에 as-of 값을 쓴다 (tools/a4_rtdsm_*.py, tools/long_history_lake.py project_alfred_asof).
   - 매 거래일 정식 정책을 실행해 risk_state.json 1개를 낸다. 정식 정책 출력의 얇은 투영이며 새 계산을 넣지 마라:
     {date, state, exposure_cap(=target_equity_weight), new_entry_mode(=block_new_buys), reentry_score, confidence,
      inputs_used[], inputs_missing[](=missing_components)}
   - 임계값은 고정 모드 값을 쓴다 (conservative 0.30/0.50/0.70). outputs/long_crisis_learning/best_thresholds.json 은
     전 구간에서 고른 값이면 B4 편향이므로 쓰지 마라.
   - 데이터 장애: 정식 정책은 핵심 입력이 없으면 DEGRADED_DATA 로 가서 주식 노출을 60%로 낮춘다.
     degraded_data_mode 옵션(derisk = 현행 기본값 / hold = 현재 노출 유지 + 신규 매수 차단)을 추가하라. D9 결정 전에는 기본값을 바꾸지 마라.
   - daily_crisis_monitor 의 NATIVE/PRIMARY 입력(A1, EODHD 등)에 risk_state 산출을 의존시키지 마라 (선택 입력, Tier B).
   - 적용 경로를 만들되 기본은 끈다: tools/build_operating_target_books.py (재평가 전용, 수정 금지) 다음, 체결 전에
     build_crisis_governed_target_books.py 와 같은 정식 정책 적용 함수로 조정 목표를 만든다. 조정 전·후 목표, 매도 사유,
     risk_state 해시를 함께 기록한다. M3-2에서 채택되기 전에는 표시만 한다 (shadow).
   - 새 워크플로를 만들지 말고 기존 일일 잡에 붙여라. STATUS.md에 매일 state, exposure_cap, confidence, inputs_missing을 표시하라.
   - 테스트: 같은 입력에서 정식 정책과 같은 상태 / hold 모드에서 DEGRADED_DATA가 매도·현금 증가를 만들지 않음 /
     적용 옵션을 끄면 체결 입력이 기존과 같음 / future_ 로 시작하는 열이 일일 판단에 들어가지 않음.
2) M3-2 A4 사전 등록 비교 (M2-4 하네스):
   - 실행 전에 docs/experiments/a4_v1.md 에 3개 안, 지표, 채택 기준 수치를 적고 커밋하라.
     3개 안은 기존 모드 그대로: build_crisis_governed_target_books.py --mode off / conservative / aggressive, --run-broker-replay.
     지표: Main·Concentrated의 MDD, CAGR, 보험 비용(MDD 1%p 감소당 CAGR 손실), 방어 진입 횟수와 whipsaw 수,
     바닥 후 60거래일 반등 포착률, 오경보율, DEGRADED_DATA 일수, 2020·2022·2025년 4월 구간 결과, 연도별 결과.
   - 새 모드나 임계값 탐색은 금지. 거부된 일괄 방어 오버레이(CAGR 33.5% → 22.7%, 과잉 방어)를 반복하지 마라.
   - 결과는 "현행(편향 포함) 하네스 기준 상대 비교"로 표기한다. M6에서 Clean v2로 다시 확인한다.
   - 채택은 사용자 결정이다. 통과한 안이 없으면 A4는 risk_state 표시만 하고 목표 북에는 적용하지 않는다.
3) M3-3 genesis (D1 = APPROVED(A), M3-2 결정 후):
   - 기존 tools/bootstrap_run287_daily_paper_accounts.py 를 재사용해 R1000_FORWARD_V2 장부를 만든다.
     장부 ID·경로가 코드에 고정돼 있으면 인자화만 하라 (새 도구 금지).
   - 시작일 = 사용자 확인 후의 다음 완료 NYSE 세션. 자본 $100,000 (Main/Concentrated 각각), 비용 25bps, next-close 체결,
     구성 = M3-2에서 채택된 챔피언.
   - 새 Drive 경로를 쓰고 기존 7/27 장부 경로에는 쓰지 마라 (읽기 전용 아카이브). genesis 직후 Drive readback 으로 검증하라.
4) M3-4 일일 루프:
   - daily_operating_selection_refresh 가 새 장부의 frontier와 risk_state를 따르게 하라. 92세션 catch-up 경로는 기본 비활성으로 둔다 (코드 삭제 금지).
   - 새 장부 한정으로 누락 세션을 시간순으로 최대 5개까지 자동 처리한다 (D4). 6개 이상이면 BLOCKED + 알림.
     모든 단계는 세션 날짜 기준으로 멱등이어야 한다 (같은 세션을 두 번 실행해도 결과가 같다).
   - 장부 → Drive 영속화 → readback → STATUS 반영이 매일 이어지는지 확인하라.
   - 관찰: 10거래일 연속 성공. 그 기간에 1회는 하루 실행을 건너뛰거나 dry 환경에서 입력을 없애 실패시킨 뒤,
     다음 실행에서 누락 세션이 시간순으로 자동 처리되는지 증명하라. 실제 장부에 역행이나 중복 쓰기가 생기면 즉시 중단하고 보고하라.
   - Pages 대시보드에 새 장부 NAV를 "모의·연구용, 시작일 X"로 표기하고 과거 replay 결과와 섞지 마라.
   - 이후 M2B·M6 결과로 챔피언 구성이 바뀌면 장부를 리셋하지 말고 새 구성을 shadow 장부로 추가하라.

수용: risk_state 매일 산출 + STATUS 표시, A4 비교표와 사용자 채택 결정, genesis run + Drive readback,
10거래일 연속 성공 run 목록 + 1회 자동 복구 근거 + Pages 표기.
```

---

## [M4·M5 프롬프트] 단순화와 데이터 견고화 (M3 관찰 기간과 병행 가능)

```text
이번 세션 범위: WORKBOARD M4-1 ~ M4-4 또는 M5-1 ~ M5-3 중 사용자가 지정한 줄들.
원칙: 동작을 바꾸지 않는 이동·통합 먼저, 동작 변경은 별도 PR.

- M4-1: daily_operating_selection_refresh.yml (5,266줄) 등의 인라인 bash/python 로직을 tools/r1000ctl.py
  (서브커맨드 daily-data, daily-paper, monthly-engine, status) 로 옮겨라. YAML은 체크아웃·시크릿·호출만 (200줄 이하).
  daily-paper 의 순서는 risk_state → 목표 북 → next-close 체결 → NAV 이다. risk_state 단계가 실패하면 그날을 데이터 장애로 기록하고
  D9 규칙(degraded_data_mode)에 따라 계속한다. 일일 루프 전체를 멈추지 않는다.
  이동 전후 같은 입력에서 같은 산출물이 나오는지 비교 테스트를 붙여라.
- M4-2: 워크플로를 12개 이하로 통합하라. 제안서 §5 M4 목록을 기준으로 하고, 나머지는 .github/workflows_archive/ 로
  이동해 비활성화한다 (삭제 금지). 이동 목록과 대체 경로를 PR 본문 표로 남겨라.
- M4-3: PR CI를 "변경 영역 기반 빠른 검사(≤10분)"와 "야간 전체 + Tier A 변경 시 전체"로 분리하라.
- M4-4: tools/ 파일별 CORE/SUPPORT/RESEARCH/ARCHIVE 라벨 manifest (tools/MANIFEST.csv) 를 만들고 ARCHIVE는 tools/archive/ 로 이동하라.
  import 깨짐이 없음을 smoke 테스트로 확인하라.
- M5-1 (D3 APPROVED일 때): 현행 yfinance 캐시를 1차로 두고, 무료 교차검증 소스 1개로 SPY/QQQ와 보유 종목 종가를 대조하라.
  불일치는 Tier B 표기. 유니버스 커버리지 %를 STATUS에 표시하라. Alpaca SIP managed capture는 선택 보강으로
  재분류하고, 일일 루프의 필수 경로에서 per-slot OWNER grant 의존을 제거하라 (기능 삭제가 아니라 필수 조건 해제).
- M5-2: (D10 APPROVED이면 이 항목 대신 [M5 데이터 계층 프롬프트]의 M5-5·M5-7·M5-8을 쓴다.)
  companyfacts 정기 갱신, estimates/13F 정기 잡 정상화 확인.
  A4 입력(FRED: BAMLH0A0HYM2, BAMLC0A0CM, DGS10, DGS3MO, WALCL, RRPONTSYD, WDTGAL)과 ALFRED vintage를 기존 수집 경로
  (tools/a4_liquidity_analysis.py, tools/long_history_lake.py)로 자동 갱신하라. 신선도 미달은 Tier B 표기.
- M5-3 (D2b APPROVED일 때): 월 1회(첫 주말) 챔피언 설정 재학습·재스코어 → 목표 북 → 고정 스냅샷 하네스 재실행 → 성과 리포트.
  상시 승인 기록은 기존 manifests/fullrun/ 아래 manifest 1개(범위: 챔피언 설정 1개, 월 1회, 만료일)로 남기고,
  월간 잡은 그 manifest가 유효할 때만 full_rebuild_manual 경로를 호출한다. 설정 변경과 승격은 포함하지 않는다.
  AGENTS.md 의 fullrun 승인 문구는 바꾸지 말고, 이 manifest가 사용자 승인의 기록임을 링크로만 추가하라.

수용: 워크플로 ≤12, YAML 각 ≤200줄, PR CI 중앙값 ≤10분, daily_data 10/10, 커버리지 ≥98%, 월간 잡 1회 성공.
```

---

## [M5 데이터 계층 프롬프트] 수집·저장·자동 갱신 (D10 APPROVED일 때, M1~M3보다 먼저)

```text
이번 세션 범위: WORKBOARD M5-4 ~ M5-10 중 사용자가 지정한 줄 1~2개. 근거: docs/DATA_AUDIT_20261206.md (먼저 읽어라).
목표: 학습·종목 선정 데이터가 매 거래일 자동으로 최신이 되고, Drive가 원본이며, 낡거나 실패한 항목이 STATUS에 드러난다.
권장 순서: M5-9 + M5-6 → M5-4 → M5-10 → M5-5 → M5-7 → M5-8. M5-10 지시는 docs/CODEX_MASTER_PROMPT_20261206.md 8절에 있다.

공통 규칙
- 이 작업은 데이터 잡만 바꾼다. full rebuild를 실행하지 말고, 엔진 피처(cfg.features, DEFAULT_FEATURES)와
  엔진 코드(r1000_pipeline.py, r1000_top30_institutional.py 등)를 바꾸지 마라.
  예외는 M5-10의 호출부 연결 최소 수정(저장소 객체와 매크로 가격 이력 전달)뿐이다.
- 엔진이 읽는 경로·형식을 유지한다: cache_prices/<px_cache_name(ticker)> (r1000_helpers.px_cache_name),
  cache_macro/fred_<name>_<SERIES>.parquet (컬럼 date, value; r1000_pipeline.load_fred_series).
- Drive가 원본이다. 산출물은 rclone으로 Drive에 쓰고 다음 실행은 Drive에서 복원한다. actions/cache는 속도용 사본으로만 쓴다.
- 이력은 병합만 한다. 새로 받은 구간이 기존보다 짧아도 기존 이력을 지우지 마라 (FRED 라이선스로 과거가 잘리는 시리즈가 있다).
- 새 표에는 available_at_utc(그 값을 실제로 알 수 있었던 시각)와 source를 둔다. observation_date를 available_at으로 쓰지 마라.
- 항목 하나가 실패해도 잡은 계속 돌고 항목별 상태(OK / STALE / FAILED)를 outputs/reports/data_freshness.json에 남긴다 (Tier B).
  잡 전체 실패는 저장소 자체 문제(Drive 인증 실패 등)일 때만이다.
- 키·개인 주소를 코드·로그·PR에 쓰지 마라. FRED는 FRED_API_KEY, SEC는 SEC_USER_AGENT 환경변수만 쓴다.
  요청 URL을 로그에 찍을 때 api_key 값을 가려라.
- 시리즈 정의는 저장소 루트 macro_series_registry.yaml 한 곳에 둔다
  (series_id, name, category, frequency, source, 발표 시각·지연, vintage 필요 여부, 신선도 기준 일수).
  기존 정의(r1000_config.MACRO_FRED_SERIES, tools/a4_liquidity_analysis.py, tools/long_history_lake.py,
  tools/chameleon_market_context_v2.py)는 이번에 지우지 말고, 레지스트리와 일치하는지 검사하는 테스트만 붙여라.
- 워크플로 변경은 기존 잡(주로 free_data_daily_update.yml, long_history_research.yml) 안에서 한다. 새 워크플로를 만들지 마라 (M4-2: ≤12개).
  로직은 tools/ 의 Python에 두고 YAML은 호출만 한다.
- PR마다 smoke 테스트를 붙이고, 수용 기준은 실제 스케줄 실행 run URL로 보고한다.

과제
- M5-9 (먼저): tools/build_data_catalog.py에 매크로(레지스트리 기준), 종목별 가격 신선도(last_date 분포,
  직전 NYSE 세션 봉이 없는 종목 수), A4 원천, 재정 항목을 추가하라.
  tools/check_10y_backtest_readiness.py는 manifest end 대신 common_coverage_end와 낡은 종목 수로 판정하라.
  STATUS.md(M1-1)에 데이터 표(항목, 마지막 값 날짜, 나이, 기준, 상태)를 넣어라.
  일부러 낡게 만든 fixture가 STALE로 판정되는 테스트를 붙여라.
- M5-6: tools/macro_daily_snapshot.py에서 yfinance ^VIX 실패 원인을 로그로 확인하고, 실패하면 FRED VIXCLS
  최근 관측값으로 대체하라. snapshot에 vix_source를 남긴다. 기존 fail-closed 검사(분산, z 범위, regime 일치)는 그대로 둔다.
  대체 값이 2영업일보다 오래되면 BLOCKED를 유지한다.
- M5-4: tools/run_free_data_lake_bootstrap.py --price-mode에 universe를 추가하라.
  대상: 현행 유니버스(r1000_pipeline.build_candidate_universe와 같은 정의, 약 993종목) + 벤치마크·섹터 ETF
  + r1000_config.MACRO_PRICE_TICKERS.
  방식: 종목별 최근 10거래일을 겹쳐 받아 병합한다. 겹침 구간의 Adj Close가 상대오차 1e-6 이상 다르면(배당·분할)
  그 종목 전체 이력을 다시 받는다. 100개 단위 배치, 429와 빈 응답은 지수 백오프로 재시도, 실패 종목은 목록으로 남기고 계속한다.
  manifests/prices/price_manifest.json에 종목별 first_date, last_date, rows, fetched_at_utc, source를 쓴다.
  replay manifest의 end와 common_coverage_end는 실제로 받은 봉으로만 쓴다 (CLAUDE.md 규칙).
  스케줄 기본값을 universe로 바꾸되 target_books 종목을 먼저 처리해 운용 장부 재평가가 늦어지지 않게 하라.
  7/2 이후 공백을 채우는 첫 실행은 수동 dispatch 1회로 하고 실행 시간과 실패 종목 수를 보고하라.
- M5-5: 레지스트리(엔진 15개 + 연구 정의 통합 + DATA_AUDIT 7절 추가분)의 FRED 시리즈를 매일 증분 갱신하라.
  저장: data_pit/macro/series/<SERIES>.parquet
  (series_id, observation_date, value, realtime_start, realtime_end, available_at_utc, source).
  vintage가 필요한 과거 값은 long-history 저장소(M5-10, D13)에서 투영해 같은 표에 합친다.
  다른 경로로 같은 시리즈의 과거 vintage를 따로 받지 마라.
  이 PIT 표에서 엔진 호환 cache_macro 파일(최신 값)을 생성하라: fred_<name>_<SERIES>.parquet 15개(DGS3MO 포함)
  + cnn_fear_greed.parquet, 모두 16개다.
  A4 원천 blob(tools/collect_a4_primary_data.py 산출: H.4.1, H.8, NY Fed, BLS, UST, H.10)을 같은 표로 바꾸는
  tools/bridge_a4_primary_to_pit.py를 만들어라. blob은 그대로 보존한다.
  FiscalData API(키 불필요)로 Daily Treasury Statement(운영 현금 잔고, 입출금, 국채 현금 발행·상환, 연방 세수),
  MTS 월간 재정수지, 국채 입찰 결과를 data_pit/fiscal/에 쓴다. 엔드포인트는 FiscalData 문서에서 확인해 PR에 적어라.
  순유동성(WALCL − TGA − RRP)은 파생 시리즈로 같은 표에 쓰고 주간 정렬 규칙을 명시하라.
- M5-7: free_data_daily_update의 토요일 실행에서만 sec_companyfacts=true로 tools/refresh_companyfacts_bulk.py를 돌려라.
  FSDS 2026q2·q3를 cache_fsds/에 백필하고, 이후 분기마다 자동으로 받게 하라. 새 companyfacts로 cache_sec_actual을 재생성하라.
  Drive companyfacts.zip 중복 정리는 D12 APPROVED일 때만 한다: 대상 목록(경로, 크기, 수정 시각)을 먼저 PR에 적고,
  최신 + 직전 1개만 남기고 휴지통으로 옮긴다 (영구 삭제 금지).
- M5-8: M1-5 수정 후 추정치 커버리지가 6%인 원인을 tools/probe_earnings_estimate_sources.py 결과로 보고하고 ≥80%를 목표로 고쳐라.
  추정치는 스냅샷 수집일 이후만 유효하다. 과거 구간을 채우지 마라.
  실적 발표일: SEC submissions(data.sec.gov, 초당 10회 이하, SEC_USER_AGENT)에서 form 8-K 중 items에 2.02가 있는
  접수의 acceptanceDateTime을 data_pit/events/earnings_8k/에 쓴다 (cik, ticker, accession, accepted_at_utc, items).
  FMP 캘린더는 선택 보강으로 내린다.

수용: WORKBOARD 각 줄의 수용 기준. [보고 형식]으로 보고하고, 근거에 신선도 표 before/after를 넣어라.
```

---

## [M6·M7 프롬프트] 수익 극대화 연구와 연구 레인 통합 (M2B·M3 완료 후에만)

```text
이번 세션 범위: WORKBOARD M6-1 또는 M7-1.
전제: M2B Clean v2 하네스와 결과표 존재, M3 일일 루프 10거래일 관찰 완료.

- M6-1: 목표는 "두 북 모두 MDD 절대 25% 이내에서 순 CAGR 최대화".
  모든 실험은 Clean v2 하네스(M2B) 위에서만 한다. 현행(편향 포함) 하네스 결과로 채택하지 마라.
  실험마다 시작 전에 가설, 지표, 데이터 구간, 후보 수(최대 5안)를 docs/experiments/<id>.md 에 사전 등록하고,
  선택은 nested 방식(각 연도는 그 이전 데이터만으로 선택)으로 한다.
  과제 순서:
  1. M2B 판단 규칙에 걸렸으면(Main이 비용 차감 후 SPY를 의미 있게 이기지 못함) 알파 코어 재점검이 먼저다.
  2. 교체 규칙: A5 보유 vs 교체 순비용 비교 (tools/a5_model_portfolio.py, research/multi_asset_v1/decisions.py)
     + leader-persistence hold. 조기 매도 누수(126일 초과수익 +8.4% 놓침, 365일 이상 보유 0%)를 해소한다.
     A4 방어 상태에서 현금 대신 더 강한 후보로 교체하는 규칙도 여기서 다룬다.
  3. A4 노출 맵과 재진입 사다리 (M3-2 채택안을 Clean v2에서 재확인한 뒤 조정).
  4. Concentrated 비중과 과잉 방어 해소.
  5. V7 A/B/C 대응안 (무조치 / 신규진입·노출 축소 / thesis 훼손 선택 매도).
  docs/run287_do_not_repeat_registry.json 21건과 거부된 방어 오버레이(CAGR 33.5% → 22.7%)를 반복하지 마라.
  이미 본 holdout을 재최적화하지 마라.
  채택 기준: ship gate (ΔCAGR ≥ +0.5pp, ΔSharpe ≥ -0.05, ΔMaxDD ≥ -3pp) + 두 북 모두 절대 MDD ≤ 25%
  + trial 수와 Deflated Sharpe 보고 + 사용자 승인.
  채택안은 먼저 shadow 장부로 forward 관찰을 붙인다. 메인 장부 구성 교체는 사용자가 결정한다. 자동 승격 금지.
- M7-1: A3/ER/A5/A8 산출물로 shadow 목표 북을 만들어 Clean v2 하네스와 일일 루프에 shadow 장부로 연결하라.
  shadow 입력이 없거나 낡으면 shadow만 쉬고 챔피언 루프는 계속 돈다. shadow는 일일 루프 성공 조건에 포함하지 않는다.

수용: 실험 리포트 (챔피언 대비 지표표, trial 수, DSR), shadow NAV가 STATUS에 표시.
```

---

## [보고 형식] (Codex 응답은 이 형식만)

```text
[M#-n] 상태: DONE | DOING | BLOCKED
한 일: (최대 3줄, 평문)
근거: run/PR URL (최대 3개)
WORKBOARD 갱신: (어느 줄을 무엇으로)
남은 일: (최대 2줄)
필요한 결정: (없음 | 예/아니오 질문 1~2개)
```
