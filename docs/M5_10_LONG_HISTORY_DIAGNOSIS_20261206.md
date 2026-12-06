# M5-10 진단: long-history 저장소와 엔진 과거 매크로 (2026-12-06)

근거: 예약 실행 47538814455 (12/05, 코드 `6c65fad`)의 작업 로그와, 그 실행이 Drive `research/macro_technical_evidence/v1/scheduled`에 쓴 실행 영수증(`db676c5d…`)과 `quality.json`(`7264071c…`). 비교용으로 12/04, 12/03(2회), 12/02, 11/28, 11/27, 11/26 실행 로그. 작업 로그는 읽기만 했고 Drive에는 쓰지 않았다.

## 1. 정정: 예약 실행은 FRED·ALFRED를 수집하고 있다

`docs/DATA_AUDIT_20261206.md` 3.2·3.8절과 총괄 프롬프트 M5-10 1)은 "자동 수집 프로필에서 FRED 공급자가 꺼져 있다"고 적었다. 12/05 예약 실행은 `HYBRID_MODE=LEGACY`로 돌았고, `quality.json`의 `macro_coverage`에 FRED 현재값(`current/`) 34개와 ALFRED vintage(`alfred/`) 12개가 들어 있다 (일별·주별 시리즈는 11/27~12/05, 월별은 10월~11월 관측까지). 꺼져 있는 것은 HYBRID 자동 프로필 경로이고, 지금 예약 실행이 쓰는 LEGACY 경로는 아니다.

## 2. 엔진 13개 시리즈의 저장소 커버리지

엔진 `load_macro_series`(`r1000_pipeline.py`)는 13개 시리즈를 모두 `project_alfred_asof`로 읽는다. 이 함수는 `alfred/<시리즈>` 보관본만 받는다 (`current/`는 쓰지 않음).

| 엔진 이름 | 시리즈 | `alfred/` (엔진이 읽는 것) | `current/` (참고) | 수집 경로 |
|---|---|---|---|---|
| m2 | M2SL | ✅ 1996-01 ~ 2026-10 | ✅ | 예약 (ARCHIVES) |
| fed_assets | WALCL | ✅ 2002-12 ~ 2026-12-02 | ✅ | 예약 (ARCHIVES) |
| cpi | CPIAUCSL | ✅ 1996-01 ~ 2026-10 | ✅ | 예약 (ARCHIVES) |
| unrate | UNRATE | ✅ 1996-01 ~ 2026-11 | ✅ | 예약 (ARCHIVES) |
| vix | VIXCLS | ❌ | ✅ 1996 ~ 2026-12-03 | scoped ALFRED 요청 전용 |
| dgs10 | DGS10 | ❌ | ✅ 1996 ~ 2026-12-03 | scoped ALFRED 요청 전용 |
| hy_oas | BAMLH0A0HYM2 | ❌ | ⚠️ 2023-12-05부터 (이용 조건상 3년) | scoped ALFRED 요청 전용 |
| dxy | DTWEXBGS | ❌ | ✅ 2006 ~ 2026-11-27 | scoped ALFRED 요청 전용 |
| reverse_repo | RRPTSYD | ❌ | ✅ 2003 ~ 2026-12-04 | scoped ALFRED 요청 전용 |
| tga | WDTGAL | ❌ | ✅ 2002 ~ 2026-12-02 | scoped ALFRED 요청 전용 |
| core_cpi | CPILFESL | ❌ | ❌ | scoped ALFRED 요청 전용 |
| ppi | PPIFDG | ❌ | ❌ | scoped ALFRED 요청 전용 |
| sahm | SAHMREALTIME | ❌ | ❌ | scoped ALFRED 요청 전용 |

- 9개는 `tools/long_history_lake.py`의 `SCOPED_ALFRED_IDS`에 있고, 레지스트리에서 `collection_scope='scoped_alfred_only'`라 예약 실행이 건너뛴다. 워크플로 입력 `scoped_alfred_request_sha256`과 요청 파일로만 수집된다.
- 따라서 엔진 rebuild의 `historical_macro_inputs_unbound`를 풀려면 호출부 연결(M5-10 4)만으로는 부족하다. 연결 뒤에도 9개 시리즈에서 `historical_macro_projection_blocked:<시리즈>`로 멈춘다.
- D13은 "FRED·ALFRED 전체를 자동 수집에 넣기"가 아니라 "이 9개 시리즈의 scoped ALFRED 요청 1건(이후 정기 갱신 방식 포함)"으로 좁혀 다시 묻는다. BAMLH0A0HYM2는 이용 조건상 과거 구간이 3년뿐이라 2016년부터의 학습 구간을 채울 수 없다. 이 시리즈를 피처에서 빼거나 대체할지는 엔진 쪽 결정이다 (M6, A/B 필요).

## 3. 예약 실행이 빨간 이유 (11/26 ~ 12/05, 7회)

| 실행 | 결과 | 원인 |
|---|---|---|
| 12/05 47538814455 | 실패 (exit 2) | 수집·Drive 검증·연구 재계산 모두 끝남 (`remote_verified=true`, 167,817행). `alfred/NFCI` 1개가 `TRANSPORT_TIMEOUT`으로 이전 값 유지(`STALE_RETAINED`) → 품질 `PARTIAL` → 도구가 설계대로 exit 2 |
| 11/28, 11/26 | 실패 (exit 2) | 같은 구조. 품질 `PARTIAL_COVERAGE` |
| 12/04, 12/02, 11/27 | 취소 | 작업 시간 제한 120분 초과. 끝까지 간 12/05 실행이 112분이었다 |
| 12/03 47063703410 | 실패 (exit 1) | SEC companyfacts 개별 다운로드 중 연결 끊김(`http.client.IncompleteRead`)을 재시도하지 않아 전체 중단 |
| 12/03 47010372476 (수동) | 실패 (exit 1) | finalization 모드 수동 실행이 `LONG_HISTORY_BLOCKED:finalization_study_not_complete`로 멈춤 |

- exit 2 규칙: `tools/long_history_lake.py`의 main은 품질이 `PARTIAL` 또는 `PARTIAL_COVERAGE`이면 2를 돌려준다. 12/05 `quality.json`에는 SEC 발행사 2곳의 영구적인 커버리지 공백(`sec/0001103838` companyfacts 없음, `sec/0001569650` 주체 역할 미해결)이 있어, 이대로면 품질이 `PARTIAL_COVERAGE` 이상이 될 수 없다. 즉 예약 실행은 데이터를 제대로 써도 계속 실패로 표시된다.
- 시간: 수집 자체는 10분 남짓(재무 7.7분, 매크로 1.9분)이고, 나머지는 Drive 복원 3회(초기·발행 후·소비자 확인)와 발행 검증이다.

## 4. 고칠 때 걸리는 고정 조건

- `tools/long_history_lake.py`의 `AUTO_PINS`가 이 워크플로, 저장소 도구, 그리고 `tools/run_data_freshness_contract.py`(PR #866이 수정) 등 30여 파일을 고정한다. HYBRID_AUTO 프로필이 켜질 때만 검사하므로 지금 LEGACY 예약 실행에는 영향이 없지만, 나중에 그 프로필을 쓰려면 다시 묶어야 한다(`auto_deployed_code_changed_NEEDS_REBIND`).
- 같은 검사가 작업 시간 제한이 정확히 120분이기를 요구한다(`auto_whole_job_reservation_and_rerun_gate`). 시간 제한을 늘리면 HYBRID_AUTO 경로의 구조 검사와 충돌한다.

## 5. V11 적용안 (D13·D16의 서로 다른 범위를 분리)

1. `PARTIAL`·`PARTIAL_COVERAGE`와 도구 exit 2는 보존한다. 별도의 진단 보고가 정상적으로 생성됐다는 사실을 표시할 수 있으나, `remote_verified`·연구 재계산만으로 source/PIT/학습/판단 적격성을 성공 처리하지 않는다. 이전 실패 실행도 재분류하지 않는다.
2. SEC 일시적 전송 실패의 제한적 재시도는 별도 최소 수정으로 검토한다. 기존 총 예산·rate limit·timeout·완전한 응답 hash·실패 기록을 유지하고 transactional 전체 재실행은 하지 않는다.
3. 120→180분 변경과 HYBRID_AUTO 구조 검사 완화는 자동 적용하지 않는다. 먼저 Drive 복원/검증 시간과 중복 I/O를 측정하고 기존 검증·원본을 유지하는 재사용안을 준비한다. 한도·pin 변경이 필요하면 정확한 diff와 비용·권한 범위를 검토한다.
4. D13은 엔진 9개 시리즈의 기존 scoped 경로 요청 준비다. 현재 catalog·원본 Reader 재사용 여부, 시리즈별 기간·vintage·실제 가용시각·용도별 권리·호출 수·hash를 명시한다. API 접근 가능성이나 3년 반환 범위는 모델 학습권의 증거가 아니다. 소유자 승인 참조를 에이전트가 만들지 않는다.
5. 실제 적격 원본이 있는 범위부터 기존 Lake 호출부를 소형 offline 재생으로 검증한다. 필수 13개 projection 부족은 명시적으로 차단하며 current 값을 역사 vintage로 대체하지 않는다. 이 작업 때문에 독립 P0 A1→A4·A3→ER→A5/Context를 미루지 않는다.

현재 이 문서의 run·행 수·coverage는 Claude가 읽은 해당 실행의 관측 기록이다. 새 시리즈 수집, 실행 영수증 발행, 보호 profile 재결속 또는 Fullrun을 수행했다는 뜻이 아니다.
