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
| 이익 추정치 | Yahoo 추정치, 상향·하향 수, 다음 발표일. 약 1,019종목 | 2026-12-23부터 매주 | 비공개 (Yahoo) |
| SEC 결제 실패 파일 | 사라진 종목의 가격까지 든 SEC 원본 | 2026-11부터 | 공개 자료, 드라이브 보관 |

### 종목 코드
해외 본사 기업(Medtronic, Chubb, Aon 등)은 N-PORT에 CUSIP이 `000000000`으로 적혀 있어 ISIN으로 식별한다(`security_key`).

### 가격 검증 방법
N-PORT에는 분기말 평가액과 주식수가 있어 그날 가격을 역산할 수 있다(평가액 ÷ 주식수). 후보 티커의 그날 실제 종가가 ±5% 이내로 맞는 분기가 80% 이상이어야 그 CUSIP의 티커로 인정한다. 이 검증으로 다른 회사가 티커를 재사용한 경우가 걸러진다. 예를 들어 ANSS는 2025년 인수 뒤 다른 종목이 같은 티커를 쓴다.

80%에 못 미치지만 일부 분기만 맞는 `partial`(2개)은 다른 회사일 수 있으므로 백테스트와 커버리지 계산에서 뺀다. 예: CoreSite(CUSIP 21870Q105)가 Cencora의 티커 COR에 잘못 붙는다.

가격 갱신(`yahoo_prices.py`)은 최근 며칠만 다시 받아 이어 붙인다. 같은 날짜는 새로 받은 값이 우선하지만, 새 행에 가격(Close, Adj Close)이 비어 있으면 저장된 가격을 그대로 둔다. 그 사이 배당이나 분할이 생기면 Yahoo는 과거 수정주가 전체를 다시 계산하므로, 겹치는 날의 값이 달라지면 그 종목은 전체 기간을 다시 받는다. 그래야 이음매에 가짜 수익률이 생기지 않는다. 다시 받은 기록이 짧으면(시작이 늦거나, 끝이 이르거나, 거래일이 2% 넘게 빠지면) 기존 파일을 그대로 두고 `status.json`의 `refetch_rejected`에 사유를 남긴 뒤 실패(종료 코드 1)로 알린다.

**빈 종가:** Yahoo는 밤사이 많은 종목의 마지막 종가를 몇 시간, 길면 하루까지 비워 둔다. `--fill-through <거래일>`을 주면 그 종가를 Alpaca(미국 전체 거래소 시세, 무료 요금제는 15분 늦음)에서 가져온다. 24종목의 2024-01~2026-10 종가 16,752개를 비교하면 99.98%가 0.5센트 안에서 같고, 가장 큰 차이는 0.09%다. 최근 다섯 종가가 두 곳에서 0.2% 안에서 같은 종목만 채우고, 분할이나 분사가 있는 날은 Yahoo를 기다린다. 배당이 있는 날은 Alpaca의 배당 금액을 쓰되, Yahoo가 적은 금액과 다르면 기다린다. 채운 값은 다음 갱신 때 Yahoo 값으로 바뀐다. 키(`ALPACA_API_KEY`, `ALPACA_API_SECRET`)가 없거나 Alpaca가 응답하지 않으면 예전처럼 Yahoo를 기다린다.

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
    alpaca_closes.py       Yahoo가 비워 둔 마지막 종가를 Alpaca로 채움
    alpaca_watch.py        비공개 관찰 목록의 일별 가격과 기업행동을 거래일마다 새 파일로 저장 (비공개)
    fred_macro.py          거시·금리 (공개/비공개 구분 저장)
    verify_identifiers.py  가격 대조로 티커 확정, 커버리지 계산
    sec_company_profile.py 티커 → SEC CIK·SIC·FF12 업종
    yahoo_estimates.py     이익 추정치 주간 저장 (비공개)
    sec_fails_prices.py    새 SEC 결제 실패 파일
    fund_files.py          ETF 82개의 일별 발행좌수와 구성종목 (비공개)
    sec_fund_reports.py    테마 ETF 월별 자금(N-PORT), 기관 보유 합계(13F)
    refresh_all.py         전체를 순서대로 실행 (매주 보관소에만 넣는 추정치, 결제 실패, 펀드, 13F 자료는 제외)
  vault.py             드라이브 보관소의 기한과 보관 규칙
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

비공개 자료의 보관소는 Google Drive `r1000_top30_institutional/data_vault/`다(2026-12-23 소유자 결정). `.github/workflows/data_vault_weekly.yml`이 매주 토요일에 채운다.

| 폴더 | 내용 | 며칠 넘게 낡으면 빨간불 |
|---|---|---:|
| `estimates/` | Yahoo 이익 추정치. 지우지 않고 쌓는다 | 9 |
| `macro/` | 거시·금리 33개 시리즈의 그날 값 | 9 |
| `sec_fails/` | SEC 결제 실패 파일 원본 | 48 |
| `fund_files/` | iShares와 State Street ETF의 최근 60일 발행좌수·순자산가치, 그날의 구성종목 | 9 |
| `nport/` | 테마 ETF 46개가 SEC에 낸 월별 판매·환매액과 보유 주식(약 두 달 늦음) | 9 |
| `form13f/` | SEC 분기 13F 자료를 종목별로 더한 주식 수, 금액(달러), 기관 수. 기관마다 정정까지 반영한 최신 신고 하나와 그 뒤의 추가 신고를 쓴다. 이름 끝에 `_v2`가 없는 파일은 금액과 주식 수가 틀리므로 쓰지 않는다 | 130 |
| `prices/` | Paper 가격 저장소 사본. 최근 4개만 남긴다 | 9 |
| `archive_20261223/` | 2026년 12월까지의 연구 자료. 복원 방법은 그 안의 `RESTORE.md` | 해당 없음 |

`fund_files/`는 운용사 약관상 개인용이라 다시 배포하지 않는다. State Street는 최신 구성종목만 보여 주므로 빠뜨린 주는 나중에 받을 수 없다. 순유입은 좌수의 하루 변화에 전날 순자산가치를 곱해 구한다. iShares는 분할 뒤 과거 값까지 고쳐 주고 State Street는 고치지 않는다.

기한과 규칙은 `vault.py`에 있다. 가격을 바로 받으려면 `yahoo_prices.py`를 쓴다. 전 종목을 처음 받는 데 약 10분 걸린다.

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
