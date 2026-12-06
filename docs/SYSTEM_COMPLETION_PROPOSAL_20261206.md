# R1000 시스템 완성 제안서 — 설계 검토와 실행 계획 (2026-12-06)

- 작성: Claude Code 세션 (읽기 전용 분석 + 문서). 코드·워크플로·장부·Drive 상태는 바꾸지 않았다.
- 기준: `master` `f25d8e30795ca111ef6666b03cb3dbccccca8f93`, GitHub Actions 실행 기록, Drive 산출물 (2026-12-06 조회).
- 이 문서는 계획이다. 머지되면 `#670`의 코멘트 스트림을 대체하는 **단일 실행 계획**이 된다. 단, `AGENTS.md`의 안전 경계(RESEARCH_ONLY, 실거래 금지, 자동 승격 금지, 승인 없는 fullrun 금지)는 그대로 유지한다.
- 실행용 Codex 프롬프트는 `docs/CODEX_COMPLETION_PROMPTS_20261206.md`, 진행 현황판은 루트의 `WORKBOARD.md`.

---

## 0. 한 줄 결론

**시스템은 "기능이 부족해서"가 아니라 "끝까지 연결된 루프가 한 번도 다시 돌지 않아서" 멈춰 있다.**
6월 23일 이후 엔진 full rebuild가 한 번도 성공하지 못했다. 모의(paper) 장부는 7월 27일에서 멈춰 92개 거래일이 밀렸다.
그 사이 약 5개월 동안 PR 약 450개가 머지됐지만 (5월 이후 전체로는 약 550개), 대부분 루프를 다시 돌리는 일이 아니라 **루프 앞에 새 관문·영수증·레인을 추가하는 일**이었다.
완성의 길은 새 기능이 아니라 **(1) 루프 재가동 → (2) 성과 진실 확정 → (3) 단순화 → (4) 그 위에서 알파 개선** 순서다.

---

## 1. 진단 요약

### 1.1 숫자로 본 현재 상태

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

같은 전략인데 숫자가 이렇게 다르다. 최근 측정치는 사용자 제약(MDD 25%)을 크게 위반한다.
**어느 것이 진짜인지 확정하지 않은 채 데이터·관문 작업만 계속됐다.** 이 문제가 1순위다.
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
- 신 경로: A1 → A3 → ER → A5. 아직 아무것도 산출하지 못한다.
**지금은 실제로 결정을 내리는 경로가 하나도 없다.**

### 1.4 근본 원인 7가지

1. **"완료"의 정의가 결과가 아니라 증거 형식이었다.** 해시, 영수증, readback, ACK를 갖추는 것 자체가 작업이 되었고, "루프가 돌았는가"는 측정되지 않았다.
2. **fail-closed가 모든 층에 똑같이 적용됐다.** 실거래 보호용 원칙이 RESEARCH_ONLY 모의 운용과 데이터 품질 문제까지 막는다. 입력 하나가 빠지면 전체 체인이 몇 달씩 정지한다.
3. **순환 의존 (확인 필요)**: full rebuild 준비도 검사가 full rebuild만 생성하는 산출물(`source_manifest`, scoped breadth evidence)을 요구하는 것으로 보인다. 6/23 산출물이 낡을수록 영원히 준비되지 않는 구조일 수 있다.
4. **도전자 경로가 챔피언 경로의 선행조건이 되었다.** A3/ER/A5는 shadow로 비교되어야 하는데, 실제로는 일일 운용의 blocker로 연결됐다.
5. **업무 로직이 YAML에 있다.** 5천 줄짜리 워크플로는 로컬 재현이 불가능해서 디버깅이 CI 왕복(약 40분)에 묶인다.
6. **작업 단위의 마찰이 크다.** 문서 하나를 고쳐도 CI 약 40분, exact-head 리뷰, 독립 A6, review-complete가 필요해서 하루 처리량이 1~3 PR에 그친다. 그 사이 상태가 바뀌어 재검증 루프가 생긴다.
7. **세션 간 기억이 사람이 읽을 수 없는 형태다.** 12.6k줄 교훈 원장과 해시 위주 코멘트 360개 때문에 새 세션이 맥락을 잘못 잡고, 방향을 재해석하고, 중복 장치를 만든다.

---

## 2. 레이어별 설계 검토

| 레이어 | 현재 구현 | 연결 상태 | 문제 | 권고 |
|---|---|---|---|---|
| L0 데이터 | yfinance 기반 `cache_prices` (1,047 파일. manifest end는 12/03이지만, 12/06 데이터 점검 결과 매일 갱신되는 것은 운용 장부 80종목뿐이고 나머지는 7월 초에 멈춤, 공통 커버리지 끝 7/2 — `docs/DATA_AUDIT_20261206.md` 3.1), Drive 데이터 레이크, SEC companyfacts/FSDS/Form4/13F/N-PORT, FRED/ALFRED, Alpaca SIP managed capture (A1, OWNER grant 필요) | 일일 무료 데이터, Form4, ETF는 정상. 13F, estimates, ADR, long-history는 실패 | 같은 일(일봉 가격)을 하는 경로가 여럿이다. 연구용 모의 운용에 per-slot 사람 승인(A1)을 요구한다 | 가격은 **무료 1차 소스 + 교차검증 1개**로 단일화한다. A1 SIP는 선택적 보강. 수집 실패는 커버리지 %로 기록하고 체인을 막지 않는다 |
| L1 엔진/스코어 | `r1000_pipeline.py` (20.6k줄), 238 features, walk-forward 앙상블 → `scored_latest.csv` | **6/23 이후 산출 없음.** `scored_latest`에 의존하는 워크플로가 13개. `unified_monthly` 실패의 직접 원인이고, `after_close_daily`의 mover-scan도 같은 파일 부재를 보고 | fullrun 승인 관문 + 준비도 순환 + 실패 원인 미진단 | 한 번의 승인된 rebuild로 산출을 복구한다. 이후 월 1회 정기 rebuild + 일 1회 가격 기반 재스코어 |
| L2 포트폴리오 구성 | AlphaOps vNext (Main / Concentrated), `build_operating_target_books.py`, advisors v1~v4 (v4는 deprecated), `main_v2` / orchestrator / layer4 등 shadow 다수 | target book이 6/23 기준에 머묾 | 포트폴리오 생성기가 7개 이상 병존한다. 무엇이 챔피언인지 코드만 봐서는 알 수 없다 | **챔피언 1개 명시** (vNext Main + Concentrated). 나머지는 `research/` 또는 archive로 표시 |
| L3 체결/장부 | `run_daily_simulated_fill_ledger.py` (next-close, 25bps, append-only), Drive durable state | 7/27에서 정지. catch-up은 attestation이 필요 | 92세션 소급은 낡은 모델로 과거를 재현하는 것이라 가치가 낮다 | **새 forward 장부 genesis (D1)**. 7/27 장부는 읽기 전용으로 보존 |
| L4 평가 | broker-ledger replay, `official_metrics`, ship gate (ΔCAGR≥+0.5pp 등), 7년 window 관문 | 숫자 3개가 충돌 | 동일 입력 → 동일 숫자를 보장하는 **고정 스냅샷 하네스**가 없다 | 데이터 스냅샷 해시 + 설정 → 결정적 replay. 6월/8월 수치를 귀속 분석으로 해명한다 |
| L5 리서치 레인 (A2~A8) | A3 기업 리서치, ER 모델, A4 매크로/위험, A5 선택 비교, A8 학습 | 산출 0. 독립 shadow 비교도 미가동 | 레인이 챔피언의 선행조건처럼 작동한다 | **shadow 장부로만** 연결. 같은 하네스로 비교하고 승격은 사용자 결정 |
| L6 제어/보고 | `#670` 코멘트, `run_agent_board.py` (수동), materializer (미연결), Pages (과거 replay를 표시 중), Telegram | 현재 상태를 한 번에 볼 수 없음 | 상태가 대화에만 존재 | **매일 자동 생성되는 `STATUS.md` 1장** + Pages/Telegram 링크 |
| 거버넌스 | AGENTS.md, Run287 운영표준, 계약 JSON 수십 개, do-not-repeat 21건 | — | 모든 규칙이 동급의 hard gate | **3단계 관문 체계 (D4)**: A=하드, B=강등 후 표기, C=절차 |
| CI/워크플로 | 55개 워크플로, PR CI 4 shard 약 45분 | — | 느리고 무겁다 | 12개 이하로 통합. PR 빠른 검사 10분 이하 + 야간 전체 검사 |

---

## 3. "완성"의 정의 (Definition of Done)

목표 함수 (V10.1/V11에서 사용자가 확정):
- **비용 차감 후 장기 복리수익률 최대화.**
- 제약: Main·Concentrated 각각 **MDD 절댓값 25% 이내**.
- 35%/50% CAGR은 참고치이며 보장이나 상한이 아니다.
- 운용 범위: RESEARCH_ONLY 모의 운용. 실거래는 사용자의 수동 결정.

완성 상태는 아래 6가지가 모두 참인 상태다.

1. **일일 루프**: NYSE 마감 후 사람 개입 없이 `데이터 → A4 위험 상태(노출 목표·신규 매수 차단·선택 매도) → 스코어 갱신 → 목표 북 → next-close 모의 체결 → NAV/리포트 → Drive/Pages/Telegram`이 돈다. **10거래일 연속 성공**하고, 실패하면 다음 날 자동 복구된다.
2. **월간 엔진**: 월 1회 rebuild/rescore가 성공하고, `scored_latest`와 target book의 기준일이 30일 이상 낡지 않는다.
3. **성과 진실**: 편향을 제거한 **깨끗한 백테스트 v2**(PIT 유니버스, 수동 리스트 시점화, nested 정책 선택)에서 Main/Concentrated의 CAGR·MDD·Sharpe·회전율이 두 번 실행해도 같은 값이 나온다. 6월/8월 수치와의 차이가 항목별로 설명되어 있다.
4. **단일 상태판**: `STATUS.md` 하나로 데이터 신선도, 각 잡 상태, 장부 기준일, 최근 성과, 열린 결정사항을 볼 수 있다. 매일 자동 갱신된다.
5. **도전자 체계**: 연구 레인 산출물은 shadow 장부로 같은 하네스에서 비교된다. 승격은 사용자 승인으로만 한다.
6. **유지보수성**: 워크플로 12개 이하, 각 YAML 200줄 이하. 업무 로직은 Python CLI에 있고 로컬에서 같은 명령으로 재현된다. PR 빠른 CI는 10분 이하.

### 목표 데이터 흐름

```mermaid
flowchart LR
  subgraph Daily["매 거래일 (마감 후)"]
    D0[L0 데이터<br/>가격·매크로·Form4<br/>커버리지 % 기록] --> D1[L1 일일 재스코어<br/>가격 기반 feature]
    D1 --> D2[L2 챔피언 정책<br/>Main / Concentrated 목표 북]
    A4[A4 위험 상태<br/>정식 정책: 노출 목표·신규매수 차단·선택 매도<br/>데이터 장애 처리는 D9] --> D2
    D2 --> D3[L3 next-close 모의 체결<br/>append-only 장부]
    D3 --> D4[L4 NAV·SPY 대비 리포트]
    D4 --> D6[L6 STATUS.md · Pages · Telegram · Drive]
  end
  subgraph Monthly["월 1회"]
    M1[L1 엔진 rebuild<br/>walk-forward 학습] --> M2[scored_latest + 후보 북]
    M2 --> D1
    M2 --> H[L4 고정 스냅샷 하네스<br/>공식 성과]
  end
  subgraph Shadow["도전자 (shadow)"]
    R[A3 / ER / A5 / A8 연구 레인] --> S[shadow 목표 북] --> H
  end
  H --> G{사용자 승격 결정}
```

---

## 4. 사용자 결정 사항 (Codex가 대신 정할 수 없는 것)

| ID | 결정 | 권장안 | 이유 |
|---|---|---|---|
| **D1** | 모의 장부: (A) 새 forward 장부 genesis vs (B) 92세션 catch-up | **(A)** 7/27 장부는 읽기 전용 보존. M2 결과 target book으로 다음 완료 세션부터 $100,000, 25bps, next-close로 시작 | catch-up은 6월 모델로 과거 4개월을 재현할 뿐이고 attestation 절차 비용이 크다. 새 장부는 깨끗한 forward 실적이 된다 |
| **D2** | (a) 엔진 full rebuild 1회 승인 (`FULLRUN_APPROVED`) (b) 이후 챔피언 설정의 **월간 정기 재학습 상시 승인** (c) 깨끗한 백테스트(M2B)용 연구 rebuild 최대 2회 | **모두 승인**. (a) 대상: M2에서 준비도 순환을 해소한 현재 master의 챔피언 설정 1개. (c)도 실행 직전에 SHA를 확인하고 승인한다 | AGENTS.md상 사용자 명시 승인이 필요하다. 이것 없이는 L1이 영원히 6/23에 머물고, 자동 운용이 매달 사람을 기다리며, 편향 제거 효과를 잴 수 없다 |
| **D3** | 연구용 모의 운용의 가격 소스 기준 | **무료 1차 + 교차검증 1개로 충분**. Alpaca SIP managed capture는 선택적 보강 | 모의 운용에 per-slot OWNER grant, 18~72시간 창, 예산 슬롯은 과하다. 이 결정이면 #862(수동 archive 예외)가 불필요해진다 |
| **D4** | 관문 3단계 체계 도입 (§5 M1 참조) + 새 장부의 **5세션 이하 자동 순차 복구** 허용 | **승인** | fail-closed는 Tier A에만 적용한다. 나머지는 "실행 + 품질 표기". 하루 실패로 사람 개입이 필요해지지 않게 한다 |
| **D5** | 신규 레인·계약·레지스트리 동결, 미결 PR 176개 정리 | **승인**. 30일 이상 방치된 draft는 닫고 브랜치는 보존. #670은 동결하고 `WORKBOARD.md`로 대체 | 진행 중 작업이 너무 많으면 아무것도 끝나지 않는다 |
| **D6** | 공개 저장소 보안 | **개인 이메일 하드코딩 제거** (5개 파일 → `SEC_USER_AGENT` 환경변수). 저장소 private 전환 검토 | 저장소가 public이다. 해당 파일: `r1000_config.py`, `run_local.py`, `tools/build_etf_nport_history.py`, `tools/long_history_lake.py`, `tools/refresh_companyfacts_bulk.py` |
| **D7** | 공식 성과 기준선을 **깨끗한 백테스트 v2** 결과로 교체 (35%/50%는 역사 기록으로 강등) | **승인** | 6월 수치는 선택 편향 B1~B5를 포함한다 (`docs/HYBRID_ENGINE_DESIGN_20261206.md` §2). 편향된 기준선에 맞춰 튜닝하면 같은 오류가 반복된다 |
| **D8** | 상장폐지 종목 과거 가격 확보 | 먼저 보유 키(Alpaca)로 무료 범위를 확인하고, 부족하면 EODHD 등 유료 1회 구매를 허용할지 결정 | 생존 편향(B1)을 제거하는 데 필요하다. 불가능하면 민감도 분석으로 대체한다 |
| **D9** | A4 데이터 장애(DEGRADED_DATA) 시 처리 | **(A) 현재 노출 유지 + 신규 매수 차단**. (B)는 현행 정식 정책대로 주식 60%로 축소 | 데이터 장애는 위험 감지가 아니다. (B)면 입력 장애만으로 시장과 무관하게 현금 40%가 된다. 최근 일일 A4 잡은 10회 중 3회만 성공했다. 실제 위험은 핵심 입력(가격 캐시)만 살아 있어도 감지된다 |

---

## 5. 실행 계획 (마일스톤)

원칙: **한 번에 하나의 마일스톤.** 각 마일스톤은 수용 기준을 실제 실행 결과(run URL)로 증명해야 끝난다.
코드 PR 수는 목표치이고, 넘어가면 범위를 줄인다.

### M0 — 결정과 동결 (사용자, 1일)
- D1~D9 결정을 `WORKBOARD.md`에 기록하고, 이 문서의 PR을 머지해 채택한다.
- **수용**: WORKBOARD에 결정 9개가 기록되어 있다.

### M1 — 상태 진실과 소음 제거 (PR 3~5개)
1. **STATUS 자동화**: 기존 `tools/run_agent_board.py`를 기반으로 하고, `materialize_system_state.py`는 실제로 쓸 수 있을 때만 재사용한다. 매 거래일 1회 `STATUS.md`를 생성한다.
   - 내용: 주요 워크플로 최근 결과와 마지막 성공일, 가격 캐시 종료일, 장부 기준일, `scored_latest` 기준일, 열린 결정사항.
   - 결과물: 저장소 커밋 대신 artifact + Drive + Pages 링크.
2. **관문 3단계 (D4)**: `docs/GATE_TIERS.md` (100줄 이하) 작성, `AGENTS.md`의 해당 절 수정.
   - **Tier A (하드, fail-closed)**: 실거래/주문, 자동 승격, 비밀값 노출, 백테스트 look-ahead(PIT 위반), 조작·대체된 데이터, 장부 중복/역행 쓰기.
   - **Tier B (강등 + 표기)**: 데이터 신선도·커버리지 미달, 선택 입력(A4 레짐, estimates, 13F) 부재, 공급자 권리 불확실(연구용) → 실행하되 `quality_flags`를 기록한다.
   - **Tier C (절차)**: 독립 A6 리뷰, review-complete 신호 → Tier A 변경에만 의무.
3. **빨간불 정리 (각 PR 1개, Tier B 원칙 적용)**:
   - `after_close_daily`: paper-executor dry-run이 receipt 없는 입력을 만나면 `BLOCKED` 보고 후 정상 종료.
   - `daily_crisis_monitor`: 선택 입력(NATIVE/PRIMARY: A1, EODHD 등)이 실패하면 Tier B로 표기하고, 그날의 상태(데이터 장애 포함)를 기록한 뒤 잡은 성공한다. 이 모니터는 원래 표시 전용(목표 북·현금 불변)이며 그대로 둔다.
   - `earnings_estimates_daily`: `missing_collector_transaction_marker` 원인 수정.
   - `adr_candidate_monthly`: 빈 결과 concat 방어.
   - `weekly_data_refresh`: commit 단계 실패 수정 (보호 브랜치 push 여부 확인).
   - `sec_13f_quarterly_refresh` / `smart_money_top30_refresh`: 2026Q3 파싱 커버리지 14.7% 원인을 수정하거나, 기준 미달이면 partial로 표기하고 진행.
4. **문서 정리**:
   - 12.6k줄 교훈 원장은 `docs/RULES.md`(300줄 이하, 중복 제거)로 요약하고 원본은 archive로 옮긴다. `AGENTS.md`의 필독 목록은 RULES.md로 교체한다.
   - `SESSION_HANDOFF.md`, `CURRENT_STATUS.md`는 "STATUS.md를 보라"는 포인터로 바꾼다.
   - `CLAUDE.md`의 기준선 수치는 "재현 안 됨, M2 참조"로 표시한다.
5. **D6**: 이메일 하드코딩 제거.
- **수용**: STATUS.md가 3거래일 연속 자동 갱신된다. 위 6개 워크플로가 각 2회 이상 연속 성공한다 (BLOCKED 보고 포함). 필독 문서 총량이 1,000줄 이하다.

### M2 — 엔진 복구와 현행 수치 재현 (PR 3~6개 + 승인된 rebuild 1회)
1. 준비도 순환 진단: `data_readiness_preflight`의 `universe breadth gate ... scoped evidence`와 `SEC enriched candidate source/hash contract` 블로커가 full rebuild 산출물을 선행 요구하는지 확인하고, 그렇다면 첫 rebuild에서는 이를 Tier B로 강등한다.
2. 8/1 실패(run `30682637459`, 로그 만료)와 그 이전 실패 3건의 원인을 재현 가능한 최소 단계로 진단한다. 필요하면 `pipeline_quick_rescore_cfg`로 먼저 검증한다.
3. **D2 승인 후 full rebuild 1회** → `scored_latest.csv`, Main/Concentrated target book, `official_metrics.json`.
4. **고정 스냅샷 하네스**: 입력 스냅샷(가격, 후보 북, 설정)의 해시를 고정하고 broker-ledger replay를 2회 실행해 동일 결과인지 확인한다.
5. **귀속 분석표**: 6월(35.2%/-23.2%) → 8월(21.2%/-40.4%) → 이번 결과 사이의 차이를 회계 수정, window, 비용, 정책 변경, 데이터 차이로 항목별 분해한다. Concentrated의 MDD -51.5%와 OOS -11.3%를 특히 해명한다.
- **수용**: full rebuild 성공 run URL, 하네스 2회 동일 결과, 귀속 분석 문서. 이 수치는 "현행(편향 포함)"으로 표기한다. MDD 25% 위반 여부를 명시한다.

### M2B — 깨끗한 백테스트 v2: 편향 제거 (PR 4~7개, M3와 병행)
사양은 `docs/HYBRID_ENGINE_DESIGN_20261206.md` §2(편향 B1~B5)와 §7을 따른다.
1. **PIT 유니버스 (B1)**: 상장·폐지 이력(Alpha Vantage LISTING_STATUS) + SEC 주식수 × 가격으로 월별 시총 상위 1,000을 만든다. 상장폐지 종목 가격의 확보 가능성을 먼저 조사한다 (Alpaca → 부족하면 D8). IWB 과거 보유내역 조회가 가능한지도 비교한다.
2. **수동 리스트 시점화 (B2·B3)**: themes/cycle play/ADR/하드웨어 리스트의 각 종목에 git 최초 추가일을 `available_from`으로 부여하고, 그 이전에는 사용하지 않는다.
3. **정책 선택 nested화 (B4)**: `best_by_cagr` 전 구간 선택을 expanding-window nested 선택으로 교체한다.
4. **다중검정·재현성 (B5)**: trial 수 기록, Deflated Sharpe/PBO 보고, 스냅샷 해시 고정 2회 동일.
5. **ablation 결과표**: 현행(편향 포함) / B1 수정 / B1~B3·B6 수정 (Clean 데이터) / + B4 nested = Clean v2. 모델 재학습은 rebuild 2회(B1 수정, Clean 데이터)로 묶고 각각 사용자 승인을 받는다 (D2c). B4는 replay 단계라 재학습이 필요 없다.
- **수용**: 결과표 문서 머지. D7 승인 시 `CURRENT_BASELINE`과 CLAUDE.md를 Clean v2로 교체한다.

### M3 — 하이브리드 챔피언 v1 + 일일 모의 루프 재가동 (PR 3~5개 + 관찰 10거래일)
챔피언 v1 = 구 엔진 알파 코어 (M2 산출) + **A4 위험 상태 v1** (위험 감지 → 노출 목표·신규 매수 차단·깨진 종목부터 선택 매도). 줄인 자리를 더 강한 후보로 채우는 교체는 M6에서 다룬다.
1. **A4 v1 연결** (`docs/HYBRID_ENGINE_DESIGN_20261206.md` §5): 새로 만들지 않는다. A4 부품은 이미 있다.
   - 일일 피처: `tools/run_crisis_signal_builder.py`는 지금 full rebuild 안에서만 정기 실행된다. 이것을 일일 데이터 갱신 단계에서 매일 실행한다.
   - 정책: 정식 정책 `tools/run287_crisis_policy.py`(상태 전이·노출 목표·선택 매도)를 그대로 쓴다. 임계값은 고정 모드 값을 쓰고, 전 구간에서 학습한 임계값은 쓰지 않는다.
   - 출력: 매일 `risk_state.json` (정식 정책 출력의 투영). STATUS에 표시한다. 채택(아래 2) 전에는 표시만 한다.
   - 데이터 장애 처리는 D9에 따라 `degraded_data_mode` 옵션으로 넣는다.
2. **A4 v1 사전 등록 비교** (M2 하네스, 3개 안): 기존 `tools/build_crisis_governed_target_books.py`의 `--mode off / conservative / aggressive`. 절대 MDD 개선, 보험 비용, whipsaw 기준을 실행 전에 적는다. 사용자가 채택을 결정하고, 채택된 안만 챔피언 목표 북에 적용한다. 아니면 A4는 표시만 한다 (shadow).
3. D1(A)에 따라 `R1000_FORWARD_V2` 장부를 genesis한다. 기존 bootstrap 도구(`bootstrap_run287_daily_paper_accounts.py`)를 재사용하고 시작일, 자본, 비용을 명시한다. 7/27 장부는 읽기 전용 아카이브로 둔다.
4. `daily_operating_selection_refresh`가 새 장부의 frontier와 `risk_state`를 따르게 하고, 92세션 catch-up 경로는 기본 비활성으로 둔다. 새 장부는 D4에 따라 5세션 이하 자동 순차 복구를 한다.
5. 장부 → Drive 영속화 → readback → STATUS 반영을 확인한다.
- **수용**: 10거래일 연속 성공, 그 사이 강제 실패 1회 후 자동 복구 1회 (기존 "3정상 + 1복구" 원칙의 확장). `risk_state`가 STATUS에 매일 표시된다. Pages에 새 장부 NAV를 "모의, 연구용"으로 표기한다.
- M2B 결과가 챔피언 구성을 바꾸면 메인 장부를 리셋하지 말고 새 구성을 shadow 장부로 추가해 비교한다.

### M4 — 워크플로·CI 단순화 (PR 4~8개, M3 관찰 기간과 병행 가능)
1. 업무 로직을 Python CLI로 옮긴다 (예: `tools/r1000ctl.py daily-data | daily-paper | monthly-engine | status`). YAML은 호출만 한다 (200줄 이하).
2. 워크플로를 55개에서 12개 이하로 줄인다 (제안 목록):
   - `pr_ci`, `nightly_tests`, `daily_data`, `daily_paper`, `weekly_research`, `monthly_engine`, `quarterly_sec`, `status_report`, `pages_deploy`, `drive_smoke`, `research_lab_manual`, `review_complete_gate`
   - 나머지는 `.github/workflows_archive/`로 이동해 비활성화한다 (삭제하지 않음).
3. PR CI: 변경 영역 기반의 빠른 검사(10분 이하)와, 야간 전체 검사 + Tier A 변경 시 전체 검사로 나눈다.
4. `tools/` 410개에 CORE/SUPPORT/RESEARCH/ARCHIVE 라벨 manifest를 붙이고, ARCHIVE는 이동한다.
- **수용**: 워크플로 12개 이하, PR CI 중앙값 10분 이하, 일일 루프를 로컬에서 같은 CLI로 재현한 기록.

### M5 — 데이터 계층 견고화 (PR 3~6개)
- 가격: 무료 1차(현행 yfinance 캐시) + 교차검증 소스 1개로 보유 종목과 SPY/QQQ의 종가 불일치를 탐지하고, 불일치는 Tier B 표기한다. 유니버스 커버리지 98% 이상을 목표로 한다.
- SEC companyfacts 정기 갱신, 13F 분기 파서 커버리지 정상화, estimates 수집 정상화.
- A1 Alpaca SIP managed capture는 선택적 보강 소스로 재분류한다. per-slot grant 의존을 일일 루프에서 제거한다.
- **수용**: `daily_data` 10/10 성공, 커버리지 리포트가 STATUS에 표시된다.

### M6 — 수익 극대화 연구 (MDD ≤ 25%, M2B Clean v2 하네스 위에서만)
- 목표: MDD 25% 제약 하에서 순 CAGR 최대화.
- 사전 등록된 실험만 한다. 대상:
  - A4 노출 맵·재진입 사다리 (nested 선택)
  - 교체 규칙: A5의 보유 vs 교체 순비용 비교 + leader-persistence hold (lever #1, 조기 매도 누수 해소)
  - Concentrated 비중·과잉 방어 해소
  - V7의 A/B/C 대응안
- do-not-repeat 21건과 holdout 규율을 지키고, 이미 본 holdout을 재최적화하지 않는다.
- 채택 기준: 기존 ship gate (ΔCAGR ≥ +0.5pp, ΔSharpe ≥ -0.05, ΔMaxDD ≥ -3pp) + **절대 MDD 25% 이내** + 사용자 승인.

### M7 — 연구 레인 통합 (shadow)
- A3/ER/A5/A8 산출물은 shadow 목표 북을 만들고 M2 하네스와 M3 일일 루프에 shadow 장부로 붙는다.
- 일일 루프의 성공 조건에는 포함하지 않는다.
- 승격은 사용자 결정으로만 한다.

### 순서와 병렬성

```
M0 ─► M1 ─► M2 ─► M3 (A4 v1 + genesis + 10거래일 관찰) ─┐
              └──► M2B (깨끗한 백테스트, M3와 병행) ──────┴─► M6 ─► M7
         M4·M5는 M1 이후 병행. 단 M3 수용 전에 daily_data 안정화
```

---

## 6. Codex 작업 방식 개선 (이번 실패의 재발 방지)

1. **계획은 하나**: `WORKBOARD.md`가 유일한 진행표다. `#670`은 동결하고 새 코멘트 스트림을 만들지 않는다. 모든 PR은 WORKBOARD의 한 줄(M#-n)에 대응한다.
2. **결과로 완료를 정의**: 각 작업은 수용 기준을 run URL로 증명하거나, `BLOCKED: 원인 / 필요한 결정(예·아니오 질문)`으로 끝낸다. 해시와 약어 위주의 장문 보고는 금지하고, **한국어 10줄 이내**로 보고한다.
3. **새 장치 금지**: 새 레인, 계약 JSON, 레지스트리, 영수증 종류, 스케줄러, 워크플로를 만들지 않는다. 필요하면 WORKBOARD에 "제안"으로만 올린다. **삭제와 단순화도 진척으로 인정한다.**
4. **우회 장치 대신 질문**: 관문 때문에 하루 이상 막히면 예외 장치(예: 18~72시간 수동 창)를 만들지 말고 사용자에게 예/아니오 결정을 요청한다.
5. **목표 고정**: 목표 함수와 제약(§3)을 재해석하지 않는다. 새 프레임(V12 등)을 선언하지 않는다.
6. **안전 경계 유지**: Tier A는 절대 완화하지 않는다. RESEARCH_ONLY, 실거래 금지, 자동 승격 금지, 승인 없는 fullrun 금지.
7. **세션 시작 루틴 (5분)**: `WORKBOARD.md` → 최신 `STATUS.md` → 해당 마일스톤 절 → `AGENTS.md`/`docs/RULES.md`. 그 외 문서는 필요할 때만 읽는다.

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
- **운영 방향 4축과의 대응**:
  - 최고 수익률 → M6 (Clean v2 위에서만)
  - A4 위험·현금·교체 → M3 A4 v1, 이후 M6에서 개선
  - 자동 데이터·운용 → M1, M3, M5 (자기 복구, 월간 상시 재학습 D2-b)
  - 성과 검증 백테스트 → M2(현행 재현), M2B(Clean v2), forward 장부(진짜 OOS)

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
