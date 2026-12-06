# R1000 시스템 완성 제안서 — 설계 검토와 실행 계획 (2026-12-06)

- 작성: Claude Code 세션 (읽기 전용 분석 + 문서). 코드·워크플로·장부·Drive 상태는 바꾸지 않았다.
- 기준: `master` `f25d8e30795ca111ef6666b03cb3dbccccca8f93`, GitHub Actions 실행 기록, Drive 산출물 (2026-12-06 조회).
- 이 문서는 V11 아래의 검토안이다. **#448→#670 공통 Control Room을 유지**하며 WORKBOARD·STATUS는 그 근거를 읽기 쉽게 보여 주는 파생 진행표다. 문서 병합은 Fullrun·장부·정책·승격·수집권한 승인이 아니다. 현재 사용자 V11과 정확한 원본 승인·검증된 상태를 우선한다.
- 12/06 ChatGPT 인계 재검토: 아래 과거 실행·Drive 수치는 Claude의 경로별 관측 기록이다. 이 개정에서는 해당 과거 원본을 전부 재검증하지 않았다. 기존 Source/MCK 증분은 #670의 최신 기록에서 재개하며 오래된 엔진 캐시 상태를 시스템 전체 데이터 상태로 확대하지 않는다.
- 실행용 Codex 프롬프트는 `docs/CODEX_COMPLETION_PROMPTS_20261206.md`, 진행 현황판은 루트의 `WORKBOARD.md`.

---

## 0. 적용 결론

종목별 신선도, 가격 기업행동, 기존 매크로 Reader 연결, 과거 성과의 편향·회계 차이 분석을 유지한다.
복구의 첫 단위는 **A1→A4와 A3→ER→A5의 적격 입력 및 AI Context 연결**이다.
입력 준비가 끝난 범위부터 실제 원본→판단→A5→독립 A6→저장·재조회→다음 실행 소비를 증명한다.
전체 데이터 확장이나 장기 백테스트가 끝날 때까지 이 P0/P1 경로를 미루지 않는다.
일부 입력이 막히면 독립 연구·진단을 계속하되 그 입력에 의존하는 공식 판단은 차단한다.

---

## 1. 진단 요약

### 1.1 Claude가 조사한 경로별 상태 (역사 관측)

| 항목 | 값 | 의미 |
|---|---|---|
| 엔진 full rebuild 마지막 성공 | **2026-06-23** | 이후 10회 연속 실패. 마지막 시도 2026-08-01 |
| 모의 장부 기준일 | **2026-07-27** | 누락 NYSE 세션 92개. 다음 누락 세션 2026-07-28. catch-up에는 owner attestation이 필요 |
| `after_close_daily` | 2026-09-19 이후 매일 실패 | `InputIntegrityError: coverage_receipt_required`. 의도된 차단이 두 달 넘게 빨간불로 남아 있음 |
| `daily_operating_selection_refresh` | 최근 10회 중 2회 성공 | 장부 frontier 사전 검사에서 `missing_nyse_session_count=92`로 종료 |
| 데이터 준비도 | `ready_for_fullrun=false`, `ready_for_policy_replay=false` | `effective_latest_target_date=2026-06-23`, 후보 북 최대일 2026-04-30 |
| 열린 PR / 열린 이슈 | **176 / 62** | PR 대부분 draft. 미완성 작업이 쌓여 있음 |
| PR 수 (2026-04 말~12월) | 766 (머지 약 547) | 브랜치 접두어: `codex/` 591개 |
| 코드 규모 | 루트 55k줄, `tools/` 410개 파일 262k줄, 테스트 374개 파일 약 170k줄, 워크플로 55개 21k줄 | 알파 엔진(pipeline+features+signals)은 약 33k줄. 나머지 대부분은 관문·영수증·수집 배관 |
| 일일 운영 워크플로 1개 | YAML 5,266줄, 45단계 | 업무 로직이 YAML 안에 있어 로컬에서 재현과 테스트가 어려움 |
| PR 검증 CI | 최근 8회 중앙값 36분, 최대 51분 (4 shard) | 코드 변경 1건 = CI 약 40분 + exact-head 리뷰 + A6 독립검토 + review-complete 신호 |
| 에이전트 필독 문서 | `docs/AGENT_SHARED_LESSONS_LEDGER.md` **12,637줄** | `AGENTS.md`가 "작업 전 필독"으로 지정. 모든 세션의 컨텍스트를 잠식 |
| 핸드오프 문서 신선도 | `SESSION_HANDOFF.md` 6/22, `CHANGELOG.md` 8/3, `CURRENT_STATUS.md` 8/23 | 최신 상태는 `#670` 코멘트 360개 안에만 있음. 해시와 약어 위주라 사람이 읽기 어려움 |
| 상태 materializer | `tools/materialize_system_state.py` 존재, **워크플로에서 호출 0회** | 그 문서 정의상 상태 파일이 없으면 현재 상태는 UNKNOWN/BLOCKED이므로 시스템은 항상 UNKNOWN |

### 1.2 성과의 "진실"이 세 개다

| 출처 | Main CAGR / MDD | Concentrated CAGR / MDD | 비고 |
|---|---|---|---|
| 6월 기준선 run `27086825471` (CLAUDE.md, AlphaOps 계약) | 35.22% / -23.24% | 50.75% / -22.99% | broker-ledger next-close |
| `#670` V7 "matched window" | 33.15% / -26.02% | 46.24% / -25.82% | 개발 구간. 공식 OOS 아님 |
| **2026-08-01 마지막 full-run 시도** (Drive `04_official_metrics.json`) | **21.16% / -40.44%** (Sharpe 0.93) | **29.68% / -51.50%** (OOS CAGR -11.3%, 마지막 현금 66%, 1종목) | `invalid_window`, `ready_for_policy_replay=false` |

기록된 수치는 크게 다르지만 같은 적격 입력·평가 조건의 결과인지 먼저 확인해야 한다. 특히 8/1 기록에는 MDD 25%를 넘는 값과 `invalid_window`가 함께 있어 현재 유효 성과로 사용할 수 없다.
입력·기간·비용·체결·평가기의 동등성부터 확인한다. 특히 `invalid_window` 결과는 유효 성과나 최신 운영 상태로 승격하지 않는다. 이 귀속 분석은 P0 적격 입력 복구와 병행한다.
가설(검증 필요): 6월 이후 회계 수정(cash-carry, FIFO 수수료, 7년 window 보정, Concentrated N=3 필터, 25bps 비용)이 반영된 효과이거나, 방어 오버레이(현금 66%, 1종목)의 과잉 발동이거나, 데이터 준비도가 미달인 상태로 replay한 결과일 수 있다.

### 1.3 방향이 바뀐 경로 (PR 제목과 문서 기준)

| 시기 | 주된 방향 | 결과 |
|---|---|---|
| 4월 | Phase 1~15 알파 팩터 (Colab) → 4/25 leakage 발견 (ML 76% CAGR이 미래수익 누출) | `SYSTEM_REDESIGN_PLAN` 7-layer 재설계 |
| 5월 | AlphaOps vNext, SEC 근거, crisis governor | — |
| 6월 | Data-first 계약, evidence tier, pre-broker 관문, broker-ledger 기준선 35%/50% | **마지막 full rebuild 성공 (6/23)** |
| 7월 | Run287: forward 모의 장부, 승격 관문, ER challenger, P0~P9, H1~H4 | **모의 장부 마지막 수락 (7/27)** |
| 8월 | fullrun 계약 강화, authority census | 8/1 full-run 시도 실패 + 성과 악화 |
| 9월 | H1/H2 무결성, Mission v3, 홈페이지, 멀티에셋, KR 엔진, Methodology/Moat, Control Plane v2 | 상태 materializer를 만들었지만 연결하지 않음 |
| 10월 | A0~A8 레인, A1 Source (Twelve, Alpaca SIP), A4 매크로, `#670` V7 | 수집 슬롯, OWNER grant, 예산 관문 |
| 11월 | A3 리뷰, ER pre-fit, A5 비교, V10에서 목표 재정의 → V11 Control Room | ER 학습 행 부족 (교집합 27행 vs 최소 200행) |
| 12월 | Source 완료·영수증 결속, 단회 renewal, 수동 archive 예외 (#856~#863) | 주말 18시간 관문 같은 시계 경계 문제로 수렴 |

**패턴**: 매달 새 프레임(Run287 → H1/H2 → Mission → A-레인 → V10/V11)이 생기고, 이전 프레임은 끝나지 않은 채 "유지되는 계약"으로 쌓였다.
그 결과 결정 경로가 두 개가 됐다.
- 구 엔진: 238-feature walk-forward 모델. 작동하지만 재실행이 막혀 있다.
- 기존 A1 → A3 → ER → A5 경로: 연구·부분 입력과 검증 산출은 #670에 있으나 현재 승인 ER·포트폴리오까지의 연결은 미완료다.
공식 판단의 미완료와 원본·연구 산출의 부재를 구분한다.

### 1.4 근본 원인 7가지

1. **"완료"의 정의가 결과가 아니라 증거 형식이었다.** 해시, 영수증, readback, ACK를 갖추는 것 자체가 작업이 되었고, "루프가 돌았는가"는 측정되지 않았다.
2. **실패 범위와 의존관계의 구분이 필요하다.** 필수 입력·권리·PIT·무결성 실패는 해당 소비를 계속 차단한다. 독립 진단이나 사전에 선택 입력으로 정의된 연구까지 불필요하게 중단하는 결합만 해소한다.
3. **순환 의존 (확인 필요)**: full rebuild 준비도 검사가 full rebuild만 생성하는 산출물(`source_manifest`, scoped breadth evidence)을 요구하는 것으로 보인다. 6/23 산출물이 낡을수록 영원히 준비되지 않는 구조일 수 있다.
4. **검증된 Control과 AI 기업평가 경로의 비교가 필요하다.** 기존 Control을 보존하고 A3/ER/A5를 V11 P0/P1로 연결한다. Control 자체도 필수 입력이 적격일 때만 사용할 수 있다.
5. **업무 로직이 YAML에 집중돼 있다.** 로컬 최소 재현과 기존 CLI 분리 가능성을 확인하고, CI 왕복에 의존하는 진단 비용을 줄인다.
6. **작업 단위의 마찰이 크다.** 문서 하나를 고쳐도 CI 약 40분, exact-head 리뷰, 독립 A6, review-complete가 필요해서 하루 처리량이 1~3 PR에 그친다. 그 사이 상태가 바뀌어 재검증 루프가 생긴다.
7. **세션 간 기억이 사람이 읽을 수 없는 형태다.** 12.6k줄 교훈 원장과 해시 위주 코멘트 360개 때문에 새 세션이 맥락을 잘못 잡고, 방향을 재해석하고, 중복 장치를 만든다.

---

## 2. 레이어별 설계 검토

| 레이어 | 현재 구현 | 연결 상태 | 문제 | 권고 |
|---|---|---|---|---|
| L0 데이터 | yfinance 기반 `cache_prices` (1,047 파일. manifest end는 12/03이지만, 12/06 데이터 점검 결과 매일 갱신되는 것은 운용 장부 80종목뿐이고 나머지는 7월 초에 멈춤, 공통 커버리지 끝 7/2 — `docs/DATA_AUDIT_20261206.md` 3.1), Drive 데이터 레이크, SEC companyfacts/FSDS/Form4/13F/N-PORT, FRED/ALFRED, Alpaca SIP managed capture (A1, OWNER grant 필요) | 일일 무료 데이터, Form4, ETF는 정상. 13F, estimates, ADR, long-history는 실패 | 같은 일(일봉 가격)을 하는 경로가 여럿이다. 연구용 모의 운용에 per-slot 사람 승인(A1)을 요구한다 | 공급자별 권리·시점·조정 기준과 기존 승인 경로를 보존하고 실제 적격 부분집합을 재사용한다. 가격 불일치·필수 결측의 소비는 차단한다 |
| L1 엔진/스코어 | `r1000_pipeline.py` (20.6k줄), 238 features, walk-forward 앙상블 → `scored_latest.csv` | **6/23 이후 산출 없음.** `scored_latest`에 의존하는 워크플로가 13개. `unified_monthly` 실패의 직접 원인이고, `after_close_daily`의 mover-scan도 같은 파일 부재를 보고 | fullrun 승인 관문 + 준비도 순환 + 실패 원인 미진단 | 기존 산출·최소 재현을 먼저 재사용한다. 필요한 rebuild는 정확한 사전검사·대상·범위 승인 후 실행하며 월간 무제한 권한을 추론하지 않는다 |
| L2 포트폴리오 구성 | AlphaOps vNext (Main / Concentrated), `build_operating_target_books.py`, advisors v1~v4 (v4는 deprecated), `main_v2` / orchestrator / layer4 등 shadow 다수 | target book이 6/23 기준에 머묾 | 포트폴리오 생성기가 7개 이상 병존한다. 무엇이 챔피언인지 코드만 봐서는 알 수 없다 | 현재 승인 Champion·Target의 원본을 확인한다. 경로의 존재나 문서 선택으로 Champion을 지정하거나 보관 경로를 이동하지 않는다 |
| L3 체결/장부 | `run_daily_simulated_fill_ledger.py` (next-close, 25bps, append-only), Drive durable state | 7/27에서 정지. catch-up은 attestation이 필요 | 92세션 소급은 낡은 모델로 과거를 재현하는 것이라 가치가 낮다 | 기존 accepted 장부를 보존하고 복구안과 새 forward 제안을 준비한다. genesis·frontier 변경은 정확한 대상 승인 후에만 실행한다 |
| L4 평가 | broker-ledger replay, `official_metrics`, ship gate (ΔCAGR≥+0.5pp 등), 7년 window 관문 | 숫자 3개가 충돌 | 동일 입력 → 동일 숫자를 보장하는 **고정 스냅샷 하네스**가 없다 | 데이터 스냅샷 해시 + 설정 → 결정적 replay. 6월/8월 수치를 귀속 분석으로 해명한다 |
| L5 리서치 레인 (A2~A8) | A3 기업 리서치, ER 모델, A4 매크로/위험, A5 선택 비교, A8 학습 | 연구·부분 입력·검증 산출은 #670에 존재. 현재 공식 ER·비중·다음 실행 소비까지의 연결은 별도 확인 필요 | 원본·연구 산출과 승인 투자 판단의 완료를 혼동하면 복구 범위를 잘못 잡는다 | A3→ER→A5와 Context를 P0/P1로 연결한다. 검증된 Control/A/B/C의 같은 조건에서 비교하고 장부·정책 승격은 별도 승인한다 |
| L6 제어/보고 | `#670` 코멘트, `run_agent_board.py` (수동), materializer (미연결), Pages (과거 replay를 표시 중), Telegram | 현재 상태를 한 번에 볼 수 없음 | 상태가 대화에만 존재 | **매일 자동 생성되는 `STATUS.md` 1장** + Pages/Telegram 링크 |
| 거버넌스 | AGENTS.md, Run287 운영표준, 계약 JSON 수십 개, do-not-repeat 21건 | — | 모든 규칙이 동급의 hard gate | 기존 보호 계약 유지. 독립 진단의 성공과 데이터·투자 적격성 실패를 분리 표시한다 |
| CI/워크플로 | 55개 워크플로, PR CI 4 shard 약 45분 | — | 느리고 무겁다 | 의존성·owner·pin·보호 gate와 산출 동등성을 확인한 통합만 제안한다. 개수·시간 목표로 필수 검사나 예약을 제거하지 않는다 |

---

## 3. 완성 기준과 목표

비용 차감 후 장기 복리수익률을 최대화한다. 기존 MDD 25% 제약은 유지하며 35%/50%는 상한이나 보장이 아니다.
완료 단계는 사용자 V11의 기존 일곱 단계를 그대로 사용한다.

| 단계 | 필요한 증거 |
|---|---|
| CODE_INTEGRATED | 정확한 head 리뷰·필수 CI·보호 병합 |
| REAL_INPUT_VERIFIED | 원본·권리·identity·공개/수집/판단 시각·실제 Reader 소비 |
| RESEARCH_PATH_COMPLETE | A1/A4 및 A3/ER/A5 연결, 독립 A6, Context, 저장·재조회·consumer ACK |
| ECONOMICALLY_VALIDATED | 같은 PIT·universe·비용·체결·평가기의 OOS 비교와 결측·실패 cohort 보존 |
| AUTOMATED_OPERATION_VERIFIED | 다음 실제 예약의 동일 입력 소비, SKIP_UNCHANGED, 만기·실패·중단 복구 증거 |
| PUBLICATION_APPROVED | A7이 승인된 결과만 발행할 수 있는 명시 범위 |
| PRODUCTION_APPROVED | 기존 별도 최종 승인. 연구·모의·실제 장부 상태를 혼합하지 않음 |

진단 job 성공·문서 병합·파일 hash만으로 뒤 단계를 완료로 올리지 않는다.
Clean v2는 연구 후보 결과다. 재현 결과의 기록과 공식 기준선·Champion 승격은 별개다.

## 4. 결정의 적용 범위

D1~D16의 구체적 내용과 현재 처리 상태는 `WORKBOARD.md`에서 관리한다.
Claude가 기록한 과거 승인 주장은 보존하되 원문 승인·정확한 대상·용도·유효기간을 대조한다.
이미 유효한 승인은 재사용하고, 요약의 APPROVED 표기만으로 Fullrun·장부·정책·Source grant를 발행하지 않는다.
이번 사용자 요청은 분석과 검토 가능한 수정의 적용이며 모든 미결정안을 일괄 승인한 것으로 해석하지 않는다.

## 5. 실행 우선순위

1. **P0:** 기존 #670 최신 포인터·master·owner·원본에서 A1→A4, A3→ER→A5 및 AI Context 결측을 줄인다. 현재 #862의 보호 예외와 #863의 기본 비활성 비교는 별도 범위를 유지한다.
2. **P1:** 준비된 실제 입력 하나부터 원본→판단→A5→독립 A6→저장·재조회→다음 실행 소비를 검증한다. 새 장부나 Fullrun을 이 소규모 연구 검증의 필수 조건으로 추가하지 않는다.
3. **P2:** 종목별 신선도·기업행동·기존 Lake 호출부와 가격 이력을 복구하고, 동일 조건 성과 귀속·편향 분석을 수행한다. 승인 없는 학습·재수집·holdout 재최적화는 하지 않는다.
4. **P3:** 경제성과 지속운용이 검증된 승인 결과에 한해 발행·제품화를 진행한다.

M1~M7 작업 번호와 상세 수용 기준은 WORKBOARD 및 총괄 프롬프트의 보조 목록을 사용한다.
종료 기준은 필요한 의존성에만 적용하고 전체 H1 완료를 독립 P0/P1 작업의 선행조건으로 만들지 않는다.
워크플로 수·YAML 줄 수는 유지보수 관찰 지표다. 기존 예약·권한·pin·검사 삭제의 근거가 아니다.

## 6. 세션 재개와 보고

- 사용자 V11 → #448→#670 최신 포인터와 검증 상태 → 현재 master/AGENTS/도메인 계약 → 해당 원본과 PR 순으로 확인한다.
- `WORKBOARD.md`, `SESSION_HANDOFF.md`, STATUS는 같은 재개점을 안내한다. 사용자가 다른 채팅에 명령문을 반복 복사하도록 요구하지 않는다.
- task_key, owner, base/head SHA, scope, dependency, status, evidence, blocker, next_action, stop_condition을 기존 #670에 기록하고 readback한다.
- 새 엔진·scheduler·Registry를 만들지 않는다. 기존 승인된 예약과 Reader를 재사용하며 같은 경로는 단일 작성자가 수정한다.
- 필수 입력·권리·시점·무결성 실패는 영향받는 공식 소비를 차단한다. 관문을 낮춰 첫 rebuild나 녹색 CI를 만들지 않는다.
- 실제 소비 ACK가 없으면 전달·게시·읽기 확인까지만 보고한다.

---

## 7. 보존해야 할 것 (버리면 안 되는 자산)

- **안전 원칙**: PIT/look-ahead 방지, next-close 체결, 비용 반영, append-only 장부, 실거래 분리. 이 원칙들은 시스템의 진짜 가치다.
- 4월 leakage 교훈과 do-not-repeat 레지스트리, 거부된 방어 오버레이 기록 (CAGR 33.5% → 22.7%로 과잉 방어 사례).
- Drive 데이터 레이크와 rclone 연결 (12/06 smoke 성공, run `47599589933`).
- 엔진 코어(`r1000_pipeline.py`, `r1000_features.py`, `r1000_signals.py`)와 broker-ledger replay.
- 이미 머지된 무결성 수정들 (FSDS 날짜, FIFO 수수료, cash-carry 등). 이것들은 M2 귀속 분석의 재료다.

---

## 8. 구 엔진 × 신규 엔진 결합과 누수 감사 (요약)

상세는 `docs/HYBRID_ENGINE_DESIGN_20261206.md`.
- **누수 판정**:
  - 직접 look-ahead(4월 pattern miner 누출, FSDS 날짜)는 고쳐졌다.
  - 그러나 선택 편향 5종이 남아 있다:
    - 현재 구성 종목으로 과거를 채우는 생존 편향
    - 2026년에 고른 수동 리스트(cycle play·ADR)를 과거 전체에 주입
    - 2026-04에 정의한 테마 분류를 과거 피처로 사용
    - 전 구간 `best_by_cagr` 정책 선택
    - OOS 재사용
  - 그래서 35%/50%는 과대평가됐을 가능성이 높다. 증거: 8/1 Concentrated IS 51.9% vs OOS -11.3%.
- **결합 원칙**: 구 엔진의 실행 기계(알파 코어, 무료 자동 데이터, broker-ledger 회계)에 신규 엔진의 검증 규율(PIT, vintage, purge, nested 선택, 교체 경제성, 노출과 선택의 분리)을 붙인다. 두 엔진의 백테스트 결과 중 좋은 쪽을 고르지 않는다.
- **운영 방향과의 대응**: P0/P1에서 적격 A4 및 A3→ER→A5·Context를 연결한다. M2·M2B·M6는 기존 Control/A/B/C와 별도 forward 검증을 재사용한다. 월간 반복 학습·장부 genesis·기준선 승격은 각 실행 범위의 승인 계약을 따른다.

---

## 부록 A. 주요 워크플로 상태 (2026-12-06 조회, 최근 10회 기준, skipped 제외)

| 워크플로 | 스케줄 | 최근 결과 | 최근 10회 중 성공 | 마지막 성공 |
|---|---|---|---|---|
| `a4_firstrate_sample_direction.yml` | 예약 | success (2026-12-05) | 9/10 | 2026-12-05 |
| `adr_candidate_monthly.yml` | 예약 | failure (2026-12-03) | 0/6 | 없음 |
| `after_close_daily.yml` | 예약 | failure (2026-12-05) | 0/10 | 2026-09-19 |
| `daily_crisis_monitor.yml` | 예약 | failure (2026-12-05) | 3/10 | 2026-12-03 |
| `daily_operating_selection_refresh.yml` | 예약 | failure (2026-12-05) | 2/10 | 2026-12-01 |
| `data_readiness_preflight.yml` | 수동/연쇄 | success (2026-12-05) | 10/10 | 2026-12-05 |
| `earnings_estimates_daily.yml` | 예약 | failure (2026-12-05) | 0/10 | 2026-10-29 |
| `etf_holdings_monthly_refresh.yml` | 예약 | success (2026-12-02) | 10/10 | 2026-12-02 |
| `free_data_daily_update.yml` | 예약 | success (2026-12-05) | 7/10 | 2026-12-05 |
| `full_rebuild_manual.yml` | 수동 | failure (2026-08-01) | 0/10 | 2026-06-23 |
| `gdrive_smoke_test.yml` | 수동 | success (2026-12-06) | 5/8 | 2026-12-06 |
| `layer4_monthly_swap.yml` | 예약 | success (2026-11-06) | 7/7 | 2026-11-06 |
| `long_history_research.yml` | 예약 | failure (2026-12-05) | 0/5 | 없음 |
| `monthly_research.yml` | 예약 | success (2026-11-16) | 6/7 | 2026-11-16 |
| `pages_deploy.yml` | 예약 | success (2026-12-05) | 10/10 | 2026-12-05 |
| `pr_validation.yml` | PR 이벤트 | success (2026-12-06) | 9/10 | 2026-12-06 |
| `quarterly_auto_learning.yml` | 예약 | success (2026-10-01) | 2/2 | 2026-10-01 |
| `run287_daily_research_monitor.yml` | 예약 | success (2026-12-05) | 10/10 | 2026-12-05 |
| `sec_13f_manager_reselection.yml` | 예약 | failure (2026-12-05) | 0/2 | 없음 |
| `sec_13f_quarterly_refresh.yml` | 예약 | failure (2026-12-01) | 0/10 | 2026-09-01 |
| `sec_form4_daily_refresh.yml` | 예약 | success (2026-12-05) | 10/10 | 2026-12-05 |
| `smart_money_top30_refresh.yml` | 예약 | failure (2026-12-05) | 0/4 | 2026-10-24 |
| `unified_monthly.yml` | 예약 | failure (2026-12-02) | 4/10 | 2026-09-02 |
| `weekly_data_refresh.yml` | 예약 | failure (2026-12-01) | 9/10 | 2026-11-24 |

## 부록 B. 근거 (실행 기록)

| 사실 | 근거 |
|---|---|
| Drive 쓰기/읽기 정상 | `gdrive_smoke_test` run `47599589933` (OAuth, 마커 쓰기 후 목록 확인) |
| after_close 실패 원인 | run `47536223585`, step "Paper executor dry-run", `coverage_receipt_required` |
| 장부 정지 | run `47501797647`, `paper_as_of=2026-07-27`, `missing_nyse_session_count=92` |
| 준비도 미달 | `data_readiness_preflight` run `47500130055`, `ready_for_fullrun=false`, `effective_latest_target_date=2026-06-23` |
| 8/1 성과 | Drive `04_official_metrics.json` (2026-08-01), `verdict_status=invalid_window` |
| 13F 차단 | run `47495665494`, `parsed_manager_coverage_below_threshold:0.147059<0.800000` |
| estimates 차단 | run `47498558486`, `ValueError: missing_collector_transaction_marker` |
| crisis monitor 실패 | run `47474767500`, `CYCLE: failure`, `NATIVE: failure` |
| ADR 스캐너 실패 | run `47098780307`, `ValueError: No objects to concatenate` |
| unified monthly 실패 | run `46934825117`, step "Verify scored_latest.csv available" |
| 사용자 목표 | `#670` 코멘트 7140002084 (V10.1), 7215231831 (V11): MDD 25% 제약 하 순 복리 최대화, 35/50%는 참고치 |
