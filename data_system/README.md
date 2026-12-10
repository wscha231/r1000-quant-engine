# R1000 데이터 시스템 (data_system)

Codex, Claude, 사람 누구나 언제든 같은 자료로 연구·백테스트를 할 수 있게 만든 공용 데이터 층이다. 스크립트 하나로 다시 만들 수 있고, 무엇이 언제 들어왔는지 `public/status.json`에 남는다.

- 기계용 목록: [`catalog.json`](catalog.json): 데이터별 출처, 이용 조건, 사용 가능 시점 규칙, 저장 위치, 갱신 일정
- 수집 영수증: [`public/status.json`](public/status.json): 마지막 수집 시각, 행 수, 기간, 해시
- 기존 자료 점검 보고서: [`docs/DATA_AUDIT_20261206.md`](../docs/DATA_AUDIT_20261206.md)

## 1. 왜 따로 만들었나

기존 자료는 Google Drive 여러 경로에 흩어져 있다. 수집은 승인 게이트가 걸린 워크플로를 거쳐야 하고, 전 종목 가격은 2026-07-02에서 멈췄다(`docs/DATA_AUDIT_20261206.md`). 그래서 백테스트 하나를 돌리려 해도 자료부터 막혔다. 이 폴더는 승인 절차 없이 바로 쓸 수 있는 연구용 기반이다. 운영 원장과 실제 매매 입력은 기존 체계를 그대로 따른다.

## 2. 지금 들어 있는 것 (2026-12-09)

| 데이터 | 내용 | 기간 | 공개 여부 |
|---|---|---|---|
| Russell 1000 편입 이력 | IWB N-PORT 29개 분기, 분기당 약 1,000종목. CUSIP·ISIN·비중·평가액·주식수 | 2019-09 ~ 2026-09 | 공개 (SEC) |
| 종목 코드 | CUSIP(해외 본사 기업은 ISIN)→티커. OpenFIGI 후보를 가격 대조로 검증, 1,186개 확정 | 1,585개 증권 | 공개 |
| 업종 | SEC 기업정보의 SIC 코드, Fama-French 12업종 | 1,157종목 | 공개 |
| 분기별 가격 커버리지 | 지수 비중 중 검증된 가격이 있는 비율 | 분기별 | 공개 |
| 일별 가격 | 약 1,230종목과 벤치마크·섹터·팩터·채권·금·달러 ETF, VIX | 2018-12 ~ 현재 | 비공개 (Yahoo) |
| 거시·금리 | 금리·커브·기대인플레·연준 자산·TGA·지준·M2·달러·실업수당·고용·물가·산업생산·소매판매 24개 | 시리즈별 | 공개 (미국 정부) |
| 거시 (제3자) | 역레포, Sahm, NFCI, STLFSI, HY/IG 스프레드, VIXCLS 9개 | 시리즈별 | 비공개 |

### 종목 코드
해외 본사 기업(Medtronic, Chubb, Aon 등)은 N-PORT에 CUSIP이 `000000000`으로 적혀 있어 ISIN으로 식별한다(`security_key`).

### 가격 검증 방법
분기말 N-PORT 평가액을 주식수로 나눠 후보 티커의 거래 당시 종가와 비교한다. 종가는 분기말까지 최근 5일 이내의 값을 쓴다. ±5% 안에 든 분기가 전체 보고 분기와 가격을 찾은 분기 각각의 80% 이상이어야 한다. 후보 둘 이상이 통과하면 `CLASS_REVIEW`로 보류한다. 가격 파일에 유효 거래일이 두 개 이하이거나 해당 보고 기간에서 가격을 찾지 못하면 `NO_HISTORY`로 기록한다. 이 표의 전체 기간 대조 결과를 과거 판단에 쓰려면 그 판단일까지 공개된 식별 근거를 별도로 확인해야 한다.

같은 거래일의 종가·분할 값이 같은 중복 행은 하나로 집계한다. 값이 충돌하면 해당 후보를 가진 키는 `PRICE_HISTORY_CONFLICT`로 보류한다. 이미 다른 주식 종류나 후속 증권으로 확인된 후보는 가격이 일치해도 `IDENTITY_CONFLICT`로 보류한다. 일부 분기만 맞는 `partial`도 백테스트와 커버리지에서 제외한다.

가격 갱신(`yahoo_prices.py`)은 최근 며칠만 다시 받아 이어 붙인다. 같은 날짜는 새로 받은 값이 우선하지만, 새 행에 가격(Close, Adj Close)이 비어 있으면 저장된 가격을 그대로 둔다. 그 사이 배당이나 분할이 생기면 Yahoo는 과거 수정주가 전체를 다시 계산하므로, 겹치는 날의 값이 달라지면 그 종목은 전체 기간을 다시 받는다. 그래야 이음매에 가짜 수익률이 생기지 않는다. 다시 받은 기록이 짧으면(시작이 늦거나, 끝이 이르거나, 거래일이 2% 넘게 빠지면) 기존 파일을 그대로 두고 `status.json`의 `refetch_rejected`에 사유를 남긴 뒤 실패(종료 코드 1)로 알린다.

### 알려진 한계 (생존 편향)
Yahoo는 상장폐지 종목 가격을 대부분 지운다(SIVB, FRC, ATVI, ABMD 등). 그래서 2019년 지수 비중의 약 9%, 2026년의 약 3%는 가격이 없다(`public/identifiers/quarterly_price_coverage.csv`). 가격이 남은 종목만의 지수 수익률은 IWB보다 연 약 0.6%p 높다(`research/clean_v2/surv.py`). 백테스트 결과에는 이 두 값을 함께 적는다. 완전히 없애려면 상장폐지 종목 가격을 유료로 구해야 한다(아래 6절).

## 3. 폴더 구조

```
data_system/
  README.md            이 문서
  catalog.json         데이터 목록 (출처·조건·시점 규칙·일정)
  collectors/          수집 스크립트
    common.py              저장 위치, SEC 접속, 재시도, 영수증
    sec_iwb_membership.py  SEC N-PORT → 편입 이력
    openfigi_cusip_map.py  CUSIP → 후보 티커
    yahoo_prices.py        일별 가격 (비공개 저장)
    fred_macro.py          거시·금리 (공개/비공개 구분 저장)
    verify_identifiers.py  가격 대조로 티커 확정, 커버리지 계산
    sec_company_profile.py 티커 → SEC CIK·SIC·FF12 업종
    refresh_all.py         전체를 순서대로 실행
  public/              GitHub에 올리는 공개 자료
    iwb_membership/  identifiers/  macro_fred/  status.json
  private/             이용권 있는 자료 (git 제외, 로컬 전용)
```

## 4. 공개·비공개 규칙

이 저장소는 **공개 저장소**다. 올린 파일은 누구나 받을 수 있다.

- 올린다: 코드, 목록, 영수증, SEC 자료, 미국 정부 통계, OpenFIGI 식별자, 이들에서 만든 식별자 표
- 올리지 않는다: Yahoo 가격, VIX, ICE 스프레드, 시카고 연준 지수 같은 제3자 자료. `R1000_PRIVATE_DATA_DIR`(기본 `data_system/private/`)에만 둔다.
- 키·개인 주소는 어디에도 넣지 않는다. SEC 접속에는 `SEC_USER_AGENT` 환경변수를 쓰고, 없으면 일반 연구용 이름을 쓴다.
- 파일 하나는 2MB를 넘지 않는다(PR 검사 규칙).

비공개 자료를 여러 에이전트가 함께 쓸 보관소는 소유자가 정한다. 후보는 비공개 GitHub 저장소와 Google Drive 폴더다. 정해지기 전에는 각자 `yahoo_prices.py`로 다시 받는다. 전 종목을 처음 받는 데 약 10분 걸린다.

## 5. 사용법

```bash
pip install pandas pyarrow requests yfinance
export R1000_PRIVATE_DATA_DIR=/path/to/private   # 선택
python data_system/collectors/refresh_all.py            # 전부
python data_system/collectors/refresh_all.py --public   # 공개 자료만 (가격, 라이선스 FRED 시계열 제외)
python tests/data_system_smoke.py                       # 수집 코드 점검 (네트워크 없이 몇 초)
```

`tests/data_system_smoke.py`는 수집 코드를 고친 뒤 직접 돌린다. PR CI 목록(`tools/run_pr_validation.py`의 `DEFAULT_TESTS`)에는 넣지 않았다. 그 목록에 들어가면 A6 검토 묶음의 고정 증명 프로그램이 되어 개수·해시 고정을 함께 바꿔야 하기 때문이다. CI에 붙일지는 따로 정한다.

백테스트에서 지킬 시점 규칙:
1. 편입 종목: 날짜 t에는 `available_from_et <= t`인 가장 최근 분기를 쓴다. `as_of_date` 기준으로 쓰면 약 2개월 미래 정보를 쓰게 된다.
2. 가격: t일 종가로 신호를 만들면 체결은 t+1일 종가로 한다. Yahoo `Close`는 이후 분할이 반영된 값이므로, 그날 실제 거래 가격이 필요하면 `verify_identifiers.raw_close`를 쓴다. 수익률 계산에는 `Adj Close`를 쓴다.
3. 거시: 일별 시장 금리는 다음 영업일부터 쓴다. 월간 통계(물가·고용)는 발표일 이후부터 쓴다. 이들은 사후 수정되므로 지연을 두거나 ALFRED 빈티지를 쓴다.
4. 결과 보고에는 `quarterly_price_coverage.csv`의 커버리지를 함께 적는다.

## 6. 갱신 일정

| 언제 (KST) | 무엇 | 스크립트 |
|---|---|---|
| 화~토 07:30 (미국 거래일 다음 날) | 전 종목 가격, 최근 7일 재수집 | `yahoo_prices.py` |
| 매일 08:00 | 일별 금리·커브·기대인플레, 연준·재무부 주간 자료 | `fred_macro.py` |
| 금 09:00 | 주간 실업수당(목요일 발표), NFCI(수요일 발표) | `fred_macro.py` |
| 월 09:00 | 새 N-PORT 확인 → 새 종목 코드 매핑 → 가격 대조 → 업종 | `sec_iwb_membership.py` → `openfigi_cusip_map.py` → `verify_identifiers.py` → `sec_company_profile.py` |
| 2·5·8·11월 하순 | 새 분기 편입 자료 공개 (분기말 후 약 55~60일) | 위와 같음 |
| 6월·12월 | Russell 재구성 (2026년부터 연 2회). N-PORT에는 다음 분기 자료부터 반영된다 | 위와 같음 |

지금은 사람이나 에이전트가 직접 `refresh_all.py`를 돌린다. 자동 실행(GitHub Actions 예약 작업)은 비공개 자료 보관소를 정한 뒤 붙인다. 공개 자료만 받는 예약 작업은 먼저 붙일 수 있다.

## 7. 새 데이터 추가 절차

1. `catalog.json`에 항목을 먼저 적는다: 출처, 이용 조건(공개/비공개), 사용 가능 시점 규칙, 갱신 일정.
2. `collectors/`에 스크립트를 만든다. `common.py`의 `PUBLIC`/`PRIVATE` 경로와 `record_status`를 쓴다.
3. 시점 규칙을 자료 안에 남긴다. 예: 공개 시각 열(`available_from_et`), 발표일 열.
4. 검증 방법을 하나 이상 넣는다. 예: 다른 출처와 대조, 행 수·기간 점검.
5. 공개 자료는 2MB 이하로 나눠 커밋한다. 비공개 자료는 영수증만 커밋한다.

다음에 구할 자료 (우선순위, 상세는 `catalog.json`의 `wanted_next`):
1. 실적 발표일: SEC 8-K Item 2.02 접수 시각 (무료)
2. 분기 재무: companyfacts를 최신으로 갱신한 뒤 제출일 기준 패널로 만든다 (무료)
3. 상장폐지 종목 가격: 생존 편향 제거용 (유료, 월 20~50달러)
4. 공매도 잔고 FINRA (무료), 과거 컨센서스 추정치 (유료)
