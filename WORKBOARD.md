# WORKBOARD — 기존 R1000 V11 실행 상태의 파생 진행표

> 이 파일은 #448→#670 Control Room, 검증된 SYSTEM_STATE/PROJECT_HANDOFF, 현재 master와 active owner를 대체하지 않는다.
> 다음 세션은 #670 최신 포인터를 직접 읽어 재개한다. 총괄 작업 지시는 `docs/CODEX_MASTER_PROMPT_20261206.md`, H 묶음은 `docs/CODEX_LONGTERM_PROMPT_20261206.md`를 참조한다.
> 아래 M ID와 과거 결정 설명은 Claude의 2026-12-06 인계에서 재사용했다. 실제 완료·승인은 원문 근거와 current head를 확인한 범위에서만 갱신한다.
> 문서 병합, CI 통과, 진행표의 표현은 실행·권리·정책·장부·승격 승인을 만들지 않는다.

## 목표·우선순위

기존 MDD 25% 제약 아래 비용 차감 후 장기 복리수익률 최대화. CAGR 35%/50%는 상한이 아니다.
P0는 기존 A1→A4, A3→ER→A5 적격 입력·AI Context 연결이다. P1은 실제 판단·A5 제안·독립 A6·Decision Archive/A8·다음 실행 소비/ACK다.
M7-1은 P0/P1로 지금 병행한다. 전체 universe 갱신, Fullrun, Clean v2, 특정 날짜를 기다릴 필요가 없는 적격 작업부터 진행한다.
P2는 재현성·PIT/경제성·추가 데이터, P3는 승인된 발행이다. 기존 Main/Source owner와 경로를 유지한다.

## D1~D11 승인 이력

**HISTORICAL_APPROVAL_REPORTED**는 Claude가 다른 대화의 승인을 보고했다는 출처 구분이다. 기존 실제 승인을 취소하거나 재승인을 강요하는 뜻이 아니다.
원문 승인 참조·owner·대상 SHA/config/input·scope·유효기간·조건을 확인해 유효한 범위를 재사용한다. 확인되지 않거나 현재 V11과 충돌하는 범위는 준비 단계로 남긴다.
특히 Fullrun, 월간 상시 실행, 장부 genesis/catch-up, Approved Target, Champion, 위험한도/보호 gate, paid data, 삭제에는 해당 실제 권한이 필요하다.

| ID | Claude가 보고한 결정 내용 | 현재 이 표가 증명하는 상태 |
|---|---|---|
| D1 | 기존 장부의 장기 catch-up 대신 새 forward genesis 권장 | HISTORICAL_APPROVAL_REPORTED — 현재 accepted 장부와 정확한 시작/쓰기 범위 확인 |
| D2 | 1회 rebuild, 월간 재학습, Clean 연구 rebuild 후보 | HISTORICAL_APPROVAL_REPORTED — 각 실제 실행의 scoped 권한 확인; 상시 자동 승인 아님 |
| D3 | 무료 가격과 교차검증 소스 활용 | HISTORICAL_APPROVAL_REPORTED — 기존 적격 A1·권리·owner를 보존하며 재사용 |
| D4 | 진단 상태 분류·누락 세션 복구 개선 | HISTORICAL_APPROVAL_REPORTED — G0·보호 gate와 장부 실행권을 완화하지 않음 |
| D5 | 중복 레인·계약·Registry 억제, 장기 미결 PR 정리 | HISTORICAL_APPROVAL_REPORTED — #670 유지, active owner 확인 없이 PR 일괄 종료 금지 |
| D6 | 하드코딩 정보 제거·저장소 공개범위 검토 | HISTORICAL_APPROVAL_REPORTED — 코드 안전 수정과 실제 공개범위/키 회전은 분리 |
| D7 | 편향을 통제한 연구 결과로 기준선 재검토 | HISTORICAL_APPROVAL_REPORTED — 연구/보고 기준선과 Champion·공식 성과 승인 구분 |
| D8 | 상폐 데이터 확보 조사 후 유료 구매 판단 | HISTORICAL_APPROVAL_REPORTED — 조사 가능; 가격·권리·구체적 비용 승인 필요 |
| D9 | DEGRADED_DATA에서 hold 대안 검토 | HISTORICAL_APPROVAL_REPORTED — 현재 정책/기본값 변경은 정확한 승인 범위 확인 |
| D10 | 데이터 복구 우선 | HISTORICAL_APPROVAL_REPORTED — P0/P1의 독립적 적격 소비 연결을 지연시키지 않음 |
| D11 | 필요한 확장 매크로 수집·저장 | HISTORICAL_APPROVAL_REPORTED — 기존 보유 원본·rights·소유자 수집 범위를 확인 |

원안에 적힌 `FULLRUN_APPROVED <SHA>` 등은 실제 저장소 계약이 요구할 때 그 계약대로 사용한다. 이 문서가 별도의 새 승인 형식이나 새 grant를 만들지 않는다.

## D12~D16: 구체화할 준비와 실제 실행 조건

| ID | 지금 진행할 준비 | 실제 실행 경계 |
|---|---|---|
| D12 | companyfacts ZIP의 file ID·hash·PIT/receipt/재현 참조·실제 중복·복구 경로 조사 | 최신 두 사본만 남기는 일괄 삭제 금지. 참조 없는 실제 중복만 구체적 승인 범위로 판단 |
| D13 | 기존 ALFRED 원본과 VIXCLS·DGS10·BAMLH0A0HYM2·DTWEXBGS·RRPTSYD·WDTGAL·CPILFESL·PPIFDG·SAHMREALTIME의 결측을 확인하고 scoped 요청·vintage 기간·rights·hash·호출/비용 준비 | 기존 scoped 계약·유효 owner 승인만 사용. 공급자 권리/보관기간은 현재 근거로 확인하고 포괄 HYBRID 확대·승인 참조 생성 금지 |
| D14 | free_data_daily_update.yml 등 PIN_PATHS의 실제 Source/consumer 영향과 조정된 전환안 준비 | 활성 A1과 유효 기존 grant를 보존. 의도적 MANAGED_CODE_DRIFT 중단·다른 workflow를 통한 owner 우회 금지 |
| D15 | 실패 transaction·accepted frontier·기존 source_only_forward 실행 정보/만료 확인 | 실제 owner 발행 유효 grant와 멱등 복구만 사용. 표식·세대의 임의 생성으로 복구를 가장하지 않으며 승인된 실제 실행 산출은 보존 |
| D16 | long-history PARTIAL/exit 2 원인, transient retry, runtime/예산, AUTO_PINS 영향 분리 분석 | PARTIAL/exit 2·consumer 차단 유지. remote_verified만으로 성공 승격 금지; 180분·pin 완화 포괄 승인 없음 |

FRED secret 회전은 소유자 작업이며 값은 어떤 로그·문서에도 옮기지 않는다. 코드/진단 수정과 실제 credential 교체를 분리해 가능한 작업을 먼저 끝낸다.

## 마일스톤

상태는 기존 TODO · DOING · DONE(근거) · BLOCKED(원인/다음 행동)를 쓴다. 아래 진행 표기는 인계 시점의 작업 대기/진행 기록이며 최신 결과를 대신하지 않는다.
각 행의 실제 갱신에는 owner, base/head SHA, scope, dependency, evidence, blocker, next_action, stop_condition과 기존 완료 단계를 연결한다.

| ID | 작업 | 수용 기준 | 인계 후 실행 상태 |
|---|---|---|---|
| M1-1 | 기존 run_agent_board/System State Materializer로 STATUS 투영 | 실제 accepted 상태·데이터·잡·결정 표시, #670 연결·readback | TODO |
| M1-2 | 진단 상태·운영 적격성 설명 보완 | 기존 G0/권리/보호 gate 불변, PARTIAL과 운영 성공 구분 | TODO |
| M1-3 | after_close_daily의 실제 차단 원인 복구 | BLOCKED를 숨기지 않고 영향 consumer·receipt 검증 | TODO |
| M1-4 | daily_crisis_monitor 원인·표시 경로 복구 | 표시 전용과 실제 A4/Target 소비 구분, 필수 입력 fail closed | TODO |
| M1-5 | missing_collector_transaction_marker 추정치 복구 | 기존 owner grant·accepted frontier·멱등 복구와 다음 소비 | BLOCKED(D15 실행정보·현재 상태 확인; 준비 가능) |
| M1-6 | ADR 빈 결과·weekly_data_refresh commit 원인 수정 | 실제 원인 재현·빈 universe 오인 방지·동일 범위 검증 | TODO |
| M1-7 | 13F/smart money parsing·mapping·접수 결측 분리 | 적격 분모·PARTIAL 원인·consumer admission 유지 | TODO |
| M1-8 | 기존 교훈·handoff 색인 정리 | 원본 ledger·consumer 링크 보존, #670 직접 재개 | TODO |
| M1-9 | 하드코딩 자격정보의 환경변수 경로 | 비밀값 출력 없이 코드 검증·pin 영향·소유자 회전 별도 기록 | TODO |
| M2-1 | breadth/SEC enriched dependency 진단 | 생산·소비 순서 수정, 첫 rebuild용 gate 강등 없음 | TODO |
| M2-2 | 실패 최소 재현·Lake/시간/메모리 복구 | 현재 적격 입력에 대한 비례 검증·원인별 근거 | TODO |
| M2-3 | 구체적 Fullrun 준비 및 허용된 실행 | 정확한 SHA/config/input/preflight/시간·비용과 유효 scoped 승인 | TODO(준비 우선; 실행권 별도) |
| M2-4 | 기존 고정 입력 replay 하네스 재사용 | 같은 PIT/universe/cost/execution에서 재현; H1/H2 분리 | TODO |
| M2-5 | 6월·8월·현재 성과 귀속 분석 | 같은 기준시점·window·회계·비용·정책 비교, 자동 기준선 교체 없음 | TODO |
| M2-6 | rebuild 단계 분리·체크포인트 제안 | 기존 보류와 owner 범위를 확인한 후 결정 | BLOCKED(기존 보류; 독립 조사만) |
| M2B-1 | 기존 PIT membership·상폐 자료 검증 | 당시 가용 identity/주식수/가격/기업행동·coverage | TODO |
| M2B-2 | 수동 목록·theme 가용시각 | git 최초 추가일과 원문 공개시각 구분·과거 주입 방지 | TODO |
| M2B-3 | 정책 선택 nested 연구 | 사전 고정된 후보·과거 데이터만 선택·운영 기본값 보존 | TODO |
| M2B-4 | 다중검정·재현성·AI 편향 보고 | trial·DSR/PBO 가정·holdout 반복·H1/H2 명시 | TODO |
| M2B-5 | Clean v2 후보 연구 결과와 증분 비교 | Control/A/B/C 동일 조건·독립 A6·실제 채택 승인 구분 | TODO |
| M3-1 | 기존 A4 피처·정식 정책 표시 연결 | 적격 원본→A4 실제 소비·Context ACK; 신규 정책 변경 없음 | TODO(P0에서 병행) |
| M3-2 | 기존 off/conservative/aggressive 사전 등록 비교 | 비용·MDD·회복·whipsaw와 독립 검토·사용자 채택 범위 | TODO |
| M3-3 | 기존 accepted 장부 기반 Forward Test 준비 | 구체적 genesis/재개 조건·readback·실제 명시 승인 | TODO(장부 생성/변경 별도) |
| M3-4 | 승인된 일일 소비·복구 검증 | accepted frontier·멱등성·시간순 처리·다음 실행 증거 | TODO(자동 catch-up 권한 추정 금지) |
| M4-1 | 기존 CLI의 중복 로직 정리 | 입력/출력·권한·pin·검증 동등성 | TODO |
| M4-2 | 실제 중복 workflow 통합 검토 | owner/consumer/권한/재개 보존; 개수 목표로 일괄 비활성화 없음 | TODO |
| M4-3 | CI 시간·비용 개선 | 필수 검사·독립 리뷰 보존·측정된 비용 개선 | TODO |
| M4-4 | 기존 도구 색인 정리 | import·consumer·계약 경로 보존, 자동 대량 archive 없음 | TODO |
| M5-1 | 허용된 기존 가격 교차검증 | 동일 세션·조정 비교, 충돌 consumer 차단·A1 권한 보존 | TODO |
| M5-2 | 재무/이벤트/매크로 하위 작업 조정 | M5-5/7/8/10·M1-7 실제 소비 증거 재사용 | TODO |
| M5-3 | 기존 월간 재학습 범위 조사·준비 | 기존 scoped 승인·횟수/기간/config 확인; 자동 grant/승격 없음 | TODO |
| M5-4 | #867 전 종목 가격 경로 검토·복구 | 과거 이력 보존·조정·stale skip·필수 coverage·실제 소비 | DOING(기존 #867; 검토 결함은 별도 코드 수정/검증 필요) |
| M5-5 | 기존 매크로 정의·A4 Reader 소비 | 새 Registry/bridge 없이 보유 원본 재사용·시점/rights·ACK | TODO(P0) |
| M5-6 | #865 VIX 대체 경로 검토 | source·관측/가용시각·기존 admission과 실제 소비 | DOING(기존 #865; 현재 head·리뷰·owner 재확인) |
| M5-7 | companyfacts/FSDS/최신 재무 결측 보완 | 실제 공시 freshness·PIT·재현 원본 보존; D12 삭제 비의존 | TODO |
| M5-8 | 추정치·8-K filing·이벤트 보완 | forward-only·실제 발표시각 구분·적격 coverage | TODO |
| M5-9 | #866 freshness/readiness/보드 검토·복구 | 미래·결측·stale 정상 통과 방지·실제 다음 소비 | DOING(기존 #866; 검토 결함은 별도 코드 수정/검증 필요) |
| M5-10 | 기존 Lake 호출부·scoped 결측 복구 | 실제 as-of 소비·rights·해시·시점·ACK; D13/D16 분리 | DOING(기존 진단 재사용; 보호된 실행은 준비 범위) |
| M6-1 | 기존 Control→A→B→C 경제성 연구 | 순비용·MDD·회복·winner·독립 A6·실제 채택 승인 | TODO(P2; 적격 연구 준비 가능) |
| M7-1 | A3→ER→A5·AI Context·A6·A8 실제 연결 | 같은 기준시점 원본→판단/제안→독립 검토→저장→다음 실행 ACK | TODO(**P0/P1, 지금 병행하는 필수 연결**) |

## 실행·갱신 규칙

1. 현재 #670의 검증 포인터·master·owner에서 재개하고 완료 결과를 재실행하지 않는다.
2. 가능한 좁은 적격 입력부터 A1→A4와 A3→ER→A5·Context를 연결한다. 달력이나 H 전체 완료를 새 gate로 만들지 않는다.
3. H0~H5는 작업 묶음이다. Fullrun·전체 데이터·Clean v2 대기 때문에 독립적인 P0/P1을 막지 않는다.
4. same-path 동시 수정 금지. 기존 Main/Source 작성자와 scope를 확인하고 연구 검토자는 읽기 전용으로 분리한다.
5. 기존 완료 단계 CODE_INTEGRATED → REAL_INPUT_VERIFIED → RESEARCH_PATH_COMPLETE → ECONOMICALLY_VALIDATED → AUTOMATED_OPERATION_VERIFIED → PUBLICATION_APPROVED → PRODUCTION_APPROVED를 증거대로 구분한다.
6. 변경 후 #670에 task_key/owner/base/head/scope/dependency/status/evidence/blocker/next_action/stop_condition delta를 저장하고 readback한다. 실제 소비에는 ACK를 남긴다.
7. BLOCKED/PARTIAL 표시 성공은 데이터/경제성/장부 성공이 아니다. 영향받는 공식 소비의 G0·freshness·rights gate는 유지한다.
8. 보호된 실행만 구체적 승인 범위를 확인한다. 이미 유효한 승인은 재사용하고, 나머지 가능한 준비/수정은 먼저 완료한다.
