# ACTIVE_OVERLAY_V1: registered before any return of the rule was computed

Question: does moving borrowed money between gold and Treasuries every month beat QQQ, and does the moving itself add anything over holding the same assets at fixed weights?

Not a retry: QQQ exposure always stays 100%. The failed rules (EXPOSURE_V2 and earlier) changed the QQQ exposure. No rule here does.

## Rule
At each month end, gold and 10-year Treasuries are each "on" when their total return over the last 12 months is above that of Treasury bills. Each asset that is on gets 25% of the money, taken from QQQ, and QLD replaces enough QQQ to keep the exposure at 100%.

| On | QQQ | QLD | Gold | Treasuries |
|---|---|---|---|---|
| none | 100 | 0 | 0 | 0 |
| one | 50 | 25 | 25 for the one that is on | |
| both | 0 | 50 | 25 | 25 |

25% is the largest equal size that fits. 12 months is the usual length in the literature. Neither will be changed after the run.
Weights are restored every month. Cost 0.25% of every amount bought or sold.

## Data
Monthly, 1971-03 to 2026-11. Nasdaq Composite, then Nasdaq-100, then QQQ. QLD: two times the month less bills less 1.45% a year before 1999-04, the daily model and then the fund afterwards. Gold: monthly averages to 2000-08, futures/GLD month ends afterwards; 0.4% a year fund cost. Treasuries: priced from the 10-year yield, 0.15% a year cost.
Because averages make trends look tradable when they are not, the gold signal before 2001-10 skips the latest month.

## Judgement (all from one run)
A. Beats QQQ: (1) at least +0.5 points a year after costs in 1971-2026, 1971-1999, 2000-2026 and 2007-2026 each; (2) t of the monthly difference to QQQ at least 2.0 over 1971-2026; (3) deepest fall not more than 5 points deeper than QQQ's; (4) still at or above QQQ in 1971-2026 when every change is made one month late.
B. Moving adds something: against a mix holding the rule's own average weights at all times, with the same costs: (1) t at least 2.0 over 1971-2026; (2) better than at least 95% of 2,000 copies of the rule whose on/off history is shifted by a random number of months (at least 12).

- A and B: the active rule goes to a Paper account.
- A only: the gain comes from owning the assets, not from moving. The fixed mix is the better choice and activity is not supported.
- not A: rejected. No retry with other lengths or sizes on these data.

Limits: that gold and bonds helped QQQ over these years was already seen with fixed mixes, so A is not independent evidence. B was not seen. Before tax; monthly changes are taxed yearly, reported separately with 22% on realised gains above KRW 2.5m (taken as 2.5% of the starting money).
