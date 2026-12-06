# M별 실행 안내 — 기존 R1000 V11 지침에 통합 (2026-12-06)

이 파일은 기존 마일스톤 ID의 탐색용 색인이다. 중복된 복사·붙여넣기 실행 프롬프트를 유지하지 않는다.
작업별 실행 지시는 [CODEX_MASTER_PROMPT_20261206.md](CODEX_MASTER_PROMPT_20261206.md), 단계별 참고는 [CODEX_LONGTERM_PROMPT_20261206.md](CODEX_LONGTERM_PROMPT_20261206.md)를 읽는다.
두 문서와 사용자 V11이 다르면 사용자 V11 및 검증된 #448→#670의 현재 상태·owner·유효 승인 범위가 우선한다. WORKBOARD·STATUS는 파생 진행표다.

## 재개

현재 #670 포인터, master SHA, active owner와 미완료 dependency를 직접 확인한다.
사용자가 매 세션 프롬프트를 복사하거나 담당자 간 인계를 수동 전달할 필요가 없도록 기존 SESSION_HANDOFF에서 이 경로를 연결한다.
원안의 D1~D11 승인 표기는 HISTORICAL_APPROVAL_REPORTED이며 실제 승인 원문·범위를 확인해 재사용한다. 문서 병합은 새로운 실행권이 아니다.

## 작업 지도

| M ID | 총괄 문서에서 읽을 절 | 우선순위·경계 |
|---|---|---|
| M5-9 | 데이터 신선도 보드 | P0, 미래/결측/readiness와 실제 consumer 확인 |
| M5-6 | 일일 VIX | P0, 관측/가용시각·출처·기존 admission 유지 |
| M5-4 | 전 종목 일일 가격 | P0, 과거 이력·기업행동·stale skip·owner/pin 보존 |
| M5-10 | 엔진 매크로 체인 / D13·D16 | P0, 기존 Lake binding과 scoped 결측 분리 |
| M5-5 | 매크로·A4 소비 | P0, 기존 정의·Reader·원본 재사용 |
| M7-1 | P0·P1 소비 연결 | **지금 A3→ER→A5·Context·독립 A6·A8·다음 실행 ACK** |
| M1-1~M1-9 | 운영 진단, 추정치 복구 | 실제 실패 원인·표시·승인 경계 보존 |
| M5-7 | 재무 / D12 | 기존 accepted 재무와 PIT/receipt 보존 |
| M5-8·M1-7 | 이벤트 | 8-K filing 가용시각과 실제 발표시각 분리 |
| M5-1 | 가격 교차검증 | 충돌 consumer 차단, A1 권한 임의 제거 금지 |
| M2-1~M2-6 | 재현성·기존 엔진 복구 | producer/consumer 수정, 첫 실행 gate 예외 금지 |
| M3-1~M3-4 | A4·Forward Test | 표시 검증과 정책·장부 실제 실행 분리 |
| M2B-1~M2B-5 | 편향을 통제한 역사 replay | 후보 연구, 실제 독립 검증·채택 전 승격 금지 |
| M4-1~M4-4 | 단순화 | owner·pin·검증·소비 동등성 우선 |
| M5-3 | 월간 재학습 | 실제 유효 범위 확인, 문서만으로 상시 fullrun 금지 |
| M6-1 | 경제성 연구 | 기존 Control→A→B→C, 비용·MDD·회복·winner |

## 보존하는 핵심 계약

- P0/P1을 Clean v2나 2027년 2분기까지 미루지 않는다.
- G0 실패 범위의 공식 ER·순위·성과·경제적 판단·목표·장부 소비는 차단한다. PARTIAL 진단 성공과 운영 성공을 혼합하지 않는다.
- 별도 macro Registry·새 bridge·scheduler를 만들기 전에 기존 카탈로그·Reader·실행 경로를 재사용한다.
- Fullrun, Approved Target, Paper/Broker, Champion, 위험한도·보호 gate에는 각각 실제 유효한 scoped 승인이 필요하다.
- D12는 원본/참조/복구 조사, D13은 기존 scoped 요청 준비, D14는 managed source를 보존하는 owner 조정, D15는 실제 owner 복구 grant, D16은 PARTIAL 보존과 retry/budget 분리 분석이다.
- #866과 #867의 코드 검토 결함은 해당 코드에서 별도 수정·검증한다. 이 문서가 해결 증거가 되지 않는다.
- CODE_INTEGRATED → REAL_INPUT_VERIFIED → RESEARCH_PATH_COMPLETE → ECONOMICALLY_VALIDATED → AUTOMATED_OPERATION_VERIFIED → PUBLICATION_APPROVED → PRODUCTION_APPROVED를 증거대로 구분한다.
- #670 read/write/readback, 실제 consumer ACK, 다음 재개점을 남기며 사용자에게 수동 인계를 요구하지 않는다.
