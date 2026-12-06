# R1000 중장기 실행 안내 — V11 및 기존 Control Room 유지 (2026-12-06)

이 문서는 Claude의 H0~H5 계획에서 유효한 작업을 재사용하는 안내다. 실행 규칙과 M별 상세는 [총괄 프롬프트](CODEX_MASTER_PROMPT_20261206.md), 작업·결정 이력은 [WORKBOARD](../WORKBOARD.md)에 둔다. 사용자 V11, 검증된 #448→#670 최신 재개점, 현재 master/owner가 우선한다.

새 세션은 기존 포인터를 직접 읽어 재개한다. 사용자에게 세션마다 명령문을 복사하거나 다른 담당자에게 수동 전달하라고 요구하지 않는다. 문서 병합·일정표·H 단계는 실행 승인을 대신하지 않는다.

## 1. 목표·역할·완료

기존 MDD 25% 제약 아래 비용 차감 후 장기 복리수익률을 최대화한다. CAGR 35%/50%는 상한이 아니다.
ChatGPT는 종합 투자 연구·판단 제안, Python/기존 Actions는 수집·계산·검증, Work/Codex는 필요한 구현·독립 검증을 담당한다.
새 엔진·scheduler·Registry를 만들지 않고 기존 코드·원본·artifact·Reader·상태·예약을 재사용한다.

완료 단계는 기존 V11의 CODE_INTEGRATED → REAL_INPUT_VERIFIED → RESEARCH_PATH_COMPLETE → ECONOMICALLY_VALIDATED → AUTOMATED_OPERATION_VERIFIED → PUBLICATION_APPROVED → PRODUCTION_APPROVED를 따른다.
CI·해시 일치, 데이터 적격성, 경제성, 운영 승인, 실제 소비는 서로 다른 증거다.

## 2. 당장 병행할 핵심

- **P0:** A1→A4, A3→ER→A5 적격 입력·AI Context 연결. M5-9/6/4/10/5에서 필요한 결측만 복구하면서 M7-1의 실제 연구 소비를 함께 검증한다.
- **P1:** 원본 → 판단 → A5 제안 → 독립 A6 → Decision Archive/A8 → 다음 실행 소비·ACK. 기존 적격 기업 한 곳에서 시작해 반복 가능한 경로를 증명한다.
- **P2:** M2/M2B 재현성·PIT 백테스트·경제성, M5 재무/이벤트 확대, M4 유지보수 개선.
- **P3:** 승인된 A7 발행만 연결한다.

전체 데이터 계층이나 Clean v2, full rebuild, 특정 분기가 끝나야 P0/P1을 시작하는 구조를 만들지 않는다. 같은 입력은 SKIP_UNCHANGED, 실패는 영향 consumer에 한정해 차단하고 독립적인 적격 작업은 계속한다.

## 3. H0~H5의 수정된 의미

H는 기존 계획의 묶음 이름이다. 전부 순차 완료해야 다음 작업이 허용되는 새 gate가 아니다. 날짜는 예상이었으며 현재 완료일·약속으로 쓰지 않는다.

| 묶음 | 재사용할 작업 | 실제 종료 근거 |
|---|---|---|
| H0 인계·검토 | #864~#867 현재 head·owner·미완료 defect·필수 리뷰 확인, #670 재개 기록 | 정확한 diff/검증/리뷰, #670 readback, 담당자 scope 일치 |
| H1 입력·소비 복구 | 필요한 M5 입력, M3-1 A4 표시, **M7-1 A3/ER/A5·Context 연결 병행** | 실제 적격 원본·consumer 출력·A6·다음 실행 ACK |
| H2 재현성·복구 | M1 진단, M2 최소 재현/귀속 분석, 승인된 범위의 실행 | 실패 원인 수정·동일 입력 재현·무결성/경제성 구분 |
| H3 역사·Forward 검증 | M2B PIT/선택편향 개선, 승인된 Forward Test 준비 | 고정 cohort·동일 비용/체결 비교·독립 A6, 필요한 실제 승인 |
| H4 지속운용·단순화 | 기존 예약/CLI/Reader 재사용, M4 중복 제거, 승인된 M5-3 준비 | 실제 실패 복구·accepted state·연속 실행과 권한/검증 동등성 |
| H5 경제성 개선 | M6 Control→A→B→C 실험·winner/교체 평가 | 사전 동결 연구·순비용·MDD·회복·실패 cohort·승인된 채택 |

A3/ER/A5/A8는 H5의 선택 기능이 아니라 P0/P1 핵심이다. H5는 이미 연결된 연구를 개선한다.

## 4. 단계별 다음 행동

### H0
현재 master와 PR head를 한 번에 확인하고 완료된 검증을 재사용한다. #866 미래 날짜/readiness 검토와 #867 이력 보존/stale skip 검토는 별도 코드 수정 대상이며 문서로 해결 처리하지 않는다.
다른 작성자의 branch/path를 수정하기 전 active owner를 확인한다. 독립 리뷰와 보호된 review_complete는 저장소 절차대로 남긴다. 상태 변동 없는 CI를 반복 확인하지 않는다.
D13은 기존 원본·권리·scope를 확인한 요청까지 준비한다.

### H1
데이터 경로별 실사용 consumer를 정하고 해당 결측만 복구한다. 현재 A1 accepted 원본과 오래된 엔진 캐시를 구분한다.
A4에는 실제 관측·공개·수집시각을 결속하고, A3→ER→A5에는 같은 기준시점의 thesis·가격·비용·하방·검토 증거를 전달한다.
일부 입력이 실패하면 그 소비의 공식 ER·순위·경제적 판단은 차단한다. 진단·비정본 공개연구의 허용 범위를 표시하고 다음 작업을 계속한다.

### H2
순환 의존은 producer/consumer 연결을 고친다. 첫 rebuild용 readiness/source/hash 예외를 만들지 않는다.
Fullrun이 필요하면 대상 SHA·config·manifest·preflight·시간/비용을 먼저 구체화하고 기존 유효 승인 계약으로만 실행한다.
6월·8월·최근 성과를 공통 조건에서 분해하며 보고 기준선과 Champion을 자동 변경하지 않는다.

### H3
PIT universe, 수동 목록 가용시각, nested 정책 선택, holdout 재사용, AI 사전지식 편향을 점검한다.
Clean v2는 후보 역사 연구 결과다. 현재 운영·Champion·공식 기준선 채택은 실제 검증 및 해당 승인과 분리한다.
새 Paper genesis·기존 장부 재개·catch-up·Target 변경은 현재 accepted frontier와 정확한 실행 범위가 확인돼야 한다. 원안의 장부 이름·자본·비용·5세션 한도를 자동 적용하지 않는다.

### H4
기존 자동화를 보존하고 실제 데이터 완료 후 실행한다. 2시간 A2·일일 CIO·수요일 연구/A8와 타 프로젝트 예약을 유지한다.
워크플로 12개·YAML 200줄·CI 10분은 원안의 개선 목표일 뿐 수집/승인/검증 경로를 잘라낼 종료 조건이 아니다.
월간 재학습은 D2b의 문구만으로 자동 실행하지 않는다. 유효한 기존 승인 범위·기간·횟수·설정·비용을 검증하며 새 grant를 작성하지 않는다.

### H5
기존 적격 하네스에서 Control과 A/B/C를 동일 조건으로 증분 비교한다. 확인된 실패를 do-not-repeat에 보존하고 같은 holdout을 계속 맞추지 않는다.
RS 단독 매도, 목표가 도달만으로 winner 전량매도, 비용·재진입위험을 무시한 교체를 피한다.
독립 A6와 실제 채택 승인이 없는 후보를 Champion·Approved Target·장부로 승격하지 않는다.

## 5. 권한과 D 결정 처리

WORKBOARD D1~D11은 HISTORICAL_APPROVAL_REPORTED다. 기존 승인 원문과 범위를 찾아 재사용하되 문서 내용에서 새로운 실행 권한을 추정하지 않는다.

| 항목 | 먼저 완료할 준비 | 실행 경계 |
|---|---|---|
| D12 | ZIP hash·PIT/receipt 참조·실제 중복·복구 목록 | 최신 두 개만 남기는 일괄 삭제 금지 |
| D13 | 기존 9개 scoped ALFRED coverage·권리·범위·요청 hash·호출/비용 | 기존 scoped 계약과 유효 owner 승인 |
| D14 | 관리형 Source/pin 영향·동등한 전환안·owner 조정 | 활성 A1 중단·다른 workflow를 통한 권한 우회 금지 |
| D15 | accepted frontier·실패 transaction·기존 복구 입력 확인 | 유효한 owner 발행 source_only_forward만 |
| D16 | PARTIAL/exit 2 원인·재시도·시간/예산·pin을 분리 분석 | 품질을 success로 승격하거나 180분을 포괄 승인하지 않음 |

키 회전·secret 갱신은 credential 소유자 작업이다. 안전한 코드 수정·분석을 그 작업 전체에 불필요하게 종속시키지 않는다.
보호된 최종 실행에 결정이 필요하면 준비한 구체적 결과와 남은 최소 범위를 제시한다.

## 6. 건강 지표와 보고

데이터별 관측 종료일·공개/가용시각·coverage 분모·권리·실패 consumer, accepted 장부 frontier, 실제 잡 상태, 제안/승인 구분을 STATUS에 표시한다.
원안의 98%·7일·35일·10/40거래일은 제안된 진단 목표이며 기존 필수 소비 계약을 완화하지 않는다.
성과는 역사 replay·동결 Forward·Paper·Actual을 분리하고 비용·MDD·회복·SPY 비교 조건을 명시한다. -20% 경고는 관찰 기준 제안이며 기존 kill switch·위험 정책을 대체하지 않는다.

매 세션 #670에 task_key/owner/base/head/scope/dependency/status/evidence/blocker/next_action/stop_condition을 간결한 delta로 남기고 readback한다.
WORKBOARD·STATUS를 같은 증거에서 갱신하며 실제 소비가 완료되면 consumer ACK를 남긴다.
source→decision→outcome이 연결되기 전에는 backend·지속운용·경제성 전체 완료로 보고하지 않는다.
