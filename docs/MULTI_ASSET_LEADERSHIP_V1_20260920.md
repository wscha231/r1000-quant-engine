# Multi-Asset Leadership Engine V1 — implementation and remaining gates

Tracking issue: [#465](https://github.com/wscha231/r1000-quant-engine/issues/465).
Implementation PR: [#466](https://github.com/wscha231/r1000-quant-engine/pull/466).
Audited master: `4494d108a7ee535bae0bb50b594bd8cfb8164402`.
Branch: `codex/multi-asset-leadership-v1-20260920`.

This is a research extension inside R1000, not a new portfolio authority.
The complete user acceptance criteria have **not** yet been met. Tested code,
observed provider data, calibrated expected returns, accepted targets and
historical strategy performance are separate evidence levels.

## A. Starting state and reuse

### Retained private price research (2026-12-01)

The existing Registry now includes MCK as a current research reference, using
the issuer's SEC filing and a separately observed provider asset identifier.
Its provider trading flag does not set broker/account eligibility: `tradable`
remains false. Historical identity, total-return certification and model
approval remain separate.

`ALPACA_SIP` is restricted to `PROVIDER_ADJUSTED_CLOSE_PROXY` price research and
requires a separately reviewed retained-price admission. Its canonical policy
pin list is empty. The input cannot grant its own admission. The requirement is
also bound to the Registry pricing source, so changing a row's provider label
cannot remove the retained-evidence requirement. The public capture
route reports `RETAINED_SOURCE_REQUIRED` for this source and does not replace
the retained private series with a new public-provider request.

The optional admission binds original rows, Registry identity, same-account
research rights and original Source completion bytes through the existing
bounded `MemoryArtifacts` resolver. Its finite window is checked at consumption.
An accepted research binding preserves `RETAINED_PROVIDER_ARCHIVE_RESEARCH_ONLY`
and does not grant historical PIT, training, formal ER, allocation or orders.
Price and relative-strength diagnostics may become available while the full
A3/ER/A5 result remains blocked by its independent requirements.

- H1 #463 is merged. The supplied INPUT_INTEGRITY_FIX handoff predates that
  publication and is not the current source status.
- Registered champion remains `run287-generated-book-champion-20260710`,
  policy source `819cbaa905bab6a455ed3e7c2a2a90ae2824833a`.
  Production, live orders and automatic promotion remain disabled.
- Reuse `theme_etf_runtime_v1.strict.compute_leadership` for fixed-horizon
  log relative total returns and strict ETF snapshot normalization.
- Reuse `r1000_legacy_input_guard.latest_completed_close` and the NYSE
  exchange calendar, including holidays and early closes.
- Reuse `macro_history_sources.request_bytes`, `parse_graph`, immutable byte
  storage and bounded no-redirect HTTP handling.
- The existing daily research monitor is the scheduling parent. No second
  cron or broker caller is introduced. The follow-on workflow publishes its
  own `daily_monitoring_report.md` and machine-readable multi-asset artifacts.
- Current selector/exact-packet, current crisis sidecars, next-close ledger
  and benchmark policy remain the production interfaces. They are not
  replaced by this research proposal function.
- Existing ER challenger has only 1/3/6-month horizons and the historical
  `cross_sectional_percentile_rank_missing_to_neutral_0_5` rule. It is **not**
  imported as a cross-asset evaluator or used to invent a 12-month forecast.
- Existing news PR #459, unified-universe #445, control-plane #451 and
  theme-source bridge #464 were unmerged at audit. Their source stacks are
  not copied. Normalized event/evaluation/base-universe interfaces are ready
  for their accepted outputs; producer wiring remains a separate dependency.
- Do-not-repeat registry was inspected. No RS-only replacement rule,
  broad gross floor, fixed commodity sleeve or historical threshold fit is
  activated. The risk packet supplies ceilings, never allocation floors.

Latest inspected scheduled evidence (not an exhaustive current run census):

| Run | Result | Relevant boundary |
|---|---|---|
| 35443247344 | success | Daily research report creation only |
| 35440144851 | failure | Collect full history / persist / clean consumption step |
| 35424976962 | failure | Restore verified risk-outcome accepted head; prices, targets and paper transaction skipped |
| 35412739085 | success | Free-data workflow status, not certified current complete coverage |

Canonical Drive accepted book/catalog were not restored in this task. Existing
failure states were not rerun or bypassed. No actual holdings are inferred from
the historical FTI/CACI/FLEX/NVT/CLS/ONTO/RBRK research examples.

## B. Implementation

| Path | Purpose |
|---|---|
| `research/multi_asset_v1/contracts.py` | Strict IDs, classes, units, timestamps, source roles and separate reviewed pins |
| `research/multi_asset_v1/prices.py` | Complete session grids, reused log-RS, volatility/drawdown/MA, acceleration, winsorized z/percentiles and correlated horizon block |
| `research/multi_asset_v1/decisions.py` | Event clusters, reviewed multi-horizon ER, candidate states, recursive ETF exposure, constrained research proposals |
| `research/multi_asset_v1/runtime.py` | Common candidate table, underlying/network metrics, separate crypto clocks, diagnostics and replay blockers |
| `research/multi_asset_v1/sources.py` | Coinbase UTC bars/recent NY snapshots, explicit UTC proxy fallback and FRED oil/gas observations |
| `tools/run_multi_asset_leadership.py` | Pinned input/capture CLI, immutable attempts and failure revocation |
| `docs/multi_asset_registry_v1.json` | 12 underlying research seeds and 32 instruments including SPY benchmark |
| `docs/multi_asset_policy_v1.json` | Fixed baseline, source roles, units; empty evaluator/risk/holdings approval pins |
| `.github/workflows/multi_asset_leadership_v1.yml` | Python 3.11/3.13 PR checks and read-only capture after existing daily monitor |

The normalized input is `multi-asset-input-v1`. Required input hash is supplied
outside the payload. Default registry/policy bytes must match the repository
HEAD blobs; custom configurations require independently expected byte hashes
through `--expected-registry-sha256` and `--expected-policy-sha256`. Actual
configuration byte hashes and semantic hashes are recorded separately.
Evaluator/model/risk/holdings approvals live in a separately
reviewed policy; an input cannot approve itself. These pins still depend on
reviewed producers: byte hashes alone do not authenticate economic claims.

### Original A3/ER input binding (2026-11-08)

The existing `--input` path accepts a frozen `requested_security_ids` list,
`a3_reference_entries` in the existing Candidate Registry reference format,
and `artifact_files` descriptors (`artifact_id`, relative `path`, exact `sha256`).
Use `--artifact-root` for the already held private evidence tree. The existing
A2 `Files` and sealed `MemoryArtifacts` loaders enforce bounded local reads and
hashes. There is no collector, second Registry, URL resolver or account writer.
The full requested list can come from the existing retain-missing candidate
queue. It is bound into feature identity and must equal the submitted base
universe; it must not be reduced to the currently mapped/complete subset.

The runtime replays original A3 packet/result bytes through
`candidate_registry_v1.build_reference_index`, resolves `validated_er_ref`, and
passes the complete original ER object to the existing policy evaluation
validator for diagnosis/preparation. The summarized A3 result is never
substituted for a model input.
Original issuer, current market session, thesis, currency, price, return basis
and four price/RS horizons must agree with the actual runtime observations.
Model/validation pins, feature identity, clocks, costs, scenarios, label maturity
and the rest of normal price/fundamental/risk admission remain mandatory.
Missing cost/model/issuer data is not fabricated, defaulted to zero or repaired
by rewriting the original artifact. Policy pins are never added by this path.

`a3_reference_coverage` preserves each requested security and distinguishes
unmapped identity, missing reference, failed A3 replay, absent original ER,
original evaluation contract failure and later runtime admission. A reference
replay alone does not authenticate current reference selection or an independent
review. Those producer decisions remain outside this adapter. In particular,
an original ER/model policy pin does not admit its current A3 packet or thesis.
The reference index's unresolved A0/independent-review/domain blockers are
preserved even after the original ER and runtime feature contracts pass.
`a3_model_input_candidates` stores the complete original objects for the next
explicit domain-review connection; they cannot enter admitted ER/rank/weights
or advance `last_success`. A missing/unmapped or
blocked requested security suppresses global rank and a portfolio proposal.
The reference index's closed authorities are not promoted by copying its flags.

For this path an empty positions input is explicitly `proposal_context.mode=MODEL`.
It does not need an Actual Broker/Paper book and writes no accepted book. A
supplied book still needs the original reviewed book receipt and is identified
as `ACCOUNT_RESEARCH_COMPARISON`. Legacy inputs without this scope retain the
existing behavior. Existing scheduled capture still supplies no reviewed ER and
therefore stays blocked until the real producer inputs are connected.

The source-identity receipt includes the reused A3/Registry/intake code. Existing
PR regression jobs install the same JSON-schema dependency range as the repository
requirements. New cases use the existing normal/-O, Python 3.11/3.13 standalone
PR workflow. Tier-1's exact 236-case publication anchor is preserved. A source push
runs checks but no provider capture; the existing daily-monitor completion or
explicit manual workflow remains the capture parent. No new schedule is added.

Candidate discovery and expected-return rank have different columns. Incomplete
base-universe coverage suppresses global rank. A proposal requires admitted
existing equity comparisons, reviewed net expected returns for every selected
asset, liquidity, same-grid correlations, risk ceilings and complete ETF
look-through. A commodity or crypto allocation can be zero. No proposal writes
an accepted target, paper fill or actual broker book.

### Optional alpha selection comparison

An externally reviewed stock/cash policy may set
`stock_cash_research.alpha_cash_shadow=true` to add
`alpha_cash_selection_research` to the existing runtime report. The default
policy has no flag. Only the boolean `true` enables this comparison; changing
the flag changes the policy hash and requires the normal current A3/A6 review.

This view scores already admitted net expected alpha multiplied by signal and
thesis confidence when alpha is positive. Nonpositive alpha remains unchanged,
so low confidence cannot improve a negative expectation. Expected drawdown is
excluded from this alternate score and retained in the original risk inputs.
The selected 63-NYSE-session or 12-calendar-month horizon is kept unchanged.

The alternate top-40 review queue preserves held names, confirmed important
events, explicitly requested names and the full roster denominator. Missing or
unreviewed ER remains unknown; incomplete coverage returns `SHADOW_QUEUE_ONLY`
with null global ranks and scores. The canonical ranking, review queue,
portfolio proposal and original admission gates retain their existing behavior.

This output creates no ER, target, trade or performance approval. It does not
implement a new stock allocation or a cash-exposure strategy. An independently
reviewed alpha-only stock composition, current A4 input, company-exit/cost
review and separate economic comparison remain prerequisites for any later
exposure research. Existing MDD, security/group, liquidity, correlation and
promotion constraints are unchanged.

### Voluntary stock replacements

For an opt-in stock/cash proposal, the original pinned exit review supplies a
`replacement_hurdle` with the allocation `horizon`, `reentry_risk_fraction`
and `uncertainty_fraction`. Both fractions are nonnegative additional allowances
per dollar switched. Tax and other execution costs remain in the existing
per-side cost basis. An absent allowance defers the voluntary swap.

The allocator compares the joint transfer with retention after mandatory exits,
then runs the same allocation with and without the voluntary bounds. Imposing
a common transfer floor on both exported arms requires the isolated transfer
and each arm to improve on retention by more than the weight-scaled allowances
and numerical tolerance. A tie retains the incumbents. The retained alternative
uses the original cadence, constraints and mandatory reviews. The model report
includes the decision, comparison evidence and reviewed input references.

### Explicit A5 stock/cash baseline without A4

The externally byte-pinned policy may select `a5_context_profile=STOCK_CASH_BASELINE_V1`
only for enabled stock/cash research with a 63-NYSE-session horizon. Omitting this
field retains `STRICT_A4_V1`; an absent, invalid or expired A4 report never
silently switches modes. Baseline is not a market assessment and returns no
A4 hashes or regime. The independently reviewed risk original must explicitly
select the same profile and omit all A4/regime fields.

Baseline MODEL context binds `baseline_risk` in the artifact inventory instead
of `a4_request`/`a4_source_root`. Its A5 inputs are expected_return, risk_limits,
qa_report and portfolio_context; its completed graph contains A1/A2/A3/A6,
with A3/A6 dependencies for A5. Original price/security identity, A3 selection,
63-session net ER/model pins, cash-rate evidence, covariance, liquidity,
concentration/risk limits, cost basis, independent QA and validity clocks are
still mandatory. Actual/Paper/ApprovedTarget books are not inferred.
Only the exact missing optional-source reason `regime:source_missing` is
ignored for this explicitly selected MODEL task; canonical state remains
UNKNOWN. G0, freshness, PIT, provided-A4 hash/clock errors and other source
failures remain blocking. Missing investment evidence does not produce a cash
allocation or a sell instruction. SPECIAL_RISK gold/treasury exceptions require
A4 and cannot be admitted by this baseline; existing reviewed OPPORTUNITY
conditions and the combined exception cap remain unchanged.

The existing module also provides a read-only entry point, with its usual
bounded original loader and current execution-time validity check:

```text
python tools/a5_model_portfolio.py --artifact-root <private-root> --request <request.json> --expected-policy-sha256 <externally-reviewed-byte-sha256> --code-sha <exact-reviewed-commit>
```

It emits JSON to stdout, exits 2 with weights/cash null when blocked, and writes
no state or output file. Capture research values only inside the approved
private boundary. Public coordination should carry status/counts/hashes.
No new scheduler or provider collection is introduced. The same public API,
original MODEL completion/next-model acceptance path and fixed-target replay
export preserve the selected profile and original context/risk bindings.
Strict and baseline records cannot be mixed into one fixed comparison.
Synthetic regression success establishes code connectivity, not real-input
admission, economic performance, backtest completion or automated operation.

## C. Asset scope

| Underlying | Registered research vehicles |
|---|---|
| Gold | GLDM, WPM |
| Silver | SIVR, PAAS |
| Copper | CPER, FCX |
| Uranium / fuel chain | CCJ, LEU, URNM |
| Natural gas | EQT, AR |
| Oil | XLE, XOM |
| Lithium | ALB, SQM |
| Rare earth | MP |
| Potash | NTR, MOS |
| Nitrogen | CF |
| BTC | BTC-USD, IBIT, COIN (company exposure kept separate) |
| ETH | ETH-USD, ETHA |

The seven example equity candidates are seed references, not a replacement for
the complete existing universe. Registry supports all requested asset-class
labels; specific non-MVP underlyings and futures contracts are not silently
treated as supported live products. Every seed has `tradable=false` until
account eligibility is established. SOL is not admitted.

Official product identity references read on 2026-09-20:
[GLDM](https://www.ssga.com/us/en/individual/etfs/spdr-gold-minishares-gldm),
[CPER](https://www.uscfinvestments.com/cper),
[IBIT](https://www.ishares.com/us/products/333011/ishares-bitcoin-trust-etf),
[ETHA](https://www.ishares.com/us/products/337614/ishares-ethereum-trust-etf).
Other seed listing checks are pending; registration is not a current tradability
claim. ETHA's issuer notice announces a reverse split after the 2026-10-05
close; no ratio is inferred. ETHA stays in corporate-action quarantine.

## D. Data integrity and collection limits

- Inputs carry observed/available/collected times, source, data quality and raw
  hash. No naive/future time, wrong currency/unit, boolean numeric, synthetic
  source, duplicate identity or stale/latest-date substitution is accepted.
- Equity/ETF Yahoo adjusted-close history is explicitly a
  `PROVIDER_ADJUSTED_CLOSE_PROXY`. Research RS can be computed and labeled, but
  these proxy inputs cannot admit ER or a target proposal.
- Coinbase daily bars use UTC boundaries; hourly bars ending at the true NYSE
  close produce a separate NY snapshot. Hourly volume is never daily volume.
  V1 capture requests 280 daily bars and 120 hourly bars per token. That is **not**
  a full NY-close history or multi-venue admission. Missing history remains
  blocked. [Official candle semantics](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles).
- When Coinbase fails, a separately labeled Yahoo crypto UTC proxy may be
  captured. Partial calendar days and null closes are omitted, never filled.
  Failed primary-source receipts remain visible. This fallback cannot supply
  NY snapshots, network fundamentals or a total-return admission.
- [FRED gas](https://fred.stlouisfed.org/series/DHHNGSP) and
  [FRED WTI](https://fred.stlouisfed.org/series/DCOILWTICO) adapters reuse the
  current-history reader. Observation date is a date label; availability is
  actual retrieval. They do not manufacture original publication timestamps.
  Spot prices are not supply-demand, inventory or scarcity scores.
- Unit-aware metric admission supports commodity/network observations, but
  LME/SHFE inventories, uranium term/SWU/HALEU prices, WASDE/CFTC vintages,
  mining costs/CAPEX, ETF flows, ETH/BTC network metrics and company analyses
  are not automatically collected by this patch.
- Article events propose thesis review and affected-asset recomputation.
  Syndicated duplicates cannot multiply a catalyst score. No sentiment-to-buy
  path exists. Canonical news collection still awaits its accepted producer.
- Source errors are controlled labels. Old successes retain their original
  bytes; the current attempt revokes consumption before input reads/capture.
  Only complete admitted output may advance `last_success.json`.
- Workflow artifacts retain diagnostics for 45 days. Raw provider snapshots
  are local to the attempt and **not** yet durably archived to Drive; this is a
  blocker for longitudinal shadow operation. No durable-history claim is made.

## E. Validation

The offline smoke suite uses explicitly synthetic fixtures. Unique test count
and final execution evidence are recorded in the PR/handoff update, not inferred
from a workflow title. It tests time/units/missing data, exchange sessions,
independent RS formula parity, reviewed evaluation pins and costs, RS-only
hold, no commodity floor, cross-asset competition, ETF overlap, failed refresh,
tamper detection, both crypto clocks and source parsers. Existing strict
Theme/ETF regressions are also run. Python `-O` is a rerun, not extra tests.

The protected full Tier-1 registry and gate policy are not altered. The new
dedicated required-by-path workflow executes the new tests. Remote CI and
exact-head independent review remain separate from local results.

## F–G. Actual result and historical validation

At the first direct probe the Financial Datasets SPY history request returned
an insufficient-credit response. Local public Yahoo/Coinbase HTTP probes could
not initially connect. A subsequent real capture completed on
`2026-09-20T04:26:16.884123+00:00`, through the `2026-09-18` NYSE close:

- 30 US-listed instruments including SPY, 281 rows each: **8,430 price rows**.
- 28 non-benchmark assets have computed proxy RS20/60/120/240. ETHA remains
  quarantined; direct BTC/ETH source calls failed on both clocks.
- Two actual FRED observations: gas **2.97 USD/MMBtu**, WTI **107.02 USD/barrel**,
  both observed **2026-09-15**, collected on September 20. Their observation
  dates were not advanced to the collection date.
- Input SHA256: `e4bd9a0d666129f9b3263f0486d68a1ac9a2f2d3d0dd8f2b6a3a38ed9ff2b682`.
- Reprocessed the exact captured input from the committed implementation tree;
  output remains `PARTIAL_RESEARCH`, global rank false and all ER fields null.
- A separate real BTC/ETH UTC fallback probe captured 729 rows per token.
  Both feeds had no September 19 close; the unfinished September 20 quote was
  excluded. These histories therefore remain blocked as current inputs.
  Combined input contains 9,888 price rows, SHA256
  `92a7438d61e4dd8e998e14155a7462c560a0dd26749c98cdf7efc7448fbdad6a`.

Within this **28-name seed cohort only**, the proxy discovery order began
RBRK, FCX, NTR, WPM, XLE, CPER, IBIT, NVT. This is a measured price/volatility
screen, not the requested whole-universe expected-return investment rank.
RBRK and CPER were classified Emerging; FCX and WPM Established. NTR and XLE
had weaker acceleration/longer-horizon state despite a high composite rank.
There were **zero BUY_CONSIDERATION** rows. No fundamentals or news score was
invented to turn these observations into a buy proposal.

Local initial publication evidence: 45 distinct new tests plus 12 existing
tests passed. Follow-up regressions bring this to **73 distinct new tests plus
12 existing tests**. Python `-O` repeats the same 73 cases. The first remote
matrix run `35489119713` exposed one packaging omission: the test reads its
workflow YAML but sparse checkout omitted `.github`. Added the declared path;
the test remains mandatory and unchanged. This does not weaken a data gate.

Independent Codex review of initial head `516c15fc2faf2f2f31ebfd0726630dcf5a303796`
identified four P1 defects. The follow-up adds regressions and fixes: risk-blocked
results cannot return CLI success or be consumed, normalized ETF availability
must precede the cutoff, carried ETF vehicle weights obey the security ceiling,
and payload flags cannot override a registry corporate-action quarantine.
The updated head requires its own CI and independent review before merge.

The second independent review (`f7b9587fe3`) found seven further issues, all
addressed with focused coverage: fail closed when a held benchmark lacks a
correlation comparator; require full source/time metadata on base-universe
and position receipts; retain the authorized input byte hash separately from
canonical payload identity; strictly type identity flags; date merged event
attributes at their latest contributing availability; publish sanitized source
receipts in result artifacts; and trigger integration tests on shared dependency
changes. A held asset also cannot receive an addition when its reviewed thesis
is negative/missing or valuation is unacceptable. Short-RS hold preservation
and separately authorized risk reduction still apply.

The third review (`e7d4f9f3ba`) adds configuration-byte admission, a separately
pinned PIT availability receipt for prior rank snapshots (published within 24
hours of the claimed session close), source-specific allowed return bases and
matching BTC/subject bases for crypto RS. Missing or retrospective history is
rejected, not converted into a historical rank change. A read-time session gate
also prevents a previously successful historical attempt from being consumed
as the current latest result. These changes require fresh exact-head review.

No verified current Top Leaders, BUY_CONSIDERATION, replacement trades or
CAGR/MDD are reported. The replay preflight exposes A–E comparisons and six
ablations as **BLOCKED**. It is not a newly implemented portfolio backtester.
Reuse of the canonical next-close/cost kernel requires admitted PIT universe,
price/corporate actions, vintage fundamental/news data, model validation,
cost receipts and the named replay preflight. Current downloaded histories
cannot be relabeled PIT. No fullrun was executed.

## H–I. Publication and remaining gates

Publication follows local diff/tests -> branch/PR -> exact-head independent
review -> required checks -> expected-head merge -> post-merge check. User
authorization covers this sequence; no gate is removed to finish it.

| Priority | Remaining item |
|---|---|
| P0 | Existing accepted-state recovery and full-equity current evaluation remain blocked upstream |
| P1 | Current confirmed listing/account eligibility; full NY crypto history and multi-venue/liquidity admission |
| P1 | Genuine total-return/corporate-action evidence; durable source archive and restore |
| P1 | Canonical news, commodity/network fundamentals, company and underlying thesis evaluators |
| P1 | Calibrated 1/3/6/12-month net ER and separate reviewed risk packets |
| P1 | Complete PIT 7–10-year replay, A–E/ablation/walk-forward evidence and shadow period |
| P2 | Broad commodity/group benchmarks, incremental execution cache, richer daily transition alerts and UI |

## J. [PROJECT_HANDOFF]

- Date: 2026-09-20 UTC.
- Fact: canonical master includes #463; new multi-asset research extension is
  based on that exact source. Accepted production policy is unchanged.
- Inference: reuse of strict RS/calendar/input contracts avoids a second
  selector and limits duplicate development against pending news/theme PRs.
- Decision: no fixed sleeve, no RS-only sells, no missing-to-neutral scoring,
  no invented ER, no orders and no model promotion.
- Changes/artifacts: paths in section B; immutable attempt outputs and status
  receipts. Code/source/config/input/output hashes are separate fields.
- Unverified: live full-cohort data, accepted books, durable new source history,
  model calibration, portfolio OOS performance, remote review/merge until linked.
- Next: finish exact-head review/CI; connect accepted whole-universe and news
  producers, actual source archives and validated ER model; then named replay
  and shadow validation before a production-promotion review.
- Stop condition: invalid/stale/future/unit-conflicting input, missing reviewed
  evaluator/risk/holdings evidence, failed accepted-state or replay preflight.
- Confidence: high only for the tested rejection and deterministic calculation
  boundaries; no current investment ranking or return target is certified.

Fourth review corrections: historical row session fields must match their claimed wrapper; SPY-relative discovery rejects mixed return bases; unsupported declared RS or commodity baseline weights are rejected; project source bytes (including shared HTTP/calendar/normalization dependencies) must match the claimed commit before capture/publication and latest-result consumption. Publication tests now use actual committed code identities; the dirty-source regression simulates a byte mismatch without changing repository files.

Fifth review corrections: every positive carried-position pair must satisfy the reviewed correlation ceiling even without a new entry signal; otherwise proposal publication is blocked rather than inventing a liquidation policy. Duplicate historical session snapshots are rejected, including separately pinned conflicting versions in either order. Full accepted-book alpha replacement and production target integration remain future work.

Sixth review corrections: an evaluation's observation must follow the latest
availability of every price, metric and event bound into its feature hash. The
same temporal boundary applies to a feature-bound risk packet. Expected benchmark
returns must identify the same benchmark in the evaluation, validated model,
reviewed policy and asset registry. Prior non-null ranks must be a unique,
contiguous positive-integer ordering. Current global ranks, best vehicles and
proposals are suppressed until the complete declared comparison cohort has
admitted prices and evaluations; a valid base receipt alone is insufficient.

During final review, master advanced to `3c07a1a3f21de7558d7eea6622c59e10c7ebbdda`
when #464 merged. The audited-state references above describe the starting point.
The latest master integration is conflict-free and is tested separately; the
source bridge's merge does not establish live company-evaluator readiness.

Additional reproduced integrity correction: a stale metric was individually
blocked but its feature-bound evaluation could still pass. Metric admission now
precedes ER admission; any bound stale/unit-invalid/missing/unapproved/synthetic
metric blocks that evaluation, global rank and proposal. The valid price
discovery output remains available with the explicit ER blocker.
