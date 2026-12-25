# 우리에게 없는 자료는 확보할 가치가 있나 v1

**상태: 등록. 이 문서와 코드(`data_value_v1.py`)를 커밋한 뒤에 한 번만 돌린다. 결과를 본 뒤 규칙을 고치지 않는다.**

## 왜 하나

가격과 재무 자료로 만든 신호는 진짜지만 약했다(`LIBRARY_V1`, `LIBRARY_STOCKS_V1`). 다른 자료를 사거나 모으면 나아지는지, 돈을 쓰기 전에 공개된 기록으로 확인한다.

## 자료

Open Source Asset Pricing 2026년 10월 판(Chen and Zimmermann, CC BY 4.0), 미국 상장 종목을 신호별로 다섯 묶음으로 나눈 시가총액 가중 월 수익(`PredictorAltPorts_QuintilesVW`). 2025년 12월까지이고 상장폐지 종목이 들어 있다. 부호는 자료실이 원 논문대로 맞춰 5번 묶음이 좋은 쪽이다.

등록 전에 본 것은 열 이름, 신호 이름, 날짜뿐이다. 수익은 보지 않았다.

## 갈래와 신호 (자료실에 있는 것을 고르지 않고 모두 쓴다)

| 갈래 | 신호 |
|---|---|
| 이익 추정치 | REV6, AnalystRevision, FEPS, fgr5yrLag, EarningsForecastDisparity, ForecastDispersion, sfe, ChNAnalyst, ChForecastAccrual, ExclExp, AnalystValue, AOP |
| 애널리스트 의견 | ChangeInRecommendation, ConsRecomm, UpRecomm, DownRecomm |
| 공매도·기관 보유 | ShortInterest, IO_ShortInterest, Recomm_ShortInterest, RIO_Disp, RIO_MB, RIO_Turnover, RIO_Volatility, DelBreadth |
| 옵션 | CPVolSpread, dCPVolSpread, dVolCall, dVolPut, RIVolSpread, SmileSlope, skew1, OptionVolume1, OptionVolume2 |
| 고객사·공급사 | CustomerMomentum, iomom_cust, iomom_supp |

다섯 묶음으로 나눌 수 없어 파일에 없는 신호는 빼고 이름을 결과에 적는다. 달마다 갈래 안의 신호를 단순 평균하고, 신호가 2개보다 적은 달은 비운다.

## 판정 (2007-01~2025-12, 갈래마다)

| 기준 | 합격선 |
|---|---|
| 좋은 쪽 − 나쁜 쪽의 t값 | 2.5 이상 (다섯 번 시험하므로 높게 잡는다) |
| 앞 절반, 뒤 절반 | 둘 다 0보다 큼 |
| 좋은 쪽 − 미국 시장 전체의 t값 | 1.0 이상 |

마지막 기준은 우리가 사기만 하기 때문이다. 시장 수익은 켄 프렌치 자료실의 값이다.

- 모두 넘으면 **확보할 가치 있음**: 과거 자료의 가격과 사용권을 알아보고, 살지는 사용자가 정한다.
- 그 밖은 **지금 사지 않음**.

## 미리 적어 두는 한계

- 비용을 빼지 않았다. 시장 전체보다 좋다는 것이지 QQQ보다 좋다는 뜻이 아니다. QQQ와의 차이는 참고로만 적는다.
- 신호는 이미 논문에 실린 것이라 2007년 전에 발표된 것과 뒤에 발표된 것이 섞여 있다. 뒤에 발표된 신호의 성적은 부풀어 있을 수 있다. 논문이 쓴 기간이 끝난 뒤의 수익도 참고로 적는다.
- 옵션 신호의 대부분은 2022년 12월에 끝난다.

## 추가 (2026-12-25, 수익을 보기 전에 적음)

첫 실행은 결과를 내기 전에 멈췄다. 애널리스트 의견 갈래에서 파일에 있는 신호가 1개(`ChangeInRecommendation`)뿐이라 "2개 이상" 규칙에 맞는 달이 없었다. 이 갈래는 **판정하지 않는다**(같은 종류의 자료는 `ANALYST_V1`에서 이미 떨어졌다). 기준 t값 2.5는 그대로 둔다. 이름과 날짜만 다시 보았고 수익은 출력되지 않았다.
