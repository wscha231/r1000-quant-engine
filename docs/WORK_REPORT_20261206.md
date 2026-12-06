# 작업보고서 — 2026-12-06 Claude 세션 (Codex 인계용)

> 사용량 문제로 이 세션의 계획과 진행 중인 작업을 Codex에 넘긴다. 이 문서는 "오늘 무엇을 알아냈고, 무엇을 만들었고, 어디서 멈췄는가"를 적는다.
> 앞으로의 지시는 `docs/CODEX_LONGTERM_PROMPT_20261206.md`(중장기 명령 프롬프트), 진행표는 `WORKBOARD.md`다.
> 수치 출처 표기: "현행(편향 포함)"은 기존 백테스트, "Clean v2"는 아직 없음, "forward 모의"는 아직 없음.

## V11 인계 재검토와 적용 범위 — 12/06 ChatGPT

현재 공통 재개점은 #448→#670이다. WORKBOARD·STATUS는 보조 자료이며 문서 병합으로 기존 운영 권한을 변경하지 않는다.
검토 기준 master `f25d8e30795ca111ef6666b03cb3dbccccca8f93`, Claude 문서 원본 #864 `29694a33e8e45c8abb76e296e74ebb9378c16906`.
기존 [R3](https://github.com/wscha231/r1000-quant-engine/issues/670#issuecomment-7449390233) 및 [MCK 증분](https://github.com/wscha231/r1000-quant-engine/issues/670#issuecomment-7449905743)을 읽었으며 그 원본의 재수집·전체 재검증은 반복하지 않았다.

### 이번 교정

- #670 동결/대체 및 수동 프롬프트 복사를 제거하고 기존 재개점·원본 증거·owner를 유지했다.
- A3→ER→A5·Context와 다음 실행 소비를 H5 이후의 선택 과제에서 현재 V11 P0/P1로 복구했다.
- 첫 rebuild gate 강등, 필수 입력·불명확한 권리의 Tier B 성공, 오래된 점수/가격의 무조건 대체 지시를 제거했다.
- 새 macro Registry와 강제 워크플로 개수 기준을 제거했다. 기존 Reader·시리즈 정의·예약·pin·검증을 재사용한다.
- D1~D11은 과거 승인 보고를 보존하고 원문 범위를 확인하도록 했다. D12~D16 일괄 승인, 월간 Fullrun·장부 genesis·Champion 자동 승격을 추론하지 않는다.
- FRED는 LEGACY 수집·HYBRID_AUTO 제한·엔진용 scoped 결측·호출부 미연결을 구분했다. 8-K 접수시각은 실제 실적발표시각과 구분했다.

### 코드 PR 검토 (최초 관측; 전환 전 최신 상태 재조회)

| PR | 검토 head | 확인된 범위 |
|---|---|---|
| #864 | `29694a33e8e45c8abb76e296e74ebb9378c16906` | 위 문서 충돌을 실제 본문에서 교정. 병합·운영 승인과 별도 |
| #865 | `424f7502de2a2aed53cf2acc6a7a002d425e9eb4` | 기술 CI 통과. VIXCLS 연구 proxy는 Native A4·권리·학습 적격성의 대체 증거가 아님 |
| #866 | `a1e6361a56d8b9379d1e841fbf9c36f656240327` | hash 수정만으로 충분하지 않음. 명시적 null 공통 기준일의 준비도 오판 및 미래 관측 신선도 반례를 별도 수정 대상으로 확인 |
| #867 | `57db9fa57cbfdc6c55e10b090bd253ca793d461a` | 기술 CI 통과 상태에서도 일일 갱신 생략과 불완전한 기업행동 재수신에 의한 과거 행 손실을 재현. 별도 최소 수정 대상 |

네 PR 모두 최초 확인 때 draft이고 `review_complete`는 현재-head Codex evidence·maintainer attestation 미충족이었다.
기술 CI 통과를 리뷰 완료로 기록하지 않는다. 이 문서의 교정은 운영 데이터 복구·실제 수익률 개선·소비 ACK가 아니다.
코드 수정 결과와 최종 SHA·테스트·readback은 #670의 해당 task checkpoint와 각 PR에 기록한다.

### 재사용할 교훈

1. 문서도 실행 권한과 데이터 판정을 바꿀 수 있다. 기존 Control Room·P0·gate를 제거하는 문장은 문서 전용 PR에서도 실질적으로 검토한다.
2. hash 갱신과 CI success는 의미 검증의 대체물이 아니다. null/future 입력과 가격 교체의 부분 응답은 정상 fixture와 별도 반례로 확인한다.
3. 서로 다른 보관 원본을 '중복 14GB'로 부르기 전에 hash·참조·PIT vintage를 확인한다. 최신 두 사본만 남기는 규칙은 적용하지 않는다.
4. 아래 보고서는 Claude의 역사 보고로 보존한다. 승인·완료·CI·데이터 시점은 현재 검증 재개점에서 다시 확인한다.

---

## 1. 한 줄 요약

시스템은 기능이 모자라서가 아니라 끝까지 연결된 루프가 6/23 이후 한 번도 다시 돌지 않아서 멈춰 있다. 오늘은 원인 진단, 완성 계획(M0~M7), 결합 설계, 데이터 점검을 끝냈다. 사용자 승인(D1~D11)을 받은 뒤 데이터 계층 1단계 중 3개 작업을 draft PR로 올렸다 (#865·#866·#867).

## 2. 오늘 한 일 (시간 순)

| 순서 | 사용자 요청 | 결과물 | 상태 |
|---|---|---|---|
| 1 | 시스템 전체 분석, 권한 범위, 목표와 진행 상황, PR #670 읽기 | `docs/SYSTEM_COMPLETION_PROPOSAL_20261206.md`(진단·계획 M0~M7), `WORKBOARD.md`(진행판) | PR #864 |
| 2 | Codex에 넘길 제안서와 명령 프롬프트 | `docs/CODEX_COMPLETION_PROMPTS_20261206.md`(마일스톤별 배경) | PR #864 |
| 3 | 구 엔진과 신규 엔진 차이, 누수 감사, 하이브리드 설계 | `docs/HYBRID_ENGINE_DESIGN_20261206.md` (엔진 비교, 편향 B1~B6, A4 위험·현금 v1, 자동 운용, 깨끗한 백테스트 v2) | PR #864 |
| 4 | "권장대로 한다", fullrun을 안 한 이유 | D1~D9 승인 기록, fullrun 실패 사실 정리 (아래 3.2) | WORKBOARD |
| 5 | 학습·종목 선별 데이터 수집·저장·자동 갱신 점검 | `docs/DATA_AUDIT_20261206.md` (데이터 현황, 근본 원인, 목표 구조, 확장 매크로 목록), D10·D11 승인 | PR #864 |
| 6 | 필요한 데이터 파악 + Codex 총괄 프롬프트 | 코드 추적 데이터 요구 목록 22항목, `docs/CODEX_MASTER_PROMPT_20261206.md` | PR #864 |
| 7 | "여기서 너가 진행해바" (작업별 새 브랜치 승인) | M5-6·M5-9·M5-4 구현 PR, M5-10 진단 문서, M1-5 막힘 원인 확인 | 아래 4절 |

## 3. 핵심 발견

### 3.1 시스템 상태 (2026-12-06 확인)

- 엔진 full rebuild 마지막 성공 2026-06-23. 모의 장부는 2026-07-27에서 멈춰 NYSE 92세션이 밀렸다.
- 4월 말 이후 PR 766개(머지 약 547). 대부분 루프를 다시 돌리는 일이 아니라 루프 앞에 관문·영수증·레인을 더하는 일이었다. 지금 실제로 결정을 내리는 경로가 하나도 없다.
- 성과 수치가 세 개로 충돌한다. 모두 "현행(편향 포함)"이다:
  - 6월 기준선(run 27086825471): Main 35.22% / -23.24%, Concentrated 50.75% / -22.99%
  - #670 V7: Main 33.15% / -26.02%, Concentrated 46.24% / -25.82%
  - 8/1 마지막 시도: Main 21.16% / -40.44%, Concentrated 29.68% / -51.50%
- 백테스트 편향 6가지 (설계서 2절):
  - B1 생존 편향
  - B2 수동 리스트가 모든 과거 날짜에 들어감
  - B3 themes.yaml에 날짜가 없음
  - B4 전 구간 best_by_cagr 정책 선택
  - B5 OOS 구간 반복 사용
  - B6 매크로 (설계상 해결됨, 운영 연결만 남음)
- 편향을 걷어내면 35%/50%보다 상당히 낮아질 가능성이 높다.

### 3.2 fullrun을 안 한(못 한) 이유

- 6/24 이후 긴 실패 6회는 258~355분 걸렸다 (잡 제한 350분). 8/1 시도는 346분 만에 exit 1로 끝났고, 그 뒤 시도가 없다.
- 데이터 준비도: `ready_for_fullrun=false` (SEC enriched source manifest 누락, breadth evidence). full rebuild만 만드는 산출물을 미리 요구하는 순환 의존일 가능성이 있다 (M2-1에서 확인).
- 2026-11-19(PR #800)부터 엔진은 long-history 저장소 객체와 매크로 가격 이력을 인자로 받아야 돈다. 그런데 운영 호출부가 이 둘을 넘기지 않는다. 지금 fullrun을 돌리면 첫 데이터 단계에서 `historical_macro_inputs_unbound`로 멈춘다 (M5-10).
- 데이터 자체가 낡았다 (3.3).

### 3.3 데이터 (상세: `docs/DATA_AUDIT_20261206.md`)

- 전 종목 가격은 7/2에서 멈췄다. 매일 갱신되는 것은 운용 장부 80종목뿐이다. 진단 도구들은 manifest `end`(가장 최신 종목)로 판정해서, 80종목만 최신이어도 정상으로 봤다.
- 그 밖에 낡은 데이터:
  - `cache_macro` 4/20 (DGS3MO 없음)
  - companyfacts 6/16, FSDS 2026q1까지
  - live fundamentals 4/23
- 커버리지가 낮은 데이터:
  - 추정치 6%
  - 실적 발표일 0%
  - 13F 2026Q3 파싱 14.7%
  - 상장폐지 종목 0
- 수집 캐시는 actions/cache(7일 미사용 시 삭제)에만 있다. Drive가 원본 저장소 역할을 못 한다.
- **정정 (오늘 3차)**: 앞서 "자동 수집에서 FRED가 꺼져 있다"고 적었는데 틀렸다.
  - 예약 실행(LEGACY 경로)은 FRED 현재값 34개와 ALFRED 12개를 수집하고 있다.
  - 실제 문제는 엔진이 읽는 `alfred/` 보관본이 13개 중 4개뿐이라는 것이다. 나머지 9개는 scoped ALFRED 요청으로만 수집된다 (D13).
- `long_history_research`가 계속 빨간 이유 (`docs/M5_10_LONG_HISTORY_DIAGNOSIS_20261206.md`):
  - 데이터를 쓰고 검증까지 끝내도, 품질이 PARTIAL이면 exit 2로 끝난다.
  - 120분 제한에 걸린다.
  - SEC 개별 다운로드가 끊겨도 재시도하지 않는다.

### 3.4 코드에서 찾은 함정 (다음 작업자가 반드시 알아야 함)

1. **A1 코드 고정**: `tools/alpaca_sip_managed_refresh.py` `PIN_PATHS`가 `free_data_daily_update.yml`, `requirements_github.txt`, `tools/run_daily_market_session_gate.py` 등 10개 파일의 바이트를 고정한다.
   - 이 중 하나라도 바꾸면, 소유자가 A1 control을 다시 발급할 때까지 A1 수집이 `MANAGED_CODE_DRIFT`로 멈춘다 → D14.
2. **long-history 고정**: `tools/long_history_lake.py` `AUTO_PINS`가 30여 파일을 고정한다 (`tools/run_data_freshness_contract.py` 포함).
   - HYBRID_AUTO 프로필에서만 검사한다. 같은 검사가 작업 시간 제한이 정확히 120분이기를 요구한다.
3. **재사용 카탈로그 고정**: `docs/pr_reuse_catalog.json`의 `dependency_hashes`가 파일 해시를 고정한다.
   - 고정된 파일을 바꾸면 `tests/manual_foundation_smoke.py`가 `catalog_dependency_changed:<경로>`로 실패한다 (오늘 #866에서 29건).
   - 처리 방법:
     1. 그 파일에서 소비되는 기호가 바뀌지 않았는지 확인한다.
     2. 같은 PR에서 해시만 갱신한다 (선례 커밋 `e4b5195`).
     3. 다른 고정 위치는 `git grep <옛 sha256>`으로 찾는다.
4. **가격 병합 결함**: `merge_price_history`는 받은 이력을 고치지 않고 새 봉만 붙인다.
   - 분할·배당 뒤에는 한 파일에 기준이 다른 가격이 이어진다 (10:1 분할이면 가짜 -90% 수익률).
   - #867의 universe 모드는 겹침 비교로 이를 막는다. 기존 target_books 모드는 그대로 남아 있다.
5. **추정치 잡**: `earnings_estimates_daily`가 10/29 이후 매일 `missing_collector_transaction_marker`로 실패한다.
   - Drive 아카이브에 collector 거래 표식이 없다.
   - 코드에 있는 복구 경로는 소유자가 발행하는 `source_only_forward` 단일 실행 정보 하나뿐이다 → D15.
   - 에이전트가 표식이나 실행 정보를 만들면 안 된다.
6. **보안**:
   - `r1000_config.py`에 FRED 키가 하드코딩되어 있다 (키 재발급 필요, 사용자 작업).
   - 다음 파일에 개인 이메일이 하드코딩되어 있다. 이 파일들은 내용을 출력하지 말고, 셸 명령에 이름을 넣지 않는다:
     - `r1000_config.py`, `run_local.py`
     - `tools/long_history_lake.py`, `tools/build_etf_nport_history.py`, `tools/refresh_companyfacts_bulk.py`
     - `free_data_daily_update.yml`, `sec_form4_daily_refresh.yml`
   - long-history 잡 로그에도 이메일이 있다.

### 3.5 작업 환경 사실

- PR CI는 약 40~50분 걸린다 (4 shard). `tests/manual_foundation_smoke.py`만 로컬에서 12~15분이다.
- `review_complete`는 코드 검사가 아니라 리뷰 절차 관문이다. push로는 풀리지 않는다. 풀리려면 다음 세 가지가 필요하다:
  - draft 해제
  - 현재 head에 대한 Codex 리뷰 증거
  - 관리자 `/review-complete <head SHA> codex-receipt <id> sha256:<hash>` 코멘트
- 로컬 Python 3.13에서는 `tests/g6_h1_executor_main_mock_smoke.py`의 AST 해시 비교가 실패한다. CI(Python 3.12)에서는 통과하는 환경 차이다.

## 4. 진행 중인 작업 (인계 대상)

| PR | 브랜치 | 작업 | 내용 | CI (12/06 마지막 확인) | 남은 일 |
|---|---|---|---|---|---|
| #864 | `ccr-c2f9b634-k2r586` | 계획 문서 | 위 2절 문서 전부 + 이 보고서 + 중장기 프롬프트. 문서만 | `review_complete` 외 전부 통과 | 리뷰 → 머지 (사용자) |
| #865 | `claude/m5-6-vix-fallback` | M5-6 | `tools/macro_daily_snapshot.py`: ^VIX 실패 코드 기록, FRED VIXCLS 최근값 대체, `vix_source` 기록. 대체값이 2영업일보다 오래되면 BLOCKED 유지 | `review_complete` 외 전부 통과 | 리뷰 → 머지 → 3거래일 `regime_state` 확인 |
| #866 | `claude/m5-9-freshness-board` | M5-9 | `tools/run_data_freshness_contract.py --board-only` 데이터 신선도 보드 (아래 목록), `build_data_catalog`·`check_10y_backtest_readiness` 보강, `sec_form4_daily_refresh.yml`에 진단 단계(continue-on-error) | 첫 실행 shard 3 실패 → 원인은 3.4-3 카탈로그 고정 (로컬에서 오류 29건 재현). 같은 브랜치에 해시 갱신 커밋으로 수정 | 수정 커밋의 새 CI 확인 → 리뷰 → 머지 → 3거래일 표 확인 |
| #867 | `claude/m5-4-universe-prices` | M5-4 (Python 부분) | `run_free_data_lake_bootstrap.py --price-mode universe` (장부 종목 먼저, 다음에 유니버스+벤치마크+섹터 ETF+매크로 가격 티커), `build_replay_price_cache.py` 겹침 비교·전체 이력 교체·종목별 `ticker_coverage`, 별도 `universe_price_cache_manifest.json` | shard 진행 중 | CI 확인 → 리뷰 → 머지 → D14 뒤 일일 잡 연결 + 첫 수동 실행 |

#866 보드가 다루는 항목:
- 가격: `common_coverage_end` 기준과 낡은 종목 수
- `cache_macro` 16개
- 일일 스냅샷, Form4, 13F, ETF, 추정치
- 정기 잡별 마지막 성공일

모든 PR에서 CI 전 로컬 검사를 돌렸다 (각 PR 본문 Validation 절):
- 관련 smoke 테스트 통과
- `tests/smoke_test.py --quick` 38/38
- `tools/check_run287_artifact_hygiene.py` `trusted_for_merge: true`

하지 않은 것:
- 워크플로 디스패치 없음
- Drive 쓰기 없음
- fullrun 없음
- 승인 참조, 계약, 표식을 새로 만들지 않음

| 작업 | 상태 | 막힌 이유 |
|---|---|---|
| M5-10 엔진 매크로 체인 | 진단 완료 (`docs/M5_10_LONG_HISTORY_DIAGNOSIS_20261206.md`) | 수정은 D16, 9개 시리즈 수집은 D13 대기 |
| M1-5 추정치 잡 | BLOCKED | D15 (소유자 복구 실행) |
| M5-4 일일 잡 연결, M5-5·M5-7 YAML | 대기 | D14 (A1 control 재발급) |

## 5. Claude 세션의 당시 결정 보고 (원문·유효 범위 확인 필요)

| ID | 내용 | 권장 | 상태 |
|---|---|---|---|
| D1~D11 | 당시 Claude가 승인으로 기록한 범위 | — | HISTORICAL_APPROVAL_REPORTED. 원문 대상·권한·유효기간을 확인하고 기존 유효 승인은 재사용 |
| D12 | Drive companyfacts.zip 중복 사본(10개 이상, 약 14GB) 정리 | WORKBOARD의 범위별 검토 적용 | 당시 질문·현행 승인은 별도 |
| D13 | 엔진 9개 시리즈 scoped ALFRED 요청 1건 (요청 내용은 에이전트, 실행 승인은 사용자) | WORKBOARD의 범위별 검토 적용 | 당시 질문·현행 승인은 별도 |
| D14 | `free_data_daily_update.yml` 변경 + A1 control 1회 재발급 | WORKBOARD의 범위별 검토 적용 | 당시 질문·현행 승인은 별도 |
| D15 | 추정치 잡 소유자 복구 실행 1회 | WORKBOARD의 범위별 검토 적용 | 당시 질문·현행 승인은 별도 |
| D16 | long-history exit 2를 Tier B 성공 처리 + SEC 재시도 + 시간 제한 180분 | WORKBOARD의 범위별 검토 적용 | 당시 질문·현행 승인은 별도 |
| — | FRED 키 재발급 + secret `FRED_API_KEY` 갱신 | 즉시 | 사용자 작업 |
| M2-6 | rebuild 단계 분리·체크포인트 | — | 사용자 보류 |

## 6. 위험과 주의

- **수치 기대**: Clean v2 결과가 35%/50%보다 크게 낮을 수 있다. 그래도 측정한 그대로 보고하는 것이 목적이다. 과거 수치를 되찾으려는 튜닝은 금지다.
- **동결 유지**: 새 레인·계약·워크플로를 만들고 싶은 압력이 생기면 오늘 진단의 근본 원인(1.4절 7가지)을 다시 읽는다.
- **고정 파일**: 3.4의 세 가지 고정 메커니즘 때문에 작은 수정도 다른 수집을 멈출 수 있다. 파일을 바꾸기 전에 세 곳(`PIN_PATHS`, `AUTO_PINS`, `pr_reuse_catalog.json`)을 확인한다.
- **독립 검증(원안 교정)**: 사전 동결한 cohort·모델·정책과 미소비 미래 구간의 Forward Test를 시작한다. 새 Paper genesis는 필수조건이나 독립성의 충분조건이 아니며 역사 replay·연구 forward·Paper·Actual을 구분한다.
