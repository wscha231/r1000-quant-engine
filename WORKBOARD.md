# WORKBOARD — R1000 시스템 완성 진행판

> **유일한 실행 계획/진행표.** 근거와 상세는 `docs/SYSTEM_COMPLETION_PROPOSAL_20261206.md`.
> `#670` 코멘트 스트림은 2026-12-06부로 동결(읽기 전용 이력)한다. 새 상태 보고는 이 파일과 자동 생성 `STATUS.md`로만 한다.
> 모든 PR은 아래 한 줄(M#-n)에 대응해야 하며, 머지 시 해당 줄의 상태와 근거(run URL/PR)를 갱신한다.
> 안전 경계(`AGENTS.md`): RESEARCH_ONLY · 실거래 금지 · 자동 승격 금지 · 사용자 승인 없는 fullrun 금지 — 변경 불가.

## 목표 (고정, 재해석 금지)

비용 차감 후 장기 복리수익률 최대화. 제약: Main·Concentrated 각각 MDD 절대 25% 이내.
CAGR 35%/50%는 참고치. 운용은 RESEARCH_ONLY 모의 장부, 실거래는 사용자 수동 결정.

## 사용자 결정 (M0)

| ID | 결정 | 권장 | 상태 |
|---|---|---|---|
| D1 | 모의 장부: 새 forward 장부 genesis(A) vs 92세션 catch-up(B) | A | PENDING |
| D2 | 엔진 full rebuild 1회 승인 (M2 준비 완료 후, 현재 master 챔피언 설정) | 승인 | PENDING |
| D3 | 연구용 가격 소스 = 무료 1차 + 교차검증 1개 (Alpaca SIP는 선택 보강) | 승인 | PENDING |
| D4 | 관문 3단계 체계 (A 하드 / B 강등+표기 / C 절차) | 승인 | PENDING |
| D5 | 신규 레인·계약·레지스트리 동결 + 30일 이상 방치된 draft PR 정리 | 승인 | PENDING |
| D6 | 개인 이메일 하드코딩 제거, 저장소 private 전환 검토 | 승인 | PENDING |

## 마일스톤

상태: `TODO` · `DOING` · `DONE(근거)` · `BLOCKED(원인 → 필요한 결정)`

| ID | 작업 | 수용 기준 | 상태 |
|---|---|---|---|
| M1-1 | 일일 `STATUS.md` 자동 생성 (기존 `run_agent_board.py` 재사용 우선) | 3거래일 연속 자동 갱신 | TODO |
| M1-2 | `docs/GATE_TIERS.md` + `AGENTS.md` 관문 절 수정 (D4 후) | 문서 머지, Tier A 목록 불변 | TODO |
| M1-3 | `after_close_daily` BLOCKED 보고 후 정상 종료 | 2회 연속 성공 | TODO |
| M1-4 | `daily_crisis_monitor` 입력 부재 시 `UNKNOWN` 기록 후 성공 (자동 현금화 금지) | 2회 연속 성공 | TODO |
| M1-5 | `earnings_estimates_daily` `missing_collector_transaction_marker` 수정 | 2회 연속 성공 | TODO |
| M1-6 | `adr_candidate_monthly` 빈 결과 방어, `weekly_data_refresh` commit 단계 수정 | 각 1회 이상 성공 | TODO |
| M1-7 | 13F 2026Q3 파싱 커버리지(14.7%) 원인 수정 또는 partial 표기 진행 | 13F/smart money 성공 또는 PARTIAL 성공 | TODO |
| M1-8 | 교훈 원장 12.6k줄 → `docs/RULES.md`(≤300줄), 핸드오프 문서 포인터화, CLAUDE.md 기준선 "재현 안 됨" 표기 | 필독 문서 총량 ≤1,000줄 | TODO |
| M1-9 | 이메일 하드코딩 제거 → `SEC_USER_AGENT` 환경변수 (D6) | 저장소 내 개인 주소 0건 | TODO |
| M2-1 | 준비도 순환 의존 진단 (`universe breadth scoped evidence`, `SEC enriched source manifest`) | 원인 문서 + 수정 PR | TODO |
| M2-2 | full rebuild 실패 원인 재현·수정 (quick rescore로 선검증) | quick rescore 성공 run | TODO |
| M2-3 | 승인된 full rebuild 1회 (D2) | `scored_latest` + target book + `official_metrics` | TODO |
| M2-4 | 고정 스냅샷 하네스 (입력 해시 고정, replay 2회 동일) | 2회 동일 결과 | TODO |
| M2-5 | 성과 귀속 분석 (6월 35.2% → 8월 21.2% → 이번), Concentrated MDD -51.5% 해명 | 분석 문서 + `CURRENT_BASELINE` 갱신 | TODO |
| M3-1 | `R1000_FORWARD_V2` 장부 genesis (D1=A), 7/27 장부 읽기 전용 보존 | genesis run + Drive readback | TODO |
| M3-2 | 일일 루프가 새 장부 frontier 사용, catch-up 기본 비활성 | 10거래일 연속 성공 + 1회 실패 후 자동 복구 | TODO |
| M4-1 | 업무 로직 → Python CLI (`daily-data`/`daily-paper`/`monthly-engine`/`status`) | 로컬과 CI가 같은 명령 | TODO |
| M4-2 | 워크플로 55 → ≤12 (나머지 `.github/workflows_archive/`) | 개수 ≤12, YAML 각 ≤200줄 | TODO |
| M4-3 | PR 빠른 CI(≤10분) / 야간 전체 검사 분리 | PR CI 중앙값 ≤10분 | TODO |
| M4-4 | `tools/` CORE/SUPPORT/RESEARCH/ARCHIVE manifest, ARCHIVE 이동 | manifest 머지 | TODO |
| M5-1 | 가격 교차검증 소스 1개 + 커버리지 리포트 (D3) | `daily_data` 10/10, 커버리지 ≥98% | TODO |
| M5-2 | companyfacts 정기 갱신, estimates/13F 정상화 확인 | 각 정기 잡 성공 | TODO |
| M6-1 | 사전 등록 실험: MDD≤25% 하 CAGR 개선 (V7 A/B/C, leader persistence, Concentrated 과잉 방어) | ship gate + 절대 MDD≤25% + 사용자 승인 | TODO |
| M7-1 | A3/ER/A5/A8 산출 → shadow 장부로 하네스·일일 루프에 연결 (성공 조건 아님) | shadow NAV가 STATUS에 표시 | TODO |

## 막힘 / 사용자 질문 (예·아니오로)

- (없음)

## 갱신 규칙

1. 작업 시작 시 해당 줄을 `DOING`으로 바꾼다. 동시에 `DOING`은 마일스톤당 최대 2줄.
2. 완료는 수용 기준을 충족한 **실행 근거(run URL 또는 PR)** 와 함께만 `DONE`.
3. 하루 이상 막히면 `BLOCKED(원인 → 필요한 결정)`로 바꾸고 위 "막힘" 절에 예/아니오 질문을 적는다. 우회 장치를 만들지 않는다.
4. 새 작업이 필요하면 표에 `PROPOSED`로 추가하고 사용자 승인 후 `TODO`로 바꾼다.
