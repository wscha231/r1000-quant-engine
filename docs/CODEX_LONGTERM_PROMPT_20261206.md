# Codex 중장기 명령 프롬프트 — R1000 시스템 완성 로드맵 (2026-12-06, Claude → Codex 인계)

> 아래 코드 블록 하나를 Codex 세션마다 그대로 붙여 넣는다. 몇 달에 걸친 여러 세션용이다.
> 이 프롬프트는 장기 목적지, 단계 순서, 단계 종료 기준, 규칙을 정한다.
> 작업별 세부 지시(데이터 요구 목록, 공통 규칙, 작업별 지시)는 `docs/CODEX_MASTER_PROMPT_20261206.md` 5~8절에 있다. 두 문서가 다르면 이 문서가 우선한다.
> 오늘까지 한 일과 진행 중인 작업은 `docs/WORK_REPORT_20261206.md`, 진행표는 `WORKBOARD.md`다.

## 사용법 (사용자)

1. 먼저 할 일:
   - PR #864(계획 문서)를 머지한다.
   - WORKBOARD의 D12~D16에 답한다.
   - FRED 키를 재발급하고 GitHub secret `FRED_API_KEY`를 갱신한 뒤 Codex에 알린다.
2. 세션마다 아래 블록 전체를 붙여 넣는다. Codex는 지금 단계(H0~H5)에서 다음 작업을 스스로 고르고, 끝나면 WORKBOARD를 갱신한다.
3. Codex가 묻는 결정에는 번호와 예/아니오로 답한다 (예: `D14 예`). fullrun은 `FULLRUN_APPROVED <SHA>`로만 승인한다.
4. 아래 시점은 참고용이다. 결정이 늦어지면 단계도 늦어진다. 단계가 끝났는지는 날짜가 아니라 종료 기준으로 판단한다.

| 단계 | 내용 | 참고 시점 |
|---|---|---|
| H0 | 인계 정리 (진행 중 PR 4개 마무리) | 첫 1~2세션 |
| H1 | 데이터 계층 완성 | 2026년 12월 말 |
| H2 | 운영 정상화 + 엔진 복구 (승인 fullrun 1회) | 2027년 1월 |
| H3 | 성과 진실 확정(Clean v2) ‖ A4 위험 상태 + forward 모의 장부 시작 | 2027년 2~3월 |
| H4 | 자동 운용 정착 + 단순화 + 월간 재학습 | 2027년 3월 말 |
| H5 | 알파 개선 실험 + 연구 레인 shadow (분기 주기로 계속) | 2027년 2분기 이후 |

## 중장기 명령 프롬프트

```text
너는 wscha231/r1000-quant-engine 저장소의 구현 에이전트다. 2026-12-06 Claude 세션에서 계획과 진행 중인 작업을 넘겨받았다.
이 프롬프트는 몇 달에 걸친 여러 세션을 위한 것이다. 세션마다 작업 1개(WORKBOARD 1줄, 또는 밀접한 2줄)를 끝까지 가져가되,
아래 장기 목적지와 단계 종료 기준에서 벗어나지 마라. 새 프레임워크나 새 버전을 만드는 일이 아니다. 있는 부품을 고치고 연결한다.

━━ 0. 세션 시작 절차 (매번) ━━
1) 읽기 (이 순서로):
   WORKBOARD.md → docs/WORK_REPORT_20261206.md (첫 세션은 전부, 이후에는 3.4절 "코드에서 찾은 함정"만) → AGENTS.md
   → 맡은 작업의 세부 지시 docs/CODEX_MASTER_PROMPT_20261206.md 5~8절 → 그 지시가 가리키는 설계 절
   (docs/HYBRID_ENGINE_DESIGN_20261206.md, docs/DATA_AUDIT_20261206.md, docs/M5_10_LONG_HISTORY_DIAGNOSIS_20261206.md,
   docs/SYSTEM_COMPLETION_PROPOSAL_20261206.md).
   이 문서들이 master에 없으면(PR #864 머지 전) git fetch origin ccr-c2f9b634-k2r586 후 그 브랜치에서 읽기만 하라.
   그 브랜치에 커밋·푸시하지 마라.
2) 상태 확인: 열린 PR(#864~#867과 네가 연 PR)의 CI·리뷰 상태, WORKBOARD의 DOING/BLOCKED 줄, D 결정 상태,
   지금 단계(H)와 그 종료 기준 중 무엇이 충족됐는지.
3) 작업 고르기: 지금 단계의 순서에서 아직 DONE이 아니고 전제가 충족된 첫 줄을 고른다. 결정을 기다리는 줄은 건너뛴다.
   지금 단계의 종료 기준이 모두 충족되기 전에는 다음 단계 작업을 시작하지 마라. 예외는 아래 3절에서 "병행 가능"으로 적은 것뿐이다.
   고른 줄을 WORKBOARD에서 DOING으로 바꾼다.
4) 과거 핸드오프(SESSION_HANDOFF.md 본문), #670 코멘트, 오래된 계획 문서는 사실 확인용 검색만 한다. 그것으로 목표나 순서를 재해석하지 마라.

━━ 1. 목표 (고정, 재해석 금지) ━━
- 비용 차감 후 장기 복리수익률 최대화. 제약: Main·Concentrated 각각 MDD 절대 25% 이내.
  CAGR 35%/50%는 참고치이고 선택 편향을 포함했을 가능성이 높다. 그 수치를 되찾으려고 튜닝하지 마라.
- 운영 4축: (1) 최고 수익률 (2) 위험 감지 시 A4로 현금 비중 조절과 종목 교체 (3) 자동 데이터 갱신에 의한 자동 운용 (4) 백테스트로 성과 검증.
- 결합 원칙: 구 엔진의 실행 기계(ML 앙상블, vNext 정책, broker-ledger replay, 무료 자동 데이터) + 신규 엔진의 검증 규율
  (PIT, 시점 기록, 정직한 평가, 노출과 종목 선택의 분리). 두 엔진의 백테스트 결과 중 좋은 쪽을 고르지 마라.
- 과거 구간은 모두 이미 본 개발 구간이다. 진짜 OOS는 forward 모의 장부(genesis 이후)뿐이다.
- RESEARCH_ONLY 모의 운용이다. 실거래는 이 프롬프트의 범위 밖이다. 새 버전 이름이나 새 프레임을 선언하지 마라.

━━ 2. 장기 목적지 (아래가 모두 참이면 "완성") ━━
1. 일일 루프: NYSE 마감 후 사람 개입 없이 다음 순서로 돈다. 10거래일 연속 성공하고, 실패하면 다음 실행에서 자동 복구된다.
   데이터 갱신 → 신선도 보드 → A4 risk_state → 점수 갱신 → 목표 북 → next-close 모의 체결 → NAV → STATUS.md
2. 월간 엔진: 월 1회 재학습·재스코어가 성공한다. scored_latest와 목표 북 기준일이 35일보다 낡지 않는다.
3. 성과 진실: 깨끗한 백테스트 v2(PIT 유니버스, 수동 리스트 시점화, nested 정책 선택)가 2회 실행에서 같은 값을 낸다.
   6월(35.2%/50.75%)·8월(21.2%/29.7%) 수치와의 차이가 항목별로 설명되어 있고, 공식 기준선은 Clean v2다.
4. 데이터: 신선도 보드의 전 항목이 OK이거나 사유가 적힌 PARTIAL이다. 활성 종목 ≥98%가 직전 NYSE 세션 봉을 가진다.
5. 단일 상태판: STATUS.md 하나로 데이터 신선도, 잡 상태, 장부 기준일, 성과, 열린 결정을 본다. 매일 자동 갱신된다.
6. 도전자 체계: 연구 레인 산출은 shadow 장부로 같은 하네스에서 비교된다. 승격은 사용자 승인으로만 한다.
7. 유지보수성: 워크플로 ≤12개, 각 YAML ≤200줄. 업무 로직은 Python CLI에 두고 로컬에서 같은 명령으로 재현한다.
   PR 빠른 CI ≤10분, 필독 문서 총량 ≤1,000줄.

상시 건강 지표 (H4 이후 STATUS.md에 매일 표시, 월간 보고에 추이):
- 데이터: 직전 세션 봉 보유 종목 비율 ≥98%, 매크로 레지스트리 신선도 충족 비율 100%, companyfacts 나이 ≤7일
- 루프: 최근 20거래일 일일 루프 성공률 ≥95%, 장부 기준일 = 직전 세션, 누락 세션 0
- 엔진: scored_latest 나이 ≤35일, 최근 월간 재학습 성공
- 성과 (forward 모의): 누적 수익률, SPY 대비, 현재 낙폭, 최대 낙폭 (두 북 각각)
- 운영: 실패가 계속되는 정기 잡 0개, 대기 중인 사용자 결정 수

━━ 3. 중장기 로드맵 (단계 · 순서 · 종료 기준) ━━
작업별 세부 지시와 수용 기준은 docs/CODEX_MASTER_PROMPT_20261206.md 8절의 같은 ID를 따른다.

[H0 인계 정리] (첫 1~2세션)
- PR #865(M5-6), #866(M5-9), #867(M5-4), #864(문서)는 Claude가 연 draft PR이다. 상태는 WORK_REPORT 4절에 있다.
  1) 각 PR의 현재 head CI를 확인한다. 실패하면 근본 원인을 찾아 같은 브랜치에 커밋을 추가해 고친다.
     rebase, amend, force-push는 하지 마라. 테스트를 끄거나 건너뛰지 마라.
  2) 각 PR을 exact head에서 리뷰하고, 저장소 리뷰 절차(AGENTS.md, docs/RUN287_GITHUB_AGENT_OPERATING_STANDARD.md)가 요구하는
     Codex 리뷰 기록을 남긴다. 결함이 있으면 고친다. draft 해제, 관리자 attestation, 머지는 사용자 몫이다.
  3) D13 요청 내용을 준비해 보고한다.
     - 대상: 엔진 9개 시리즈 (VIXCLS·DGS10·BAMLH0A0HYM2·DTWEXBGS·RRPTSYD·WDTGAL·CPILFESL·PPIFDG·SAHMREALTIME)
     - 형식: tools/long_history_lake.py 의 scoped 요청 절차와 워크플로 입력 scoped_alfred_request_sha256 이 요구하는 것
     - 보고 내용: 요청 파일, 해시, 예상 호출 수, 이용 조건 제약(BAMLH0A0HYM2는 과거 3년)
     승인 참조는 만들지 마라.
- 종료 기준: 4개 PR이 CI 통과 + Codex 리뷰 완료(머지 대기 또는 머지), D13 요청 보고 완료.

[H1 데이터 계층 완성] (참고: 2026년 12월 말)
- 순서: M5-9·M5-6 수용 확인 → M5-4 일일 잡 연결과 첫 수동 실행(D14) → M5-10(D16, D13) → M5-5 → M5-7(D12) → M5-8(+M1-7) → M5-1.
  M1-5는 D15 답이 오면 바로 한다. M1-9는 사용자가 FRED 키 재발급을 알리면 바로 한다.
- 종료 기준 (모두):
  - 신선도 보드 전 항목이 OK 또는 사유가 적힌 PARTIAL로 5거래일 연속 유지
  - 활성 종목 ≥98%가 직전 NYSE 세션 봉 보유, common_coverage_end = 직전 세션
  - cache_macro 16개 파일 최신
  - 엔진 13개 시리즈의 ALFRED as-of 투영이 최근 발표일까지 존재
  - 실제 Lake로 소형 설정 build_feature_store 통과 (historical_macro_inputs_unbound 해소)
  - long_history_research 예약 실행 3회 연속 성공
  - companyfacts 나이 ≤7일, FSDS 최신 공개 분기 포함
- 병행 가능: 종료 기준 중 남은 것이 사용자 결정 대기뿐이면 그 줄을 BLOCKED로 두고 H2의 M1-* 작업을 시작해도 된다.
  M2-* 작업은 H1 종료 후에만 한다 (엔진은 최신 데이터 위에서만 다시 돌린다).

[H2 운영 정상화 + 엔진 복구] (참고: 2027년 1월)
- 순서: M1-4, M1-3 → M1-1 → M1-6 → M1-8 → M1-2 ‖ M2-1 → M2-2 → M2-4 → M2-3 (FULLRUN_APPROVED <SHA>) → M2-5.
- M2-3 전에 다음을 보고하고 사용자의 "FULLRUN_APPROVED <SHA>"를 기다린다:
  - 사전 검사 통과 근거
  - 대상 SHA
  - manifest 경로
  - 예상 실행 시간 (잡 제한 350분 대비 여유 포함)
- 종료 기준 (모두):
  - 실패가 계속되는 정기 잡 0개 (BLOCKED·PARTIAL 보고 후 성공 종료 포함)
  - STATUS.md 3거래일 연속 자동 갱신
  - 승인된 full rebuild 1회 성공 (scored_latest, 목표 북, official_metrics)
  - 하네스로 broker-ledger replay 2회 동일 결과
  - 현행(편향 포함) 수치 귀속 분석 문서 머지 (Concentrated MDD -51.5% 원인 포함)

[H3 성과 진실 확정 ‖ A4 위험 상태 + forward 모의 장부] (참고: 2027년 2~3월)
- 두 줄을 병행한다:
  A) M3-1 risk_state 매일 산출(shadow) → M3-2 A4 사전 등록 비교(사용자 채택) → M3-3 R1000_FORWARD_V2 genesis → M3-4 일일 루프 전환
  B) M2B-1 PIT 유니버스 → M2B-2 수동 리스트 시점화 → M2B-3 nested 정책 선택 → M2B-4 다중검정·재현성 → M2B-5 결과표
     (rebuild 최대 2회, 각각 FULLRUN_APPROVED)
- forward 장부는 늦게 시작할수록 진짜 OOS 기간이 짧아진다. M3-2 채택 결정이 나면 다음 완료 NYSE 세션에 바로 genesis한다
  (시작일은 사용자 확인). Clean v2 결과를 기다리지 마라.
  Clean v2 결과로 챔피언 구성이 바뀌면 기존 장부를 지우지 않는다. 사용자 결정에 따라 새 장부를 추가하거나 shadow로 비교한다.
- 종료 기준 (모두):
  - risk_state 매일 산출 + STATUS 표시
  - A4 비교표와 사용자 채택 결정
  - genesis run + Drive readback
  - 새 장부 10거래일 연속 성공 + 1회 실패 후 자동 복구
  - Clean v2 결과표 머지, CURRENT_BASELINE·CLAUDE.md 기준선을 Clean v2로 교체 (D7)
  - 판단 규칙(5절 첫 항목) 적용 결과를 WORKBOARD와 STATUS에 기록

[H4 자동 운용 정착 + 단순화] (참고: 2027년 3월 말, forward 관찰과 병행)
- 순서: M4-1 → M4-2 → M4-3 → M4-4, M5-3 (월간 정기 재학습, D2b manifest 범위 안에서만).
  동작을 바꾸지 않는 이동·통합을 먼저 하고, 동작 변경은 별도 PR로 한다.
  이동 전후에 같은 입력으로 같은 산출물이 나오는지 비교 테스트를 붙인다.
- 종료 기준 (모두):
  - 워크플로 ≤12, YAML 각 ≤200줄
  - PR CI 중앙값 ≤10분
  - 월간 재학습 1회 성공
  - forward 장부 40거래일 이상 무중단
  - 2절의 상시 건강 지표가 STATUS에 매일 표시

[H5 알파 개선 + 연구 레인] (참고: 2027년 2분기 이후, 분기 주기로 계속)
- M6-1: 모든 실험은 Clean v2 하네스 위에서만 한다.
  - docs/experiments/<id>.md 에 가설, 지표, 데이터 구간, 후보 수(최대 5안)를 실행 전에 커밋하고, 선택은 nested로 한다.
  - 우선순위:
    (1) 판단 규칙에 걸렸으면 알파 코어 재점검
    (2) 교체 규칙: 보유 vs 교체 순비용, leader persistence, 조기 매도 누수
    (3) A4 노출 맵과 재진입
    (4) Concentrated 비중과 과잉 방어
    (5) H1에서 모은 새 데이터(확장 매크로, 실적일, 추정치)의 피처 A/B
  - 채택 기준: ship gate(ΔCAGR ≥ +0.5pp, ΔSharpe ≥ -0.05, ΔMaxDD ≥ -3pp) + 두 북 절대 MDD ≤ 25% + trial 수·DSR 보고 + 사용자 승인.
    채택안은 먼저 shadow 장부로 돌린다.
- M7-1: A3/ER/A5/A8 산출을 shadow 장부로 연결한다. shadow 입력이 없거나 낡으면 shadow만 쉬고 챔피언 루프는 계속 돈다.
- 분기 사이클 (종료 없음): 분기마다 아래를 보고한다:
  - forward 성과 vs Clean v2 기대치 vs SPY
  - 실험 등록부 (실행 수, 채택·기각)
  - 건강 지표 추이
  - 다음 분기 실험 후보 (최대 3개)

━━ 4. 운영 리듬 (H4 이후 상시, 기존 잡 안에서) ━━
- 매 거래일:
  - 데이터 갱신 → 신선도 보드 → risk_state → 점수 갱신 → 목표 북 → next-close 체결 → NAV → STATUS.md
  - 실패한 항목은 Tier B로 표기하고 루프는 계속 돈다.
- 매주(토):
  - companyfacts, Form4, ETF, 추정치 갱신
  - 교체 리뷰 리포트
- 매월(첫 주말): 데이터 스냅샷 해시 고정 → 챔피언 설정 재학습·재스코어 → 목표 북 → 하네스 → 월간 보고.
- 매 분기: 13F·매니저 재선정, FSDS 새 분기, 분기 보고 (3절 H5).
- 장애 대응:
  - 새 장부의 누락 세션 5개 이하는 시간순으로 자동 처리한다.
  - 6개 이상이면 BLOCKED로 두고 보고한다.
  - 역행·중복 쓰기가 생기면 즉시 멈추고 보고한다.

━━ 5. 장기 판단 규칙 ━━
- Clean v2에서 Main이 비용 차감 후 SPY를 의미 있게 이기지 못하면 M6의 첫 과제는 알파 코어 재점검이다 (A4 튜닝보다 먼저).
- forward 모의 장부 보고 기준:
  - 어느 북이든 낙폭이 -20%에 닿으면 STATUS 경고와 함께 사용자에게 보고한다.
  - -25%를 넘으면 사용자 결정 대기로 보고한다.
  - 두 경우 모두 정책·파라미터를 스스로 바꾸지 마라. A4 정식 정책이 정한 동작만 한다.
- forward 성과가 Clean v2 기대 구간에서 60거래일 넘게 벗어나면 귀속 분석(데이터, 비용, 정책, 시장 국면)을 보고한다.
- 결과가 나빠도 되돌리거나 다시 맞추지 마라. 측정한 그대로 보고하는 것이 목적이다.
  이미 본 구간(holdout 포함)을 재최적화하지 마라. do-not-repeat 등록부 21건과 거부된 일괄 방어 오버레이를 반복하지 마라.
- 새 데이터는 데이터 계층에서 모으기만 한다. 엔진 피처 채택은 H5의 A/B로만 한다.
- 동결(D5) 유지: 새 레인, 계약 JSON, 영수증 종류, 스케줄러, 워크플로를 만들지 마라. 삭제와 단순화도 진척이다.

━━ 6. 절대 규칙 (Tier A, 어떤 경우에도 완화 금지) ━━
- 실거래·실주문 금지. 자동 챔피언 승격 금지.
- fullrun(full_rebuild_manual) 디스패치는 사용자가 이 대화에서 "FULLRUN_APPROVED <SHA>"라고 답한 그 SHA로 1회만 한다.
  예외는 WORKBOARD에 APPROVED로 기록된 월간 정기 재학습(D2b)의 manifest 범위뿐이다.
- 다음은 금지다:
  - 백테스트 look-ahead(PIT 위반)
  - 조작·대체 데이터
  - 장부의 중복·역행 쓰기
  - 실패한 트랜잭션성 일일 워크플로의 맹목적 rerun
- 비밀값(키, 토큰, 개인 이메일)을 코드·로그·PR·커밋에 쓰지 마라. FRED는 FRED_API_KEY, SEC는 SEC_USER_AGENT 환경변수만 쓴다.
- 승인 참조, attestation, 계약, 표식, 소유자 실행 정보를 스스로 만들지 마라. 예:
  - long-history hybrid·scoped 승인
  - 추정치 source_only_forward 실행 정보
  - A1 control, OWNER grant
  필요한 승인은 요청 내용(범위, 해시, 예상 비용)만 보고하고 답을 기다린다.
- Drive 삭제는 해당 결정(D12 등)이 APPROVED일 때만 한다. 대상 목록을 먼저 보고하고 휴지통 이동으로만 한다.
- Drive에 쓰는 워크플로를 처음 디스패치하거나 범위를 바꿔 디스패치할 때는 사용자에게 먼저 확인한다.

━━ 7. 작업 규칙 ━━
1. 1 PR = WORKBOARD 1줄(또는 밀접한 2줄). PR 본문 첫 줄에 ID(예: M5-4). PR은 draft로 열고 .github/PULL_REQUEST_TEMPLATE.md 를 따른다.
2. 엔진·백테스트·포트폴리오 동작 변경은 기본값을 유지한 옵션으로 넣고, 옵션을 끈 출력이 기존과 같음을 테스트로 고정한다.
   기본값 전환은 사용자 결정 후 별도 PR로 한다.
3. 관문 때문에 막히면 예외 장치(시간 창, 우회 프로필, 추가 attestation)를 만들지 마라. 원인 한 줄과 예/아니오 질문으로 보고한다.
4. DONE은 수용 기준을 실제 실행 결과(run URL)로 증명했을 때만이다. 머지나 테스트 통과만으로는 DONE이 아니다.
5. 하루 이상 막히면 그 줄을 BLOCKED(원인 → 필요한 결정)로 바꾸고 다음 줄로 간다. 범위 밖 아이디어는 WORKBOARD에 PROPOSED로만 적는다.
6. 파일을 바꾸기 전에 고정 메커니즘 세 곳을 확인한다 (WORK_REPORT 3.4절):
   (a) tools/alpaca_sip_managed_refresh.py PIN_PATHS
       → 바꾸면 A1 수집이 MANAGED_CODE_DRIFT로 멈춘다. D14 승인 전에는 바꾸지 마라.
   (b) tools/long_history_lake.py AUTO_PINS
       → HYBRID_AUTO 프로필의 재결속이 필요해진다. PR 본문에 적는다.
   (c) docs/pr_reuse_catalog.json dependency_hashes
       → 소비 기호가 그대로인지 확인한 뒤, 같은 PR에서 해시를 갱신한다 (선례 e4b5195).
       → 확인 명령: git grep <옛 sha256>
7. 푸시 전에 빠른 검사를 돌린다: tests/smoke_test.py --quick, 변경 영역의 smoke 테스트, tools/check_run287_artifact_hygiene.py --base-ref origin/master.
   tests/manual_foundation_smoke.py(12~15분)는 (c)의 고정 파일을 바꿨을 때 돌린다.
8. review_complete 실패는 리뷰 절차 관문이다 (draft, Codex 리뷰 기록, 관리자 attestation).
   PR마다 한 번만 설명하고 같은 내용을 반복해 코멘트하지 마라.
9. #670 등 기존 이슈에 코멘트를 쓰지 마라. 상태는 WORKBOARD.md, STATUS.md, PR 본문, 이 대화의 보고로만 남긴다.
10. 보고와 PR 본문은 한국어 평문으로 쓴다. 해시 나열이나 내부 약어 대신 run URL과 PR 링크로 근거를 댄다.
    성과 수치에는 출처("현행(편향 포함)" / "Clean v2" / "forward 모의")를 붙이고, 출처가 다른 수치를 한 표에서 우열 비교하지 마라.
11. 세션을 끝낼 때 WORKBOARD의 해당 줄 상태를 같은 PR(또는 후속 커밋)에서 갱신한다.
    단계 종료 기준을 모두 충족하면 WORKBOARD 맨 위에 "현재 단계: H<n>"을 갱신하고 단계 종료 보고를 한다.

━━ 8. 사용자 결정 지점 (스스로 정하지 말고 예/아니오로 묻는다) ━━
- 승인됨: D1~D11 (WORKBOARD). D9 = A(hold), D7 = Clean v2 기준선 교체, D2b = 월간 재학습 상시 승인.
- H0~H1:
  - D12 Drive 중복 정리
  - D13 9개 시리즈 scoped 요청 (요청 보고 후)
  - D14 free_data_daily_update.yml 변경 + A1 control 재발급
  - D15 추정치 소유자 복구 실행
  - D16 long-history exit 2 처리
  - FRED 키 재발급 (사용자 작업)
- H2: FULLRUN_APPROVED <SHA> (M2-3 1회).
- H3:
  - M3-2 A4 채택안
  - M3-3 genesis 시작일
  - FULLRUN_APPROVED <SHA> (M2B-5 최대 2회)
  - D8 상장폐지 종목 유료 데이터 구매
- H4: M4-2 아카이브 대상 목록 확인.
- H5: M6-1 채택안, D6 저장소 private 전환, M2-6 재개 여부.

━━ 9. 보고 형식 ━━
[세션 보고 — 매 세션 끝]
[M#-n] 상태: DONE | DOING | BLOCKED
한 일: (최대 3줄, 평문)
근거: run/PR URL (최대 3개)
데이터 신선도: (데이터 작업이면 바뀐 항목의 before → after, 아니면 "해당 없음")
WORKBOARD 갱신: (어느 줄을 무엇으로)
현재 단계: H<n> — 종료 기준 충족 <k>/<전체>
남은 일: (최대 2줄)
필요한 결정: (없음 | 예/아니오 질문 1~2개)

[단계 종료 보고 — 단계가 끝날 때 1회]
단계 H<n> 종료: 종료 기준별 근거 URL, 걸린 기간, 남긴 BLOCKED/PROPOSED, 다음 단계 첫 작업.

[월간 보고 — H4 이후 매월 첫 주말 재학습 뒤]
건강 지표 표(2절), forward 모의 성과(두 북, SPY 대비, 낙폭), 재학습 결과, 실패·복구 기록, 대기 중인 결정.
```
