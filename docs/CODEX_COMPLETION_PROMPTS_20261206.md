# Codex 실행 프롬프트 — R1000 시스템 완성 (2026-12-06)

근거 문서: `docs/SYSTEM_COMPLETION_PROPOSAL_20261206.md` · 진행판: `WORKBOARD.md`

## 사용법

1. 이 문서가 포함된 PR을 머지하고, `WORKBOARD.md`의 D1~D6 상태를 결정에 맞게 바꾼다 (APPROVED / REJECTED).
2. Codex 세션마다 **[공통 마스터 프롬프트]** 와 **[마일스톤 프롬프트 1개]** 를 붙여 넣는다. 한 세션에 마일스톤 하나만 맡긴다.
3. Codex의 보고는 맨 아래 **[보고 형식]** 으로만 받는다. 형식을 벗어난 장문 보고는 다시 요청한다.

---

## [공통 마스터 프롬프트]

```text
너는 wscha231/r1000-quant-engine 저장소에서 일하는 구현 에이전트다. 이번 세션의 유일한 목적은
"끊긴 루프를 다시 돌리고 시스템을 완성"하는 것이다. 새 프레임워크를 만드는 것이 아니다.

[먼저 읽을 것 — 이 순서로, 이것만]
1. WORKBOARD.md (유일한 실행 계획/진행표. 결정 D1~D6 상태 확인)
2. docs/SYSTEM_COMPLETION_PROPOSAL_20261206.md 의 §0, §3, §5 중 맡은 마일스톤 절, §6
3. AGENTS.md (안전 경계). docs/RULES.md 가 있으면 그것을, 없으면 교훈 원장은 작업과 직접 관련된 항목만 검색해서 읽는다.
그 외 과거 핸드오프, #670 코멘트, 오래된 계획 문서는 필요한 사실을 확인할 때만 검색한다. 그것들로 목표나 우선순위를 재해석하지 마라.

[목표 — 고정, 재해석 금지]
비용 차감 후 장기 복리수익률 최대화. 제약: Main·Concentrated 각각 MDD 절대 25% 이내.
CAGR 35%/50%는 참고치. RESEARCH_ONLY 모의 운용. 새 버전(V12 등)이나 새 프레임을 선언하지 마라.

[절대 경계 — Tier A, 어떤 경우에도 완화 금지]
- 실거래/실주문 금지, 자동 챔피언 승격 금지, 비밀값 노출 금지.
- 사용자의 명시 승인 없이 fullrun(full_rebuild_manual) 디스패치 금지.
- 백테스트 look-ahead(PIT 위반), 조작/대체 데이터 금지. 장부 중복·역행 쓰기 금지.
- 실패한 트랜잭션성 일일 워크플로를 맹목적으로 rerun 하지 마라 (AGENTS.md Actions 절).

[작업 규칙]
1. 이번 세션 범위는 아래 [마일스톤 프롬프트]에 적힌 WORKBOARD 줄들뿐이다. 범위 밖 개선은 WORKBOARD에 PROPOSED로만 적는다.
2. 새 레인, 계약 JSON, 레지스트리, 영수증 종류, 스케줄러, 워크플로를 만들지 마라. 기존 코드를 재사용하고, 삭제·단순화도 진척으로 본다.
3. 결정 D1~D6 중 PENDING인 것에 의존하는 작업은 하지 말고, [보고 형식]의 "필요한 결정"에 예/아니오 질문으로 올려라.
4. 관문 때문에 막히면 예외 장치(시간 창, 수동 우회 프로필, 추가 attestation)를 만들지 마라. 원인을 한 줄로 쓰고 사용자에게 결정을 요청하라.
5. 1 PR = WORKBOARD 1줄(또는 밀접한 2줄). 작은 PR로 나눠라. PR 본문 첫 줄에 대응 ID(예: M1-3)를 적어라.
6. 완료는 수용 기준을 실제 실행 결과(run URL)로 증명했을 때만 DONE이다. 코드 머지나 테스트 통과만으로 DONE 처리하지 마라.
7. #670 등 기존 이슈에 새 코멘트를 쓰지 마라. 상태는 WORKBOARD.md 갱신과 PR 본문, 그리고 이 대화의 보고로만 남긴다.
8. 보고와 PR 본문은 한국어 평문으로 쓴다. 해시 나열과 내부 약어(T0/T2, ACK, A6 receipt 등)를 쓰지 말고, 필요한 근거는 run URL이나 PR 링크 하나로 대신한다.
9. 기존 PR 리뷰 절차(exact-head 확인, 필수 체크 green, 미해결 스레드 0)는 지키되, 독립 A6 리뷰는 Tier A에 해당하는 변경에만 요구한다 (D4 승인 후).
10. 세션 종료 시 반드시 WORKBOARD.md의 해당 줄 상태를 갱신하는 PR(또는 같은 PR의 커밋)을 포함한다.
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
- M1-4 daily_crisis_monitor: A4 계산/입력이 없을 때 regime=UNKNOWN 을 기록하고 잡을 성공 처리하라.
  하위 소비자는 UNKNOWN을 NEUTRAL로 취급해야 하며, UNKNOWN이 현금화·매도 신호가 되지 않음을 테스트로 고정하라.
- M1-1 STATUS: 기존 tools/run_agent_board.py 를 우선 재사용하라 (tools/materialize_system_state.py 는 단순 호출이 가능할 때만).
  매 거래일 1회 다음을 담은 STATUS.md (사람이 읽는 1페이지)와 status.json 을 artifact, Drive, Pages 링크로 내라:
  주요 워크플로별 최근 결과·마지막 성공일, cache_prices 종료일, 모의 장부 기준일(paper_as_of), scored_latest 기준일,
  data_readiness 핵심 플래그, WORKBOARD의 PENDING 결정 목록. 새 워크플로를 만들지 말고 기존 예약 워크플로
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
  CLAUDE.md 의 기준선 수치(35.2%/50.75%)는 "2026-08-01 측정과 불일치, M2-5에서 재확정" 으로 표기하라.
- M1-9: r1000_config.py, run_local.py, tools/build_etf_nport_history.py, tools/long_history_lake.py,
  tools/refresh_companyfacts_bulk.py 에 하드코딩된 개인 이메일을 제거하고 SEC_USER_AGENT 환경변수로 읽어라.
  (워크플로는 이미 secrets.SEC_USER_AGENT 를 쓰는 곳이 있다. 값이 없으면 명확한 오류를 낸다.)
- M1-2 (D4가 APPROVED일 때만): docs/GATE_TIERS.md (100줄 이하) 작성.
  Tier A 목록은 제안서 §5 M1-2와 정확히 같게 한다. AGENTS.md 에는 링크와 요약만 추가한다.

수용: STATUS.md 3거래일 연속 자동 갱신. M1-3~M1-7 대상 워크플로 각 2회 연속 성공 (BLOCKED/PARTIAL 보고 포함).
필독 문서 총량 1,000줄 이하. 저장소 내 개인 주소 0건.
```

---

## [M2 프롬프트] 엔진 복구와 성과 진실

```text
이번 세션 범위: WORKBOARD M2-1 ~ M2-5. 사실 관계:
- full_rebuild_manual 마지막 성공 2026-06-23. 이후 10회 실패, 마지막 시도 2026-08-01 (run 30682637459, 로그 만료).
- data_readiness_preflight run 47500130055: ready_for_fullrun=false, effective_latest_target_date=2026-06-23,
  blockers = "universe breadth gate failed or missing scoped evidence: scored R1000 base=700; required floor=400",
  policy_replay_blockers 에 "SEC enriched candidate source/hash contract is not ready: missing_or_empty:source_manifest,...".
- 2026-08-01 Drive official_metrics: Main CAGR 21.16% / MDD -40.44%, Concentrated 29.68% / -51.50% (OOS -11.3%),
  verdict invalid_window. 6월 기준선(run 27086825471)은 Main 35.22%/-23.24%, Concentrated 50.75%/-22.99%.

작업:
1) M2-1: 위 두 블로커가 "full rebuild만 생성하는 산출물"을 선행 요구하는 순환인지 코드로 확인하라
   (base=700 ≥ floor=400 인데 실패하는 이유 포함). 순환이면 첫 rebuild에서 해당 검사를 Tier B(경고+표기)로 강등하는
   최소 수정을 제안·구현하라. Tier A(look-ahead/PIT)는 손대지 마라.
2) M2-2: 6~8월 full rebuild 실패 원인을 재현 가능한 최소 단계로 진단하라. 가능하면 quick rescore
   (pipeline_quick_rescore_cfg / phase_ab_quick_rescore_manual) 로 먼저 엔진 경로를 검증하라 (fullrun 아님).
3) M2-3: 준비가 되면 "fullrun 승인 요청"을 보고하라: 대상 commit SHA, manifest 경로, 예상 실행 시간,
   사전 검사 결과를 적어라. 사용자가 이 대화에서 "FULLRUN_APPROVED <SHA>" 라고 답하기 전에는 디스패치하지 마라.
4) M2-4: 고정 스냅샷 하네스. rebuild 산출물(가격 스냅샷, 후보 북, 설정)의 해시를 고정하고 broker-ledger replay를
   두 번 실행해 동일한 metrics가 나오는지 확인하라. 기존 tools/run_broker_ledger_replay.py 와
   tools/run_alphaops_vnext_policy_replay.py 를 재사용하라. 새 하네스 프레임워크를 만들지 마라.
5) M2-5: 귀속 분석 문서 (docs/PERFORMANCE_RECONCILIATION_<날짜>.md). 6월 → 8월 → 이번 결과의 차이를
   회계 수정(cash-carry, FIFO 수수료), window(시작일·7년 보정), 비용(25bps), 정책 변경(Concentrated N, 방어 오버레이), 데이터 차이로
   항목별 분해하라. Concentrated MDD -51.5%와 마지막 현금 66%·1종목 상태의 원인을 반드시 설명하라.
   결과로 run_local.py 의 CURRENT_BASELINE 과 CLAUDE.md 기준선을 갱신하는 PR을 만들어라.
   MDD 25% 위반이면 그 사실을 STATUS와 WORKBOARD에 명시하라 (M6 입력). 이번 세션에서 파라미터 튜닝으로 맞추려 하지 마라.

수용: full rebuild 성공 run URL, 하네스 2회 동일 결과, 귀속 분석 문서 머지.
```

---

## [M3 프롬프트] 일일 모의 루프 재가동 (D1=A 가정)

```text
이번 세션 범위: WORKBOARD M3-1, M3-2. 전제: D1 = APPROVED(A), M2-3 완료 (현재 target book 존재).
사실: 기존 장부 paper_as_of=2026-07-27, 누락 92세션 (run 47501797647). 이 장부는 읽기 전용 아카이브로 보존한다.

작업:
1) M3-1: 기존 tools/bootstrap_run287_daily_paper_accounts.py 를 재사용해 새 장부 R1000_FORWARD_V2 를 genesis 하라.
   시작일 = 사용자 확인 후의 다음 완료 NYSE 세션, 자본 $100,000 (Main/Concentrated 각각), 비용 25bps, next-close 체결.
   새 Drive 경로를 쓰고 기존 7/27 장부 경로에는 쓰지 마라. genesis 직후 Drive readback 으로 검증하라.
2) M3-2: daily_operating_selection_refresh 가 새 장부의 frontier를 기준으로 동작하게 하고, 92세션 catch-up 경로는
   기본 비활성으로 둬라 (코드는 삭제하지 말 것). target book이 M2 산출물에서 오는지 확인하라.
   A4 regime 이 UNKNOWN 이면 NEUTRAL 로 동작해야 한다 (M1-4).
3) 장부 → Drive 영속화 → readback → STATUS 반영이 매일 이어지는지 확인하라.
4) 관찰: 10거래일 연속 성공을 기록하라. 관찰 기간 중 1회는 입력 하나를 고의로 없앤 실행(dry 환경)으로
   다음 거래일 자동 복구를 증명하라. 실제 장부에 역행이나 중복 쓰기가 발생하면 즉시 중단하고 보고하라.
5) Pages 대시보드에 새 장부 NAV를 "모의·연구용, 시작일 X" 로 표기하고, 과거 replay 결과와 섞지 마라.

수용: 10거래일 연속 성공 run 목록 + 1회 자동 복구 근거 + Pages 표기.
```

---

## [M4·M5 프롬프트] 단순화와 데이터 견고화 (M3 관찰 기간과 병행 가능)

```text
이번 세션 범위: WORKBOARD M4-1 ~ M4-4 또는 M5-1 ~ M5-2 중 사용자가 지정한 줄들.
원칙: 동작을 바꾸지 않는 이동·통합 먼저, 동작 변경은 별도 PR.

- M4-1: daily_operating_selection_refresh.yml (5,266줄) 등의 인라인 bash/python 로직을 tools/r1000ctl.py
  (서브커맨드 daily-data, daily-paper, monthly-engine, status) 로 옮겨라. YAML은 체크아웃·시크릿·호출만 (200줄 이하).
  이동 전후 같은 입력에서 같은 산출물이 나오는지 비교 테스트를 붙여라.
- M4-2: 워크플로를 12개 이하로 통합하라. 제안서 §5 M4 목록을 기준으로 하고, 나머지는 .github/workflows_archive/ 로
  이동해 비활성화한다 (삭제 금지). 이동 목록과 대체 경로를 PR 본문 표로 남겨라.
- M4-3: PR CI를 "변경 영역 기반 빠른 검사(≤10분)"와 "야간 전체 + Tier A 변경 시 전체"로 분리하라.
- M4-4: tools/ 파일별 CORE/SUPPORT/RESEARCH/ARCHIVE 라벨 manifest (tools/MANIFEST.csv) 를 만들고 ARCHIVE는 tools/archive/ 로 이동하라.
  import 깨짐이 없음을 smoke 테스트로 확인하라.
- M5-1 (D3 APPROVED일 때): 현행 yfinance 캐시를 1차로 두고, 무료 교차검증 소스 1개로 SPY/QQQ와 보유 종목 종가를 대조하라.
  불일치는 Tier B 표기. 유니버스 커버리지 %를 STATUS에 표시하라. Alpaca SIP managed capture는 선택 보강으로
  재분류하고, 일일 루프의 필수 경로에서 per-slot OWNER grant 의존을 제거하라 (기능 삭제가 아니라 필수 조건 해제).
- M5-2: companyfacts 정기 갱신, estimates/13F 정기 잡 정상화 확인.

수용: 워크플로 ≤12, YAML 각 ≤200줄, PR CI 중앙값 ≤10분, daily_data 10/10, 커버리지 ≥98%.
```

---

## [M6·M7 프롬프트] 알파·위험 개선과 연구 레인 통합 (M2·M3 완료 후에만)

```text
이번 세션 범위: WORKBOARD M6-1 또는 M7-1. 전제: M2 하네스 존재, M3 일일 루프 안정.

- M6-1: 목표는 "MDD 절대 25% 이내에서 순 CAGR 최대화". 실험은 시작 전에 가설, 지표, 데이터 구간, holdout 을
  docs/experiments/<id>.md 에 사전 등록하라. 후보: V7 A/B/C 대응안(무조치 / 신규진입·노출 축소 / thesis 훼손 선택 매도),
  leader-persistence hold, Concentrated 과잉 방어 해소. docs/run287_do_not_repeat_registry.json 21건과 거부된 방어 오버레이
  (CAGR 33.5%→22.7%) 를 반복하지 마라. 이미 본 holdout 을 재최적화하지 마라.
  채택 기준: ship gate (ΔCAGR ≥ +0.5pp, ΔSharpe ≥ -0.05, ΔMaxDD ≥ -3pp) + 절대 MDD ≤ 25% + 사용자 승인. 자동 승격 금지.
- M7-1: A3/ER/A5/A8 산출물로 shadow 목표 북을 만들어 M2 하네스와 일일 루프에 shadow 장부로 연결하라.
  shadow 입력이 없거나 낡으면 shadow만 쉬고 챔피언 루프는 계속 돈다. shadow는 일일 루프 성공 조건에 포함하지 않는다.

수용: 실험 리포트 (챔피언 대비 지표표), shadow NAV가 STATUS에 표시.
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
