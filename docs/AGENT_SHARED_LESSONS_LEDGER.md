# Agent Shared Lessons Ledger

## 2026-12-29 — Verify the complete producer for each scheduled refusal

The #933 worker and campaign changed together while the workflow stayed fixed.
Check all three Git blobs at the refusal's own protected ancestor. Keep the
earlier combination and reject mixed versions. A matching producer still
requires the original result-only archive, exact job and full reservation.

## 2026-12-28 — A ZIP built twice in a test has two digests

`ZipFile.writestr` with a plain name stores the current time in steps of two
seconds. A fixture that rebuilt its ZIP and compared the SHA-256 failed only
when the two builds fell in different steps, so one shard of an unrelated PR
turned red. Pass a `ZipInfo`, whose date is fixed, when a digest is compared,
and check a fix with a clock that moves on at every reading.

## 2026-12-28 — Check every ex-date and the direction of ledger progress

A missing interior day can hide a distribution even when the latest close
exists. Compare the entire expected NYSE index, distinguish an unread store
from zero events, and reject a rollback even when it lands on the target day.

## 2026-12-28 — Verify the committed Paper session even after a successful save

Two scheduled attempts for NYSE 2026-12-22 saved unchanged ledgers with
processed=0 on all three accounts. The next save advanced one day but was
still behind the probe. Compare each account's last_session to the intended
NYSE day, contiguous NAV rows, and durable state_history. A later nothing_new
receipt cannot prove which run committed the session. Record the stored SPY
date and the cross-section coverage separately when diagnosing a delayed bar.

## 2026-12-28 — Include collector dependencies in the CI checkout

A clean_v2 Paper test imported the price refresher locally while Tier 1
omitted its directory. Keep the sparse paths and A6 inventory in sync
with the transitive Python imports of the registered offline smoke.

## 2026-12-28 — Keep reviewed distribution quotes current

A distributed security outside the identifier files needs a price through
settlement and throughout holding. Check the refresh input separately from
the selection universe. Keep the fallback provider scope unchanged.

## 2026-12-28 — Reconcile the Paper and Parquet validation registrations

After #953, both branches expected 251 entries for different inventories.
Retain both tests and both A6 dependency sets, then verify all 252 programs
and the actual process exit. For a held ETF, compare declared distributions
with cash changes at full precision before reporting rounded dollar amounts.

## 2026-12-21 — An optional state key can bypass a restart check

Verify the restored corporate-action map against a separate committed
event digest before reading any new prices. Test a deleted map, a single
missing receiving lot and altered values as well as the normal restart.

## 2026-12-21 — Check both legs and the restored identities

Reject a simultaneous split on a distributed security unless separately
reconciled. Bind both identities through restart before admitting a later
mark. Register new Paper tests in the runner and A6 inventory together.

## 2026-12-21 — Missing prices and total-return adjustments cannot establish merger terms

A missing quote supplies no sale price. Check explicit split and dividend records,
apply stock and cash terms to opening lots only, and stop publication when the
terms, identity, fraction or time are unresolved. On the 21 pending symbols
including BIL, all 5,292 archived transitions reconciled the ordinary action
fields. This checks the feed shape, not the completeness of its event coverage.

## 2026-12-21 — Test both representations of a distributed security

The clean_v2 Paper synthetic probe on ff37ecd3 showed two failure modes.
An unadjusted parent drop can create a false trailing stop. A change in the
total-return adjustment can create dividend cash while losing the child
shares and their subsequent return. Check the entitlement, cash and both
securities across the ex-date and a later price move. A successful save
before the first fill proves persistence only. Verify order rows separately.

## 2026-12-21 — A digest of joined files does not fix where each file ends

Hashing 14 quarterly files as one byte stream accepts a row moved from one
quarter into the next, because the joined bytes do not change. Pin one entry
per expected file (basename, byte count, SHA-256) in order, record a separate
digest of that manifest, and test a boundary shift that still parses.

## 2026-12-21 — Verify the frozen source before opening a derived cache

Correct file names and positive byte counts also accept headers without
holdings. Require rows and compare the original ordered S1 digest before
loading derived data. Exercise the publication entry point with invalid
bytes, a header alone and an otherwise valid changed row.

## 2026-12-21 — Preserve the initial cost and all compared arms

When the first reported NAV is already net of a purchase, an end/start
ratio cancels that cost. Use the funding observation for the initial
denominator only, test flat prices across the period boundary, and compare
the full set of pre-registered arms at each cost. Verify frozen source
provenance before allowing a cached extension to publish a verdict.

### 2026-12-20 - A high-low spread estimate cannot resolve trading costs below its own volatility noise

- Pre-registered test (`research/clean_v2/prereg/COST_ESTIMATE_V1.md`): the repository's existing execution cost model (prior 20-session Corwin-Schultz median half-spread plus square-root impact) put the trade-weighted one-way cost of the three Paper accounts at 18-20bp, under the 25bp assumption, and at 5.5-6bp after subtracting a simulated zero-spread floor. At those costs conc_x80 beats SPY over 2016-2026 (15.7-17.4% against 14.9%), Main falls on either side (break-even 13.6bp), and Concentrated stays below SPY and past the 30% MDD limit. The 2016-2019 shortfall remains at either cost, so it is mainly selection, not cost.
- The paper-style mean of non-negative two-day estimates gave about 40bp for the stocks, below the roughly 47bp it reports at zero spread for their 2.3% daily volatility, and 11bp for SPY, whose real half-spread is about 0.2bp. On liquid large caps that estimator measures volatility. Check any spread estimator on an instrument with a known spread before trusting it.
- Repricing trades on a zero-cost run is exact only when no decision depends on NAV. Check first that the trade lists match and that a flat-cost rebuild reproduces the engine's own NAV.

### 2026-12-20 - The stop that costs the most return is also what holds the drawdown limit

- Pre-registered structure test (`research/clean_v2/prereg/STRUCTURE_V1.md`) on one continuous 2016-2026 run: dropping the trailing stop and widening the keep buffer cut turnover by a third to two thirds and raised CAGR by 1.3-6.0pp, but MDD went to -36% to -42% on both stop-based accounts. A 50% SPY blend lifted the weak 2016-2019 stretch and Sharpe, yet over 10.8 years it only matched holding SPY. No arm passed.
- Before removing a costly control, measure what it protects: here the stop's cost and its drawdown protection were the same trades.
- At 25bp per side the accounts trail SPY over 2016-2026; at 10bp two of them lead it. Measure real execution cost before treating the cost assumption as settled, since it decides the comparison with the index.

### 2026-12-20 - Seven good years of a momentum rule did not hold in the four years before them

- Pre-registered out-of-sample check (`research/clean_v2/prereg/EXTEND_2016_V1.md`): the unchanged Paper rules on 2016-02-29..2019-12-31, with IWB N-Q/N-CSR lists and price-checked identities, returned 9.6% (Main), 6.1% (Concentrated, MDD -31.9%) and 7.2% (conc_x80) a year against 16.5% for SPY and 15.6% for an equal-weight book of the same candidates. Survivorship favoured the strategy (+1.0pp a year at index level) and it still lagged.
- Before trusting a backtest window, run the frozen rules on a period nobody tuned on. The 2019-2026 edge is not shown to be a property of the rules; it may belong to that period.
- An 8-name book can change by 0.5pp CAGR over seven years from one rank swap caused by a 0.00017 score difference between two downloads of the same prices. Reproduce on a fresh download and explain any gap before comparing arms that differ by less than about 1pp.

### 2026-12-20 - A signal that predicts the cross-section can still hurt a momentum top list

- Pre-registered test (`research/clean_v2/prereg/QUALITY_ISSUANCE_V1.md`): dropping negative-ROA names or names whose basic weighted shares grew more than 5% a year cost 1.5-5.4pp CAGR on all three Paper accounts and worsened both halves. Issuance had the expected negative rank IC over all candidates (-0.026, t -2.17), but the highest-momentum names are often the ones issuing stock after a run-up, so the filter removed winners.
- Judge a filter on the names the portfolio actually holds, not only on its IC across the whole candidate list.
- Compare share counts inside one filing (current period against its prior-year comparative): the filer restates both for splits, so no price-based split adjustment is needed. Large jumps that remain are real events (IPOs, spin-offs, SPAC mergers).

### 2026-12-20 - One pass in six from a statistically weak signal is a candidate, not a result

- Pre-registered insider buying test (`research/clean_v2/prereg/INSIDER_BUY_V1.md`): a +0.10 score bonus for director or officer open-market purchases passed every check on the stop-based Concentrated account (+4.5pp), but failed on Main (first half -0.04pp) and on conc_x80 (MDD -30.2%). The signal's own next-month spread was +0.15% (t 0.92), and most of the gain came from 2020.
- Report such a pass with the diagnostic that undercuts it, and do not add forward accounts or data feeds for it without the user's decision.
- When a data set ends before the price store (quarterly SEC files lag a quarter), cut every arm, baseline included, at the data's last covered day so no arm trades on missing data.

### 2026-12-19 - A tight trailing stop on a small momentum book costs more than a fixed cash share

- Pre-registered test (`research/clean_v2/prereg/EXPOSURE_VS_STOP_V1.md`): on the 8-name Concentrated account, no stop with 80% stocks and 20% BIL returned 19.70% CAGR at -28.84% MDD versus 12.23% at -29.16% with the 15% trailing stop, better in both halves and at all three exposure levels. The stop fired 154 times in seven years, parked the cash until month-end through rebounds and raised turnover from 5.7x to 10.4x a year at 25bp.
- On the 20-name Main account the same change only tied (+0.02pp at 80%), so the benefit depends on book size and stop width. Measure the stop's turnover and sit-out cost before assuming it is the cheapest way to meet a drawdown limit.
- The no-stop drawdown was already known when the exposure grid was fixed, so treat the pass as a candidate for a separate forward Paper account, not as a replacement of the running one. The trade-off is a worse single month (-22.4% versus -15.0%).

### 2026-12-19 - Net income SUE does not improve the clean_v2 momentum accounts

- A pre-registered test (`research/clean_v2/prereg/EARNINGS_SUE_V1.md`, committed before any fetch) added point-in-time net income SUE from first-filed SEC XBRL values to the Paper rules at 25bp. All four arms failed: each pushed MDD past -30%, Main lost 1.1-1.5pp CAGR, and the only gain (Concentrated blend, +0.77pp) came from 2023-2026 while 2020-2022 fell from 10.1% to 3.9%.
- The signal was weak before any portfolio effect: monthly rank IC 0.0126 (t 1.21) over 84 months at 87% coverage. Check IC and both halves before trying weights; filtering negative surprises out of a momentum list hurt both accounts.
- Do not rerun the same data with new weights or thresholds. A new earnings signal needs a new pre-registration. Keep derived SEC tables in the private data folder and publish only aggregate metrics.

## 2026-12-15 — Isolate ticker-only snapshots before computing historical factors

- Clearing selected columns after computing valuation left derived scores sensitive to a later quote. A maximum date, including a one-month replay, is not evidence of current availability. Keep the latest coverage view separate, block undated fallback lookups in historical computations, and test both historical invariance and the current positive control.
- A6 also reproduced strict-view statement repairs copied into base TTM values and date-only SEC evidence parsed differently across formats. Block the lookup before normalization, quarantine legacy repaired inputs, and keep the proof inventory and registered smoke count aligned.
- A cache may already contain operating margins and arbitrary derived metrics from a live repair. Preserve only row keys on flagged legacy rows and require the normalized current view to survive a Parquet round trip without changing any historical factor. Preserve the repair flag on repeated normalization and on early exits without a provider response.

### 2026-12-14 — Keep a benchmark warmup separate from a spent supplement

- A complete 252-session benchmark archive can still omit the earlier warmup.
  Bind a separate fixed SIP window and its mapping asof, independently count
  the exact sessions per basis, and reserve a new one-shot grant. Archived
  identity can anchor the current asset comparison without transferring the
  previous grant or establishing historical PIT eligibility.

### 2026-12-14 — Bind the VIX response clock to the reviewed body

- The calendar decision time on a FREE_PROXY row does not establish when
  the official close was received. Preserve the fresh Cboe body digest,
  observation date and completion clock together. Require the same evidence
  in the independent supplier review and verify the archived original again
  before writing a Native request. Reparse the body and compare the exact
  session and close with the current VIX level. Consistent hashes alone
  can bind a header-only file, a previous session, or a mismatched value.
  Recheck the actual NYSE close clock in the reviewer, including early closes,
  before treating the timestamp as evidence of a closing observation.
- For a timed VIX capture, validate raw close tokens before type inference.
  A CSV boolean can otherwise compare equal to a numeric VIX level.
- Verify the lineage hash of any preserved VIX original before applying a
  recoverable candidate refusal. An omitted or null timing receipt cannot hide
  changed bytes. Eligibility for a timed capture still requires its own receipt.

### 2026-12-14 - Carry the reservation when the benchmark meter is missing

- An Actions result can report zero provider and Drive requests without a
  final meter. Keep the hosted result and carry the entire signed reservation.
  A later control must bind the original control and exact failed attempt
  before its new approval can authorize another capture.

### 2026-12-14 - Create the benchmark meter directory in the capture job

- Run 49123442867/1 reported `BENCHMARK_REPAIR_INTERNAL` and zero
  provider and Drive requests. An isolated replay of the protected base in a
  clean worker raised `FileNotFoundError` when opening the atomic meter file
  under a missing parent. The replay's failure JSON matched the hosted
  result byte for byte.
- Create the meter parent in capture before constructing the runtime meter.
  Exercise a missing nested output path with the real meter in the offline
  smoke test.

### 2026-12-13 — Keep one-shot benchmark supplements outside daily deployment pins

- The December benchmark supplement needs four distinct price requests and two
  current asset checks. Changing the shared collector or daily adapter would
  invalidate the existing exact code pins before the regular workflow collected.
- Verify the exact grant before joining the existing Source writer queue. Use
  dedicated private folders and a scope-wide run-history fence so the attempt
  can neither advance the daily frontier nor be reset with a new control.
- Publish only hashes and counters. The private reader verifies the final meter
  hash, journal reservation, both price originals and both normalized grids.


### 2026-12-11 — Bind SEC root-form queries to their completion checkpoints

- SEC EFTS interprets a mixed `25,25-NSE,25/A,25-NSE/A` query as root-form
  AND exact-amendment filters, excluding original filings. The actual 2018-01
  response was HTTP 200 with zero hits; root forms alone returned 48 filings,
  exactly matching the retained ten-year reference. A 2017-12-22 response
  also retained the amendment, so explicit `/A` request filters are not needed.
- A valid hash and immutable `.ok` marker certify bytes, not query coverage.
  Version SEC query payloads and filenames so old incomplete-query checkpoints
  no longer advance the daily frontier or skip historical months. Preserve
  original payloads and markers and keep the one-month-per-run budget.
- Replay real original/amended filing responses and exercise old/new marker
  selection in the existing registered SEC history smoke. Other collectors'
  checkpoint formats and all acceptance-clock checks remain unchanged.
- This fixes retrospective event discovery, not security identity, settlement
  terms, historical investment admission, portfolio approval or performance.

### 2026-12-07 — Resolve ETFs as trust series before reading N-PORT holdings

- The scheduled ETF holdings refresh concluded `success` while its N-PORT
  history step wrote 0 rows: all 16 thematic ETFs printed `no CIK` because the
  lookup used SEC's operating-company ticker file, which lists no fund series.
  A green conclusion is not evidence that a producer wrote eligible rows.
- Resolving the symbol alone would still be wrong: one trust CIK files N-PORT
  for every series, so a trust-level filing list attributes other funds'
  holdings to the ETF. Resolve symbol -> (trust CIK, series id) from the fund
  ticker file, list filings per series, and keep a document only when every
  `seriesId` copy in it (headerData and genInfo) names that series and its SEC
  header has an acceptance clock.
- N-PORT `pctVal` is a percent at every magnitude. A `> 1` heuristic turned
  every sub-1% holding into a 100x larger fraction; tests that only used
  weights above 1% could not see it.
- A producer that has never written a row hides defects in every step after
  it. The first live run on the fixed branch (47734428315, 2,782 rows) exposed
  three latent defects that offline review had missed:
  - `as_of_date` read `repPdEnd`, the fund's fiscal year end, which is often a
    future date. The report date is `repPdDate`.
  - The only ticker-bearing rows of five ETFs were futures, money-market funds
    and repo counterparties. Keep equity positions (`assetCat` EC/EP) only, and
    skip filings whose top equity weight is mostly identified by CUSIP/ISIN.
  - The merge returned only its own columns, so writing back to the shared
    holdings file silently stripped `coverage_kind` and `source_weight_unit`
    from every snapshot row.
- Before the first write into a shared store, run the merge against a copy of
  the real target file and compare its columns and row sources.
- A monthly snapshot workflow dispatched mid-month also adds a snapshot, which
  shortens the window of the next change signal.

### 2026-12-06 — Separate weekly artifact publication from data freshness

- Reproduce ignored-path publication failures with real Git; a permissive Git
  stub cannot prove that a generated file can be added or pushed.
- Retain weekly payloads through the existing Actions artifact and manifest
  verifier. Keep collection time, observed periods and future expected events
  separate; zero theme proposals can be a valid result.
- A collector can fall back to CSV while a restored old parquet survives.
  Require current-attempt collection clocks and preserve BLOCKED diagnostics.
  Byte integrity alone does not prove provider freshness or consumer ACK.

### 2026-12-06 — Preserve SEC event metadata without inventing exact knowledge

- A date-only or timezone-free SEC acceptance value previously became an
  aware UTC timestamp and passed the recent delta's exact-acceptance gate.
  Retain original values and validate an explicit source clock before the
  consumer can label acceptance exact; match the daily-index form as well.
- Keep Item 2.02 tokens for both recent and flat historical submissions,
  distinguish absent/null/empty items, and limit reported-results metadata to
  8-K/8-K amendments with a verified acceptance clock. SEC acceptance is not
  first earnings-announcement time; reportDate is not a certified fiscal end.
- A bounded cached-only adapter must require explicit CIKs, dates, positive
  limits and isolated output before writing. Reuse existing parsing and file
  formats, preserve source bytes, reject conflicting accessions, and leave
  source checks CACHED_NOT_CHECKED with no current/PIT/target authority.

### 2026-12-06 — Use the canonical master base for financial preparation review

- A stacked PR checkout lacked a master ref. The unchanged training-release
  verifier correctly refused an empty Git identity before its missing-release
  test could run. Reproduce that checkout limitation and review against the
  actual master base; never substitute a feature branch for master authority.
- Keep the bulk retry dependency explicit in the PR diff. Retargeting the
  review does not approve the feature, issue a training release or weaken CI.

### 2026-12-06 — Prepare SEC financial caches with an explicit consumer binding

- The standard companyfacts archive location is absent from the engine's
  default bulk-store candidates. Validate the actual ZIP and requested CIKs,
  then record an explicit bulk-path proposal and exercise the existing reader.
  A different stale fallback store is not evidence that the new archive works.
- Do not infer collection time from mtime or a new validation time. A matching
  source receipt supplies the collection clock; missing provenance remains
  DUE_UNVERIFIED. Weekly due calculation keeps the seven-day boundary.
- Run existing downloaders only inside an isolated preparation generation.
  Validate CRC, schemas, immutable source bytes and readback before publishing
  the directory. Old operating caches and legacy direct download paths stay
  untouched; preparation does not activate the protected daily workflow.
- FSDS archive quarters describe submission dates, not fiscal period ends.
  Preserve the original accepted timestamp precision and naive SEC semantics;
  do not claim UTC, first earnings-announcement time or historical PIT approval.

### 2026-12-06 — Preserve the original small-download error through cleanup

- Record the temporary download byte count before deleting an invalid file.
  A second stat after unlink raises FileNotFoundError before the intended
  bounded retry handler sees the source validation error.
- Test exhaustion and later success with actual temporary files and ZIP CRCs,
  while mocking only network I/O and sleep. Preserve the prior archive until
  the replacement passes the existing size and member-count gates.
- Open ZIP handles block deletion on Windows. Close the archive before deleting
  a failed CRC download so it follows the existing retry budget and preserves
  the accepted archive. Test both repeated corruption and a subsequent valid ZIP.

### 2026-12-06 — Keep current macro preparation separate from historical authority

- Materialize the six non-scoped current series through the existing pinned
  local Lake reader and verified execution receipt. Preserve a PARTIAL source
  status and original retained SP500 clocks; reject observations later than
  their original collection date or clocks that relabel retained data.
- Publish one isolated, read-back-verified cache bundle atomically. It is not
  an active engine cache, historical PIT input, cash-carry history, Native A4
  input or target approval. Observation freshness remains unverified even
  when the source-check clock is recent.
- Test the actual engine cache reader and assert zero HTTP calls explicitly:
  an exception-raising HTTP stub alone is insufficient when a consumer catches
  provider failures and falls back to an existing file.

### 2026-12-06 — Isolate reviewed fixture epochs and check credential entrypoints

- A historical group_577 positive replaces the shared config in its temporary root. A current group_556 positive must select its own already hash-pinned config and restore the historical bytes afterwards; never repin production or waive the hash guard to fix this fixture collision.
- CI 47656280364 reproduced two errors in one manual-foundation method. The isolated snapshot correction passes the complete 182-test manual suite and preserves current-versus-historical rejection.
- Follow credentials through actual command entrypoints. Removing EngineConfig literals is incomplete when COMMON_CFG_OVERRIDES restores an embedded fallback. Let per-instance environment defaults supply credentials.
- Credential tests must compare booleans, not pass secret strings to unittest assertions. Inject synthetic failures and verify that the failure output contains no credential value. Never print old credential-bearing source diffs; historical copies still require owner rotation/revocation.
- No key rotation, provider validation, operational dispatch, approval, or merge is implied by offline regression success.

### 2026-12-06 — Inject provider credentials without a repository fallback

- A provider credential embedded as a configuration default survives missing
  environment injection and can mask a failed secret rotation. Read FRED and
  Alpha Vantage credentials at configuration construction, preserve explicit
  caller injection, and leave missing credentials empty. Exclude both fields
  from the configuration representation; never print old values in diagnostics.
- Keep missing-environment, per-instance injection and legacy-alias regressions
  in the existing credential smoke entrypoint. Refresh only active reuse
  dependency digests for the changed config bytes; historical evidence and
  Source owner pins remain unchanged. Removing defaults does not revoke old
  credentials: the owner still rotates them and updates the injected secrets.

### 2026-12-06 — Keep unavailable exchange calendars unknown in diagnostics

- A weekday fallback treated the NYSE holiday July 3 as a completed session
  after the calendar loader failed, allowing a fabricated holiday price to
  appear current. An empty-session unit test did not exercise that fallback.
- Return unavailable sessions at the real calendar boundary and preserve
  UNKNOWN price freshness. The diagnostic CLI still writes its board and
  exits normally without creating a selection-ready marker. Test the actual
  calendar failure through that CLI and retain the default selection gates.
### 2026-12-06 — Resolve one daily session and bind both price passes

- Make daily refresh explicit. Resolve the existing NYSE gate once without
  force, pass the same exact session to book and universe collection, and use
  exact-close evidence instead of calendar-age skips for that daily request.
- Bind latest targets, actual account positions and pending orders with their
  input bytes. Missing or corrupt state cannot stand for an empty account.
  A same-ticker quantity change still invalidates the planned input snapshot.
- Recheck book cache bytes after broad collection. Do not re-download already
  exact-session book data solely because a weekend increased calendar age.
  Daily price readiness is distinct from historical replay and does not grant
  state/target approval or activate a Source-pinned workflow.

### 2026-12-06 — Keep adjusted history coherent without losing execution observations

- Matching raw closes do not prove comparable adjusted history. A changed or
  incomplete declared price basis requires a full-history response, including
  a missing adjusted value outside the overlap. Preserve the basis requested
  by the first response; reject an incomplete replacement instead of filling
  adjusted prices from raw closes and manufacturing a return discontinuity.
  Count all dated rows, including a row where both closes are missing, so an
  empty final price bar cannot advance the advertised coverage date.
- A replacement must preserve every existing valid OHLCV observation, including
  zero volume. Changed values on the new adjustment scale are valid; missing
  Open, High, Low or Volume is a loss of execution or liquidity evidence.
  Refuse that response and keep the original bytes rather than mixing old
  execution prices into the newly adjusted series. Historical Close-only
  input remains supported; this check does not certify opening execution.

### 2026-12-06 — Count bound book prices before expanding a shared cache

- A cache directory containing only unrelated Parquet files satisfied the
  old book-count readiness check, even when its manifest recorded a blocked
  collection. Derive the denominator from the actual book bytes and replay
  the producer's manifest/file integrity checks at the consuming bootstrap.
- A zero subprocess exit can coexist with failed downloads. Verify the book
  manifest before starting broad collection and again after it; preserve
  failed-attempt evidence and refuse a shared-file hash changed by stage two.
  Keep an optional broad failure separate from verified book availability;
  reject numeric row indexes and temporal/boolean values as price evidence.
  Historical proxy availability remains separate from an exact current close,
  authenticated lifecycle/source admission and a completed daily operation.

### 2026-12-05 — Test the complete reviewed Source-to-A4 price path

- Account for the complete 608-member roster as 606 observed members and two
  independently reviewed, same-session nontrading equities. Preserve null
  prices and both actual benchmark closes; never lower the denominator alone.
- Reuse the actual Source owner, rights, lifecycle and archive verifiers in
  native consumer tests. Keep only GitHub/Drive transport at the fixture
  boundary and exercise publication-time mutation and expiry refusals.
- Source completion and current publication are separate clocks. A later
  lifecycle observation cannot replace evidence that existed at completion.
  Count real replay I/O; an offline passing receipt is not an operating budget,
  current production input, Native risk assessment or A5 approval.

### 2026-12-05 — Preserve a verified refusal without inventing completion

- A managed Source precheck can publish its original BLOCKED result before a
  final usage meter exists. Preserve the known refusal only after checking the
  failed run, exact attempt/job, archive and member hashes, clocks and unchanged
  collection witness. Keep completion, usage, freshness and admission unverified.
- A5's current A3 review and Native A4 report gates can fail at different stages.
  Carry only explicitly allowlisted ContractError codes through the blocked
  proposal. Preserve null weights, original generic reasons and all no-write
  flags; never publish arbitrary exception strings or private input locations.
- Verify fixes through the original full modules and their registered smoke
  programs. A selected-function harness does not prove entry-point, Git identity
  or downstream consumer compatibility.
- Revalidate the current readiness reuse entry when its imported monitor
  changes. Refresh that dependency digest only; preserve historical source
  heads, classifications, clocks and the remaining dependency closure.

### 2026-12-04 — Preserve the reviewed session after a delayed reservation

- A later scheduled market gate can see a newer close than the next session
  named by the retained baseline and suspension proof. Bind that one NYSE
  session in the OWNER control and preserve it through reservation, request
  and checkpoint readback. Both benchmarks and every other price-bearing
  member are still required to complete the session.

### 2026-12-04 — Carry official nontrading across a reviewed A1 close

- The December 2 archived close had 606 price pairs and two official
  suspensions. The retained 608 bootstrap refused the two price gaps.
  Bind the hosted close to the next session's reviewed lifecycle record
  and carry forward prior reservations. Appending two old bootstrap
  groups duplicated six live symbols.

### 2026-12-03 — Compare voluntary switches with feasible retention

- The saved R5 case forced a 15% holding with a 30% forecast into a 4%
  challenger. Both constrained allocators agreed while the research objective
  worsened by 3.975 percentage points. Replay retention under the same original
  risk and costs, preserve mandatory exits, and test the isolated transfer
  before attributing an improvement to the switch.
- Off schedule the retain branch actually holds its prior positions. An
  unexecutable rebalance can incorrectly veto a beneficial switch. A
  rejected challenger cannot cancel a separately verified mandatory exit.

- A4 report availability can coexist with a skipped Native job or an
  incomplete risk assessment. Verify the completed Native job and incumbent
  axis evidence before reporting a consumed regime. Price ACK has its own scope.

### 2026-12-02 — Preserve the registered start across A5 research consumers

- Replaying the retained 53,061-row research projection exposed 42 decision
  dates before the legacy comparison start. Bind the reviewed start to the
  plan, first eligible next-close fill and matched SPY assessment. Keep the
  final report cutoff separate from each earlier decision and prevent a
  warmup month-end from consuming the opening rebalance. Count input
  coverage separately from point-in-time admission and realized performance.

### 2026-12-01 — Admit retained prices only for their reviewed research purpose

- Current SEC and provider security references can resolve a research Registry
  identity while broker eligibility and historical identity remain unverified.
  Keep the provider's tradable flag separate from the Registry's account flag.
- A source allowlist alone does not bind retained prices to the original account,
  rights, source completion or rows. Require an independently pinned, finite
  research admission and replay its original operands. Preserve the original
  retained-evidence kind and clocks; do not relabel it as historical PIT.
- Bind the requirement to the Registry's pricing source as well as row metadata.
  Relabelling retained rows as another allowlisted feed must not drop the original
  evidence requirement or permit changed rows to reuse a valid asset seal.
- A split-adjusted proxy can support observed price diagnostics while formal ER
  and allocation remain blocked. An existing model file must satisfy the current
  benchmark, label-clock and validation contract before it supplies an ER.

### 2026-12-01 — Bind a new Source completion to the existing A4 consumer

- A successful Source refresh does not update A4's fixed bundle or checkpoint
  pins. Preserve the scheduled pins while accepting one explicitly reviewed,
  current manual control through the existing price consumer.
- The old A4 snapshot and the standing Source can use different journals.
  Bind the original Source control bytes and its checkpoint hash before
  selecting that existing journal; retain A4's authenticated root, owner and
  analysis folder. A Source head and its later A4 receiving head are distinct.
- Enforce current session, Source/receiver run identity, expiry and input
  readback before publication. A 261-row split-price history still does not
  certify TOTAL_RETURN, Native risk, a validated ER model or portfolio approval.

### 2026-12-01 — Connect private Context through the existing public A0 consumer

- A local state/public A0 replay does not prove a hosted receiver. The manual
  Agent Board must supply a freshly observed intake and the same evidence/request
  root, retaining archive expiry and separately reporting expired task BLOCKED.
- Read private dispatch controls from the runner event; step environment values
  can be logged before add-mask. Keep original/task bodies outside the public
  artifact path. Normalize errors to fixed codes, never schema/provider text.
- Reuse OwnerDrive's authenticated-owner, exact-parent, create-only write and byte
  readback. Bound ZIP membership/expansion before extraction. Preserve a phase/hash
  locator after an uncertain write without retrying POST, granting Source/ER/A5
  authority, or claiming the next consumer ACK before private readback completes.
- ZIP central-directory sizes do not bound deflate allocation: bind local headers
  and cap the decompressor itself. Final success must follow temporary-file cleanup;
  a second receipt-write failure must retain the first verified output's hash.

## 2026-12-01 KST — Preserve archived research meaning and cross-index identity

- A generic A1 task accepting an inventory does not prove that Context has
  consumed the linked research. Bind the existing partial indices to Context
  and replay their complete A3 results with original clocks and closed rights.
- Archived expiry is a diagnostic, not a reason to renew its research window.
  Expose issuer/period/row coverage and missing evidence while keeping current
  research, formal A3, ER and A5 admission separate.
- Independent review found that per-index checks miss conflicting immutable
  IDs nested in unconsumed references across indices. Register those nested
  descriptors globally using the existing bounded decoder, without fetching
  them. Keep disjoint same-issuer period sets while refusing duplicate evidence.

## 2026-11-30 KST — Bind broad ER input across price generations

- Partition the price archive by security and keep each security's complete
  bound history together. Compare the exact union against the full cohort
  and bind each original row-set hash separately from the canonical request
  digest used by the reviewer, rights document and label proof.
- Replay one Reader generation at a time within an aggregate I/O budget.
  Verify SPY originals once and reject the whole replay on any required
  partition failure. A metadata fixture or split-adjusted observation
  cannot certify training eligibility.

## 2026-11-28 KST — Bind the exact financial replay and data rights before fit

- Exact 63-session price arithmetic and dated issuer/class witnesses can be
  recovered without proving a historical tradable security, the original
  label availability or training rights. Keep those limits in the receipt.
- Seal the complete V2 feature and label binding, rights, and independent A6
  replay before allowing reviewed as-filed financial bytes into the fit path.
  Require the same protected registry head at the canonical U0 gate.
- Keep the shared Reader's empty admission list separate from reviewed Run287
  releases. Bind label returns and clocks to both actual price legs at replay.
  A named benchmark and an opaque evidence hash alone leave a gap.
- SEC fails-to-deliver files can corroborate a ticker and CUSIP on a settlement
  date. Later publication and missing zero-balance records make the series
  unsuitable as a real-time identity feed, price clock, or listing register.
- Validate the entire benchmark response against its separately recorded
  observation clock. Filtering to requested dates can hide a later bar in a
  response that would otherwise be accepted as available earlier.
- Quote both SPY endpoints from one adjustment vintage. A dividend between
  two individually verified adjusted snapshots can still distort their ratio.
  Key the endpoint by its exact row, so different exits can share an entry
  session without forcing the earlier label onto the later vintage.
- The reader registry is a byte-pinned dependency of the current reuse
  entries `group_423_574` and `group_591`. Even an empty training-release
  field changes both bindings. Update the exact current Git blob hash and
  run the manual catalog tests, preserving historical snapshots and the
  refusal of modified or missing dependencies.

## 2026-11-27 KST — Separate pre-fit descriptor count from financial admission

- Bound V2 Reader descriptors by one price generation plus the distinct
  issuers in the full decision denominator. Descriptors are local metadata
  covered by the existing byte and row caps. That count does not change the
  budget for reading source objects.
- Count mature 63/126-session labels in both the long and recent windows.
  The long cohort cannot substitute for the recent cohort. SEC filing-date
  replay and archival CompanyFacts readback each establish a narrower scope
  than historical financial training. Verify qualifying version availability,
  purpose rights, security linkage and derived feature values separately.

## 2026-11-26 KST — Keep the two-benchmark archive recovery separate

- The approved Alpaca store's 304 recent receipts matched the two stock-only
  runs. OHLC.io November 18 and 19 readback proves a separate raw series.
  The finite manual recovery uses a dedicated grant and journal and derives
  exactly five missing sessions from the verified November 17 benchmark
  prefix. Restore its complete checkpoint and final meter before preparing
  the next bootstrap. Use one recovered SPY/QQQ group there and preserve the
  older originals separately for history.
- PR 826's focused collector smoke passed while the broader control-plane
  checks caught a changed ordinary policy refusal and the prior workflow
  predicate. Keep the ordinary policy scope check before subset validation
  and exercise both mutually exclusive manual inputs in the control-plane
  contract before submitting the reviewed head.

## 2026-11-26 KST — Continue retained QQQ under a finite managed scope

- The original QQQ exception is a one-run discovery path. To continue its
  verified raw/split archive, bind the 608-symbol scope and permitted session
  floor in a finite OWNER control. Reject an older missing session before
  the first provider call. A partial 607-of-608 result cannot complete A4's
  same-session source checkpoint, and a duplicate session cannot publish
  a second completion.

### 2026-11-20 — Register new Reader tests in the independent QA inventory

When a new Reader test enters the PR validation runner, include the test and
the implementation it exercises in the A6 proof inventory. Run the inventory
and stale-packet tests locally. The hosted check for #806 found both the old
test count and the missing file in the isolated QA fixture.

### 2026-11-20 — Bind each issuer to its own financial generation in ER pre-fit metadata

A cohort may span separate issuer archives. In a v2 pre-fit binding, keep one
price request and one financial request per issuer within the existing eight-request
budget. Pin the financial generation and row-set hash on features and labels,
including unlabelled dates. Matching these references proves metadata integrity only.
Training still requires an independently qualified historical financial Reader.

### 2026-11-20 KST - Keep recession observations on their own capture clocks

- Both Treasury slopes are available from a matched original. Preserve the
  exchange grid when testing crossings and prior moves. The supplemental
  three-month parser does not change legacy source generations.
- October 2025 unemployment is null in the BLS original used for the
  November 18 report. Leave the 15-month Sahm proxy blocked, and retain
  the official realtime Sahm series as a separate input requirement.
- The original Shiller workbook retains partial-month price and CPI estimate
  notes. Bind the CAPE value to the actual later download clock and preserve
  the difference between a one-time observation and historical PIT.

- PR 802 showed that adding report implementation files also requires
  literal coverage in the checkout-byte witness. Pin LF for new document
  operands and rerun the witness with Windows autocrlf enabled.

### 2026-11-20 KST - Keep settlement horizons and market review actions distinct

- The 21-session Native observation can request a review at the first pending
  escalation. Its confirmation must not emit a duplicate. Reentry needs a
  newly advanced incumbent recovery stage with available, unpaused guards.
- A handoff expires at the next NYSE close or input expiry, whichever comes
  first. Released benchmark evidence also respects the learning policy expiry.
  A missing Native state or benchmark release leaves its own status explicit.
- Replaying the archived November 18 decision accepted the pinned funding
  originals and exposed the missing Native operands. This verifies input
  consumption. Incremental performance still needs matched market events
  and bases that were available at each decision.

### 2026-11-19 — Measure stock research against matched SPY across a full cycle

- Score both independent books against the same dividend-reinvested SPY CAGR and drawdown. Report 40% separately for Concentrated after its base goal passes. Record the goal-policy version alongside the pinned evidence so older scorecards remain interpretable.
- Group only completed NYSE months. Compare down months and their immediately following positive months after the fact. Bind the equity curve and its modeled trade-date cash basis before measuring prior-close exposure. Broker-settled buying power would require separate settlement records. These month labels are unavailable to the trading decision.

### 2026-11-19 KST — Prepare exact A4 inputs before policy activation

- A historical close and its availability clock must bind to the same exported
  row and original. A re-encoded export that uses an earlier timestamp fails
  against the unchanged clock receipt. Restore the three RTDSM generations via
  the existing reader and keep each provider original in its private location.
- A candidate retains complete input hashes and evidence references for review.
  The same independently reviewed policy pin materializes the consumer request
  after a second read of the evidence. Preserve the case where edited clock
  evidence or a missing vintage generation prevents that publication.
- Add packet checks to the existing RTDSM proof suite. The shared A6
  census pins the Tier-1 program inventory and does not supply new
  standalone proof paths as fixture dependencies. PR 799 run 44470954793
  exposed both invariants when a separate registration was attempted.

### 2026-11-19 KST — Verify each A5 comparison arm against its own fills

- Replay an early divergent integer fill before the next decision and compare the
  verified A5 incumbent weights with that arm's marked holdings and cash. The C0
  stepping ledger is synthetic and has no cash carry. Its trace cannot supply the
  dated price, corporate-action and cash-rate evidence for economic measurement.

### 2026-11-19 KST — Bind A5 replacement checks to the reviewed portfolio

- Pin the portfolio in the research policy, request and reviewed allocation risk.
  A 55/45 two-sector transition exercises different existing limits in Main and
  Concentrated. Preserve legacy Main replay and verify the identity of a carried model book.

### 2026-11-25 — Show the absolute mission beside benchmark-relative research goals

Only a verified matching-grid net NAV can support the absolute mission comparison. Reuse the existing mission contract and report its target and hash per portfolio. Keep the SPY-relative result and Concentrated stretch result separate. Input refusal leaves the absolute result unavailable. A research-window pass grants no official performance or promotion authority.

### 2026-11-19 KST — Measure both research goals on one authenticated daily grid

- An adjusted-close benchmark cache alone does not attest dividend reinvestment.
  Require the reviewed SPY total-return receipt and matching NAV anchors, daily
  closes and cost policy for each independent portfolio. Keep sensitivity cases
  separate from the 25-bps objective. Apply both thresholds before rounding.
- When adding a registered validation program, include the test and its product
  entry point in the fixed A6 proof inventory and exercise the byte-change refusal.

### 2026-11-14 KST — Keep real A4 analysis out of public workflow artifacts

- The repository is public; broad artifact paths included full daily reports,
  research attempts and primary/data-center analysis JSON/Markdown. Activating
  real native/credit inputs would publish financial values and derived scores.
  Stop hosted dispatch until the public output scope is repaired; private
  Source input publication and private report readback are separate operations.
- Publish fixed status/count/hash metadata only. Hash private bytes without
  parsing payload fields, retain failure/skipped outcomes, and never fall back
  to an old report for a skipped step. Preserve the full private Drive copy/check
  and process exit codes, including the legacy monitor's captured console log.
- Keep the privacy fix separate from H.10, Source normalizer, data policy,
  scheduler and learning changes. Metadata is not a completed model or evidence
  of Source/PIT, portfolio or trading approval.

### 2026-11-14 KST — Separate H.10 observation age from weekly publication

- Daily H.10 broad-dollar values are released for the previous business week
  on Monday16:15 New York or the next federal business day. An eight-day-old
  Friday can still be current before the next release; retain its date and
  clocks rather than increasing a fixed age allowance or inventing publication.
- Require the complete expected business week, retain nulls and gaps, and
  reject early/future-period anomalies. A fresh fetch cannot renew an old week
  after the next deadline. Recheck the schedule when explaining stored context;
  DST/holidays alter scheduled clocks, never actual first availability or PIT.
- Keep the rule confined to the registered Board series and reviewed calendar
  window. Consumer freshness does not migrate archived normalizer hashes,
  change native readiness, qualify supplier rights or authorize a model fit.

### 2026-11-14 KST — Preserve supplied credit originals through the A4 index

- The official primary feed set has no HY/IG series. Copying only native risk
  operands drops separately supplied credit originals at collection, indexing
  and cold restore. Retain only the registered FRED HY/IG source roles with
  exact bytes, original specs/clocks and the existing aggregate byte limits.
- Keep credit originals separate from native risk operands; a scalar risk score
  or ETF ratio cannot substitute for an OAS original. Invalid latest retained
  inputs must not fall back to an older request or refresh old observations.
  Durable paired replay preserves context, not supplier rights, PIT or learning
  approval. Bind the collector helper in the index implementation identity.
- Native preparation accepts a separately pinned current-credit request so its
  fresh risk-only packet cannot discard those originals. Configured missing,
  stale or changed credit fails before writing; preserve the existing native
  axis gate and extend its hosted failure guards to the optional credit pin.

### 2026-11-14 KST — Replay the dated feature prefix before releasing forecasts

- Current BLS observations cannot replace RTDSM's delayed monthly/quarterly
  archive clocks. A dated release must replay original-bound macro-only inputs,
  the same logical sources, complete visible vintage rows and the exact sparse
  feature prefix used in training. Changed old values require a reviewed refit.
- Use the completed NYSE close grid for both fit and forecast. Post-close and
  weekend releases cannot enter the preceding anchor; no new reference period
  means no new quantitative sample. Keep current context and fixed forecasts
  distinct, retain native risk gates and never infer training/PIT permission.
- Bind a separate forward request and its policy from the externally reviewed
  release policy. Do not embed a policy's own hash in itself, republish prices
  in macro forward inputs, or auto-promote a challenger after a valid replay.

### 2026-11-14 KST — Exercise the decoded hosted checkpoint shell

- Real A4 run43405611285/job131819121654 captured and rechecked19 originals
  and published its data-center index, then failed before checkpoint restore:
  the nested Python heredoc body/terminator retained two shell-indent spaces.
  Bash consumed the following fi as heredoc text and refused the entire script.
  A valid YAML document and positive workflow-string tests did not detect this.
- Dedent the heredoc body and delimiter in the YAML literal, then parse the
  actual decoded run scripts with bash-n. Execute the restore/genesis/refusal
  branches against local fake transport commands; retain checksum verification,
  the parent-absence proof and refusal after restore/check/auth failures.
- The failed run never reached the research consumer or checkpoint publisher.
  Reset the one-time genesis enable flag; source capture/index success does not
  certify research-state persistence, native readiness, fitting or forecasts.

### 2026-11-13 KST — Dated macro archives require explicit availability precision

- RTDSM employment/CPI monthly vintage labels do not establish announcement
  instants; unemployment has quarterly vintages of monthly observations. Use
  separately labeled conservative month-end/day-end New York bounds with null
  publication timestamps. Preserve the source's deep-history and correction
  caveats; no initial-release or operational PIT claim follows from replay.
- Keep complete original workbooks, pinned method documents and the notice in
  the existing primary archive. A bounded24-month view within each vintage is
  a feature-preparation scope, not the full raw history or global absence. Never
  fill a missing latest value from a newer vintage or multiply a quarterly
  snapshot into daily independent samples.
- New dated-vintage learning rows require exact original/normalized replay and
  independent purpose/source-policy pins. A caller's edited earlier clock must
  fail even if it supplies a newly hashed input policy. Extra resolver objects
  share the existing object/byte budget; frozen releases also bind this adapter.
- Current BLS report points may be available before the deliberately delayed
  vintage bounds. Identify dated-vintage trials and refuse their forward release
  until a source/clock-aligned consumer is implemented and independently reviewed.
  A reviewed challenger by itself cannot establish that timing alignment.
- A clean bot review's decorative sentence may be outside the protected receipt
  parser. Inspect its actual evidence and retain failed attestations. A fresh
  trusted reaction on the PR body is an existing supported evidence route; do
  not synthesize receipts, edit bot comments or weaken the evaluator.
- Keep the504-session capacity bound separate from the seven-horizon learning
  family. No price collection, actual price fitting, policy activation, A3/A5
  connection or accepted model/portfolio mutation accompanies this preparation.
- The supplementary labor release workbook labels reference months, not release
  months. Join on observation_date, retain its premature/delayed-release notes
  and exclude dates marked tentative for2010. The179 matched latest-observation
  dates support initial-release consistency only, not every revision in a vintage.
- An additional BLS PDF preflight repeated the already documented raw-archive
  403. Apply the existing refusal lesson to PDF as well as HTML: stop, preserve
  the failed attempt and never substitute rendered headers for original bytes.
  This optional check does not invalidate the independently replayed RTDSM pairs.
- While exact-head validation was running, PR764 advanced master to17cd8155.
  Retain its accepted A5 files during local alignment, require fresh final-head
  review/checks and keep the prior preparation/cancelled CI receipts distinct.

### 2026-11-13 KST — Separate account entitlement from retained-file qualification

- Owner-approved read-only UI inspection established a Basic Market Data plan
  and a signed customer-agreement entry. Official Alpaca documentation supports
  historical SIP queries ending at least fifteen minutes earlier without the
  paid real-time subscription. Do not require an upgrade for completed daily
  history or treat Basic as a supplier-rights denial. No subscription, account,
  credential or trading settings were changed.
- The UI's signed agreement version was23.2025.05, while its generic download
  link served V26.2026.07. Preserve both facts; the current public PDF is not the
  account's executed older copy. General backtesting documentation supports the
  personal research purpose, but is not a complete account-bound retention or
  source-admission receipt. Resolve applicable scope rather than demanding a
  blanket custom AI-training letter or declaring the use prohibited.
- Re-read SPY/QQQ consumer caches with the existing stable reader. Both retained
  their previously verified hashes and2,639 rows through2026-07-02; metadata had
  only the pandas schema. Those files do not establish their supplier/account,
  adjustment or historical availability. Today's Alpaca login cannot supply
  missing lineage or authorize unrelated-provider bytes. Managed Source includes
  SPY but not QQQ; this is membership evidence, not global archive absence.
- PR763 exact head e083476af12b1403dc6b765910a3889b753d38ba passed236/236 hosted
  checks in4042.24s (run43336812993/job131594939008), with exact-head clean review
  and zero unresolved threads. Expected-head merge produced
  4a48d63020354c85ae61ccfb300abb1c97f64d91. This is source publication, not an
  actual new fit/backtest, scheduled-run completion or model approval.

### 2026-11-13 KST — Check long-horizon feasibility before extending learning

- A 504-session label cannot meet the current twenty-window prefilter within
  the 10,000-session input ceiling: even complete dense data permit only
  nineteen nonoverlapping mature windows before OOS training/purge. At least
  10,101 sessions are needed for that prefilter alone. The previously verified
  2,639-row SPY/QQQ cache permits at most five such windows; this arithmetic is
  neither a new data qualification nor a fit/backtest. Do not duplicate sparse
  releases, splice pre-inception index history into an ETF, or lower the gate
  simply to emit a long-term forecast. Keep limited-evidence scenarios separate.
- Philadelphia Fed RTDSM is a candidate dated-vintage research route, not an
  already admitted input. Employment/CPI monthly vintages and unemployment
  quarterly vintages have different timing; a vintage label is not an exact
  intraday release clock. Review original documentation/caveats, applicable
  rights and a dedicated bounded adapter before binding it to learning. Never
  relabel it as the existing forward-only Board/BLS captures or FRED archive.
- Account-specific Alpaca/feed applicability still needs read-only verification.
  Public backtesting documentation is relevant evidence, not a blanket denial
  or a completed retention/training review. Preserve the current learning hold.

### 2026-11-13 KST — Benchmark direction and QE are separate research questions

- The existing expanding study already measures OOS direction accuracy against
  its training-mean baseline, but the report's horizon field described only
  SPY's contribution-relative tailwind/headwind. Expose separate SPY/QQQ return
  signs and relative contributions with their original per-feature validation.
  Opposing estimates remain mixed; shared signals are not independent votes,
  accuracy is not a calibrated current up probability, and no best-row selection
  or smaller multiple-testing family is introduced by the benchmark focus.
- A verified two-benchmark input subset can use the existing research route;
  other targets remain insufficient in the fourteen-target declared family.
  Native ten-axis readiness and whole-system completion remain separate.
- H.4.1 asset/reserve growth and policy-rate changes cannot label a QE event.
  Keep TGA redistribution, reserve-management purchases, repos/emergency loans,
  reinvestment and QT cessation distinct. Official dated policy originals and
  episode-level independence are still needed for a QE likelihood model.
  Reference-page reading does not create historical training originals or rights.
- The first QE-driver fixture supplied only four-week endpoints; the unchanged
  weekly-gap guard correctly returned UNKNOWN. Supply all five weekly points
  in the fixture rather than weakening contiguous-change validation.
- Data-center readiness passed validate_inputs' DatetimeIndex into price_series,
  which expects original session/close dictionaries, falsely blocking a valid
  price packet. Pass the actual payload sessions and report two-benchmark input
  readiness separately from full fourteen-target coverage. All-null price arrays
  remain missing evidence; schema/rights/PIT/basis checks still precede readiness.
- A policy valid at a historical payload cutoff may already have expired at
  actual execution, including a same-session grace/weekend replay. Check actual
  policy validity before fitting or opening focus readiness. Keep the reviewed
  auxiliary forecast Markdown separate from the native A4/A3/A6 graph.
- QE-driver displays need distinct level/change units: an IORB level is percent
  while its displayed rate change is bp. Preserve both rather than applying
  the change-unit label to the level; bank/central-bank amount bases stay native.

### 2026-11-13 KST — Finish A4 independently of the optional A5 proposal

- Combined scope requests A5 even when its original request is missing. Count
  execution at the native consumer call. A blocked diagnostic with empty
  weights can be produced before that call or by the consumer itself.
- The combined cloud cycle required an A5 proposal for overall completion and
  read its replay clock even during A4-only work. Preserve that compatible
  combined path, but make the hosted scope default explicitly A4_ONLY. Skip
  the A5 packet/allocator and all portfolio files in that scope; retain previous
  proposal history. Scope selection does not enable learning or relax A4 gates.
- Report cycle scope separately from quantitative forecast availability. A
  computation containing insufficient/negative trials is not a qualified model
  or a completed fourteen-target backtest. Synthetic orchestration tests cannot
  supply real source, rights, PIT or durable-readback evidence.
- Latest Legacy history run43248966833 committed generation33 but was cancelled
  during its consumer/study phase. Diagnostic artifact13968236529 contains only
  quality.json (PARTIAL), not a completed study/execution. Its ZIP SHA256 is
  7b6dca742512f6f3e1740f72385e3d3b6c087efca537c6aa6386d24f9073dc4b.
  Do not reuse generation32's receipt. Legacy finalize_existing would recompute
  the retained FRED study, so it was not dispatched while that use is blocked.
- Rechecked the actual accepted request8d31ef17d17e1d5c at the real2026-11-12
  execution clock. Its session2026-11-11 was refused as REQUEST_SESSION_NOT_CURRENT
  for completed session2026-11-12. The new A4-only diagnostic kept DATA_BLOCKED,
  learning BLOCKED and A5 NOT_REQUESTED with zero portfolio files/provider calls
  or remote writes; it did not replay all original pairs or certify a new fit.

### 2026-11-12 KST — Native A4 handoff needs qualified current originals

- The mounted legacy consumer cache contains SPY/QQQ for two of the fourteen
  A4 targets, both ending2026-07-02; GLD ends2026-03-20. Missing cache keys are
  not global Source absence, and recent filesystem times do not renew sessions,
  supplier rights or original row availability. No price recollection occurred.
- Generated the existing normalizer's actual1,507-session NYSE calendar through
  2026-11-11 and validated its hash with the native reader. DST, the July3
  holiday and the2025 Thanksgiving early close passed. A valid calendar alone
  does not supply500 breadth symbols, eight ready axes or the required credit
  and volatility originals.
- Package an explicitly pinned current normalizer result through the existing
  A4 reader, not a new indicator model. Recheck member/row-lineage/calendar/code
  hashes and native readiness before writing; preserve FREE_PROXY and all
  original row clocks. Write request.sha256 last, so an interrupted preparation
  has no usable commit marker. Hashes and local preparation never grant rights,
  Source/PIT or learning admission; upstream qualification remains required.
- The existing hosted workflow may prepare the independently pinned native
  result after restore, but defaults off. Set its attempted root before replay,
  propagate failed native preparation through the final gate, and never fall
  back to the restored request. No source pin or learning flag was activated.
- The two grounded license folders remain empty; the separately verified
  three-document Alpaca archive still has no new account-purpose training or
  long-retention evidence. FRED's current official terms retain their explicit
  software/ML restriction; do not train on old FRED cache bytes or create an
  affirmative learning policy from these missing records. Current account
  contract details were requested while offline connection work continued.
- BLS's official archive and public-domain policy are visible through the web
  reader, but four bounded direct HTML preflights (policy plus three dated
  releases) returned403. Record the raw-byte access failure separately from
  data-use rights; do not substitute rendered text for original bytes, retry
  around the refusal, or call these samples verified historical/PIT inputs.
  This does not change the working BLS API captures or create a new collector.

### 2026-11-12 — Revalidate native A4 handoff after accepted master advances

- PR760 head0d68ba082d passed236/236 protected checks in3905.69s, but accepted
  master advanced toceba0bc685 through independent A5 PR759 during that run.
  Preserve both lesson sections and accepted A5 bytes through normal merge;
  unchanged A4 runtime bytes do not make the old head a final merge approval.
- Recheck the aligned exact head, review threads and protected CI. This is
  source alignment only, never an A3/A5 execution or a qualified data/model run.
- Aligned head004517241 run43213702855/job131167476443 hit its90-minute
  execution cap after229/236 scripts passed; no assertion failure was logged.
  Cancellation occurred in catchup-price-capture, so the remaining seven are
  unverified, not passes. Preserve the annotations and cancelled attempt.
  An attempted120-minute cap retained the test commands but was later rejected
  by frozen publication (see correction below). A timeout is never a full pass.
- The local Windows workflow smoke passed its112 embedded cases, then failed
  a separate existing operating-capture path assertion (`/` versus `\\`). Do
  not call that invocation passed or mix an unrelated path repair into A4.
  The same smoke passed in the cancelled Linux run before its time cap;
  retain the failure and require the new full hosted result.
- Accepted master then advanced to7d92b821ff via independent ER PR761.
  Resolve only the shared lesson append conflict, preserve accepted ER bytes,
  and keep these alignment notes beside the A4 entry rather than the shared
  append boundary. Recheck the resolved exact head before publication.
- Stop only the superseded side-effect-free PR run43228490855 for this
  required conflict resolution; retain that attempt separately from the
  earlier90-minute timeout. Never apply this retry to a transactional daily
  or paper workflow, and never count an interrupted check as a pass.
- After that stop made logs available, e17's run showed a real P0-4 inventory
  failure at14:12UTC. The runner deferred failure details until its final
  summary, so incomplete step metadata was not evidence of no failing tests.
  Local reproduction4.845s identified post_publication_protected_delta for
  .github/workflows/pr_validation.yml: the cap edit violated its frozen byte
  contract despite parsed-YAML equivalence elsewhere. Restore accepted workflow
  bytes exactly; preserve pins/tests and both failed/superseded attempts.
  Stop the known-bad ebf prior-head ordinary CI43239703767 before replacement,
  then require focused P0-4 replay and a fresh complete exact-head CI.

### 2026-11-12 KST — A4 condition explanations do not complete return prediction

- Scheduled run43146534856/job130945549357 at accepted531a872f captured19
  originals/68,116 rows and published its index; all three artifact ZIP hashes
  and Drive execution/catalog/request/report bytes were checked. Witness
  9bae766fa087673172b8f924aa607f333443aad85a0b316676d69f2677f80ffc was stored
  and read back. Original pairs were not independently replayed by this witness.
  Native risk still lacks operands; legacy daily failure is separately
  STALE_SUCCESS_NOT_CURRENT_REPORT. No rerun, learning or A3/A5 execution occurred.
- The examined ETF265/116 Drive folder contains summary matrices and blocked
  research evidence, not a qualified daily-price bundle. This bounded search
  does not prove absence across Drive. Capture consent, a successful API and
  public product docs do not establish supplier licensing or historical PIT.
- Fixed observations can explain funding, balances, growth and discount-rate
  pressure, including contrary directions and gaps. Such explanations must not
  fill horizon return directions, manufacture independent signals, lower native
  readiness, backdate current histories or assert successful training.
- The first159-case aggregate found the new diagnosis files missing from the
  cross-platform byte-identity closure. Add both to its LF checkout rules and
  explicit round-trip test; do not weaken the closure comparison or drop it.
- Actual-input review then found the draft bank explanation omitted falling
  cash assets while deposits and loans rose. Retain all four quantities and
  use expansion/contraction labels, not inferred credit/funding easing. Labor
  and dollar directions also need their own vocabulary. A clean code review
  does not replace checking the financial meaning against actual inputs.
- The current Lake Reader subsequently reverified generation32,1,157 datasets
  (1,155 COLLECTED/two COVERAGE_GAP), historical pack dependencies and linked
  report hashes in1,076.598s. Stored/read-back proof
  b959f6383a57dfb1cface31a72d846076e7664300db3f92fb9e977708f7c2fff
  confirms bytes and PARTIAL_COVERAGE, not learning rights, PIT or a new fit.
- The original three-document account-rights archive was located and its
  current connector ZIP bytes matched retained archive1337e9f1; every member
  hash passed. It contains general terms, API FAQ and a consent audit explicitly
  retaining UNKNOWN supplier rights. The separate scoped SPY665 working-copy
  review is not a blanket A4 training, perpetual-retention or commercial grant.
  Preserve the human hold on unverified new price training/distribution.
- Empty indexed folder searches were contradicted by direct folder fetch.
  Two bounded raw CLIcopyto attempts failed UNCLASSIFIED; do not infer quota,
  account denial or a license conclusion. Connector bytes plus the retained
  hash-bound ZIP resolved the read without another download. Missing PDF text
  tooling was handled by reviewing all four rendered pages; no source changed.

- Parquet top-level field indices are physical column indices only when the
  whole schema is flat. Reject even unprojected nested/extension fields before
  computing projected footer budgets; otherwise an earlier struct can hide a
  selected column's true decoded size. Keep optional21 label-column absence
  explicit None/UNKNOWN in supplied binding records, with63/126 labels strict.

- Stock-leader input binding is a local, untested WIP checkpoint while stock
  review fixes take priority. Keep immutable V1/252 contracts unchanged and
  distinguish exact supplied cohort metadata from Source/PIT authentication.
  The public price Reader supports training; financial component reads remain
  research-only, so never alias price authority into financial training. Retain
  unlabelled current prediction rows and separate maturity from training eligibility.
- A metadata-only CLI must branch before optional U0 path resolution. Bound the
  projected Parquet footer before table allocation and decode the same hashed
  buffer. Keep the actual completed NYSE session, per-feature close/availability,
  full as-of denominator and latest unlabelled rows; regenerated report clocks,
  role labels and matching hashes do not grant financial training admission.
- Optional21-session warning fields remain explicit UNKNOWN in the fixed hash;
  never make them a new63/126 selection gate. Date/horizon sector-neutral labels
  also inherit their complete peers' latest actual availability, while every
  original per-row clock remains unchanged. A Parquet dictionary page's encoded
  size does not bound expanded strings: keep dictionaries, bound value lengths
  and decoded expansion before pandas conversion. Preserve the earlier R1 scope.
- A reviewed healthy-winner RISK_EXIT must replay all existing ceilings, not
  only gross/direct caps. Share the native factor over the original current
  book, verified ETF look-through and risk groups; require exactly old*factor.
  Missing review/holdings, a book within its limits or excessive liquidation
  remain blocked. A new entry failure alone never authorizes a winner trim.
- The initial synthetic ETF trim fixture omitted its reviewed class risk
  multiplier; native scoring correctly refused it. Declare that fixture value,
  preserve the failed run, and keep missing/nonfinite live risk inputs blocking.

- Multiple typed exits into one replacement must sum their released weights
  before applying the shared hard-cap constraints in both comparison arms.
  An exited or already eliminated row has zero capacity and cannot veto another
  candidate through pair correlation. Preserve the active incumbent conflicts.
- Keep UNKNOWN stub fields consistent with registered rows through admitted
  history and actual publication/readback; initialize absent signals and lag
  deltas to None instead of allowing a later history lookup to raise KeyError.
- The first covariance regression supplied NumPy scalars where the native JSON
  number contract requires Python int/float. Correct that fixture conversion;
  retain its failed run and do not widen the production finite-number guard.

- A public stock opt-in consumer must use the same scoped readiness contract
  as its native allocator, preserve UNKNOWN/global-incomplete output, and compare
  only verified MODEL allocation weights/cash. Previous proposal weights are
  not incumbents; Actual/Paper/ApprovedTarget remain separate. Attest the public
  adapter and every newly consumed A4 implementation-identity/helper operand,
  and run the existing public suite in the dedicated normal/-O contract job.

- A verified MODEL helper is insufficient when its public board/CLI drops the
  externally reviewed policy. Preserve canonical-state replay and transport the
  separately hash-pinned policy; neither its hash nor task preparation grants
  Source, economic or book authority.
- Event cadence follows first confirmed material meaning, not the cluster's
  original rumour time or a later duplicate's collection time. Check joint
  replacement transitions and both final allocation arms with native sector/
  theme concentration; isolated passing swaps need not pass together. Keep
  direct ETF vehicle caps alongside constituent caps, blocking an over-limit
  incumbent for reviewed action rather than silently normalizing it away.

## 2026-11-09 - Separate A5 preparation from economic admission

- Missing actual/approved account state must not masquerade as a missing model
  research input. Scope only exact canonical account-source reasons; keep all
  unknown, data/PIT/G0/freshness and candidate-domain failures blocking. A global
  thesis or model-allowed flag is not per-candidate A3/ER evidence.
- Original A3 packet/result replay and A4 native request/report parity can prepare
  a proposal task without authenticating current A3/economic admission. Keep
  dispatch and writes false. Batch/performance receipt counts are not current
  input/axis readiness; consume the actual original native artifacts.
- The Main sparse checkout omitted the tracked A4 request contract. Preserve the
  failed fixture runs and hydrate only its exact approved Git blob, without
  changing sparse settings or weakening the original loader. Preserve the bound
  original cutoff spelling when comparing canonical reports (Z versus +00:00).

## 2026-11-08 - Share model inputs without duplicating sources

- A model/version/config change does not require another provider collection.
  Bind separate model metadata to the same exact Reader generation, rows and
  decision cutoff. Keep the qualified application consumer ID unchanged.
- Stored input metadata is a locator, never Source trust or current freshness.
  Replay validates the original Reader again; a new decision needs a new cutoff.
- A requested date outside a verified slice is not a proven provider gap. Expand
  the Reader first; unknown session coverage must not trigger duplicate capture.
- Initial synthetic validation used the Reader-reserved component name `missing`
  and imported a TestCase directly, unintentionally running its suite too. Rename
  the fixture and import its module; preserve the failure, keep the original guard.
- Independent review found duck-typed Reader substitution, detached genuine
  bundles and serialization-before-limit paths. Require the original Reader;
  compare manifest/receipts and stream row-set verification before reuse/write;
  preflight metadata and bound encoding before decoding or allocating results.
  The draft registered suite was interrupted for these corrections, not passed.
- Rehashing only a wrapper cutoff must not renew the original read. Bind wrapper
  dataset/generation/cutoff/application/requests and fixed false authority to the
  actual aggregate/component receipts. Windows isolated-test subprocesses need
  PYTHONUTF8=1 as well as PYTHONIOENCODING; preserve the cp949 harness failure.

## 2026-11-08 - Research freshness belongs to its original session

- Public research scores were hidden when legacy account quotes were absent
  or stale. Reuse the original score verifier and export its own source/model
  clocks; keep legacy price and accepted-portfolio gates separate.
- Compute expiry from the bound session's real close, never the build clock.
  During the next close's settlement buffer the selected session is still old;
  a rebuild must not extend it to another trading day. Verify holidays, early
  closes, DST and expiry while a browser tab stays open.
- A model hash identifies a model; it does not validate its predictive value or
  create ER, a full-universe ranking, independent holdings or performance.
- The legacy public wrapper passed on Python3.14 but mocked HTTPError cleanup
  printed unraisable ResourceWarnings despite warnings-as-errors and exit0.
  Preserve that caveat; a successful exit is not warning-free validation.

## 2026-10-31 - Sparse workflow closure includes deferred test file reads

- Long-history run41063456778/job124088724339 failed before Source/Drive
  access: the registered BindingTest read `tools/run_pr_validation.py`, which
  the workflow's sparse checkout omitted. Terminal evidence was288tests,
  one error and7skips; transport/namespace/collection steps6-10 were skipped.
  That failed run did not refresh financial or macro history.
- Importing all sparse suites did not exercise the deferred registry AST read.
  Execute that actual registered test in the isolated copied projection and
  prove failure when its runner file is removed. Keep credential scrubbing,
  socket denial and portable/POSIX macro checks; do not skip the failing gate.
- Add a consumed file to both sparse checkout and the workflow path filter.
  Preserve the existing producer's `event_name != 'push'` condition: publishing
  a code fix is not a collection grant, dispatch or transactional rerun.

## 2026-10-26 - Version enablement independently from a finite maintenance grant

- Archive exact revision1 policy bytes and bind revision2 to that actual parent
  hash. A policy-only enablement retains the roster, watch history, close buffer
  and null execution authorization; repository variable/private control/OWNER
  grant and every runtime gate remain separate. Preserve old revision1 test
  oracles as an immutable fixture, and independently validate actual revision2
  transition and missing-contract refusal before any remote I/O.
- Reuse actual selected private evidence rather than collecting rights or prices
  again. The MU preparation read back existing originals and six immutable
  evidence objects with provider0/dispatch0. Preserve the original108-record,
  40of40 spent family plus both full preparation reservations. A prior Windows
  venv redirector refusal preceded product imports/credentials/I/O; the corrected
  direct-base child required real-process timeout QA as well as static guards.
  Evidence preparation does not grant Source/PIT, portfolio or live authority.

## 2026-10-25 — Keep a fixed SPY capture in the existing spent family

- Hosted review found that real native-read runs retain typed title suffixes.
  Reconstructing every closed-parent title as a capture title made a fully
  settled family unusable. Pin each full historical display_title separately
  from its strict nonce, validate only the existing typed suffixes, and compare
  canonical metadata exactly. Preserve failed native-read costs in the parent;
  never omit those runs or turn them into successful price captures. Cover the
  actual three metadata shapes plus missing/unknown/changed title refusals.
- A new data genesis does not grant a new budget. The one-symbol 2024-03-01
  through 2026-10-23 profile must authenticate the closed historical run vector,
  unchanged shared journal prefix, owner/account binding and fresh finite grant.
  Unknown dispatches, missing accounting or pending outcomes stop execution;
  test fixtures and a local approved flag cannot close the real parent.
- Independent review caught two pre-I/O accounting gaps: count the current
  completed offline job against the scope's active-time allowance, and compare
  the complete workflow census with the nonce-filtered campaign history. Bind
  each final meter to both data genesis and shared prefix, and recheck settled
  checkpoint references against canonical run output on replay.
- The existing 262144-byte source guard also tests projected Windows CRLF.
  LF normalization alone passed the byte read but failed that unchanged oracle.
  Move the one shared group verifier mechanically into the existing collector,
  retain its public controller wrapper and controller globals, and rerun old
  recovery/174 and new scope tests; do not raise the cap or duplicate verifiers.
- Distinguish workflow POST acceptance from worker success in fixtures and
  operation. Fsync failure must precede POST; an uncertain POST keeps its one
  reservation; a failed worker still spends its measured costs. Correcting a
  synthetic response queue or an end-exclusive query expectation is not actual
  provider evidence. Owner-authorized manual dispatch remains within the same
  finite worker caps; the local fsync protocol is guaranteed by the host path.
- This is code/synthetic preparation only. Actual SPY coverage, provider rights,
  Source admission, Reader consumption and economic validation need their own
  current receipts. Preserve the old MU657 and frozen174 records unchanged.

## 2026-10-24 — Separate Source archives from Reader generation acceptance

- A capture checkpoint proves retained original/normalized bytes, not the Reader's
  identity, CA/lifecycle, rights and availability bindings. Reuse the existing
  archive verifier and preserve the raw/split distinction; do not relabel an
  update COMPLETE receipt as a consumed generation.
- First-observed complete readback can bound PIT_PROXY current research, but is
  not historical publication. Keep unknown clocks and supplier expiry unknown;
  bind derivation evidence before the manifest to avoid receipt/hash cycles.
- A real preparation branch needs an independently supplied Source trust anchor
  plus exact existing proof bytes; an evidence packet must not approve itself.
  Bind its original meter/checkpoint/account/capture window and code/config before
  typing rows. Real acceptance, storage publication, consumer ACK and economics
  remain NOT_RUN; VERIFIED strings and green synthetic tests grant none of them.
- Model reused transport defaults exactly: OwnerDrive.check defaults to folders,
  so file reads must explicitly pass folder=False. Fix Decimal precision,
  exponent, rounding and trap context together; precision alone inherits hidden
  caller state. Independent counterexamples caught both fixture blind spots.
- After #627 is protected and integrated, validate the same prepared fixture
  through its component API as well as read(): optional absent SPY may be
  reported locally, while a required missing benchmark must refuse the batch.
  That compatibility does not authenticate actual Source evidence. The strict
  real branch can be tested with injected synthetic trust; report that separately
  from an actual prepared/published generation or account-rights approval.
- Preserve the distinct supplier and research clocks, but constrain the Reader's
  effective expiry by both; a provenance-only rights expiry does not guard later
  reads. Untrusted DEFLATE corruption can raise zlib.error before evidence checks,
  so translate decoder errors into finite refusal at both verification layers.
## 2026-10-23 — Preserve typed SEC completion, reparse replacement and issuer clocks

- Successful checked ownership generations do not require a legacy Form4 signal.
  Form3/5, holdings and derivatives can have typed rows with zero legacy signals;
  preserve successful empty checks and CSV headers as well as source failures.
- Merge only hash/index/count-proved successful whole-accession replacements,
  including empty parses. Keeping an old v2 transaction absent from a shorter
  replacement corrupts scope counts. Failed/unproved reparses cannot delete it.
  A6 reproduced older inactive shards resurrecting a corrected/empty accession
  during a later unrelated batch. Carry hash-bound canonical scope/tombstones
  across generations; only the selected proved active reparse may replace them.
  Revoke current pointers before rejecting corrupt/missing prior scope proof.
  Apply the same version protection to the filing index: inactive cache clocks
  must not overwrite a corrected accession while transaction rows stay corrected.
- Keep the earliest issuer check for conservative expiry, but bind each filing
  acceptance and event clock to its corresponding checked issuer. Missing issuer
  proof blocks new intake. Immutable old MU requests retain their original
  conservative proof for historical readback only; no old manifest is rewritten
  or promoted to a new current-generation receipt.
- Unknown/missing/mixed 13F amendment types remain incomplete review and cannot
  replace a complete boundary or synthesize removals. Only explicit RESTATEMENT
  and NEW HOLDINGS types have replacement/additive semantics after lineage checks.

- Hosted followup reproduced pandas nullable numeric promotion rejecting real
  XML semantics. Compare exact finite numeric values while keeping booleans,
  nulls, strings and structure distinct; replay preserves original stored bytes.
- Exercise amendment consumption through the actual CLI with explicit parent
  accession; API-only positives miss absent command inputs. Retain the original
  13F accession separately from its latest revision across successive amendments.

## 2026-10-22 — Bind SEC research storage to current raw scope and preserve Native semantics

- Existing Main needs its original reader object alternate; missing Git parents
  are an object-access configuration failure, not absent H: access. Use the
  incumbent exclusive integration lease and preserve its original branch/sparse
  state. Do not create another checkout to hide that failure.
- A new MU submissions check changed accession0001568238-26-000003's accepted
  clock from historical2026-10-20T23:03:21Z to current2026-10-21T03:03:21Z.
  Preserve both source generations. Reparse retained original XML when filing
  metadata or parser identity changes; replace every old row of an attempted
  accession, including fewer-row/empty results. Accession-only resume can block
  permanently on old clocks. Bare legacy completion flags do not prove reuse.
- Bind each persisted event to its checked issuer/accession/form/document scope
  and reparse raw XML. Stable row IDs are document-local, never DataFrame-index
  based. Keep nulls, joint owners, codes, holdings, options and notes. P alone
  does not establish an open-market trade. One accession/security request must
  survive source-generation replay without another candidate or alert intent.
- Independent A6 caught an additive13F amendment branch overwriting failed
  parent-lineage eligibility, Form4 holdings labeled as transactions, unbound
  source membership, mismatched thesis references, and null report formatting.
  Keep incomplete snapshots from replacing complete boundaries. Pending A3
  filing references and locally stored Registry requests are not accepted full
  A3 assessments, canonical current pointers or investment authority.
- Exact-head A6 also reproduced a CLI prerequisite failure leaving an old
  current-success summary when identities were missing. Revoke current success
  before all prerequisite reads, including selected-accession and raw/identity
  reads, and persist a distinct consumer-prerequisite failure. A valid historic
  Registry is not evidence that the current attempted read succeeded.
- Windows write_text changes LF to CRLF. Frozen JSON replay must compare the
  same exact bytes: publish JSON bytes explicitly rather than weakening equality.
  Directory reads raise different OS exception subclasses; classify directory
  inputs before I/O. Native PowerShell seven-digit fractional clocks fail the
  existing six-digit exact bridge contract; supply actual Python-compatible
  clocks rather than relax it. One author future decision probe was discarded
  and rerun with the actual clock; it is not current-source evidence.
- Independent A6 found a verified amendment of pending intake still labeled as
  another discovery. Route it as FILING_CORRECTION_REASSESSMENT / A2 WATCH with
  its original request reference; do not fabricate an existing full thesis.
  Reject caller-supplied amendment parents on plain filings, including replay.
  Preserve the original and prove correction replay creates no extra intent.
- Product pages are not acquired fund returns. HFR/With/WhaleWisdom yielded
  documentation, PSH one fund's NAV and HedgeFollow a20-manager holdings-proxy
  screen. Observed access restrictions and missing comparable/cutoff-bound
  performance prevent admitting an automated ranking. Missing NAV must not
  globally block an independently eligible SEC filing research request.
- Full CI found four ManualFoundation errors after current A3/Registry extension:
  historical catalog positives were copying new HEAD bytes. Preserve the catalog
  hashes and production changed-byte refusal; use a separate bounded immutable
  two-file fixture only in temporary historical positive roots. Test current
  bytes/tamper and mandatory A6 pins; never refresh old catalog pins to green CI.
- The shared Drive read verified commit c5a1a025's catalog chain/packs (1153
  datasets), but its exact execution lookup refused
  execution_receipt_missing_or_ambiguous. This is storage evidence only, not a
  completed consumer cycle. Consume no macro/financial rows; do not replay a collector.

## 2026-10-18 — Isolate native readback after an unknown Drive CREATE

- SIP run39085031884 stopped at checkpoint76 after a Drive POST502 while
  opening response headers. Its302,101B unconfirmed storage remains charged.
  A connected search omitted even the directly readable known checkpoint;
  an empty result therefore cannot establish absence of the failed object.
- The dedicated native mode reuses RuntimeMeter and OwnerDrive, excludes
  provider calls and Drive writes, and requires a successful exact-file list
  positive control before one small parent/time-window list. OAuth refresh
  is separately metered credential maintenance, not a Drive CREATE.
- Unknown connector request/transfer costs cannot be treated as zero. Native
  execution requires a referenced OWNER transport-accounting record and keeps
  its own meter, dispatch and active-time reservation separate from capture.
  Its marked run stays visible to later capture history, which must stop until
  a separately reviewed exact recovery settles that read. No retry/admission,
  budget reset, protected deployment or market-data collection is authorized
  by a successful diagnostic.

## 2026-10-13 — Bound EODHD/FMP source-probe checkout (#605)

- Earnings Estimate Source Probe runs `38267566200` and `37183899304`
  were cancelled during full `actions/checkout@v4` under the 5-minute
  job limit. The first run's exact-master guard passed, but neither run
  reached provider GET; no controlled probe report/artifact was produced.
  Do not classify these as EODHD/FMP authentication or entitlement failures.
- Use a depth-one `blob:none` non-cone sparse checkout limited to `/tools/`
  and `/r1000_config.py`, with a 15-minute job limit. The original
  exact-head guard, selected-secret isolation, request/unit budget,
  concurrency group, read-only permissions and no durable source admission
  remain unchanged. Regression tests pin this exact checkout contract.
- Do not rerun cancelled run IDs as proof of the correction: old attempts
  use their original source revision. After a reviewed merge, dispatch a
  *new* exact-master, single-provider, bounded sample only with confirmed
  API-unit authorization. No full-universe, Drive, paper or broker mutation.

## 2026-10-12 — Close default CSV and reuse proof inputs (#593)

- Pin the repository defaults consumed by lifecycle and candidate-metadata
  proof cases even when most tests supply synthetic files. Pin every reusable
  catalog dependency hashed by the registered manual proof, including reference
  documents and test programs; an empty packet reuse selection does not omit
  those proof inputs. Fixed names survive deletion and complete hash rebinding.
- Fresh hashes still prepare work only: proofs NOT_RUN, no worker/completion
  or economic authority, and no accepted lifecycle or metadata byte mutation.

## 2026-10-12 — Preserve catalog and rejected-research history (#593)

- Pin broker audit data consumed by the registered challenger proof. When master
  adds a dynamically loaded cohort proof, include that actual test in A6 pins.
- Validate catalog header verification time and historical master SHA as well
  as row provenance. Rehashing cannot erase accepted do-not-repeat identities
  or their normalized matching descriptors; evidence updates and new rows remain
  possible, along with existing explicit coverage/semantic-change exceptions.
- Preparation remains NOT_RUN with no economic or execution authority.

## 2026-10-12 — Preserve ETF proof and manual provenance (#593)

- Pin the ETF universe whose existence the registered smoke proof consumes;
  stale packets and fully rebound omissions must refuse preparation.
- Issue declarations must equal their metadata references while source heads
  stay empty. Validate manifest verification clocks and historical master SHA
  before trusting any playbook, including fully rebound packets.
- These integrity checks permit preparation only, with proofs NOT_RUN and no
  worker completion, source admission, portfolio, broker or live authority.

## 2026-10-12 — Bind promotion proof evidence and declared PR groups (#593)

- Pin the canonical promotion evidence hashed by the registered accepted-publication
  proof; stale bytes and completely rebound omitted dependencies must fail closed.
- A grouped PR declaration must match both exact-head and metadata mapping keys.
  Removing a source from both mappings cannot silently shorten the declared group;
  retain the separate ISSUE contract with no fabricated source heads.
- These are preparation-only integrity guards. They grant no proof completion,
  source admission, promotion, portfolio, paper, broker or live authority.

## 2026-10-12 — Keep SEC proof schedules and accepted catalog identities pinned (#593)

- A registered SEC 13F test consumes the actual filing schedule JSON; hash-bind the
  schedule along with proof code, rejecting stale bytes and fully rebound omissions.
- A rehashed or empty reuse catalog cannot erase the independently reviewed 22
  historical entry identities. Keep the accepted baseline fixed while permitting
  independently reviewed metadata updates and additive new entries.
- These guards validate offline preparation only; they do not grant A6 completion,
  provider/source admission, portfolio execution, target, broker, or merge authority.

## 2026-10-11 — Bind proof modules and reuse implementation closure (#593)

- A registered test route can delegate to another test which imports research
  modules. Pin the actual candidate packet and registry implementations as
  mandatory A6 sources, retaining names after source deletion or hash rebinding.
- A reusable replay entrypoint also consumes NAV, weekly-price, execution-cost
  and reserve implementations. Bind their actual byte hashes in the existing
  catalog row and require the bounded local closure for both replay and its
  risk-grid subprocess wrapper, including unselected and renamed rows.
- Refresh source verification metadata from the checked snapshot without
  certifying economic results. Fresh hashes permit preparation only. Final
  Codex findings stop the merge gate even after scoped independent A6 CLEAN.

## 2026-10-11 — Keep proof packages and preflight boundaries fail closed (#593)

- Bind the complete local AutoLearning package consumed by registered proofs,
  including package initialization and sibling imports. Mandatory paths remain
  required after deletion or fully rebound dependency omission. Fresh hashes
  allow preparation only, never proof approval or economic execution.
- JSON decoding can exhaust recursion before schema validation. Return the
  existing structured input refusal at the CLI/API entrypoint, without raising
  recursion limits or exposing a traceback.
- An explicit output leaf needs directory ancestors. Refuse existing regular
  file ancestors while retaining valid existing files and prospective directories.

## 2026-10-11 — Reconstruct tracked test inputs in sparse CI (#593)

- Native proof pinning can include canonical tracked inputs outside CI's sparse
  checkout. A copy-only test fixture then fails before any assertion executes.
- Capture one checked-out Git commit and reconstruct absent tracked regular
  blobs only into temporary test fixtures. Preserve existing working-tree bytes;
  unavailable, untracked, symlink and non-blob inputs must fail, never skip.
- Production dependency existence and byte checks remain mandatory. Exercise
  stale-byte and fully rebound missing-pin refusal with the reconstructed input.
  A Native scoped CLEAN does not replace fresh required CI on the successor.

## 2026-10-11 — Bind non-Python subprocess proof entrypoints (#593)

- Python imports and repository read traces miss local programs passed to a
  subprocess and files read by embedded non-Python programs. The registered
  dashboard chain executes a Node child and inline Node reads of app.js and
  project-results.js; its Python consumer also reads the canonical promotion
  state. Bind every actual procedure and input, preserving canonical state bytes.
- Retain mandatory names after deletion and reject their omission even after
  every packet/catalog/playbook hash is rebound. Fresh binding permits offline
  preparation only; it does not invoke or approve the altered proof program.
- A scoped independent CLEAN is one gate. A later actual Codex finding stops
  the merge gate and requires fresh tests and reviews on the corrected HEAD.

## 2026-10-11 — Pin consumed proof inputs and reject future verification (#593)

- A proof entrypoint/import inventory also needs non-Python read inputs: workflow
  glob members, contract JSON, schemas and tracked fixture/evidence files. Retain
  mandatory paths when files are removed; bind newly consumed workflow members.
- Verify stale-byte and fully rebound omitted-pin refusal with actual API/CLI
  controls; a fresh byte binding prepares work and does not attest proof success.
- Parse verification clocks and compare them to one current UTC snapshot. Valid
  syntax is insufficient evidence of past verification; retain equal/past clocks
  and future expiry controls across selected and unselected catalog rows.

## 2026-10-11 — Resolved schema cycles need structured runtime refusal (#593)

- A valid metaschema and resolvable local pointer can still loop on one instance.
  Normalize RecursionError only at schema evaluation to the existing contract
  refusal; keep terminating recursion valid and do not raise recursion limits.
- Rebind canonical/dependency/packet hashes and exercise actual API/CLI in both
  optimization modes. A CI pass does not supersede an independent failing case.
- Preserve both sides of accepted lesson changes during master reconciliation;
  pin new proof helpers and embedded workflows consumed by registered tests.
- Pin the parent workflow read/compiled by a registered test as well as a new
  helper's workflow. A pinned entrypoint alone cannot bind its embedded source;
  verify old-byte and fully rebound omission refusal with fresh-binding controls.

## 2026-10-10 — Board lazy consumers and catalog/schema refusal boundaries (#593)

- Trace mandatory lazy imports as well as top-level imports. The Board's
  materializer executes during verification, so every Board consumer must pin
  it even when a successor Toolbox omits it. Refuse changed bytes with old pins;
  a freshly authorized dependency binding is preparation, not inherited proof.
- Validate verification timestamps and exact master identities for every
  canonical catalog row, including unselected rows. Complete hash rebinding
  cannot replace missing provenance. Preserve historical master evidence and
  timezone-aware clocks; normalize UTC conversion overflow and never claim
  current live review from syntax.
- Check both local canonical schemas and normalize SchemaError to structured
  BLOCKED_INPUT for API/CLI callers; invalid schema JSON is different from an
  invalid packet. Test the actual refusal under normal/-O with child optimization
  inherited. Preserve separate author/A6/Codex evidence and all authority gates.
- Metaschema checks do not resolve instance-time references. Catch the public
  Unresolvable family at iter_errors and use a Registry with no retrieval;
  missing pointers/anchors must refuse without traceback or external reads.
  Hash-rebound packet/scope negatives and valid local-reference positives
  need actual API/CLI coverage before a new exact-head review can be CLEAN.
- Reconcile current master in the existing released Main checkout. Keep both
  accepted shared-lesson blocks when resolving an append conflict; an older
  green CI or scoped CLEAN does not approve the reconciled source HEAD.

## 2026-10-11 — Bind conditional private retention to actual account and storage

- Owner consent and provider terms are distinct evidence. Twelve's current
  Individual Basic pricing includes internal non-display use; its US equities
  guide explicitly includes EOD/history from Basic without an additional license.
  Terms2.2/16 still restrict retention by subscription/provider conditions and
  require deletion on termination/expiry. Do not demand perpetual rights for a
  conditional research capture, or claim that conditional rights are perpetual.
- A live api_usage result must identify the selected individual plan and actual
  quota. Unknown plans/limits, auth/quota failures or an absent selected Secret
  stop capture; no account fallback. Do not retain the usage response body.
  Official SDK JSON fields are plan_category and plan_daily_limit. Strictly
  bound the known Basic quota signature; invented plan/daily_limit fixtures
  do not verify the real endpoint. Reject unexpected price-response fields.
- Reuse reviewed rclone OAuth validation/refresh without exposing configuration;
  verify the actual Drive user/sole owner, parent folders, sharing, contract hash,
  capacity and upload/readback before price capture. Service-account sharing is
  not equivalent to the requested sole-owner destination.
- A bounded four-symbol raw/splits history pack and its clean Drive restore can
  prove research-byte persistence. It cannot prove Russell membership, complete
  NYSE sessions, historical identity/PIT, Alpaca IEX concordance, an Immutable
  Reader generation, source admission or economics. Whole-cohort batches remain
  disabled until this pilot and the exact versioned cohort are independently
  verified. Vendor raw must never enter public Actions artifacts or output.

## 2026-10-11 — Use the provider instrument's segment MIC in strict probes

- Current Twelve AAPL/MSFT catalog and daily EOD sample use `XNGS`; generic
  older examples use operating MIC `XNAS`. Verify the instrument-specific MIC
  before filtering. Keep exact response MIC validation; do not accept aliases.
- Model a catalog that refuses the wrong MIC. A response echoing any requested
  MIC misses the failure. Current catalog identity does not certify historical
  identity, PIT, account entitlement or retained-data rights.

## 2026-10-11 — Model provider date boundaries in access probes

- Twelve's daily historical example excludes the date-only `end_date`; equal
  start/end dates can produce an empty query. Use the next date as the upper
  bound while still requiring the exact requested session in the response.
- A mock that returns a valid bar for any query misses this failure. Exercise
  the documented half-open range behavior. Keep runtime 400 causes, account
  entitlement, retained data rights and historical admission unverified.

## 2026-10-11 — Separate provider availability probes from historical admission

- Use the owner's exact GitHub Secret name (`TWELVE_API_KEY` here); an empty
  Native environment does not prove repository Secrets are missing.
- Validate a fixed one-bar response and earliest-date metadata without retaining
  prices or vendor error text. Stop on authentication, quota or redirect refusal;
  use one account and no retry to multiply access attempts.
- An advertised or reported ten-year span does not certify account-bound private
  retention, complete sessions, raw/split concordance, historical identity or PIT.
  A Draft workflow cannot replace reviewed-master execution or independent A6.

## 2026-10-10 — Frozen Stage A/B receipt capacity and consumer evidence (#595)

- A valid source contract can produce an oversized phase receipt. Reserve the
  consumer's unchanged byte/node limits before callbacks or evidence writes,
  including maximum legal sink ID lengths and JSON-escaped caller identities.
  An outer partition cap alone cannot guarantee verifiable output capacity.
- Budget immutable retained evidence per phase, as the producer snapshots do.
  Fresh IDs per save are valid without content deduplication. Recheck every
  prior physical snapshot at the end so later reads cannot mask its mutation;
  report the bounded retained-memory allowance separately from archive size.
- Equal price/source hashes and Git HEAD cannot authenticate all native reads.
  ConsumerView is a trusted API, not an OS/network sandbox; undeclared external
  reads and executed module bytes remain unverified. Byte PASS never grants
  fairness, G0, economic readiness or A1 source admission.
- Normalize timezone conversion overflow to a finite clock refusal. Keep author
  regressions separate from independent exact-head A6 and final PR review;
  later reproducible findings supersede a prior scoped CLEAN result.

## 2026-10-10 — Manual review anchors and proof pins need complete scope (#593)

- A packet/manifest rehash proves consistency, not adoption. Preserve immutable
  semantic content for every accepted retained playbook version, including
  successors; deleting history cannot reset the reviewed baseline. Capture a
  separately reviewed anchor before adoption. Explicit successor preparation
  covers only the selected playbook and never approves an unselected proposal.
- Validate canonical JSON object roots before field access. Malformed roots
  must return structured BLOCKED_INPUT, including under Python optimization.
- Pin actual mandatory consumers, not only their entrypoint: Board mission,
  configuration/requirements/schema inputs; A1 Reader imports/default registry;
  A6 fixed registered test programs and their local program helpers. Keep fixed
  pins even when mutable Toolbox/manifest declarations remove them. A changed
  proof program invalidates its old packet just as a changed operating contract
  does. Review consumed-input inventory changes with the proof procedure.
- Independent QA must derive attacks from every claimed validation target and
  actual consumer path. Large test counts and normal/-O PASS do not close a
  missing boundary; exercise fully rebound hashes, selected/unselected rows,
  omitted pins and actual CLI behavior. Record reusable lessons in this ledger,
  not only PR comments. Review receipts remain NOT_RUN/RESEARCH_ONLY preparation;
  no source admission, economic, Fullrun or trading authority follows.

## 2026-10-09 — Manual pinning is preparation, not execution authority

- Bind the recurring playbook version/hash, actual dependency bytes, base,
  owner, files and proof in one task envelope. A new model/computer does not
  change domain authority. Matching supplied JSON/hash alone neither verifies
  human approval nor creates an A0 completed-task receipt.
- The canonical reuse catalog records PR heads separately from Issue
  requirements: #505/#510/#516/#526/#531 are Issues, not PRs. Reuse only the
  named current capability; a merged guard or reference index is not complete
  source admission, calibrated economics or actual execution.
- Resolve failed-research IDs in the existing do-not-repeat registry. Keep
  superseded/manual/catalog records historical; version and recheck only the
  affected Process/Toolbox/Proof dependency. See MANUAL_FOUNDATION_V1.md.

## 2026-10-03 — Workflow paths need complete admission evidence (#556)

- Authenticated review of `9de5aede` found four defects despite Linux232/232
  and rollback-specific QA. Separate frozen-source probes reproduced valid
  no-op rejection, fresh manual queue absence, cache-only snapshot contamination
  after Drive overlay, and an interleaved-provider revision loss. Preserve prior
  test results but supersede whole-source acceptance when new evidence arrives.
- A no-op has a current planner and a historical accepted collector producer.
  Verify the zero-selection plan against actual accepted parent bytes, bound
  output hashes, complete queue state and current planner run identity. Do not
  waive producer/hash checks from status or a zero-count hint alone.
- Manual requests require a queue selecting only requested tickers; subsequent
  canonical planning must preserve verified counters even when the manual
  checkpoint has no canonical-universe metadata. Testing that transition caught
  an additional count-reset path during correction.
- Drive `copy` overlays leave destination-only snapshots. Configured Drive
  restore must synchronize the local archive, check content and stop after any
  required transfer failure. Gate publication and downstream prerequisites on
  successful restoration; the supported cache-only path applies without Drive.
- The independent real-rclone local-alias fixture showed that strict `copyto`
  alone may skip stale bound components with equal size and modification time.
  The verifier safely rejected that restored signal hash, but valid restoration
  failed. Apply `--checksum` to signals, summary and queue copies as well as the
  archive sync; synthetic transfer fixtures enforce those actual command flags.
- Select the latest revision boundary within the current provider. Retain
  latest-null/identity/tie rejection and whole-archive integrity checks so this
  correction cannot search backward for a favorable value or ignore corruption.
- Correction QA on `c1781a3f` truncated the same ticker from checkpoint and
  queue, rebound their output hashes, and still published against a canonical
  CSV containing that ticker. Mutual equality is not completeness. Bind the
  actual current canonical CSV/hash/full ticker set and all declared counts to
  the trusted workflow expected count. Preserve legitimate current-universe
  changes rather than requiring the accepted parent's ticker set.
- A real same-logical-run retry with a pre-mutation collector exception left
  the prior accepted transaction hash-valid, so its manifest remained publishable.
  Transaction validity cannot prove this attempt's prerequisite succeeded.
  The workflow separately requires collector-step success when collection is
  required; only a verified no-op may skip collection. Real exception/replay
  and actual workflow-condition controls cover this boundary.
- Source correction and local fixtures do not repair durable state or authorize
  financial execution. New-head QA, CI, authenticated review and merge gates
  remain required; no stale head supplies final acceptance.

## 2026-10-03 — A rollback marker is a repair boundary, not restart proof (#556)

- Exact-head hosted review of `8c5ab318` identified that a rolled-back marker
  bypassed transaction binding and let the planner rewrite unverified state.
  Actual signal/summary replacement failures reproduced the bypass.
- The shared entry guard now rejects rollback before planning, vendor collection,
  acknowledgement or another transaction. Repeated attempts retain all existing
  bytes; manifests remain non-publishable. No automatic repair clears the marker.
- A committed label alone cannot repair damaged payloads. Restore the complete
  accepted generation through an explicitly verified repair and validate every
  required transaction binding before admission. Source tests do not authorize
  runtime repair or durable publication.
- Independent correction QA also reproduced count advancement when checkpoint
  and archive lived in different directories. The acknowledgement utility now
  requires an explicit archive root and checks its marker as well as the
  checkpoint parent's marker before preparing or writing bytes. Infer neither
  transaction scope nor success from a checkpoint's parent directory alone.

## 2026-10-03 — A planning parent hash does not prove preserved collection state

- PR #556's committed-parent IDs/hashes alone admitted a planned checkpoint
  whose selection count advanced from 1 to 99 without a collection commit.
  Preserve the actual accepted checkpoint bytes, recompute their bound hash,
  and compare collection acknowledgement/count/time before consuming a plan.
  Newly introduced tickers require zero selections and no previous clock.
- Repeated plans retain one accepted generation. Drop the embedded planning
  parent on the next collector acknowledgement so later checkpoints do not
  recursively embed older state. Missing or malformed proof blocks reuse.
- Native Windows file fsync needs a writable descriptor. Synthetic Windows
  fault probes cover abrupt process death with POSIX directory fsync mocked;
  real directory durability and SIGKILL remain Linux CI responsibilities.
- A sparse worktree created with --no-checkout has no populated index yet.
  Initialize it before merging; otherwise automatic stashing can interpret
  the absent files as deletions. Keep bulky archived outputs out of a source
  checkout and preserve all unrelated user work.

## 2026-10-03 — Every publication and cache restore must carry complete transaction proof

- Independent QA on #556 head0c9b369 reproduced acceptance of V1/unknown/missing
  transaction schemas without a final marker, and corrupted signals after all
  binding hashes were omitted. Require the supported V2 schema, matching final
  marker, snapshot/signals hashes and acknowledged checkpoint/queue hashes.
  Apply mandatory hash validation in both restart and publication readers.
- Check acknowledgement evidence in both summary and checkpoint. A summary
  changed to disabled must not waive hashes for an acknowledged checkpoint or
  downgrade transaction-required state; reject that status contradiction.
- The workflow declared cache-only operation but omitted the summary/queue from
  both cache path lists. The stricter restart reader correctly rejected that
  partial restore. Retain those two evidence files and exercise an offline copy
  of the actual cache save/restore paths followed by the native planner.
- Missing historical proof remains blocked; a compatibility fallback must not
  silently turn unavailable evidence into a verified durable transaction.

## 2026-10-03 — Separate safe access from row-local expiry (#560 R3)

- Immutable provenance preflight must use only valid ID/hash and eligible
  availability/collection clocks. Expiry, optional fields and cross-reference
  ordering remain row-local checks; they must not conceal decoded nested-ID
  conflicts. Future or malformed access clocks still permit zero reads.
- Cover early metadata errors across packet/result roles, conflict locations,
  both input orders and future boundaries. Preserve once-per-identity work,
  verified immutable cached views and every closed economic/reuse authority.

## 2026-10-03 — Bound traversal and seal cached evidence (#560 R2)

- A decode cache alone does not bound repeated nested traversal. Memoize full
  packet/dependency preflight by exact immutable identity, including failures;
  measure actual node visits and one-time sealing on large shared artifacts.
- Gate nested bytes/cache access against both packet as_of and batch cutoff.
  Register syntactically valid descriptor conflicts without resolving future
  evidence, and do not let a future context suppress a later eligible context.
- Retain immutable JSON views sealed once after strict byte/hash decoding.
  Caller mutation or exported copies must not change byte-bound semantics;
  repeated cache hits must not copy, decode, seal or rehash large objects.
  Default A3 results and closed economic/reuse authority remain unchanged.

## 2026-10-03 — Bound artifact work across every validation phase (#560)

- Charge every returned byte buffer before blob/type/hash rejection; memoize
  bounded provider, type, size, hash and decode failures per immutable identity.
  A fresh invocation retries. Failure caches must retain no private provider
  text or tracebacks holding large objects.
- Register nested identities from time-eligible decoded packets/dependencies
  before row-local asset or dependency validation. An earlier bad dependency
  must not conceal a later immutable-ID conflict; future-collected references
  remain unresolved.
- Share a raw-byte-verified strict decode cache through downstream A3 replay.
  Test actual parse/hash work, raw-reference tracking and both conflict orders,
  not only provider call counts. A reference pass still grants no reuse or A5
  economic authority.

## 2026-10-02 — Reconcile current reference-index evidence before integration (#560)

- The current PR head already contains immutable-ID preflight and per-invocation
  JSON decode caching. Reproduce current behavior before treating an unresolved
  review thread as an unimplemented finding; review status and code status differ.
- Integrating current master conflicts only in this append-only lesson ledger.
  Preserve both the registry lessons and the migration/recovery lessons. Keep
  reference and reuse authority closed; source integration grants no A5 approval.

## 2026-09-30 — Preflight immutable IDs and cache JSON outcomes (#560)

- Register all syntactically valid supplied packet/result ID-hash pairs before
  row-local metadata validation; an invalid timestamp or missing field must not
  hide a batch-level immutable identity conflict.
- Cache both decoded objects and bounded decode-failure reasons per invocation.
  A resolved-byte cache alone permits repeated parsing of the same malformed
  blob; preserve per-row read tracking on cache hits. Regression tests reproduce
  both findings and cover packet/result cross-role conflicts and input ordering.
- Native Python 3.12 focused/integrated tests and quick smoke pass. The broader
  smoke runner cannot pass in this environment without numpy/pandas; do not
  report focused validation as full repository CI or exact-head review.

## 2026-09-29 — A3 reference replay is not current or economic authority (#516)

- Reuse the existing A3 validator to bind saved results to exact packet and
  upstream bytes. Keep raw artifact SHA-256 distinct from semantic packet hash;
  canonical comparison must not equate false with numeric zero.
- A consistent supplied bundle does not authenticate an independent reviewer,
  current-pointer selection, domain applicability or freshness. Keep A5 and
  reuse authority closed until the existing A0/A6 and economic gates pass.
- Preserve identifiable rejected candidates. Do not silently pick one of
  duplicate security rows or conflicting immutable artifact identities.
- Expiry, catalyst/collection failures and outcome maturity need their own
  checks; an unexpired caller declaration is not CURRENT. No new scheduler,
  receipt store, scoring rule or protected runner change is needed here.
- See docs/CANDIDATE_REGISTRY_V1_REFERENCE_INDEX.md for the bounded contract.

## 2026-09-30 — Immutable publication may lead mutable aliases (#563 P1 C/D)

- Publication is not atomic across immutable heads and mutable aliases. Recovery
  must first bind a mutable paper alias to the exact physically verified
  immutable snapshot it represents, then prove the selected terminal descends
  from that alias. The original six-head migration chain remains a required
  prefix, and aliases older than the migration snapshot remain invalid.
- Risk-outcome recovery follows the same rule: mutable archive bytes may match
  any physically verified predecessor in the accepted linear lineage, or the
  exact embedded quarantined predecessor of the migration root. Arbitrary stale,
  forked, orphaned, disconnected, or byte-divergent aliases remain fail-closed.
- This is repository verification/recovery logic only. It does not authorize a
  Drive write, migration dispatch, paper/broker mutation, or economic action.

## 2026-09-30 — Migration recovery must separate producer from verifier (#563)

- Exact-head Codex review found that a committed migration root could not be
  verified after master advanced: reconstruction used the current verifier SHA
  as the original preflight producer SHA. Preserve the producer in the immutable
  manifest, reconstruct with that producer, and attest the current verifier
  separately in a versioned receipt. First-build authorization still requires
  producer and exact current master to match.
- A later ordinary daily run may legitimately advance both mutable paper and
  risk-outcome aliases. Recover the original six-head paper prefix from the
  immutable head chain and the original legacy bytes from the migration
  manifest. Verify current aliases against the descendant paper and accepted
  outcome chains; do not require mutable aliases to remain at migration time.
- Existing accepted namespaces may contain a linear descendant chain, so a
  verify-only rerun must validate the whole chain and retain the original root.
  Missing ancestors, divergent aliases, or payload-only heads still fail closed.
  This repository correction does not authorize a Drive write or migration run.

## 2026-09-30 — Legacy outcome repair must preserve original evidence (#509)

- Bash clears `errexit` inside command substitution on common runners. A
  `BEFORE="$(discover)"` call can otherwise treat a failed Drive listing as an
  empty namespace after a later successful command. Check each authoritative
  `rclone lsf` status explicitly inside the function, and test the command
  substitution path with an unreadable synthetic remote.
- A quarantined migration root is lineage repair only. Preserve the allowlisted
  summary/event bytes and exact preflight/verifier/selection receipts inside its
  manifest; the accepted-head manager intentionally allows only its existing
  three-file bundle. Recompute the receipt and reconstruct the entire manifest
  on readback rather than trusting a saved READY label or newly computed run ID.
- Keep the legacy outcome date distinct from the dispatch session; an empty
  migration root must not claim that missing paper sessions were completed.
- Drive has no cross-file compare-and-swap here. Reuse the daily concurrency
  group, re-list before payload writes and immediately before the manifest-last
  commit, and reject incomplete/divergent namespaces. An interrupted payload
  upload requires separate recovery; a blind rerun must not create another root.
  T5 live audit must confirm that all authorized writers honor the shared lock.
- Local verification uses temporary synthetic paper chains, denied socket
  connections, and stubbed persistence commands. This is no evidence of current
  Drive readiness. Lane A, fresh exact-head A6/final Codex R3 and a new T5 live
  audit/user approval remain separate gates; no migration was executed.

## 2026-09-28 — Partial readiness is not global promotion authority (#538)

- PIT membership, universe breadth and comparison-baseline integrity prove only
  their own prerequisites. Emit `pit_evidence_eligible`,
  `universe_breadth_gate_pass`, `eligible_as_comparison_baseline` and
  `baseline_integrity_ready`; keep production promotion/mutation false.
- Migrate both full-rebuild artifact routing predicates and data readiness in
  the same change. Never alias an old promotion field to a true scoped pass;
  a present legacy audit without the scoped field must fail closed.
- A technically usable control can miss the mission (Main 21%/-30%,
  Concentrated 32%/-35%). Preserve nested broker source-validity contracts,
  but do not label the baseline itself production-valid or promotion-eligible.
- Regression checks for these boundaries must remain active under Python `-O`.
  Workflow checks execute only extracted read-only predicates on temporary
  fixtures; no fullrun, dispatch, Drive or economic mutation is required.

## 2026-09-27 — SEC coverage gaps and issuer lifecycle identity

- Latest directly read durable execution `30392ac5bd890ab273deed4aeccc82a9ec6330c5015ee890aeb3b3c5767174b7` binds catalog `ec25a042c07cddc18bafdc6a8d7e89384731d69510eeda037ac084a83b7f9487`; its quality report is PARTIAL with two SEC HTTP 404s and HOLX without a current CIK match. NFCI no longer appears in its provider failures; historical PIT remains false.
- Preserve prior SEC mapping only as a verified historical collection identity. Explicit source-role hashes prevent raw-object ordering from becoming a permanent contract; legacy recovery requires a known producer and byte-validated cohort and mapping.
- A Companyfacts 404 with valid same-CIK submissions is an archived coverage gap, never financial facts or current eligibility. Keep current-mapped and history-retained issuer counts separate and fail the selector gate while lifecycle or source coverage remains open.
- A consumer admission guard must not prevent the collector from rebuilding a valid price prefix after a transient stale state. Internal lineage recovery may read verified old bytes, while ordinary readers remain blocked until a fresh provider response succeeds.
- Every producer and workflow reader of cohort/mapping raw objects must use the same source-role contract. Persist historical mapping source hashes across generations and scan the verified legacy chain at migration; the latest mapping alone cannot retain a ticker that disappeared earlier.

## 2026-09-27 — A0 completion evidence must cover output bytes and causal time

- A receipt cannot certify an output collected at or after the receipt was created. Require each output to follow its causal inputs and finish collection strictly before the receipt is issued.
- Bind runtime, focused-test and CI evidence identities to the output roles and SHA-256 values as well as task/input/dependency/code identity. Changing output bytes and their descriptor must invalidate prior evidence.
- Keep the canonical feature map's identity formula aligned with the verifier so a receipt producer cannot generate systematically rejected evidence.
- Runtime, focused-test and CI evidence must be available after the final output collection and before the completion receipt is created; bind that availability to its identity.
- Output SHA-256 alone cannot prevent expiry/path relabeling. Bind the full output descriptors to the evidence identity before reusing a receipt.
- Require output availability strictly after final causal input collection; equal timestamps do not prove event order.
- Review and attestation are PR-scoped, even when the code SHA is shared. Bind the repository/PR of each observation to the packet's independent scope.
- Merge and post-merge PASS evidence must carry the same packet PR scope; a shared commit SHA cannot complete a different PR's task.
- Read the complete current required-check policy and require every non-attestation check to pass; two hard-coded checks alone cannot represent a later branch-protection change.
- Bind that check set to an authenticated current ruleset observation, including app IDs, PR head and strict base freshness; a caller-supplied list alone can omit a new failing check.
- Evaluate `review_complete` after attestation even if listed in required checks; bind its PASS to the exact PR/head and required GitHub Actions app, so it cannot deadlock pre-attestation or borrow another app's result.
- Require the current check map to agree with the structured attestation PASS; an older PASS must not override a current FAIL for the same app/context.
- Python booleans are integers; an unresolved-finding count must be a real integer, so `False` cannot masquerade as zero at the review gate.

## 2026-09-27 — Exact A0 trust boundaries for merge, action and test evidence

- A truthy post-merge flag can mark a failed or previous merge DONE. Require structured PASS evidence bound to the observed merge SHA and current default-branch head; a trusted caller must obtain those facts from GitHub.
- An optional risk tier cannot make an unrecognized action safe. Keep explicit safe actions closed, escalate unknown and economic actions, and require repository governance for reversible writes.
- A PASS label and nonempty test/run ID do not bind evidence to its task. Scope runtime, focused-test and CI identities to the task key, complete input/dependency identity and exact code head before reusing a receipt.

## 2026-09-27 — Worker handoff metadata cannot become A0 authority

- A high confidence label and suggested next action are useful handoff metadata, not evidence. Keep A0 state transitions tied to independently checked artifact bytes, dependencies, tests, current-head CI/review and post-merge verification.
- Record whether AI was actually invoked and why in the existing completion receipt. CI waiting, hash comparison, dependency verification and state reduction require no AI call. T4/T5 and explicitly protected actions stop for human approval even if a worker labels them lower risk.

## 2026-09-27 — A0 receipt reuse must follow causality and current-head gates

- Extend the existing `completed_tasks` row instead of creating a second receipt store. Recompute source/input/dependency/config/model/parameter/code identity, read output bytes, and require receipt availability after every causal input. A matching but stale or conflicting receipt blocks reuse; a missing receipt remains an uncompleted READY proposal.
- Bind downstream dependency identity to upstream task keys and output hashes. A repeated CI run or receipt timestamp change with identical verified bytes must not invalidate downstream `SKIP_UNCHANGED`.
- A worker's success declaration, local hash, or V2 receipt cannot attest a PR. Current-head GitHub CI, clean review, zero unresolved findings, and `review_complete` remain independent gates. Keep the lifecycle reducer pure and leave specialist dispatch disabled so CI waits produce neither AI polling nor automated mutation.
- The A1/A2/A4/A6 eligibility bit is only a deterministic future dispatch candidate. No specialist runs, target/book writes, fullrun, production activation, or notification delivery follows from it.

## 2026-09-27 — Recompute mission verdicts from current numeric broker evidence

- WP-G01 findings A/B: the broker path alone does not certify metric mode or completion. Require the artifact itself to exist and declare completed/exact next-close mode with finite, non-boolean CAGR/MDD; never borrow missing status/mode from an account summary. Keep production validity separate from headline mission admission. Cross-surface regressions cover both portfolios and stale summaries; baseline regressions preserve admission for valid non-production-ready evidence.

- Mission thresholds are not enough by themselves: a headline pass also needs a current completed broker-ledger source; deprecated legacy weight metrics must never satisfy the mission.
- A/B comparison baselines must have their own completed finite broker replay. A stale official summary cannot stand in for missing baseline broker evidence or silently disable regression comparisons.
- Governance/activation queues use the canonical mission; only genuine search/challenger optimization paths may retain transitional PORTFOLIO_GOAL_TARGETS.

- The authoritative headline mission lives in `r1000_config.PORTFOLIO_MISSION_TARGETS`; transitional `PORTFOLIO_GOAL_TARGETS` remains challenger/search-only until #535.
- Stored `target_pass=true` and old declared target values are historical metadata, not current authority. Recompute from current broker CAGR/MDD and fail closed when numeric evidence is missing.
- Mission headline pass is distinct from PIT/window/Tier-2 promotion readiness. A mission pass must not imply production authorization.
- Portfolio Guard CLI target overrides are diagnostics only; they cannot replace the canonical mission verdict.
- A0 reports the canonical mission source separately from the legacy/interim operating gate.
- Reconstructed WP-G01 on master `1d95310009c784998e05afd51c242d5ad75bb211`. Preserve #550 Tier-1 registration without a runner delta or P0-4 pin/artifact changes. Passing broker fixtures must actually meet the mission (Main .36/-.24), not reuse the old .31 CAGR expectation.
- Mission consumers import the single canonical target; missing configuration must not silently fall back to duplicated local targets.
- Guard probes reproduced false mission passes for missing, infinite, and boolean drawdowns. Preserve missing mission metrics and reject nonfinite/boolean evidence; add boundary and invalid-metric regressions.

## 2026-09-23 — ALFRED pagination should raise throughput without relaxing integrity

- NFCI exceeded the legacy 20×10,000 observation pagination envelope.
- Raise only the per-request ALFRED page size to 50,000 while retaining MAX_PAGES=20, yielding a hard 1,000,000-row cap.
- Keep the 16 MiB response cap, stable count/offset checks, complete-pagination requirement, no redirects and credential-echo rejection unchanged.
- A larger bounded page is a transport H1 fix, not PIT certification or selector readiness.

## 2026-09-23 — Security-basis hashes must bind actual source bytes

- A syntactically valid corporate-action or ADR SHA string is not provenance.
- Every admitted basis row now carries an immutable source artifact ID and declared SHA-256; a trusted resolver returns actual bytes and the validator recomputes the digest.
- Corporate-action and ADR share-basis evidence are independently hash-bound. Missing/tampered bytes block only the affected security row.
- The CLI uses a content-addressed raw-artifact root; a missing resolver is a build-level failure.
- The default content-addressed resolver requires `source_artifact_id == SHA256:<source_sha256>`; a valid hash cannot be relabeled with an invented artifact ID.
- This repairs provenance only. It does not grant selector, target, order or portfolio authority.

## 2026-09-21 — Scenario research is not validated expected return

- A3 Bull/Base/Bear scenarios may express 12/24-month conditional outcomes and assumptions, but they must not carry unvalidated probabilities or be labeled statistical expected return.
- Only a separately reviewed, net-of-costs `WALK_FORWARD_VALIDATED` ER artifact may populate 1/3/6/12-month expected-return, benchmark-return, alpha and downside fields.
- A candidate packet is an evidence aggregator, not a new selector. Bind Methodology V1, Moat V2, market/valuation and source-graph artifacts by exact bytes/hash and identity.
- Company/securities require Moat V2 where competitive advantage is economically applicable; non-company underlyings may explicitly mark moat not applicable rather than receiving a neutral score.
- Missing validated ER means `SCENARIO_RESEARCH_COMPLETE`, not BUY_CONSIDERATION.
- Market snapshots must use a completed session and recompute 20/60/120/240D RS as log-relative return from disclosed asset/benchmark returns.
- Telegram/community V0 evidence is discovery-only with zero assessment/score contribution; assessment evidence requires independently corroborated V1/V2 source groups and raw-byte hash verification.
- Selector/portfolio/target/order authority remains zero.

## 2026-09-21 — Gold sets calibrate methodology; they are not recommendation lists

- A cross-market gold set is a bounded research calibration surface, not a hidden portfolio or approved universe.
- Include heterogeneous business models and explicit falsification/control cases so methodology quality can be tested, not merely confirmed.
- Preserve one shared Methodology V1 pillar contract while allowing sector/lifecycle interpretation adapters.
- Candidate priority is research sequencing only. Do not encode buy/sell/rank/target/weight/ER fields in the registry.
- Global peer snapshots and reviewed evidence must be built later; registry membership alone never confers moat, valuation or expected-return credit.
- Do not claim global ranking until U.S., Korea and multi-asset coverage flows through the same ER/downside competition.

## 2026-09-21 — Investment styles are lenses over canonical pillars, not additive alpha

- Do not add Buffett, Graham, O'Neil, Minervini, GARP, Greenblatt, etc. as separate weighted factors when they reuse the same ROIC, growth, valuation, revision or RS evidence.
- Compare every serious candidate on the same ten canonical pillars. Report absolute and peer-relative assessments separately; sector/lifecycle adapters change interpretation and evidence, never pillar weight.
- Keep named investment methods as explanatory lens views over those pillars. Lens agreement/disagreement is diagnostic and must not be summed into selector alpha.
- Pre-commercial biotech, financials, commodities and project businesses may use explicit stage/sector-adjusted economics, but missing universal pillars are not imputed or removed.
- Global industry peers are preferred where economically comparable. Small or lifecycle-specific peer sets remain visible as thin-peer diagnostics.
- Any future unequal pillar weights or method-consensus signal require preregistered PIT-safe purged walk-forward/OOS evidence. Current equal-pillar scores remain research-only.

## 2026-09-21 — Qualitative moat evidence needs a trusted evidence graph before alpha

- Existing `moat_proxy_score`, `moat_quality_blueprint_score`, manual overrides and financial quality factors are model/proxy surfaces; do not relabel them as reviewed evidence of durable competitive advantage.
- A qualitative packet cannot authorize its own clock. Require a caller-supplied trusted cutoff and bind every evidence row to the reviewed asset and issuer.
- A syntactically valid hash is not evidence integrity. Resolve immutable raw bytes and recompute SHA-256 before admission; missing or mismatched bytes fail closed.
- Freshness means current verification of the fact. Preserve publication/availability/verification/valid-through separately, and reject stale or expired evidence.
- Management-only support cannot establish a positive moat assessment. Require independent corroboration, reconcile SUPPORT/CHALLENGE direction with the assessment, and keep confidence separate from the unweighted research index.
- Current reviewed evidence is not historical PIT data. No selector or portfolio weight may use this layer before timestamped history and a preregistered purged walk-forward/OOS incremental-alpha test.
- Reuse an already registered generic smoke entrypoint for focused regression coverage; do not edit the frozen Tier-1 registry merely to register one research-only test.

## 2026-09-20 — Control-plane proposals need current identity, not old baseline labels

- Replace the board's May role/baseline authority with explicit A0–A8 contracts;
  mission and the existing temporary operating gate are separate fields.
- Queue creation is not task success. Exact reuse requires the five identity
  dimensions plus matching successful output bytes and fresh provenance. Include
  dependency results and context in identity; a changed receipt invalidates reuse.
  Also bind each downstream input role to the upstream output, not just its status.
  Result availability must follow every causal input collection time.
- Null data_as_of is diagnostic-only. Bind QA PASS to the actual artifacts it
  reviewed, not just a qa_report filename; changed/uncovered inputs block consumers.
  Dirty specialist/transitive code and untracked source bytes must invalidate reuse,
  even while the Git HEAD string remains unchanged.
- A6 must inspect failures read-only without waiting for failed upstream work to
  succeed. Peer dispatch, model calls and automatic promotion are absent.
- Existing manual workflow defaults point at legacy metrics. Without a v2 state,
  block explicitly rather than silently treating those files as current evidence.
- Repository PR-open automation ran a Codex review before CI finished. Create
  future PRs as Draft until final CI to avoid this unrequested intermediate review.
  Restore instructions must explicitly request fresh v2 state rather than run the
  new board unconditionally on a legacy bundle.
- Reuse the registered board smoke entrypoint; do not alter the frozen Tier-1
  runner or install a second scheduler. See CONTROL_PLANE_V2_PHASE1_20260920.md.

## 2026-09-20 — Observed commodity/network data is not calibrated alpha

- Multi-asset issue #465: EIA storage has a weekly observation date and a
  separate release-date label. Preserve both; use actual retrieval as availability
  for this forward capture. The JSON midnight label is not a release timestamp.
- Coin Metrics public metric coverage differs by asset/metric. One unavailable
  request must not suppress available metrics. Missing latest values stay missing.
  BTC HashRate is TH/s (multiply by 10^12); native fees remain BTC/ETH, not USD.
- The public coinmetrics/data CSV probe ended 2026-05-24 with missing network
  fields; never substitute it for current September network observations.
- Keep exact raw responses and normalized capture inputs in diagnostic artifacts.
  Their 45-day retention is not a durable PIT archive or accepted Drive state.
- General Drive search omitted opaque objects; direct folder listing found them.
  Latest commit/catalog/execution/quality/context byte hashes were verified,
  but full-chain/all-pack restore remains unverified and quality is PARTIAL.
- Failed fundamental receipts must be bound to the evaluator feature identity
  and reject ER admission, even when the remaining metric list is empty.
  A successful receipt must match the complete producer request set and its
  actual admitted subject/series/metric/unit/count/raw-hash evidence.
  Malformed metric fields must not prevent diagnostic report publication.

## 2026-09-20 — Multi-asset discovery is not a new allocation authority

- Issue465 extends merged strict log-RS and the existing completed-session
  calendar without adding a fixed commodity/crypto allocation or RS-only exits.
- Keep source-adjusted equity price proxies visibly distinct from admitted
  total-return evidence. A freshly downloaded historical series is not a PIT
  archive. UTC crypto bars cannot stand in for NY-close observations, and
  hourly volume cannot stand in for daily liquidity.
- Reviewed ER/risk/holdings pins belong outside the input. Missing evaluators
  and incomplete existing-equity coverage must block global ranking/proposals,
  even when discovery features are calculable. Complete ETF look-through must
  add direct and indirect issuer exposure once; partial coverage is unknown.
- Provider credit/connectivity failures and existing durable-state failures
  are not fixed by making a test fixture pass. No live rank or historical CAGR
  is inferred. See docs/MULTI_ASSET_LEADERSHIP_V1_20260920.md for exact scope.
- Separately pinned evaluator bytes still need feature-availability ordering
  and an explicit model/evaluation/policy/registry benchmark identity. Complete
  universe identity is not complete evaluation coverage; suppress global ranks
  on missing evaluations and reject impossible historical rank sequences.
- A rejected fundamental observation must also invalidate an evaluator bound
  to those same raw feature bytes; a separate review pin cannot erase a stale,
  missing, unit-invalid or unapproved-source metric admission failure.

This is the shared "mistake notebook" for Codex, Claude, GPT Pro, and any other
agent working on `wscha231/r1000-quant-engine`.

Every non-trivial task must leave a short entry here or in a linked dated
directive/report when it discovers any of the following:

- a failed test, failed workflow, or failed hypothesis
- a data entitlement, coverage, freshness, or provenance blocker
- a measurement-contract caveat that could be misread later
- a negative alpha result worth not repeating
- a security or credential-handling issue
- a meaningful positive result that changes the next step

Do not paste secrets, raw API keys, account tokens, or private credentials into
this ledger. Use secret names only.

## 2026-09-13 KST — Keep manual replay steps within GitHub's script limit
- Master run34719702311 (and earlier runs34685942437/34717195027) failed before creating a replay job. The unchanged manual workflow contained a 31,252-character run step, exceeding GitHub's documented 21,000-character limit; server annotation text was unavailable through the connection.
- Move that exact command body to tools/run_alphaops_replay_sidecars.sh. Pass the existing decision-time input through DECISION_TIME_UTC; preserve command order, pipefail, exit handling, policy inputs and artifact paths. Keep the workflow manual-only.
- Validate Bash syntax and the existing artifact, lifecycle and capacity wiring contracts against the executed script. Check the inline length limit as part of the existing workflow contract. Do not execute the research replay merely to validate this extraction.

## 2026-09-13 KST — Retire obsolete scheduled research loops
- Audit master e39d4f5338b186acdd7753a6007dfbea92211a51: 43 workflow files, 22 with schedule.
- Agent Board and AutoLearning use committed full-rebuild paths; Live Extension run34663352311 uses a 2026-06-23 anchor on 2026-09-12.
- This change removes only their schedules and updates display names; manual inputs, jobs and historical outputs remain intact.
- Daily monitor run34693116190 is green but reports ATTENTION_REQUIRED and current ranking/scores unavailable. Workflow success is not data readiness.
- Keep core price/SEC/estimate/macro collection; authentication failures before token replacement do not prove that current credentials fail.
- Validate YAML semantic equality except name/schedule and exact patch application. Code publication requires an approved local worktree and exact-head review.

## Entry Template

```text
### YYYY-MM-DD - short title

- Agent:
- Branch/PR/run:
- Context:
- Attempt:
- Result:
- Failure or caveat:
- Root cause:
- Reusable lesson:
- Next action:
- Do-not-repeat:
- Evidence files:
```

## 2026-09-06 - Consume current score exports through their explicit evidence graph

- Agent: Codex. Branch: `codex/run287-research-score-handoff-20260906`.
- Context: The daily monitor hardcoded every engine score to null although a
  current nonranking score-stack producer already existed.
- Reusable lesson: Bind the artifact and upstream receipt to the source bundle,
  both decision-manifest references, final score-stack CSV, source commit,
  frozen model metadata and availability times. Same-close reuse must read the
  original referenced attempt; constructing current-attempt filenames fails.
- Caveat: A verified export remains a nonranking diagnostic. It cannot certify
  selector outputs, accepted account state, future returns, or historical PIT
  performance. A failed operating run remains visible even if report creation
  succeeds. Keep independently verified prices when only the score graph fails.
- Validation: Registered monitor regressions cover valid/invalid transport,
  graph identity, dates, six active heads, null/zero, and escaped offline HTML.
- Evidence: `docs/CODEX_RUN287_RESEARCH_SCORE_HANDOFF_20260906.md`.

## 2026-09-07 - Credential rotation needs isolated endpoint probes

- Agent: Codex. Branch: `codex/api-credentials-check-20260907`.
- Context: The user rotated US and Korean provider keys and requested an
  automated check without manually uploading the diagnostic workflow.
- Result: Added a no-checkout workflow with ten bounded GET
  probes across eight providers. It reports controlled status labels only;
  response bodies, URLs, exceptions and credentials are never published.
- Reusable lesson: A repository secret's presence does not establish endpoint
  access. Probe base access separately from estimate-plan access; classify
  403 as ambiguous key/plan/IP rejection. Disable redirects so credentialed
  requests cannot follow a vendor redirect to another destination.
- Caveat: Sample endpoint success proves neither complete historical/PIT
  coverage nor production or trading readiness. ECOS and Alpha Vantage
  aliases are diagnosed; conflicting values keep the check non-green.
- Evidence: `.github/workflows/api_credentials_check.yml` and
  `tests/api_credentials_check_smoke.py` (offline mocked responses only).
- Validation caught and fixed a one-argument ECOS tuple construction error
  in the earlier standalone draft; destination checks cover this regression.
- CI run `34089080506` then passed the new smoke but correctly rejected
  `post_publication_protected_delta:tools/run_pr_validation.py`. The protected
  publication anchors in both the verifier and regression test now bind the
  exact causal parent `26a43ce322f98870262333dcb10d0c54ec869b1e`; no protected
  paths, immutable data, source hashes or rejection rules were removed.
- Execution: The user authorized the real check. The workflow runs after its
  own reviewed file changes on master, and also supports manual dispatch;
  the job additionally requires `github.ref == 'refs/heads/master'` so an
  ordinary manual dispatch against a feature ref is skipped. This makes the
  first probe automatic after the normal review and merge gates.
- Exact-head review at `b0e1e9a1b0aeee2a25cd8bf71ce289b61afd30b6`
  identified the missing manual-ref guard, false failure on working fallback
  aliases, and generic classification of FRED's HTTP 400 key errors. Added
  the job guard, separated successful fallback notices from conflict warnings,
  and classified structured FRED key rejection before generic HTTP failures.
  Regression checks retain non-green conflicts even when all probes succeed,
  allow each supported fallback, and suppress credential echoes in HTTP 400
  responses. A job condition protects normal dispatches; repository write
  access itself is not a credential sandbox against deliberately changed code.
- Local caveat: The full P0-4 byte-stability test reached a Parquet mismatch
  with local pandas 2.2.3 / pyarrow 21.0.0, versus the pinned 2.3.3 / 23.0.1.
  Dependency installation could not complete in this environment. Relevant
  ancestry and negative protected-mutation tests passed; the complete check
  must still pass in CI with its pinned dependencies. Frozen artifacts were
  not regenerated or relaxed to accommodate local versions.
- No fullrun, orders, targets, account/ledger or Drive mutations are part of
  this check. Actual credential results require a separate Actions execution.

## Standing Rules For Agents

- Keep run287 and related strategy work research-only unless the user explicitly
  reopens production promotion.
- Do not dispatch a fullrun unless a gate explicitly requests human approval and
  the user gives it.
- Do not add new alpha hooks, tune thresholds, or edit losing dates to fit a
  known bad period.
- Frozen-book, regenerated-book, zero-yield, cash-carry, and replay-window
  results must be labeled separately.
- `pit_universe_label_clean=false` means production promotion is blocked.
- Forward-label screens are audit-only until independently validated out of
  sample.
- Forward-only API snapshots can build future evidence but cannot be pasted into
  historical 7Y backtests.
- API keys live in GitHub encrypted secrets or local environment variables, not
  repo files, chats, PR text, or artifacts.
- If a vendor echoes a key in an error body, redact before writing artifacts and
  delete affected runs/artifacts.

## Current API Access Surface

GitHub repository secrets now include these names:

- `FINNHUB_API_KEY`
- `ALPHAVANTAGE_API_KEY`
- `FMP_API_KEY`

Other agents can use them through GitHub Actions workflows or local environment
variables with the same names. They cannot read the encrypted values from the
repository, and they must not ask the user to paste keys into source files.

The active forward estimate workflow is:

- `.github/workflows/earnings_estimates_daily.yml`

Safe one-ticker smoke:

```bash
gh workflow run earnings_estimates_daily.yml \
  --repo wscha231/r1000-quant-engine \
  --ref master \
  -f tickers='AAPL' \
  -f ticker_limit=1
```

Expected contract:

- `status=completed` if enough requested tickers return forward estimates
- `available_from=fetch_date`
- `backtest_acceptance_allowed=false`
- `production_activation_allowed=false`
- `live_trading_enabled=false`

## Ledger

### 2026-09-05 - Keep installer metadata out of rclone's environment namespace

- Agent: Codex GPT-5.6.
- Branch/PR/run: `codex/run287-capture-rclone-env-hotfix-20260905`, failed
  read-only capture run `33944035434`, job `101246758073`.
- Context: The first merged multi-session catch-up price capture was dispatched
  from exact `master` `34bab52743c238c3419db0d03d17a366645459da` through
  completed NYSE session `2026-09-04` with the transactional job skipped.
- Attempt: The job downloaded and checksum-verified the pinned rclone archive,
  then invoked the pinned binary's `version` command before writing Drive
  credentials or reading canonical evidence.
- Result: Dispatch-shape, default-branch, dependency, and latest-session gates
  passed. The job failed closed before Drive access; credential cleanup passed,
  artifact upload was skipped, and no target, order, ledger, accepted head,
  migration, catch-up, production, or live state changed.
- Failure or caveat: The job-level `RCLONE_VERSION=1.75.0` variable was consumed
  by rclone as its Boolean `--version` option, producing a Boolean parse error.
  The same installer-variable naming pattern existed in the separate read-only
  risk-outcome recovery preflight.
- Root cause: Installer metadata used rclone's reserved `RCLONE_*` environment
  namespace instead of an application-owned Run287 namespace.
- Reusable lesson: Keep pinned tool version and archive-checksum metadata under
  an application-owned prefix. Never export an installer variable whose
  `RCLONE_*` name collides with a registered rclone flag, and test both the
  failing old environment and the accepted replacement environment.
- Next action: Merge the isolated two-workflow naming fix only after focused
  validation, exact-head review, and green PR checks; then make a fresh
  read-only capture dispatch rather than rerunning job `101246758073`.
- Do-not-repeat: Do not rerun the failed job, weaken Drive read-only scope,
  remove checksum/version verification, or combine this fix with migration or
  chronological ledger catch-up.
- Evidence files: `.github/workflows/daily_operating_selection_refresh.yml`,
  `.github/workflows/run287_risk_outcome_recovery_preflight.yml`, and
  `tests/workflow_artifact_smoke.py`.


### 2026-09-05 - Daily research needs source dates, not workflow success

- Agent: Codex
- Branch: `codex/run287-daily-research-monitor-20260905`.
- Context: independently refreshed prices, forward estimates and ownership
  data did not make the after-close July-13 score current. Daily operating run
  `33947924742` stopped at the explicit legacy recovery authorization gate.
- Result: added a read-only artifact handoff with exact run/commit/digest
  checks, separate collection/market/disclosure dates, null-preserving US/KR
  research gaps and failed-run visibility. The existing registered workflow
  smoke invokes the new focused regressions.
- Caveat: local connector artifact URL materialization returned HTTP 403
  (error 1010); only actual GitHub-runner evidence can establish the live
  artifact integration. Source monitoring is not restored portfolio operation.
- Lesson: full archive coverage is not forward-estimate coverage; quarterly
  13F snapshots are not today's buying; a green reporting job is not a current
  score. Keep validated current ranking unavailable until its handoff exists.
- Do-not-repeat: do not mask a newer failure with an older successful run,
  impute missing/Korean inputs as zero, blend new moat scores with arbitrary
  weights, or bypass an accepted-state recovery approval for research.
- Evidence: `docs/CODEX_RUN287_DAILY_RESEARCH_MONITOR_20260905.md`.
- Review correction: archive byte integrity does not establish member
  completeness. Required missing members now alert explicitly, and Smart Money
  includes quarterly SEC-triggered `workflow_run` executions in its source
  event contract. Both regressions have no-network reproduction tests.

### 2026-09-04 - Preserve every accepted same-session paper transition

- Agent: Codex GPT-5.6
- Branch/PR/run: `codex/run287-mark-only-head-preservation-20260904`,
  post-H1 scheduled run `33842012286`
- Context: A normal daily session can first settle fills as `MARK_ONLY` and
  then enqueue a changed same-close target as `SELECTED_TARGET`.
- Attempt: Inspect the post-H1 evidence and trace the two local paper
  transactions through the later immutable-head persistence step.
- Result: The workflow now verifies and byte-preserves a first `MARK_ONLY`
  state under `$RUNNER_TEMP`, then requires it and the final state to form the
  prospective immutable chain before any Drive publication. An idempotent
  same-session `SELECTED_TARGET` retry is instead accepted only when the
  suppressed pass leaves the pre-transaction ledger byte-identical.
- Failure or caveat: Previously only the final mutable ledger directory was
  installed prospectively; a successful second same-session transaction could
  therefore reference a parent head that was never retained. The first draft
  of the fix also incorrectly required every suppressed retry to materialize a
  `MARK_ONLY` state, blocking the ledger's intentional byte-identical
  `SELECTED_TARGET` reuse path.
- Root cause: Immutable-head collection happened after both transactions, while
  the first accepted state was held only in the mutable state directory.
- Reusable lesson: When one job permits multiple accepted state transitions,
  freeze and verify every newly created intermediate parent before the next
  mutation and publish the complete chain in parent-first order. Distinguish
  that transition from an integrity-verified idempotent no-op retry.
- Next action: Require exact-head review and green CI before merge, then keep
  migration and chronological catch-up work in separate changes.
- Do-not-repeat: Do not infer an intermediate immutable parent from a final
  child manifest, allow a later transaction to overwrite its only copy, or
  force a synthetic parent onto a byte-identical same-session retry.
- Evidence files: `.github/workflows/daily_operating_selection_refresh.yml`,
  `tests/run287_paper_ledger_transaction_smoke.py`

### 2026-09-04 - Read-only Drive credentials need early deterministic cleanup

- Agent: Codex GPT-5.6
- Branch/PR/run: `codex/run287-post-h1-readonly-preflight-20260903`, PR #391
- Context: A dedicated post-H1 recovery preflight downloads durable evidence
  with rclone under `drive.readonly` scope and uploads diagnostics only.
- Attempt: Pin rclone, keep all Drive operations read-only, and remove temporary
  credential files in an always-run cleanup step before artifact upload.
- Result: Both fixed credential paths are exported before any secret bytes can
  be written, and cleanup removes those exact `$RUNNER_TEMP` paths directly.
- Failure or caveat: The first draft registered cleanup paths only after
  validating the supplied rclone config; the first regression assertion then
  checked ordering for only one of the two credential paths.
- Root cause: Failure-path cleanup depended on environment variables populated
  too late, and the test encoded token presence without the complete ordering
  invariant.
- Reusable lesson: Register every deterministic secret-file cleanup target
  before the first write, delete fixed targets independently of setup success,
  and assert every registration precedes every possible credential write.
- Next action: Require exact-head review and green CI before merging, then run
  only the merged read-only preflight to produce a migration approval packet.
- Do-not-repeat: Do not validate a credential-bearing config before cleanup can
  locate it, and do not treat one-path ordering coverage as a two-path guard.
- Evidence files: `.github/workflows/run287_risk_outcome_recovery_preflight.yml`,
  `tests/workflow_artifact_smoke.py`

### 2026-07-10 - SEC identity coverage repaired and forward-only queue/ledger hardened

- Agent: Codex GPT-5.6
- Branch/PR/run:
  - branch `codex/sec-cik-coverage-20260710`
  - source backfill run `29064427303`
  - source estimate catch-up run `29028159934`
  - no new API workflow or fullrun dispatched
- Context:
  - The handoff required validation of the downloaded successful artifact,
    repair of 252 blank CIK rows, an exact-universe resumable collection queue,
    a latest-only overlay rerun, and a forward paper ledger.
- Attempt:
  - Recomputed the artifact counts and hashes, collected the current official
    SEC ticker/CIK reference plus companyfacts bulk, filled only unique blank
    CIKs, and preserved all existing CIKs.
  - Reworked the estimate add-on planner into a 993-row durable queue/checkpoint.
  - Required true forward-estimate coverage before any forward score and made
    auxiliary actual, recommendation, and lifecycle evidence explicit.
  - Started an append-only 21D/63D/126D SPY-relative paper ledger.
- Result:
  - CIK coverage improved from `741/993` to `992/993`; 251 equity names were
    filled and `CASH` remained an unmapped non-equity placeholder.
  - SEC companyfacts coverage improved from `739/993` to `990/993`, or
    `990/992` eligible equity issuers. `IBN` and `OZK` have CIKs but remain
    absent from the current companyfacts ZIP.
  - SEC ticker reference SHA-256 is
    `354f84eb0c74c56244e824cec2876815df0e5ee864212e84518c26fcc879f49c`,
    available from `2026-07-08T20:56:16Z` and ingested at
    `2026-07-10T03:07:24Z`.
  - The exact queue reports 993 total rows, 992 vendor-eligible tickers, one
    placeholder, 13 fresh successes reused, 153 missing equity snapshots, and
    826 uncovered slow-retry rows. The bounded request is 150 names: 100
    missing plus 50 rotating retries.
  - Queue seeds/checkpoints now require the exact `993/992/1` contract; zero
    disables a lane, negative limits fail, and retry rotation advances only for
    tickers the collector actually reaches.
  - Overlay v2 has 11 true forward-estimate matches. It neutralized 613 rows
    that previously received a positive forward component without an estimate,
    reports 664 auxiliary actual rows, 739 lifecycle matches, and two
    lifecycle-missing neutral rows. Top-30 additions are `NUE,QCOM`; removals
    are `FIX,WDC`. No target book changed.
  - The paper ledger captured 30 contemporaneous observations. With no local
    adjusted-price cache, all next-close references and 21D/63D/126D outcomes
    remain pending. An identical rerun left the 30-event JSONL hash unchanged.
    New observations also fail closed when their receipt is stale, and NYSE
    calendar gaps cannot be replaced by a later cached close.
  - FMP earnings-calendar 401/402/403 responses now stop after one chunk. The
    known HTTP 402 endpoint is opt-in and disabled by default.
  - SEC refreshes validate and stage the response before atomic replacement;
    the shared estimate archive is serialized across refs, and scanned outputs
    are not uploaded/synced if the manifest secret gate fails.
- Failure or caveat:
  - `pit_universe_label_clean=false`; the 993 rows are a current-universe proxy,
    not historical Russell 1000 membership.
  - True usable forward estimates remain `13/993`; FMP calendar remains `0/993`;
    Alpha Vantage delisted history remains a partial zero-row/2-byte response.
  - The downloaded backfill artifact omitted companyfacts ZIP and estimate raw
    snapshots. The SEC audit was therefore re-derived from a newly downloaded
    official bulk ZIP, while forward counts were reproduced from the separate
    successful catch-up artifact.
  - No credential value could appear in the new SEC fetch or local queue/ledger
    runs. Existing vendor errors remained redacted; only secret names are used.
  - One local audit rerun initially used the absent default
    `cloud_results/full_rebuild/latest_global_alpha_universe` path and wrote a
    `blocked_no_universe` summary. It was immediately re-run with the downloaded
    run artifact's exact `universe_coverage.csv`, listing snapshot, and separate
    estimate artifact, restoring the verified `993`-row output and original
    `741 -> 992` before/after mapping evidence.
- Root cause:
  - The prior audit relied only on CIKs already present in each latest-run file;
    251 candidate-book rows had no CIK join and `CASH` collided with a real SEC
    ticker.
  - The prior overlay treated recommendation breadth as part of a forward score
    even when `has_forward_estimate=0`.
- Reusable lesson:
  - Current SEC identity data may fill blank CIKs only when ticker-to-CIK is
    unique. Preserve and report existing conflicts such as `XOM`; never map a
    portfolio cash placeholder to an issuer.
  - A broad API queue must fail closed without an exact universe, reuse fresh
    successes, persist retry state, and keep missing coverage neutral.
  - Report true forward estimates, auxiliary actuals, recommendations, and
    lifecycle evidence as separate coverage sources.
- Next action:
  - Review the draft PR, then let the bounded scheduled archive accumulate new
    forward snapshots. Evaluate paper-ledger outcomes only as 21D/63D/126D
    windows and adjusted-price data become available.
- Do-not-repeat:
  - Do not dispatch a fullrun, retry the entitlement-blocked FMP endpoint,
    infer positive alpha from missing estimates, map `CASH`, or call the current
    993-name proxy PIT-clean.
- Evidence files:
  - `outputs/free_historical_data_coverage/summary.json`
  - `outputs/free_historical_data_coverage/sec_cik_mapping_report.md`
  - `outputs/earnings_estimate_queue_validation_20260710/summary.json`
  - `outputs/free_data_selection_overlay/summary.json`
  - `outputs/free_data_selection_overlay/report.md`
  - `outputs/free_data_forward_paper_ledger/summary.json`
  - `outputs/free_data_forward_paper_ledger/schema.json`

### 2026-07-09 - Broad estimate archive needs catch-up mode, not only one daily shard

- Agent: Codex
- Branch/PR/run:
  - branch `codex/earnings-estimate-universe-catchup-20260709`
  - PR #256
  - PR #257
  - cancelled run `29026640545`
  - successful run `29028159934`
- Context:
  - User objected that the forward estimate archive collected only about 65
    names in the latest auto-shard run.
- Attempt:
  - Kept the scheduled archive quota-safe, but added a manual all-shards
    catch-up path that combines every checked-in forward-estimate shard into one
    deduped universe file.
- Result:
  - Workflow input `catchup_all_universe_shards=true` now requests the full
    checked-in candidate universe instead of one rotating shard.
  - Archive manifest/index records `shard_id=all_shards` and
    `shard_mode=all_shards_catchup`.
  - Catch-up raises the collector error cap to avoid stopping after the first
    100 expected free-vendor coverage/entitlement errors.
  - Successful all-shards run requested 863 tickers and wrote 863 snapshot rows.
  - Only 13 tickers had true forward-estimate rows, for 1.506% estimate
    coverage.
- Failure or caveat:
  - This can consume materially more free API quota and may still return low
    usable estimate coverage.
  - Missing vendor coverage remains neutral, not bearish.
  - Current snapshots remain forward-only and cannot revise 7Y CAGR/MDD.
  - First-day archive rows do not yet provide 30/90-day revision deltas; they
    are baseline snapshots for future forward scoring.
- Root cause:
  - The previous daily schedule intentionally optimized safety over immediate
    broad coverage.
- Reusable lesson:
  - Separate safe daily rotation from explicit broad catch-up collection.
  - Label catch-up provenance so later analysis does not mix one-shard and
    all-universe coverage.
  - Broad coverage paths need a larger explicit error cap than smoke-size
    archive paths.
  - Free FMP/Finnhub coverage is not presently enough for a broad
    estimate-revision alpha source.
- Next action:
  - Feed the 13 covered names into forward paper-ledger tracking.
  - Treat broad estimate-revision alpha as data-blocked unless paid PIT
    estimates or better entitlement is added.
- Do-not-repeat:
  - Do not infer universe-wide estimate coverage from a single 50-name shard.
  - Do not treat broad catch-up as historical backtest evidence.
- Evidence files:
  - `.github/workflows/earnings_estimates_daily.yml`
  - `tools/build_forward_estimate_catchup_universe.py`
  - `tests/earnings_estimate_catchup_universe_smoke.py`

### 2026-07-10 - Forward estimate archive should refresh covered and new names incrementally

- Agent: Codex
- Branch/PR/run:
  - branch `codex/earnings-estimate-incremental-addons-20260710`
- Context:
  - User asked where estimate data is stored permanently and whether the system
    should collect only new forward data plus newly added universe tickers.
- Attempt:
  - Added an incremental add-on universe builder for the daily estimate archive.
- Result:
  - Scheduled runs keep the rotating shard, but also add known-covered tickers
    from restored archive history and current-universe tickers not yet seen in
    the archive.
  - Existing uncovered names are not all retried daily; they are retried slowly
    through the rotating shard.
- Failure or caveat:
  - Estimate snapshots are historically usable only from their
    `available_from=fetch_date` forward.
  - Pre-archive estimate history still requires a paid PIT estimate source.
- Root cause:
  - Free/current estimate APIs expose snapshots, not full historical revision
    history.
- Reusable lesson:
  - After a broad baseline catch-up, use incremental covered/new/rotating-retry
    collection instead of repeating a full all-universe pull every day.
- Next action:
  - Use the archive as forward paper-ledger evidence once enough dates exist for
    21/63/126-day outcome scoring.
- Do-not-repeat:
  - Do not call current snapshots "past data" for dates before collection.
  - Do not collect all uncovered tickers every day when a rotating retry shard is
    enough.
- Evidence files:
  - `tools/build_forward_estimate_incremental_universe.py`
  - `tests/earnings_estimate_incremental_universe_smoke.py`
  - `.github/workflows/earnings_estimates_daily.yml`

### 2026-07-10 - Same-day estimate archive writes must merge, not overwrite

- Agent: Codex
- Branch/PR/run:
  - branch `codex/earnings-estimate-sameday-merge-20260710`
- Context:
  - The durable snapshot filename is date-based:
    `data_pit/events/earnings_estimates/estimates_YYYYMMDD.parquet`.
- Attempt:
  - Added same-day merge semantics to the forward estimate collector.
- Result:
  - If a same-date snapshot already exists, the collector unions existing and
    current rows by ticker and keeps the latest row for duplicated tickers.
  - Summary/manifest/index now expose same-day merge fields.
- Failure or caveat:
  - This does not create historical estimate data before the fetch date.
- Root cause:
  - Same-day manual smokes, broad catch-ups, and incremental runs can otherwise
    overwrite a larger durable snapshot with a smaller request.
- Reusable lesson:
  - Date-partitioned durable archives need append/merge semantics whenever run
    size can vary.
- Next action:
  - Keep using one date-partition per fetch date; rely on merge fields to audit
    same-day run behavior.
- Do-not-repeat:
  - Do not let a small same-day incremental archive shrink a prior all-shards
    catch-up file.
- Evidence files:
  - `tools/collect_earnings_estimates_finnhub.py`
  - `tests/collect_earnings_estimates_smoke.py`
  - `tools/build_earnings_estimate_archive_manifest.py`

### 2026-07-09 - Estimate confirmation now requires actual forward estimate coverage

- Agent: Codex
- Branch/PR/run:
  - workflow run `28997279936`
  - branch `codex/fix-estimate-confirmation-coverage-20260709`
- Context:
  - User asked to continue setup and search for the best CAGR/MDD path.
  - A bounded forward archive was run on the latest Concentrated holdings:
    `MU,SNDK,AMD,UMC,TXN`.
- Attempt:
  - Ran the default `fmp,finnhub` estimate archive and inspected the artifact.
  - Aggregated existing run287 cheap A/B outputs into a local candidate
    inventory.
- Result:
  - Workflow run `28997279936` succeeded but returned usable forward estimates
    for only `1/5` tickers, with `AMD` covered by FMP.
  - Initial signal inspection showed non-covered tickers could still be marked
    as estimate-confirmed from positive recommendation breadth.
  - The collector and latest-confirmation helper were changed so confirmation
    requires `has_forward_estimate > 0`.
  - After the fix, only `AMD` passes latest estimate confirmation; `MU`, `SNDK`,
    `TXN`, and `UMC` are neutral.
- Failure or caveat:
  - Free vendor coverage is too low for a Concentrated confirmation decision.
  - Forward archive evidence still cannot change historical 7Y CAGR/MDD.
  - The best nominal historical candidate remains rejected on OOS CAGR.
- Root cause:
  - Recommendation breadth is not the same as forward EPS/revenue estimate
    coverage.
- Reusable lesson:
  - Missing estimate rows must be neutral, even when a vendor can return
    earnings surprises or recommendation counts.
  - Gate latest confirmation on actual forward-estimate availability, not on
    auxiliary sentiment fields.
- Next action:
  - Rotate `ALPHAVANTAGE_API_KEY` before Alpha Vantage-only smoke or
    `LISTING_STATUS` work.
  - Continue forward archive collection as paper-ledger evidence only.
- Do-not-repeat:
  - Do not count recommendation-only rows as estimate revision confirmation.
  - Do not claim historical CAGR/MDD improvement from current API snapshots.
- Evidence files:
  - `tools/collect_earnings_estimates_finnhub.py`
  - `tests/estimate_revision_features_smoke.py`
  - `tests/estimate_confirm_selection_smoke.py`
  - `outputs/run287_forward_concentrated_estimates_20260709/report.md`
  - `docs/CODEX_RUN287_CAGR_MDD_SEARCH_STATUS_20260709.md`

### 2026-07-09 - Default FMP/Finnhub estimate smoke succeeded after AV pause

- Agent: Codex
- Branch/PR/run:
  - workflow run `28994832444`
- Context:
  - After Alpha Vantage was paused pending key rotation, the user asked Codex to
    run the safe estimate workflow.
- Attempt:
  - Ran `earnings_estimates_daily.yml` on `master` for AAPL with
    `ticker_limit=1` and the default vendor order.
- Result:
  - Workflow conclusion was `success`.
  - `vendor_order=["fmp","finnhub"]`.
  - `fetch_sources=["fmp"]`.
  - `status=completed`, `estimate_coverage_ratio=1.0`, and
    `has_forward_estimate_rows=1`.
  - `backtest_acceptance_allowed=false`,
    `production_activation_allowed=false`, and `live_trading_enabled=false`.
  - Artifact scan found no raw key pattern in `summary.json` or
    `collector.log`.
- Failure or caveat:
  - This is a forward-only archive smoke, not historical CAGR/MDD evidence.
  - Alpha Vantage remains paused until key rotation is completed.
- Root cause:
  - FMP can supply at least one usable forward estimate row under the current
    free-vendor setup.
- Reusable lesson:
  - The default post-pause path can continue collecting forward archive evidence
    without calling Alpha Vantage.
- Next action:
  - Rotate `ALPHAVANTAGE_API_KEY` before any Alpha-Vantage-only smoke or
    `LISTING_STATUS` work.
- Do-not-repeat:
  - Do not treat this run as 7Y backtest acceptance.
  - Do not run broad Alpha Vantage jobs before rotation.
- Evidence files:
  - `.github/workflows/earnings_estimates_daily.yml`
  - `outputs/earnings_estimates_daily/summary.json` from run `28994832444`
  - `outputs/earnings_estimates_daily/collector.log` from run `28994832444`

### 2026-07-09 - Alpha Vantage calls paused pending key rotation

- Agent: Codex
- Branch/PR/run:
  - `codex/pause-alphavantage-until-rotation-20260709`
- Context:
  - Claude review directive identified Alpha Vantage key rotation as the only
    open credential incident after a vendor response echoed a key in a
    rate-limit body.
- Attempt:
  - Removed Alpha Vantage from the default estimate vendor order.
  - Left explicit `vendor_order='alphavantage'` available only for the bounded
    post-rotation smoke.
- Result:
  - Scheduled/default estimate archive uses FMP then Finnhub and does not call
    Alpha Vantage by default.
- Failure or caveat:
  - This does not rotate the key. The user still needs to create/install a new
    Alpha Vantage key and verify the old one is dead.
- Root cause:
  - Key exposure risk cannot be fully closed by log deletion and redaction
    alone.
- Reusable lesson:
  - Pause a vendor in default workflows when rotation is pending, even if
    redaction has been hardened.
- Next action:
  - User rotates `ALPHAVANTAGE_API_KEY`, then run a one-ticker
    Alpha-Vantage-only smoke and scan `summary.json` plus `collector.log`.
- Do-not-repeat:
  - Do not run broad Alpha Vantage jobs with the pre-rotation key.
  - Do not record any key value in this ledger, PR text, or artifacts.
- Evidence files:
  - `.github/workflows/earnings_estimates_daily.yml`
  - `tools/collect_earnings_estimates_finnhub.py`
  - `docs/AGENT_API_ACCESS_CONTRACT.md`

### 2026-07-09 - Finnhub replacement key smoke failed authorization

- Agent: Codex
- Branch/PR/run:
  - local smoke only, no workflow run
- Context:
  - User supplied a candidate replacement for `FINNHUB_API_KEY` and asked to try
    it.
- Attempt:
  - Temporarily set the candidate key in a local environment variable and ran
    the forward estimate collector with `--vendor-order finnhub` on AAPL.
- Result:
  - Finnhub returned HTTP 401 Unauthorized for `/stock/eps-estimate`,
    `/stock/revenue-estimate`, `/stock/earnings`, and `/stock/recommendation`.
  - GitHub `FINNHUB_API_KEY` was restored to the previous repository secret
    value after the failed smoke.
- Failure or caveat:
  - This is not merely lack of estimate entitlement; HTTP 401 indicates the
    candidate key itself was not accepted by Finnhub.
- Root cause:
  - Candidate key invalid, inactive, or not provisioned for the API account.
- Reusable lesson:
  - Test replacement secrets with a one-ticker local or workflow smoke before
    leaving them as the repo default.
  - Do not run broad workflows with an unverified replacement key.
- Next action:
  - If a new Finnhub key is desired, verify it on a non-sensitive endpoint first,
    then on estimate endpoints, then update the GitHub secret.
- Do-not-repeat:
  - Do not leave a failed replacement key installed in `FINNHUB_API_KEY`.
  - Do not record the key value in this ledger, PR text, or artifacts.
- Evidence files:
  - `tools/collect_earnings_estimates_finnhub.py`
  - `docs/AGENT_API_ACCESS_CONTRACT.md`

### 2026-07-09 - Forward estimate feed made usable with free vendor fallback

- Agent: Codex
- Branch/PR/run:
  - PR #242, #243, #244, #245, #246, #247
  - final safe workflow run: `28989287304`
- Context:
  - User wanted daily EPS/revenue estimate and revision data to support
    Concentrated strengthening.
- Attempt:
  - Implemented forward-only estimate archive, then promoted it to `master`.
  - Added Alpha Vantage and FMP fallbacks after Finnhub estimate endpoints were
    blocked.
- Result:
  - FMP returned usable forward estimate rows for AAPL in the final smoke.
  - Earlier 5-ticker smoke returned FMP rows for AAPL, MSFT, NVDA, AMD and no
    forward estimate for AVGO.
- Failure or caveat:
  - Finnhub `/stock/eps-estimate` and `/stock/revenue-estimate` returned 403.
  - FMP returned 402 for some tickers.
  - Alpha Vantage free tier returned rate-limit messages.
  - These snapshots are forward-only and cannot change historical CAGR/MDD.
- Root cause:
  - Vendor entitlement and free-tier coverage/rate limits.
- Reusable lesson:
  - Use multi-vendor fallback and classify partial coverage by
    `estimate_coverage_ratio`, not by the existence of any vendor error.
  - A usable row should be preserved even if another vendor failed for the same
    ticker.
- Next action:
  - Continue daily bounded archive for Concentrated candidates.
  - Use forward paper-ledger evidence until enough PIT history exists.
  - Decide later whether paid PIT estimate history is worth buying.
- Do-not-repeat:
  - Do not mark a whole feed blocked when 80%+ of requested tickers have usable
    estimates.
  - Do not treat current estimate snapshots as historical PIT data.
- Evidence files:
  - `docs/CODEX_FORWARD_EARNINGS_ESTIMATE_FEED_20260709.md`
  - `.github/workflows/earnings_estimates_daily.yml`
  - `tools/collect_earnings_estimates_finnhub.py`
  - `tests/collect_earnings_estimates_smoke.py`

### 2026-07-09 - Vendor error messages can leak API keys

- Agent: Codex
- Branch/PR/run:
  - PR #247
  - affected runs deleted: `28987731184`, `28988568483`
  - final safe workflow run: `28989287304`
- Context:
  - Alpha Vantage returned a rate-limit message that included the key in the
    response body.
- Attempt:
  - Downloaded artifacts for verification and scanned summary/logs.
- Result:
  - The final run has no raw API keys in summary/log artifacts.
- Failure or caveat:
  - Initial redaction covered `token=` and `apikey=` URL query strings but not
    body text like `API key as ...`.
- Root cause:
  - Vendors may echo credentials outside URL query parameters.
- Reusable lesson:
  - Redaction must cover URL query parameters and vendor prose messages.
  - Always scan both `summary.json` and `collector.log` before declaring a
    credentialed workflow safe.
- Next action:
  - Rotate any key that may have appeared in chat, vendor logs, or deleted
    artifacts.
- Do-not-repeat:
  - Do not persist vendor error bodies without sanitization.
- Evidence files:
  - `tools/collect_earnings_estimates_finnhub.py::sanitize_error_message`
  - `tests/collect_earnings_estimates_smoke.py`

### 2026-07-08 - Concentrated source search: current cheap sources mostly weak

- Agent: Codex plus external review synthesis
- Branch/PR/run:
  - run287 fixed-book / one-pass A/B artifacts in local `outputs/run287_*`
- Context:
  - User wanted Concentrated CAGR strengthened toward the 50% target.
- Attempt:
  - Tested several cheap or existing source paths, including 13F/Form4-style
    evidence, financial proxy screens, multisource fusion, actual-results
    one-pass, consensus variants, and best-path source searches.
- Result:
  - Several candidates were rejected or left as negative evidence.
  - Estimated revision/guidance data remained the most plausible missing source,
    but historical PIT data was not available for 7Y acceptance.
- Failure or caveat:
  - Free/current snapshots can support forward monitoring only.
  - Some apparent full-window improvements did not hold on OOS or were too
    underpowered to justify hooks.
- Root cause:
  - Missing W4/PIT estimate history and weak coverage of free evidence sources.
- Reusable lesson:
  - For Concentrated, do screen-first and fixed-book A/B before hook design.
  - Treat `present` and `capturable` as different claims.
- Next action:
  - Keep 13F/fixed-book A/B evidence separate from forward estimate archive.
  - Use forward archive to accumulate evidence rather than forcing backtest use.
- Do-not-repeat:
  - Do not combine weak signals into a hook just because each has a plausible
    story.
- Evidence files:
  - `outputs/run287_13f_fixedbook_ab/` local untracked artifacts
  - `outputs/run287_multisource_fusion_broker_ab/` local untracked artifacts
  - `outputs/run287_w4_consensus_broker_ab_cash_carry/` local untracked artifacts

### 2026-07-09 - Forward estimates must scan the broad universe, not only current holdings

- Agent: Codex
- Branch/PR/run:
  - `codex/universe-forward-estimate-scan-20260709`
  - first shard workflow run `29015925250`
- Context:
  - User correctly challenged the current-holdings-only estimate scan and asked
    whether every universe ticker should be analyzed before selection.
- Attempt:
  - Added a forward-only universe planning tool that reads broad ticker sources,
    dedupes tickers, removes non-equity placeholders, and emits shard inputs for
    `.github/workflows/earnings_estimates_daily.yml`.
  - Added an archive manifest/index writer so every future estimate archive run
    records file hashes, run metadata, coverage, and storage pointers.
  - Added scheduled shard rotation so the daily archive keeps a core watchlist
    fresh while walking the broad 858-ticker universe over time.
- Result:
  - Broad scans can now be staged from tracked candidate sources such as
    `research/entry_classifier_predictions.csv` rather than only the latest
    Concentrated names.
  - Shard 0 workflow completed successfully, but collector status was
    `blocked_partial_coverage`: only 2 of 50 requested tickers had true forward
    estimates (`AAPL`, `ADBE`).
- Failure or caveat:
  - Free API coverage can still be partial or blocked.
  - Current estimate snapshots remain forward-only and cannot restate run287 7Y
    CAGR/MDD.
- Root cause:
  - Holding-only scans create selection bias and miss replacement/missed-leader
    candidates before the data can score them.
- Reusable lesson:
  - Build broad-universe coverage first, then rank confirmed names.
  - Missing vendor coverage is neutral, not a sell/reject signal.
  - Persist snapshot hashes and run ids outside chat so future agents can
    reproduce which data was used.
  - Rotate broad universe shards gradually; do not dispatch all shards at once
    on free APIs.
- Next action:
  - Treat the current free-vendor estimate feed as coverage-blocked for broad
    alpha use unless later shards or a higher-entitlement vendor materially
    improve coverage.
  - Continue shard measurement only as a data-coverage audit; do not rank
    missing-coverage tickers negatively.
- Do-not-repeat:
  - Do not use a current snapshot archive as historical backtest evidence.
  - Do not add Alpha Vantage back into the default vendor order before key
    rotation is complete.
- Evidence files:
  - `tools/build_forward_estimate_universe_plan.py`
  - `tools/build_earnings_estimate_archive_manifest.py`
  - `tests/forward_estimate_universe_plan_smoke.py`
  - `tests/earnings_estimate_archive_manifest_smoke.py`
  - `tests/earnings_estimate_workflow_rotation_smoke.py`
  - `docs/CODEX_FORWARD_ESTIMATE_UNIVERSE_SCAN_20260709.md`

### 2026-07-06 - run287 baseline and measurement discipline

- Agent: Codex plus external review synthesis
- Branch/PR/run:
  - run287 evidence and run287 reinforcement PRs
- Context:
  - Frozen/local policy combo was stronger than the regenerated fullrun result.
- Attempt:
  - Decomposed metric-mode, window, book, and hook differences.
- Result:
  - Latest generated-book cash-carry baseline remained below targets:
    Main around 33.81% CAGR / -25.36% MDD, Concentrated around 48.41% CAGR /
    -22.96% MDD.
- Failure or caveat:
  - Cash-carry did not fully restore 35/50.
  - Regenerated-book parity was not established.
  - Main MDD was structural, not merely latest-window shock.
- Root cause:
  - Window honesty, target-book regeneration drift, and substrate/provenance
    gaps.
- Reusable lesson:
  - Do not read frozen-book results as regenerated fullrun acceptance.
  - Do not add alpha before measurement substrate is honest.
- Next action:
  - Keep generated-book acceptance separate from fixed-book diagnostics.
  - Prioritize data/provenance and forward evidence.
- Do-not-repeat:
  - Do not hide bad windows by clamping only the losing side.
  - Do not revive falsified crash-prediction or threshold-tuning levers.
- Evidence files:
  - `docs/CODEX_DIRECTIVE_POST_RUN287_REINFORCEMENT_20260706.md`
  - `docs/CODEX_POST_RUN287_ALPHA_WORKPLAN_20260706.md`
  - `outputs/run287_alpha_closure_summary/report.md`

### 2026-07-05 - Business-day audit age fixed but exchange-calendar caution remains

- Agent: Codex plus external review synthesis
- Branch/PR/run:
  - commit `15176b58` and prefullrun gate discussions
- Context:
  - Price freshness gate falsely blocked over a weekend using calendar-day age.
- Attempt:
  - Changed audit-age logic to business-day age.
- Result:
  - Weekend false-block was fixed.
- Failure or caveat:
  - Plain weekday calendars are not always exchange calendars.
  - Good Friday, Thanksgiving, Independence Day observed, and Christmas/New Year
    edges need XNYS-aware handling or loud fallback.
- Root cause:
  - Calendar-day freshness conflated record age with trading-day data staleness.
- Reusable lesson:
  - Separate record freshness from bar freshness.
  - Use XNYS/market calendar where the gate is trading-day-specific.
- Next action:
  - Keep calendar source in readiness summaries.
- Do-not-repeat:
  - Do not silently treat weekday count as market trading-day count.
- Evidence files:
  - readiness/gate docs around `CODEX_PREFULLRUN_GATE_STATUS_20260705.md`

### 2026-07-05 - Production gate separation remains mandatory

- Agent: Codex plus external review synthesis
- Branch/PR/run:
  - run287 and prefullrun governance reviews
- Context:
  - User asked whether `pit_universe_label_clean=false` blocks research fullrun
    or only production promotion.
- Attempt:
  - Verified gate separation in code and reports.
- Result:
  - Research evidence can be collected with explicit approval.
  - Production promotion, live trading, and public return claims remain blocked.
- Failure or caveat:
  - Survivorship-biased current-constituents proxy can inflate absolute CAGR.
- Root cause:
  - PIT membership data contract is not clean.
- Reusable lesson:
  - Label outputs `production_blocked_research_pass` or
    `ready_for_human_review`, not `production_ready`.
- Next action:
  - Keep PIT membership unblock as a strategic data track.
- Do-not-repeat:
  - Do not quote proxy CAGR/MDD as production acceptance.
- Evidence files:
  - run287 post-run reports
  - PIT membership audit docs

### 2026-07-13 - Public portfolio dashboard must separate executed replay from review proposals

- Agent: Codex
- Branch/PR/run:
  - `codex/run287-public-dashboard-20260713`
- Context:
  - User requested a GitHub-hosted website with daily system changes, current
    Main/Concentrated holdings and cash weights, and BUY/SELL history, with a
    custom domain to be added later.
- Attempt:
  - Replaced the GitHub Pages placeholder with a static Korean dashboard and a
    standard-library JSON exporter.
  - Added a `workflow_run` deployment lane that consumes the successful
    `Daily Operating Selection Refresh` review artifact from `master`.
  - Published the latest validated replay snapshot as of the 2026-07-10 close.
- Result:
  - The public contract contains weights, prices, normalized performance,
    replay BUY/SELL records, and review-only target deltas.
  - Share quantities, dollar account/cash values, cost basis, P&L, fees,
    secrets, and local paths are rejected before deployment.
  - The initial public snapshot reports Main 14 equities / 10.63% cash and
    Concentrated 5 equities / 16.40% cash.
- Failure or caveat:
  - The daily operating artifact does not include an executed trade ledger.
    Its `03_order_preview.csv` is a human-review proposal, not a fill record.
  - The Pages repository setting was found in legacy `master:/docs` mode and
    must be changed to `build_type=workflow` before the new deployment is used.
- Root cause:
  - Previous Pages work stopped at a placeholder and had no privacy-safe bridge
    between review artifacts and a public dataset.
- Reusable lesson:
  - Preserve last validated executed history when a daily artifact has no
    fills; never relabel order previews as trades.
  - Build public data from an explicit allowlist and fail closed on local paths,
    secret-like values, missing review flags, or production/live flags.
  - Use relative asset URLs so moving from the GitHub project URL to a custom
    domain does not require an application rewrite.
- Next action:
  - Validate the public-only Pages artifact in PR checks, change Pages source to
    GitHub Actions, merge, and verify the live URL plus the next successful
    daily artifact refresh.
- Do-not-repeat:
  - Do not publish `outputs/`, `docs/`, user_current, or broker artifacts
    directly.
  - Do not expose quantities or account dollar values on a public Pages site.
  - Do not treat a review-only target delta as an executed BUY/SELL.
- Evidence files:
  - `tools/build_public_portfolio_dashboard.py`
  - `tests/public_portfolio_dashboard_smoke.py`
  - `docs/public/`
  - `.github/workflows/pages_deploy.yml`

### 2026-07-13 - Daily forward paper fills require persistent state and next-close resolution

- Agent: Codex
- Branch/PR/run:
  - `codex/run287-daily-paper-ledger-20260713`
- Context:
  - The public dashboard retained validated replay trades because the daily
    workflow emitted order previews but no confirmed simulated fills.
- Attempt:
  - Added a private, review-only forward paper ledger that restores its last
    validated state, resolves prior pending orders at the next cached close,
    builds the next preview from the updated paper account, and enqueues only a
    changed normalized target hash.
  - Added deterministic client-order idempotency, sell-before-buy integer-share
    execution, 25 bps costs, no-negative-cash enforcement, a seven-day fill-lag
    bound, and a hash chain across fill/rejection events.
  - Wired validated state to a dedicated GitHub cache and Google Drive
    `paper_archive`, while publishing only allowlisted forward fill fields.
- Result:
  - A synthetic two-session scenario queued on the signal close, filled once at
    the next close, preserved nonnegative cash, rejected an expired missing-price
    order, detected a tampered event, and remained idempotent on rerun.
  - The public table now distinguishes `Backtest` from `Forward 모의`; private
    quantities, fees, and account dollars remain excluded.
- Failure or caveat:
  - No scheduled real-market artifact has run this code yet; synthetic success
    is not operating evidence.
  - The forward account currently records zero-yield cash for execution
    monitoring. Historical acceptance metrics retain the separate DGS3MO cash
    carry contract and must not be replaced by forward metrics.
  - Forward CAGR is underpowered until at least 252 observations and 300 elapsed
    days.
- Root cause:
  - The prior daily preview was rebuilt from the fixed historical account state
    and had no persistent pending-to-fill lifecycle.
- Reusable lesson:
  - Resolve yesterday before proposing today, persist only validated state, and
    never infer a fill from a same-day preview.
  - Target-hash idempotency is necessary to prevent unchanged target books from
    causing daily drift rebalancing.
  - Operational forward evidence measures implementation durability; it does
    not establish seven-year CAGR/MDD.
- Next action:
  - Run targeted PR validation, review the first scheduled artifact, and verify
    the next Pages deployment shows only actual forward simulated fills.
  - Use 21/63/126-session forward checkpoints and open a timestamped PIT
    estimate/guidance source procurement gate rather than retuning rejected SEC
    or downside-beta arms.
- Do-not-repeat:
  - Do not persist partial state after a failed resolver.
  - Do not publish paper quantities or account dollars.
  - Do not call forward paper fills live or broker-executed trades.
  - Do not tune the rejected Main downside-beta arm or rejected SEC source
    screen to cross an endpoint.
- Evidence files:
  - `tools/run_daily_simulated_fill_ledger.py`
  - `tests/daily_simulated_fill_ledger_smoke.py`
  - `.github/workflows/daily_operating_selection_refresh.yml`
  - `tools/build_public_portfolio_dashboard.py`
  - `tests/public_portfolio_dashboard_smoke.py`
  - `docs/RUN287_FORWARD_DURABILITY_AND_IMPROVEMENT_PLAN_20260713.md`

### 2026-07-13 - Daily publication must require a real completed session and exact closes

- Agent: Codex
- Branch/PR/run:
  - `codex/run287-daily-paper-ledger-20260713`, PR #266 update
- Context:
  - The user requested automatic portfolio and homepage updates only after the
    prior US trading close, with correct weekend and exchange-holiday handling.
- Attempt:
  - Replaced the age-only inline check with an exact NYSE calendar gate that
    recognizes holidays and early closes, requires a 90-minute settlement
    buffer, and rejects scheduled sessions older than 18 hours.
  - Added a fail-closed coverage audit for every current target, held position,
    pending-order ticker, and required benchmark before the paper ledger runs.
  - Made the Pages workflow verify that the successful daily run actually
    produced a completed-session artifact before deploying.
- Result:
  - Synthetic regular-day, too-soon, Independence Day holiday, weekend, and
    post-Thanksgiving early-close cases pass.
  - A stale single-ticker price blocks the entire portfolio/public refresh;
    exact same-session coverage passes.
  - A holiday/no-new-close run leaves the previous valid website deployed.
- Failure or caveat:
  - The first scheduled real-market artifact still must be reviewed after the
    PR is merged; synthetic calendar/price fixtures are not operating evidence.
  - Manual `force_run` may replay an older completed session, but exact-close
    coverage and paper-ledger idempotency still apply.
- Root cause:
  - The previous workflow knew a recent NYSE close existed but did not prove
    exact session-date coverage across the complete operating book, and the
    Pages follower could run after a successful holiday no-op.
- Reusable lesson:
  - Calendar completion, data availability, account marking, artifact
    publication, and Pages deployment are separate gates and must all agree on
    the same exchange session date.
- Next action:
  - Merge only after CI passes, then inspect the first scheduled artifact's
    session and close-price coverage manifests before trusting daily updates.
- Do-not-repeat:
  - Do not label a portfolio with a new as-of date using prior-session prices.
  - Do not deploy Pages from a successful workflow that emitted no completed-
    session artifact.
  - Do not turn a holiday skip into a failed trade or invented fill.
- Evidence files:
  - `tools/run_daily_market_session_gate.py`
  - `tools/validate_daily_close_prices.py`
  - `tests/daily_market_close_gate_smoke.py`
  - `.github/workflows/daily_operating_selection_refresh.yml`
  - `.github/workflows/pages_deploy.yml`

### 2026-07-13 - Partial-resize confirmation saves fees but destroys target-book alpha

- Agent: Codex
- Branch/PR/run:
  - `codex/run287-partial-resize-confirm-20260713`
  - local fixed-book replay only; no fullrun
- Context:
  - A 25bps versus 0bps upper-bound diagnostic showed enough theoretical cost
    headroom to cover the remaining headline CAGR gaps, while small trades were
    too small to matter. Monthly partial resize and reversal churn was the only
    cost bucket large enough to investigate cheaply.
- Attempt:
  - Added one fixed research-only execution mechanism: entries, full exits, and
    partial sells during a total target-gross reduction execute immediately;
    every other held-name partial resize requires the same side at two
    consecutive decisions.
  - Used integer shares, next-close fills, 25bps per side, lag at most seven
    days, the frozen generated baseline books, cash-carry as primary, and
    zero-yield sensitivity. No threshold grid was run.
- Result:
  - Control parity passed with exact Main and Concentrated trade-ledger SHA-256
    matches.
  - Main cash-carry fell from 34.4032% CAGR / -25.3619% MDD to 31.5886% /
    -27.0363%; OOS dCAGR was -14.4485pp and OOS2 dCAGR was -6.9461pp.
  - Concentrated cash-carry fell from 49.0971% / -22.9552% to 38.2025% /
    -23.5305%; OOS dCAGR was -31.9098pp and OOS2 dCAGR was -15.6199pp.
  - Zero-yield OOS and OOS2 deltas were also negative for both portfolios.
  - Main saved $5,259.96 of fees and 295 trades; Concentrated saved $21,147.52
    and 91 trades. The forgone target-weight alpha was much larger.
- Failure or caveat:
  - `REJECT_OOS_CAGR_WORSE`; this is a genuine firing arm, not a no-op.
  - The proxy universe remains `pit_universe_label_clean=false`, so even a pass
    would have remained production-blocked research evidence.
- Root cause:
  - Monthly target-weight changes contain useful allocation information. A
    generic delay treats informative conviction changes as execution noise.
- Reusable lesson:
  - Cost upper bounds identify an opportunity size, not a valid mechanism.
  - Reduce costs only when a new decision-time signal can distinguish noisy
    resizes from informative resizes; do not suppress the target book blindly.
- Next action:
  - Open the preregistered PIT estimate/guidance source lane. Continue free
    snapshots as forward paper evidence only.
- Do-not-repeat:
  - Do not retune confirmation count, add a resize threshold grid, or rename
    this as a deadband/no-trade-band arm on the same books and window.
  - Exact key:
    `target_weight_direction+partial_resize_two_signal_confirmation+generated_baseline_books+2019-06-03_2026-07-10`.
- Evidence files:
  - `docs/CODEX_RUN287_PARTIAL_RESIZE_CONFIRMATION_RESULT_20260713.md`
  - `outputs/run287_partial_resize_two_signal_20260713/summary.json`
  - `outputs/run287_partial_resize_two_signal_20260713/{main,concentrated}/{control,arm}_{cash_carry,zero_yield}/`

### 2026-07-13 - PIT estimate/guidance procurement is now fail-closed before alpha

- Agent: Codex
- Branch/PR/run:
  - `codex/run287-pit-estimate-source-gate-20260713`
  - provider-neutral local data audit only; no fullrun
- Context:
  - The remaining Main and Concentrated CAGR gaps require a genuinely new
    historical source lane. The free estimate archive is forward-only and its
    successful catch-up artifact found true estimates for only 13 of 863
    requested names.
- Attempt:
  - Preregistered one new combination:
    `pit_estimate_guidance_composite_revision_state + single_source_screen + single_source_events + 2019-06-03_2026-07-10`.
  - Added a provider-neutral gate for exact timestamps, stable IDs, source
    hashes, EPS/revenue revisions, guidance pairs, delisted coverage, OOS/OOS2
    coverage, reproduction rights, approved sample cost, and no lock-in.
- Result:
  - Do-not-repeat preflight: `ALLOWED_NEW_COMBINATION`.
  - Synthetic complete export: `READY_FOR_SOURCE_SCREEN`.
  - Synthetic date-only, chronology, schema, coverage, and lock-in faults each
    reached their intended blocked state.
  - Existing free run `29028159934`: `BLOCKED_SCHEMA`; it remains valid only as
    forward evidence and was not backfilled or scored historically.
  - Local standard PR validation passed 137 of 141 tests. The four failures are
    the existing sparse-checkout omissions; the new gate and adjacent estimate
    tests passed.
- Failure or caveat:
  - No real historical provider sample has passed yet. The new lane is data-
    ready, not alpha-ready, portfolio-ready, purchase-approved, or production-
    ready.
- Root cause:
  - A current snapshot cannot reconstruct when a historical consensus or
    guidance value became available. Ticker-only identity also cannot prove
    delisted and symbol-change coverage.
- Reusable lesson:
  - Audit schema, PIT chronology, stable identity, coverage, rights, and cost
    before joining returns or purchasing a broad license.
  - `READY_FOR_SOURCE_SCREEN` authorizes only the next research gate.
- Next action:
  - Build a deterministic 50-security sample request with at least five
    delisted stable IDs and obtain a zero-cost schema sample first.
- Do-not-repeat:
  - Do not retrofit the 13 current free snapshots into 2019-2026.
  - Do not weaken the frozen sample thresholds after seeing provider coverage
    or return labels.
  - Do not buy full-universe history before sample gate and source screen pass.
- Evidence files:
  - `tools/audit_pit_estimate_guidance_source.py`
  - `tests/pit_estimate_guidance_source_gate_smoke.py`
  - `docs/run287_pit_estimate_guidance_source_requirements.json`
  - `docs/CODEX_RUN287_PIT_ESTIMATE_GUIDANCE_SOURCE_GATE_20260713.md`

### 2026-07-14 - Long estimate/guidance outcomes and unbiased sample request frozen before labels

- Agent: Codex
- Branch/PR/run:
  - `codex/run287-long-horizon-source-contract-20260714`
  - local request preparation only; no provider call, return join, or fullrun
- Context:
  - The final research must cover the historical eligible union, not only a
    small sample or the current 993-row snapshot. The user also requested
    longer post-event trading-day outcomes.
- Attempt:
  - Froze 21/63/126/252/504-session roles before any estimate/guidance return
    labels are available.
  - Built a deterministic 50-row zero-cost schema request from the 993-row
    current research queue without using holdings or future returns.
- Result:
  - Current reference: 992 equity issuers and 64 ADR/global listings.
  - Sample: 45 current active issuers, exactly five ADR/global listings, and
    five historical-delisted provider-query slots across 13 current sector
    labels.
  - Status: `READY_ZERO_COST_SCHEMA_REQUEST_WITH_PROVIDER_DELISTED_QUERY`.
  - 252D is a powered long-confirmation gate; 504D is a powered directional
    sensitivity because endpoint censoring is material.
  - Synthetic deterministic, delisted-slot, and missing-long-horizon cases
    passed.
  - Local standard PR validation passed 138 of 142 tests. The four failures are
    the existing sparse-checkout omissions; both estimate/guidance tests passed.
- Failure or caveat:
  - The free listing artifact returned zero delisted rows. The historical union
    count remains unknown and `pit_universe_label_clean=false`.
  - No real provider sample or historical return was evaluated.
- Root cause:
  - Projecting current constituents backward would omit failed/delisted names.
    Treating unresolved 504D outcomes as zero would also bias recent events.
- Reusable lesson:
  - Separate sample procurement QA from final all-universe research.
  - Long outcomes require explicit right censoring, longer bootstrap blocks,
    and verified terminal returns for delisted securities.
- Next action:
  - Send only the zero-cost schema request. Run the source gate on the delivered
    50-security export before joining any price outcomes.
- Do-not-repeat:
  - Do not back-project the current 993 rows as historical membership.
  - Do not fill unresolved 252D/504D labels with zero or remove delisted names.
  - Do not change horizon lengths or the 2026-07-10 endpoint after results.
- Evidence files:
  - `docs/run287_pit_estimate_guidance_outcome_contract.json`
  - `tools/build_pit_estimate_guidance_sample_request.py`
  - `tests/pit_estimate_guidance_sample_request_smoke.py`
  - `docs/CODEX_RUN287_LONG_HORIZON_SAMPLE_REQUEST_20260714.md`
  - `outputs/run287_pit_estimate_guidance_sample_request_20260714/`

### 2026-07-14 - Exact-time management guidance can be scouted without vendor email

- Agent: Codex
- Branch/PR/run:
  - `codex/run287-email-free-guidance-scout-20260714`
  - bounded SEC public-data run only; no fullrun or portfolio run
- Context:
  - The user asked for a way to obtain useful PIT estimate/guidance evidence
    without emailing a commercial data provider.
- Attempt:
  - Preserved the frozen provider-neutral consensus/guidance contract.
  - Preregistered a separate management-guidance revision source lane.
  - Reused existing exact accepted-time indexes and collected only the missing
    NVS/RIO foreign-issuer submission indexes.
  - Scanned at most eight recent 8-K/6-K complete submissions for each of ten
    deterministic sample names.
- Result:
  - Do-not-repeat preflight: `ALLOWED_NEW_COMBINATION`.
  - Selected/indexed names: 10/10; ADR/global identity routes: 5/5.
  - SEC complete submissions: 80/80; exact accepted-time: 80/80.
  - Untrusted heuristic candidates: 17 filings and 42 passage rows across
    NVS, PG, RIO, VZ, and YMM.
  - Hardened offline replay verified 80/80 raw SEC acceptance headers and
    reduced the heuristic candidate set to 16 filings without using returns.
  - Status: `READY_FOR_MANUAL_SCHEMA_REVIEW`.
  - Provider email, API key, purchase, returns, portfolio A/B, fullrun,
    production, and live trading were not used.
- Failure or caveat:
  - Historical analyst consensus, stable historical membership, and verified
    delisting returns/cash proceeds remain unavailable from SEC alone.
  - Five tickers without a candidate in their latest eight filings remain
    neutral; this bounded scout does not prove complete historical absence.
  - A post-run audit found calendar-year, qualitative-outlook, physical-volume,
    one-time-effect, and republication false-positive risks. The 17 filings are
    not 17 validated revision events.
- Root cause:
  - Company guidance is public issuer disclosure, while analyst consensus and
    exchange terminal-return histories are separate proprietary or
    market-data records.
- Reusable lesson:
  - Separate public management-guidance revision semantics from analyst-
    consensus surprise semantics instead of weakening the original gate.
  - Use strict explicit guidance/outlook anchors; generic words such as
    `expected`, `projected`, `lower`, or `update` create material boilerplate
    and current-results false positives.
- Next action:
  - Label all 80 inspected filings to measure recall, apply detailed labels to
    the 16 hardened candidates, and build the EPS/revenue range, fiscal-period,
    currency, unit, and prior-guidance pairing parser.
  - Expand to all 45 active sample names only if review precision is at least
    90% and registered-schema completeness is at least 80%.
- Do-not-repeat:
  - Do not treat SEC management guidance as historical analyst consensus.
  - Do not join returns, run A/B, or expand the full archive before candidate
    precision and schema completeness pass.
  - Do not treat missing guidance as negative.
- Evidence files:
  - `docs/run287_sec_management_guidance_scout_contract.json`
  - `tools/run_sec_management_guidance_scout.py`
  - `tests/sec_management_guidance_scout_smoke.py`
  - `docs/CODEX_RUN287_EMAIL_FREE_GUIDANCE_SCOUT_RESULT_20260714.md`
  - `outputs/run287_sec_guidance_foreign_gap_index_20260714/`
  - `outputs/run287_sec_management_guidance_scout_20260714/`
  - `outputs/run287_sec_management_guidance_scout_20260714_hardened_v2/`
### 2026-11-22 — Keep composite review evidence distinct from approved exits

- Reuse the existing A2 log-RS/volume, A3 thesis/net ER, A4 risk and A5 audited
  exits. Adding options or a sentiment presentation must not recalculate
  allocations, count correlated inputs as extra votes or manufacture dealer
  gamma. Legacy Cboe CSV support does not prove a current source entitlement.
- The native sentiment engine retains internal greed through missing inputs.
  Mask the current greed conclusion until its own conditions are ready; keep
  recovery guard missingness separate from a false pause flag.
- Independent review reproduced overall Native readiness with a missing trend
  axis and a CFTC report with only2 of10 supplied rows observed. Family-level
  coverage must remain PARTIAL. The candidate rank is risk-adjusted expected
  alpha, distinct from the discovery rank and from raw expected alpha.
- Initial local checks stopped on missing declared calendar/requests packages;
  install the existing requirements while retaining pandas2.x. A new test
  initially addressed `observations` instead of the existing snapshot `rows`
  field; correct the fixture assertion, not the production schema. Preserve
  those failed attempts separately from the subsequent validation results.

### 2026-07-14 - Held-security risk must be measured separately from broad-market regime

- Agent: Codex
- Branch/PR/run:
  - `codex/run287-holding-risk-watch-20260714`
  - local exact-close diagnostic for 2026-07-13; no fullrun or execution
- Context:
  - SPY remained above MA20/MA50 and the broad crisis state stayed green while
    several held semiconductor and storage names fell much more sharply.
- Attempt:
  - Registered a current/forward-only, past-quantile held-security risk watch
    with no stop, exit delay, partial resize, cluster cap, tilt, or order hook.
  - Added an idempotent daily history and exact-close workflow integration.
  - Regenerated the deterministic 50-row estimate/guidance request with a
    provider-ready no-cost message.
- Result:
  - Exact 2026-07-13 prices were available for SPY and all 15 unique holdings.
  - Main alerts: SNDK, NXT, ALAB, MRVL. Main watches: FLEX, WDC, ON, CIEN, MU,
    QCOM. Concentrated alert: SNDK. Concentrated watch: MU.
  - Estimated one-session return: Main -5.4295%; Concentrated -6.0107%.
  - The provider request remained 45 active plus five deterministic delisted
    query slots with exactly five ADR/global active names and unchanged CSV
    hashes.
  - Local standard PR validation passed 139 of 143 tests. The four failures are
    the existing sparse-checkout omissions; all new and adjacent tests passed.
- Failure or caveat:
  - This is one current event and does not prove that selling, trimming, or
    delaying buys improves CAGR/MDD.
  - No provider/contact is selected, so the request was not dispatched.
- Root cause:
  - A broad SPY crisis gate cannot identify idiosyncratic held-name damage when
    the index remains healthy. The prior workflow also lacked a persistent
    per-position forward warning archive.
- Reusable lesson:
  - Separate observation from execution. Rank held-name shock and loss
    contribution first; require forward outcomes and a separately preregistered
    broker-ledger A/B before changing weights.
  - Record data availability after the exact close, not at an earlier decision
    timestamp.
- Next action:
  - Let the daily archive accumulate and resolve 1/5/21/63/126-session outcomes.
  - Select a provider/contact and send only the zero-cost 50-row package; then
    run the frozen PIT source gate before any return join.
- Do-not-repeat:
  - Do not convert this watch into the rejected stop/exit-delay, partial-resize,
    aggregate-cluster-cap, or generic technical-risk-control mechanisms.
  - Do not tune quantiles after observing 2026-07-13.
- Evidence files:
  - `docs/run287_holding_risk_watch_contract.json`
  - `tools/build_run287_holding_risk_watch.py`
  - `tests/run287_holding_risk_watch_smoke.py`
  - `docs/CODEX_RUN287_HOLDING_RISK_WATCH_RESULT_20260714.md`
  - `outputs/run287_holding_risk_watch_20260714_close_20260713/`
  - `outputs/run287_pit_estimate_guidance_sample_request_20260714_v2/`
### 2026-07-14 - Scheduled full rebuild violated the separate-approval boundary

- Agent: Codex
- Branch/PR/run:
  - `codex/disable-scheduled-fullrun-20260714`
  - GitHub Actions incident run `29249021773`; governance fix only, no fullrun
- Context:
  - Run287 requires exact hashes and expected cost to be shown for separate
    user approval before any fullrun.
  - The nominally manual full-rebuild workflow still contained a weekly cron.
- Attempt:
  - Audited the live workflow and the failed scheduled run before editing.
  - Removed the automatic trigger and added a first-step manual approval guard.
- Result:
  - The workflow is `workflow_dispatch`-only.
  - A dispatch now requires `FULLRUN_APPROVED`, the exact dispatched commit
    SHA, a frozen source-manifest SHA-256, and expected runner minutes.
  - Blank core inputs and `alphaops_vnext_production` fail before expensive
    runner work; approved manual runs are serialized.
- Failure or caveat:
  - Run `29249021773` had already started automatically on 2026-07-13. It
    failed at `run_local.py --full` because the scheduled event supplied an
    empty `fast_mode`, after earlier setup, SEC refresh, and restore steps ran.
  - This fix does not make a future fullrun approved; it only enforces the
    prerequisites. No fullrun was used to validate the fix.
- Root cause:
  - A `schedule` trigger was combined with logic that read
    `workflow_dispatch`-only inputs. GitHub scheduled events do not populate
    those dispatch inputs.
- Reusable lesson:
  - Expensive manual workflows must not also have automatic triggers.
  - Approval evidence must be validated before checkout, collection, restore,
    or any other material runner work.
- Next action:
  - Run targeted smoke and standard PR CI, then merge this governance fix
    before integrating the SEC/CIK and risk-watch PRs.
- Do-not-repeat:
  - Do not restore a cron, `workflow_call`, or chained automatic trigger to the
    full-rebuild workflow.
  - Do not use a fullrun to test the governance guard.
  - Do not treat incident artifacts or diagnostics as a valid performance
    baseline.
- Evidence files:
  - `.github/workflows/full_rebuild_manual.yml`
  - `tests/smoke_test.py`
  - `docs/CODEX_FULLRUN_SCHEDULE_GOVERNANCE_RESULT_20260714.md`
### 2026-07-14 - Candidate-only review cannot measure SEC guidance recall

- Agent: Codex
- Branch/PR/run:
  - `codex/run287-guidance-goldset-20260714`
  - hardened v3 offline scout and dual-review packet; no fullrun or execution
- Context:
  - The hardened scout found 16 heuristic candidate filings, but reviewing only
    those rows could estimate precision and could not reveal false negatives.
- Attempt:
  - Froze all 80 bounded filings with exact acceptance, raw-header agreement,
    complete-submission SHA-256, full allowed-document text, and separate blank
    reviewer A/B files.
  - Registered EPS/revenue-only extraction fields and fixed promotion gates.
- Result:
  - Source integrity passed for 80/80 filings across 10 issuers, including all
    five ADR/global sample names.
  - The packet contains 16 heuristic candidates and 64 heuristic negatives.
  - No return or portfolio outcome label is present in the packet.
- Failure or caveat:
  - The packet is evidence ready, not a validated signal. Precision, recall,
    schema completeness, and revision-pair availability are still unknown.
  - The repository-wide smoke has six unrelated sparse-checkout failures from
    absent `aggressive/` and IWB seed files; the new and adjacent SEC tests pass.
- Root cause:
  - Candidate discovery is a retrieval heuristic. Candidate-only review
    conditions the sample on the heuristic firing and therefore hides false
    negatives and inflates apparent recall.
- Reusable lesson:
  - Freeze the complete bounded denominator and source hashes before labeling.
  - Keep reviewers blind to one another and keep market outcomes out of source
    labeling so financial results cannot influence semantic judgments.
- Next action:
  - Complete two independent 80-filing reviews, adjudicate every disagreement,
    and calculate frozen precision, recall, and registered-schema completeness.
  - Build the deterministic parser only if those gates pass; do not join returns.
- Do-not-repeat:
  - Do not label only heuristic candidates or treat missing labels as negatives.
  - Do not expand to 45 names, join returns, run A/B, or tune extraction rules
    after seeing market outcomes before the gold-set gates pass.
- Evidence files:
  - `docs/run287_sec_guidance_goldset_contract.json`
  - `tools/build_sec_guidance_goldset_packet.py`
  - `tests/sec_guidance_goldset_packet_smoke.py`
  - `docs/CODEX_RUN287_SEC_GUIDANCE_GOLDSET_PACKET_RESULT_20260714.md`
  - `outputs/run287_sec_management_guidance_scout_20260714_hardened_v3/`
  - `outputs/run287_sec_guidance_goldset_packet_20260714/`
### 2026-07-14 - SEC guidance heuristic failed frozen precision before parser work

- Agent: Codex with independent reviewer A and reviewer B agents
- Branch/PR/run:
  - `codex/run287-guidance-goldset-adjudication-20260714`
  - source-only dual review and adjudication; no returns, fullrun, or execution
- Context:
  - The 80-filing packet required two blind reviews and filing-level
    adjudication before any parser, archive expansion, or outcome join.
- Attempt:
  - Independently classified all 80 filings, reconciled exactly three filing-
    level disagreements from frozen text, and evaluated fixed precision/recall
    gates without seeing market outcomes.
- Result:
  - Agreement was 77/80. Adjudicated TP/FP/TN/FN was 13/3/61/1.
  - Recall passed at 92.86%; precision failed at 81.25% versus the fixed 90%.
  - The evaluator returned `CLOSED_SOURCE_PRECISION_OR_RECALL_GATE` and blocked
    parser work, component adjudication, 45-name expansion, returns, and A/B.
- Failure or caveat:
  - Two packet rows were unreadable because allowed attachments were not plain
    extractable text, including a uuencoded PDF payload.
  - Reviewer component counts differed materially, but resolving them cannot
    rescue the already failed mandatory filing precision gate.
- Root cause:
  - The broad text-window heuristic admitted qualitative growth language,
    physical-volume/unit-cost disclosures, and one-time transaction text while
    missing one conditional long-horizon revenue outlook.
- Reusable lesson:
  - Blind-label the entire bounded denominator and adjudicate semantic scope
    before parser tuning or market-outcome access.
  - Stop at the first failed mandatory gate; downstream schema work cannot
    repair source precision without becoming post-result retuning.
- Next action:
  - Register this exact lane as closed and move to an independent planned lane,
    such as the existing accepted-time filing-quality event or forward paper
    evidence, without reusing these rows for threshold tuning.
- Do-not-repeat:
  - Do not add special-case rules for the known NVS, RIO, VZ, or TPL rows.
  - Do not expand this heuristic to 45 names, build its parser, join returns,
    or run portfolio A/B under the same research key.
- Evidence files:
  - `docs/run287_sec_guidance_goldset_adjudication.csv`
  - `tools/evaluate_sec_guidance_goldset_reviews.py`
  - `tests/sec_guidance_goldset_review_gate_smoke.py`
  - `docs/CODEX_RUN287_SEC_GUIDANCE_GOLDSET_REVIEW_GATE_RESULT_20260714.md`
  - `outputs/run287_sec_guidance_goldset_review_gate_20260714/`
### 2026-07-14 - PR CI spends more time fetching archived rebuilds than validating

- Agent: Codex with GitHub dependency audit agent
- Branch/PR/run:
  - `codex/ci-sparse-checkout-cost-20260714`
  - read-only timing audit of PR #271 through #274 followed by workflow-only fix
- Context:
  - Repeated PR checks took about five minutes in checkout before tests or the
    portfolio guard could start.
- Attempt:
  - Compared job-step timings and measured the master Git tree by subtree.
  - Added identical cone-mode sparse checkout contracts to the two PR workflows.
- Result:
  - Seven observed checkouts across PR #271-#273 took 300-321 seconds.
  - PR #273 fetched for 289 seconds and checked out files for about 31 seconds;
    its 145 tests then took 107 seconds, while the guard's post-checkout work
    took about five seconds.
  - The 6.36 GiB master tree is approximately 99.6% `cloud_results/`, dominated
    by repeated dated full-rebuild snapshots. The bounded checkout retains all
    code/test directories and `latest_global_alpha_universe` while excluding
    dated and failed-run copies.
- Failure or caveat:
  - `fetch-depth: 1` limits history but not blobs in the current tree.
  - Sparse checkout can expose a hidden test dependency on an archived path;
    complete PR validation and guard success are mandatory before merge.
- Root cause:
  - Large run artifacts are stored as ordinary Git blobs, and the workflows
    had no sparse path filter. Push and pull-request events also run duplicate
    validation for the same open-PR SHA.
- Reusable lesson:
  - Keep immutable run archives in Actions/Drive and keep only a canonical
    manifest or latest baseline in the code checkout.
  - Optimize the checkout tree before dropping validation coverage.
- Next action:
  - Measure the sparse-checkout PR job timings and merge only if full validation
    and the portfolio guard remain green.
  - Consider removing duplicate push validation in a separate decision; do not
    combine that trigger-policy change with this data-path change.
- Do-not-repeat:
  - Do not restore the entire dated `cloud_results/full_rebuild` archive to
    automatic PR jobs merely to hide an undeclared dependency.
  - Do not rewrite Git history, delete user artifacts, or move LFS data as part
    of this reversible workflow optimization.
- Evidence files:
  - `.github/workflows/pr_validation.yml`
  - `.github/workflows/portfolio_system_guard.yml`
  - `tests/workflow_artifact_smoke.py`

### 2026-07-14 - Forward archives need exact cohorts and a durable state path

- Agent: Codex
- Branch/PR/run:
  - `codex/run287-forward-paper-ledger-recovery-20260714`
  - local recovery and targeted tests; no fullrun or execution
- Context:
  - A valid v2 forward ledger existed in an earlier commit and local outputs,
    but the source had been lost from later squash/merge history and the daily
    collector did not durably append the fixed comparison cohorts.
- Attempt:
  - Restored the original v2 overlay, ledger, tests, and manual workflow exactly
    from commit `2f3c9750`.
  - Added a fail-closed bounded price-universe builder and integrated the lane
    after the completed-NYSE-session gate in the durable estimate workflow.
- Result:
  - Exact 30-name base, 30-name overlay, and 30-name ranks 31-60 control cohorts
    are required for every new decision date.
  - The dedicated price cache contains only current cohort names, unresolved
    prior observations, and SPY and begins on 2026-07-01.
  - Existing 30 observations and their immutable event log were preserved; the
    lane remains `UNDERPOWERED` with 10 distinct true-forward tickers and zero
    resolved 63D outcomes.
- Failure or caveat:
  - The pre-v2 overlay lacks `free_data_base_selection_rank`, so it cannot be
    used to invent historical base/control membership. It remains outcome-
    refreshable but cannot seed a new fixed-cohort capture.
  - The canonical tracked score snapshot has feature date 2026-06-24. Fresh
    estimate evidence does not make that base ranking a same-day score refresh.
- Root cause:
  - Source recovery and output preservation were not coupled to a durable daily
    append path, and a candidate-only file cannot reconstruct an unselected
    control cohort.
- Reusable lesson:
  - Persist forward state in both a serialized global path and immutable per-run
    evidence. Derive comparison cohorts from the contemporaneous full ranked
    universe, never from the selected book.
  - Bound price refreshes by unresolved evidence instead of repeatedly fetching
    the entire universe.
- Next action:
  - Merge only after targeted and complete PR CI pass, seed or verify the global
    Drive state without overwriting a newer ledger, and inspect the first
    scheduled exact-cohort run.
- Do-not-repeat:
  - Do not backfill observations before their recorded source time.
  - Do not infer base or control membership from top-30 candidates.
  - Do not use FMP calendar HTTP 402, fullrun, production, or live execution for
    this lane.
- Evidence files:
  - `tools/run_free_data_forward_paper_ledger.py`
  - `tools/build_forward_paper_price_universe.py`
  - `.github/workflows/earnings_estimates_daily.yml`
  - `docs/CODEX_RUN287_FORWARD_PAPER_LEDGER_RECOVERY_RESULT_20260714.md`

### 2026-07-14 - The first durable forward run passed while vendor coverage stayed partial

- Agent: Codex
- Branch/PR/run:
  - PR #276 merge `29060b0c3731cd74b11818e17ec8af378ac2625b`
  - GitHub Actions run `29303018492`
- Context:
  - The recovered ledger needed one real completed-session execution to prove
    that cache/Drive restore, exact cohorts, bounded prices, append-only events,
    artifact upload, and Drive persistence work together.
- Attempt:
  - Dispatched the manual 16-name default watchlist on merged `master`; no
    fullrun, broad catch-up, portfolio A/B, or execution path was enabled.
- Result:
  - The run succeeded in 7m03s and used the completed 2026-07-13 NYSE session.
  - Exact 30/30/30 cohorts produced 60 unique current names, 60 new signal
    observations, and 30 next-close references for the earlier decision date.
  - The ledger now has 90 observations, 11 distinct true-forward tickers, and
    zero resolved 63D outcomes; the review state remains `UNDERPOWERED`.
  - The bounded price cache wrote 61 of 61 tickers with zero failures.
  - Current Drive ledger and overlay state matched the artifact with zero
    differences; immutable per-run copies also exist.
- Failure or caveat:
  - Only 10 of 16 requested watchlist names had true forward estimates. The
    collector reported `blocked_partial_coverage` and 18 vendor-blocked errors.
  - The queue acknowledgement was absent because this was a manual watchlist
    smoke, not an incremental 993-name scheduled queue run.
- Root cause:
  - Free vendor entitlement and symbol coverage remain incomplete even when the
    archive workflow itself is healthy.
- Reusable lesson:
  - Separate transport/workflow health from signal coverage. Partial vendor
    coverage must remain missing-neutral and must not invalidate exact cohort
    persistence or be presented as full-universe coverage.
  - A source observed after a session close must enter at the next close; the
    just-completed close cannot be reused as its reference.
- Next action:
  - Let the serialized scheduled queue continue bounded incremental collection,
    inspect the first scheduled queue manifest, and wait for frozen sample gates
    before any portfolio A/B.
- Do-not-repeat:
  - Do not promote 62.5% watchlist coverage to a 993-name coverage claim.
  - Do not use the 2026-07-13 close as the entry reference for the cohort
    observed at 2026-07-14T03:16:59Z.
  - Do not run fullrun, production, live trading, or return-driven retuning.
- Evidence files:
  - `outputs/earnings_estimates_daily_29303018492/`
  - `docs/CODEX_RUN287_FORWARD_PAPER_LEDGER_RECOVERY_RESULT_20260714.md`

### 2026-07-14 - Positive SEC event point estimates failed clustered OOS confidence

- Agent: Codex
- Branch/PR/run:
  - `codex/run287-sec-filing-quality-closure-20260714`
  - frozen existing output; no rerun, fullrun, or portfolio replay
- Context:
  - The preregistered accepted-time filing-quality event had complete output
    evidence, but its producer and smoke were lost from later squash history.
- Attempt:
  - Restored only the exact single-source producer and offline smoke from commit
    `2f3c9750`, verified frozen output and producer hashes, and audited the fixed
    power and return gates.
- Result:
  - Exact acceptance was 100% for 115,185 eligible ticker events; the source
    screen contained 113,466 unique issuer/accession events.
  - OOS and OOS2 were well powered, but their 63D filing-week bootstrap lower
    bounds were -1.2681%p and -0.6535%p. OOS 21D direction was -0.2468%p.
  - The existing `REJECT_SOURCE_SCREEN` verdict was confirmed and the exact
    combination was added to the do-not-repeat registry.
- Failure or caveat:
  - Large full-period positive-minus-negative return does not generalize with
    nonnegative clustered confidence in the registered OOS windows.
  - Current ticker identity is not PIT historical index membership.
- Root cause:
  - The accounting-improvement event has weak and unstable conditional return
    separation in recent periods despite a strong long-history average.
- Reusable lesson:
  - Apply power checks before interpretation, but do not waive clustered OOS
    confidence merely because the sample is large or the point estimate is
    positive.
  - Recover rejected-lane code only for reproducibility; never interpret code
    availability as permission to tune after outcomes.
- Next action:
  - Keep the historical SEC event lane closed. Continue forward paper evidence
    and open a portfolio A/B only for a genuinely independent source that first
    passes its frozen single-source gates.
- Do-not-repeat:
  - Do not change event component thresholds, horizons, weights, tickers, eras,
    or bootstrap units after this rejection.
  - Do not build Main veto or Concentrated replacement arms from this event.
- Evidence files:
  - `outputs/sec_filing_quality_event/source_screen_summary.json`
  - `tools/run_sec_filing_quality_event.py`
  - `docs/CODEX_RUN287_SEC_FILING_QUALITY_SOURCE_SCREEN_CLOSURE_20260714.md`

### 2026-07-14 - Current scoring needs an exact-close lane and explicit symbol lifecycle

- Agent: Codex
- Branch/PR/run:
  - `codex/run287-scored-latest-20260713`
  - local bounded refresh for completed NYSE session `2026-07-13`
- Context:
  - The canonical tracked `scored_latest.csv` still represented the prior full
    rebuild while the source price cache was split across several stale dates.
  - A current score was needed without running fullrun or changing any book.
- Attempt:
  - Restored the previously validated non-ranking feature/model/score helpers.
  - Added a source-cache-immutable incremental lane that downloads a short
    provider overlap, recomputes 42 registered technical fields, applies the
    frozen 238-feature scaler and model heads, and emits an append-only packet.
  - Ran the exact-session gate before download and required every current
    context ticker to have the 2026-07-13 close.
- Result:
  - 989/989 current-context tickers have an exact 2026-07-13 close; future
    provider rows are zero and all ticker refresh audits pass.
  - The refreshed snapshot contains 989 unique tickers, 705 columns, finite
    scores, 347 research-eligible names, and exact ranks 1 through 347.
  - All six non-ranker prediction heads are nonzero for all 989 rows. The new
    score has 0.9121 Spearman correlation on 738 names shared with the prior
    canonical snapshot.
  - The canonical score file and append-only output copy have identical SHA-256
    `9cbb6586f995b59446d4c65d67acca3c428ebfbf9c75d1e33ebde58efcf906a0`.
- Failure or caveat:
  - The first pass blocked at 988/989 because stale universe symbol `IAC` has no
    2026-07-13 quote. SEC identity and provider metadata show the same issuer
    now trades as `PPLI`; the successful pass records explicit alias
    `IAC=PPLI` and uses PPLI close 45.89 without rewriting historical identity.
  - A diagnostic overlay using the archived estimate signal snapshot has no
    local listing-status source, so 989 lifecycle rows remain missing-neutral.
    Its top-30 differences are diagnostic only.
  - Initial PR validation passed 150/151 but the new smoke could not import in
    the minimal CI image because CatBoost was loaded at module import time.
    Moving CatBoost imports into the actual scoring functions preserved runtime
    behavior and lets pure contract tests run without the optional dependency.
- Root cause:
  - Daily operations updated prices and forward evidence but did not own a
    current full-universe score refresh. Symbol lifecycle and the score audit's
    stale `pred_*` merge collision were not explicit in that path.
- Reusable lesson:
  - Fail closed on the exact completed session, preserve price caches, and put
    symbol changes in a reviewed logical-to-provider map with provenance.
  - Drop stale prediction columns before merging new model heads; otherwise
    pandas suffixes can silently route registered scoring to default zeros.
  - Heavy optional model libraries must be imported at the execution boundary,
    not at module import time, so low-cost contract CI stays usable.
  - A score observed after the close is eligible only for the next close. Never
    revise an immutable forward cohort already recorded for the same date.
- Next action:
  - Run targeted and complete CI, publish this lane, then use the refreshed
    ranking only for a separate selector-diff review. Do not mutate target
    books or the 2026-07-13 forward ledger without a new decision-time gate.
- Do-not-repeat:
  - Do not carry the 2026-07-10 IAC close into 2026-07-13.
  - Do not overwrite the Google Drive source cache or rerun full history for a
    one-session score update.
  - Do not treat the diagnostic overlay as a portfolio instruction while its
    lifecycle evidence is missing-neutral.
- Evidence files:
  - `outputs/run287_scored_latest_refresh_20260714_close_20260713/manifest.json`
  - `outputs/run287_scored_latest_refresh_20260714_close_20260713_v2/manifest.json`
  - `outputs/free_data_selection_overlay_scored_20260713_v2/summary.json`
  - `docs/CODEX_RUN287_SCORED_LATEST_REFRESH_RESULT_20260714.md`

### 2026-07-14 - Exact-close scoring still needs benchmark, macro, and accepted-time SEC completion

- Agent: Codex
- Branch/run:
  - `codex/run287-decision-complete-frame-20260714`
  - bounded current decision for completed NYSE session `2026-07-13`
- Context:
  - The 989-ticker price/technical score packet was exact-close, but benchmark
    and macro fields still represented the prior decision substrate and the
    canonical accepted-time SEC index ended at July 9.
- Attempt:
  - Restored the previously validated isolated macro, official FRED benchmark,
    exact Companyfacts, and complete-cross-section contracts.
  - Added an EDGAR daily-index prefilter that requests submissions JSON only
    for universe CIKs with relevant July 10/13 filings.
  - Rebuilt the 989-row selection context, refreshed the only new statement
    candidate (DAL), and regenerated the frozen 238-feature scaled matrix.
- Result:
  - Macro passed 9/9 market, 13/13 FRED, and 49/49 finite-column coverage.
  - Official FRED SP500 was refreshed to the latest observation available by
    the decision time, July 10; the previous five-day tolerance would have
    incorrectly accepted July 9 without fetching.
  - SEC discovery found 56 relevant filings across 49 CIKs. All 56 have exact
    acceptance, zero future rows, 55 metadata-only event rows, and one 10-Q.
  - DAL's July 10 10-Q resolved with 331 exact Companyfacts records, 271
    selected records, 35 panel rows, 71 changed shared values, and 41 changed
    frozen model inputs.
  - The final frame has 989 unique tickers, 238 model features, 100% finite
    scaled coverage, zero missing-neutral violations, and zero future rows.
  - Total bounded requests were 55; source caches, canonical SEC index,
    scored_latest, target books, and forward ledgers were not mutated.
  - Local Tier-1 PR validation passed 159/159.
- Failure or caveat:
  - The first frame attempt stopped on mixed tz-aware/tz-naive acceptance
    timestamps. The second stopped while serializing a mixed period type. Both
    append-only failure directories remain preserved; `v3` is the valid packet.
  - Current Companyfacts is current-vintage and current-decision-only. Historical
    PIT membership remains unclean, so no historical or production claim is
    permitted.
- Root cause:
  - An exact current stock close does not make global or filing-derived model
    inputs current. The older benchmark freshness gate was too permissive, and
    refreshing all 989 SEC CIKs would have hidden the real one-statement delta.
- Reusable lesson:
  - Prefilter recent EDGAR daily indexes, then fetch exact submissions only for
    matching universe CIKs. Require the latest benchmark session actually
    available at decision time, not a broad stale-day tolerance.
  - Normalize UTC storage representation before frozen feature formulas, while
    retaining the exact source instant for leakage checks.
  - Keep producer row flags false; certify completeness only in a separate
    hash-pinned manifest with ranking and portfolio actions still disabled.
- Next action:
  - Produce a separate score-only packet from the verified frame, then run the
    pinned advisory selector and 25/50/100 bps cost comparison. Do not mutate a
    target book or run fullrun.
- Do-not-repeat:
  - Do not infer a complete decision frame from current prices alone.
  - Do not accept a five-business-day-old benchmark when a newer observation
    was already publicly available.
  - Do not refresh all universe submissions when daily-index prefiltering can
    isolate the exact candidate CIKs.
  - Do not delete failed append-only outputs or promote current-vintage data to
    historical PIT evidence.
- Evidence files:
  - `outputs/run287_macro_sidecar_20260714_close_20260713/manifest.json`
  - `outputs/run287_benchmark_event_sidecar_20260714_close_20260713_v2/manifest.json`
  - `outputs/run287_recent_sec_delta_20260714_close_20260713/manifest.json`
  - `outputs/run287_recent_companyfacts_20260714_close_20260713/manifest.json`
  - `outputs/run287_current_decision_frame_20260714_close_20260713_v4/manifest.json`
  - `docs/CODEX_RUN287_CURRENT_DECISION_FRAME_20260714.md`

### 2026-07-14 - Complete current inputs must be rescored before any selector comparison

- Agent: Codex
- Branch/run:
  - `codex/run287-current-score-only-20260714`
  - score-only research packet for completed NYSE session `2026-07-13`
- Context:
  - The exact-close 989-ticker decision frame passed its data gate, but the
    prior score-only runner was tied to an older feature manifest plus a
    separate verifier and could not safely consume the new single manifest.
- Attempt:
  - Added a single-manifest, hash-pinned lane for the four frozen linear heads.
  - Verified the scaled matrix, selection context, ticker coverage, frozen
    model metadata, availability timestamps, ticker order, and independent
    matrix/engine parity before emitting any predictions.
  - Added fail-closed fixtures for a wrong manifest hash, future feature
    availability, and ranking-enabled model metadata.
- Result:
  - All 989 tickers and 3,956 prediction cells are finite; all four frozen
    heads match independent direct matrix calculations within `1e-16`.
  - The source order is preserved, network requests are zero, and no score
    sort, rank, selector, backtest, fullrun, or source/target-book mutation ran.
  - The earlier embedded predictions were finite for only 738 tickers. The
    complete missing-neutral matrix provides first-time scores for 251 tickers.
  - Local Tier-1 PR validation passed `160/160` in 238.8 seconds.
- Failure or caveat:
  - All 738 overlap rows changed in every head and overlap correlations range
    from 0.3115 to 0.8025. The embedded prior predictions are not a control
    replay because their decision substrate was incomplete and different.
  - Raw `decision_feature_complete` remains false and current ticker identity
    is not PIT historical membership.
- Root cause:
  - Price freshness and complete current-decision inputs were established in
    separate stages. Reusing embedded prior predictions would silently ignore
    the completed macro, benchmark, and accepted-time SEC/fundamental matrix.
- Reusable lesson:
  - Freeze and verify the complete decision-frame manifest first, then score
    every ticker in source order with the frozen model metadata. Treat prior
    prediction deltas as sensitivity diagnostics, never as selector evidence.
  - Independent head parity proves arithmetic only; it does not prove the
    cross-sectional score stack, eligibility, turnover, or portfolio outcome.
- Next action:
  - Run a separate pinned score-stack parity audit with ranking and selection
    still disabled. If it passes, open an advisory selector diff and
    25/50/100 bps turnover-cost review without changing a target book.
- Do-not-repeat:
  - Do not feed the old two-manifest dry-run contract with the new decision
    frame by bypassing its verifier relation.
  - Do not sort or choose securities from raw head deltas.
  - Do not interpret 989 finite predictions as historical CAGR/MDD evidence.
- Evidence files:
  - `outputs/run287_current_decision_score_only_20260714_close_20260713/manifest.json`
  - `tools/run_run287_current_decision_score_only.py`
  - `tests/run287_current_decision_score_only_smoke.py`
  - `docs/CODEX_RUN287_CURRENT_DECISION_SCORE_ONLY_20260714.md`

### 2026-07-14 - Score-stack parity must verify live prediction passthrough, not only deterministic zeros

- Agent: Codex
- Branch/run:
  - `codex/run287-current-score-stack-20260714`
  - non-ranking score-stack audit for completed NYSE session `2026-07-13`
- Context:
  - The complete 989 x 238 current-decision frame and four frozen linear heads
    had passed, but the older score-stack audit could not be trusted as a score
    control: every emitted linear and CatBoost prediction was zero.
- Attempt:
  - Froze the current decision and score-only manifests plus the older READY
    score-stack manifest as an engine-artifact anchor.
  - Removed embedded stale `pred_*` fields before joining the six current
    non-ranker heads, then verified CatBoost batch/chunk parity, adaptive
    weights, exact prediction passthrough, ticker order, and two-run registered
    stack determinism.
  - Added low-cost regression fixtures that do not require CatBoost.
- Result:
  - All six active heads are finite, nonzero, and nonconstant across 989 names.
  - Fresh prediction passthrough passed 6/6, CatBoost parity 2/2, and registered
    stack determinism 13/13.
  - The registered engine marks 347 tickers eligible; the frozen DD corporate
    action quarantine is retained. No sort, rank, selector, sizing, book write,
    backtest, fullrun, network request, or trade ran.
  - Local PR validation passed `161/161` in 340.7 seconds.
- Failure or caveat:
  - The 2026-07-10 score-stack packet's deterministic parity was a false comfort
    because both compared runs consumed the same silent zeros. Its score values
    must never be used as a parity control.
  - `decision_feature_complete` and PIT universe membership remain false. This
    output is a current advisory substrate, not historical alpha evidence.
- Root cause:
  - The context already carried prediction fields. A merge created suffixed
    columns, so registered scoring could not find the expected names and used
    its missing-column zero defaults.
- Reusable lesson:
  - Before a current model join, remove stale predictions explicitly and prove
    the fresh values survive the join. Determinism alone cannot detect a
    deterministic all-zero failure.
  - Use an older READY packet only to pin immutable engine artifacts when its
    emitted values are independently shown to be invalid.
- Next action:
  - Run a separate no-write Main/Concentrated selector audit from the immutable
    current score stack, followed by advisory turnover and 25/50/100 bps cost
    comparison. Keep target books, fullrun, and trading disabled.
- Do-not-repeat:
  - Do not merge fresh predictions into a context that still owns `pred_*`.
  - Do not accept score-stack parity without nonzero/nonconstant head activity
    and exact input-to-output passthrough checks.
  - Do not merge PR #280 or use its incomplete partial ranking as current
    selector evidence.
- Evidence files:
  - `outputs/run287_current_decision_score_stack_20260714_close_20260713/manifest.json`
  - `tools/run_run287_current_decision_score_stack_audit.py`
  - `tests/run287_current_decision_score_stack_smoke.py`
  - `docs/CODEX_RUN287_SYSTEM_FLOW_AND_SCORE_STACK_20260714.md`

### 2026-07-14 - A valid current score stack is not an executable transition plan

- Agent: Codex
- Branch/run:
  - `codex/run287-selector-no-write-20260714`
  - exact-close current selector audit for completed NYSE session `2026-07-13`
- Context:
  - The complete current decision frame and six-head registered score stack had
    passed, but holdings, current marked cash, official prior-book semantics,
    candidate relative strength, transition costs, and held-security risk had
    not yet been reconciled in one no-write gate.
- Attempt:
  - Restored the exact pinned Git-object loader, crisis-state sidecar, official
    selector adapter, and bounded SOXX price recovery from the previously
    verified policy-reproduction branch.
  - Advanced the pinned crisis state and all four selector benchmarks to the
    2026-07-13 close, then ran the official policy commit on 347 registered
    names under Main strict, Main prior-hold bridge, and Concentrated strict.
  - Compared every advisory weight with both the frozen official prior book and
    the exact-close marked account. Added 25/50/100 bps cost, concentration,
    held-risk conflict, and unassessed-new-entry diagnostics.
- Result:
  - The pinned crisis state is GREEN and deterministic. The selector itself
    used zero network requests and emitted no target book or order.
  - Main one-way turnover is 50.1923% strict and 44.7147% bridge. Concentrated
    turnover is 60.8017% and its advisory cash is 34.0937% versus 17.4686%
    marked cash.
  - Main strict has two incremental buys into WATCH/ALERT holdings, one under a
    freeze warning; the bridge has four such conflicts, two under freeze.
    Concentrated has none, but two proposed new entries are not yet covered by
    the holding-risk watch. Every scenario remains review-only.
  - Local PR validation passed `165/165` in `427.1` seconds.
- Failure or caveat:
  - This is one current date, not a policy-book sequence or historical replay.
    It cannot establish CAGR/MDD improvement or transition stability.
  - Concentrated high cash is mostly structural: risk caps leave 30.625%
    unallocated before the neutral-regime 0.95 gross multiplier raises cash to
    34.0937%.
  - Six official prior holdings are currently ineligible as new entries. The
    bridge is a transition diagnostic, not permission to grandfather them.
- Root cause:
  - Correctly rescoring the complete input substrate materially changes the
    current cross-section. Immediate execution would convert repaired data
    integrity into large turnover, cost, and candidate-risk uncertainty.
- Reusable lesson:
  - Always compare selector output with exact-close marked accounts as well as
    frozen target books; they answer different questions.
  - Include cash in one-way turnover, exclude cash from transaction fees, and
    intersect proposed incremental buys with held-security risk warnings.
  - A GREEN market crisis state does not imply full investment when name caps,
    candidate gates, and regime capacity independently constrain gross.
- Next action:
  - Build a no-order risk packet for every proposed new entry, then append
    selector observations across distinct future decision weeks. Do not choose
    a transition rule, mutate a book, or run fullrun from this one-date result.
- Do-not-repeat:
  - Do not treat a current selector projection as historical CAGR/MDD evidence.
  - Do not hide turnover by comparing only with stale target weights.
  - Do not increment ALERT/WATCH holdings or buy unassessed new entries merely
    because the market-level crisis state is GREEN.
  - Do not grid-search cash, turnover, or replacement thresholds after seeing
    this packet.
- Evidence files:
  - `outputs/run287_current_crisis_state_20260714_close_20260713/manifest.json`
  - `outputs/run287_selector_benchmark_price_20260714_close_20260713/manifest.json`
  - `outputs/run287_current_selector_no_write_20260714_close_20260713_v2/manifest.json`
  - `docs/CODEX_RUN287_CURRENT_SELECTOR_NO_WRITE_RESULT_20260714.md`

### 2026-07-14 - A candidate risk packet closes missing data, not the transition gate

- Agent: Codex
- Branch/run:
  - `codex/run287-candidate-risk-no-write-20260714`
  - exact-close proposed-new-entry risk packet for `2026-07-13`
- Context:
  - The current selector proposed seven new entries that were absent from the
    marked accounts and therefore outside the held-security risk archive.
- Attempt:
  - Derived the exact candidate union mechanically from the hash-pinned
    no-write selector comparison.
  - Reused the held-security price-feature and classification functions without
    adding candidate-specific thresholds.
  - Joined immutable long histories through 2026-07-10 to the hash-pinned
    provider increment for 2026-07-13, and verified SPY through the macro
    manifest and market-component audit.
  - Added fail-closed tests for future rows, overlap mismatch, SPY hash mismatch,
    source mutation, deterministic rerun, and non-executable safety fields.
- Result:
  - All seven candidates had exact 2026-07-13 closes and sufficient history.
    STX is ALERT; AMAT and COHU are WATCH; ARM, DELL, FTNT, and PANW are NORMAL.
  - The maximum 130-session provider overlap error was about `1.14e-7`, below
    the frozen `1e-5` ceiling. Network requests were zero and source inputs
    remained unchanged.
  - The first run archived seven events and the exact same-date rerun appended
    zero. No selector weight, target book, cash, order, backtest, fullrun, or
    production state changed.
  - Local standard PR validation passed `166/166` in `228.94` seconds.
- Failure or caveat:
  - ARM's -7.55% one-session move did not fire the narrow frozen quantile
    contract. NORMAL is not a complete company-risk review or buy evidence.
  - One date cannot establish candidate risk efficacy, transition stability,
    or CAGR/MDD improvement.
- Root cause:
  - The held-security watch intentionally covered current positions only; the
    candidate set was not known until the repaired current selector ran.
- Reusable lesson:
  - Evaluate proposed entries with the exact same preregistered contract as
    holdings, but keep candidate state separate from selector alpha and sizing.
  - Pin both long-history and current-increment hashes, validate their overlap,
    and verify the benchmark through its owning manifest before classification.
- Next action:
  - Append the unchanged selector and risk packets across distinct completed
    decision weeks. Review STX/AMAT/COHU manually, but do not retune or convert
    the warning into a forced trade rule.
- Do-not-repeat:
  - Do not treat NORMAL as buy authorization.
  - Do not tune risk thresholds after seeing the 2026-07-13 semiconductor drop.
  - Do not use this current forward packet as seven-year CAGR/MDD evidence.
- Evidence files:
  - `outputs/run287_candidate_risk_watch_20260714_close_20260713/summary.json`
  - `docs/run287_candidate_risk_watch_contract.json`
  - `tools/build_run287_candidate_risk_watch.py`
  - `tests/run287_candidate_risk_watch_smoke.py`
  - `docs/CODEX_RUN287_CANDIDATE_RISK_WATCH_RESULT_20260714.md`

### 2026-07-14 - Conditional exact-packet ingestion must not substitute another selector

- Agent: Codex
- Branch/run:
  - `codex/run287-decision-week-archive-20260714`
  - first exact-close decision observation for `2026-07-13` / `2026-W29`
- Context:
  - The no-write selector and proposed-candidate risk packets were valid, but
    no durable common archive existed for distinct-date and decision-week
    stability measurement.
- Attempt:
  - Added a frozen identity contract for the policy commit, selector contract,
    held-risk contract, candidate-risk contract, and three scenario keys.
  - Normalized decision, scenario, position/cash, and candidate-risk events into
    separate append-only histories with same-date exact-payload enforcement.
  - Wired conditional ingestion and archive persistence into the completed-close
    daily workflow after the held-risk step.
- Result:
  - The first run appended 1 decision, 3 scenarios, 50 position/cash rows, and
    7 candidate-risk rows. The exact rerun appended zero in every family.
  - There is one decision date and one ISO week, so neither the four-week early
    review nor twelve-week minimum gate is met. Archive promotion stays false.
  - A missing current-date Run287 packet records SKIPPED without overwriting the
    last READY manifest or history. Cache, GitHub artifact, and Drive persistence
    are wired under `paper_archive/run287_decision_observation_archive`.
  - Local standard PR validation passed `167/167` in `212.23` seconds.
- Failure or caveat:
  - The workflow ingests only an already validated exact Run287 packet. It does
    not yet generate the decision frame, score stack, selector, or candidate
    risk packet automatically.
  - The existing daily operating selector is semantically different and is not
    accepted as a fallback.
- Root cause:
  - The repaired Run287 current-decision stages were developed as hash-pinned
    local research tools; the daily workflow predates that pipeline and only
    produces its separate operating outputs.
- Reusable lesson:
  - Separate durable archive ingestion from upstream packet generation. A safe
    missing-input skip is better than silently changing selector semantics.
  - Exclude environment-specific paths and timestamps from same-date event
    identity, while freezing semantic rows and policy/contract identities.
- Next action:
  - Design a separate cost-audited exact Run287 packet producer workflow. Do
    not invoke fullrun or reuse the daily operating selector to fill missing
    weeks.
- Do-not-repeat:
  - Do not count a skipped day as a decision observation or decision week.
  - Do not accept an older observation after a newer archived close.
  - Do not interpret four or twelve weeks alone as promotion without resolved
    forward outcomes and a separate approval gate.
- Evidence files:
  - `outputs/run287_decision_observation_archive/manifest.json`
  - `docs/run287_decision_observation_archive_contract.json`
  - `tools/archive_run287_decision_observation.py`
  - `tests/run287_decision_observation_archive_smoke.py`
  - `docs/CODEX_RUN287_DECISION_OBSERVATION_ARCHIVE_RESULT_20260714.md`

### 2026-07-14 - Exact packet automation must require an explicit same-close registry

- Agent: Codex
- Branch/run:
  - `codex/run287-exact-packet-producer-20260714`
  - zero-network selector/risk replay for the 2026-07-13 close
- Context:
  - The decision archive could ingest a validated packet but could not create
    the no-write selector and proposed-candidate risk pair.
- Attempt:
  - Added a hash-pinned input-registry contract separating the expensive
    decision-frame/score-stack refresh from the zero-network selector/risk
    stage.
  - Added portable manifest and price-map resolution that verifies content
    hashes before replacing stored Windows paths.
  - Wired the daily workflow to use producer paths explicitly and disabled
    discovery fallback when the producer is not ready.
  - Hardened archive contract hashing against Windows checkout line-ending
    conversion by requiring both the committed Git blob hash and parsed JSON
    equality.
- Result:
  - The actual 2026-07-13 producer reproduced three scenarios and the same
    seven proposed entries in about 17.9 seconds with zero network requests.
  - The exact rerun reused the existing packet. Archive ingestion appended zero
    in all four history families because the normalized decision was identical.
  - Missing registry skips; stale or changed registry blocks. No target book,
    order, backtest, fullrun, production, or live-trading state changed.
  - Local standard PR validation passed `168/168` in `225.10` seconds.
- Failure or caveat:
  - The daily workflow still needs the upstream exact-close decision frame,
    score stack, crisis/benchmark inputs, and registry to be produced for each
    date. This change does not claim that expensive half is automated.
- Root cause:
  - The valid local research packet used hash-pinned but environment-specific
    paths, while the daily workflow had neither a semantic input handoff nor a
    safe way to distinguish current Run287 inputs from its separate operating
    selector.
- Reusable lesson:
  - Split costly source refresh from deterministic portfolio projection, but
    join them through one exact-date hash registry rather than path discovery.
  - A restored packet is not current evidence unless its registry, close date,
    source hashes, and prior producer provenance all match.
- Next action:
  - Build the bounded upstream input-registry producer with explicit SEC and
    market request ceilings; do not run fullrun or silently reuse a prior-date
    registry.
- Do-not-repeat:
  - Do not accept a same-date packet solely because its directory name matches.
  - Do not fall back to the daily operating selector when Run287 inputs are
    missing.
  - Do not count producer automation as historical CAGR/MDD improvement.
- Evidence files:
  - `docs/run287_exact_packet_producer_contract.json`
  - `tools/run_run287_exact_packet_producer.py`
  - `tests/run287_exact_packet_producer_smoke.py`
  - `docs/CODEX_RUN287_EXACT_PACKET_PRODUCER_RESULT_20260714.md`

### 2026-07-14 - Exact input publication must be explicit and immutable by close

- Agent: Codex
- Branch/run:
  - `codex/run287-upstream-input-registry-20260714`
  - actual 2026-07-13 registry and fresh-root selector/risk replay
- Context:
  - The exact packet producer was deterministic after a registry existed, but
    the validated local registry was hand assembled and the daily workflow
    could not safely distinguish one of several similarly named manifests.
  - The 2026-07-13 semiconductor shock also raised pressure to change portfolio
    risk rules before the one-date warning had resolved outcomes.
- Attempt:
  - Added an explicit twelve-path source-bundle contract and a zero-discovery,
    zero-network registry builder.
  - Validated dynamic status/date/safety fields, required manifest output
    hashes, all 363 price-map sources, and six frozen input hashes.
  - Added immutable dated publication, exact rerun reuse, same-date collision
    blocking, older-date blocking, and safe missing-bundle behavior.
  - Wired the registry attempt between the held-risk watch and exact packet
    producer in the daily completed-close workflow.
- Result:
  - The actual registry built in about 0.33 seconds with zero failures and hash
    `f592436927f961ea717467c1db90bab4d4909d18281db9b94ab3758d1fb655c4`.
  - A fresh packet replay completed in about 11.47 seconds with three scenarios
    and the same seven candidates. Selector output matched the prior packet on
    50 rows/15 semantic columns; candidate risk matched on 7 rows/53 semantic
    columns.
  - The 2026-07-13 marked accounts remained Main -5.4295% and Concentrated
    -6.0107% for the session. Broad crisis stayed GREEN, while ALERT weights
    were 26.0836% and 27.7027%, respectively. SNDK generated about 62.6% of the
    Concentrated session loss.
  - No network request, target-book write, order, backtest, fullrun, production,
    live-trading, cash-policy, or selector-weight mutation occurred.
  - Full local PR validation passed `169/169` in `236.11` seconds.
- Failure or caveat:
  - The workflow still needs an upstream producer to publish the exact source
    bundle for each completed close. The builder intentionally does not infer
    paths from directory names.
  - One shock does not prove that an exit, trim, replacement, or cash change
    improves forward or historical CAGR/MDD.
- Root cause:
  - Operational reproducibility and alpha evidence are separate bottlenecks.
    The first required a deterministic handoff; the second still requires
    resolved forward observations or a true historical PIT source.
- Reusable lesson:
  - Freeze explicit upstream paths and their internal outputs before running a
    selector. Never use latest-file discovery to bridge research stages.
  - Security-level warnings can be severe while the broad crisis state is
    green, but observation alone is not authority to change a book.
- Next action:
  - Build the bounded upstream source-bundle orchestrator without fullrun.
  - In parallel, continue the unchanged weekly observation archive and advance
    the timestamped PIT estimate/guidance source gate; do not wait for twelve
    weeks to perform data-source validation.
- Do-not-repeat:
  - Do not turn the 2026-07-13 shock into a tuned stop, partial resize, cluster
    cap, generic technical-risk rule, or immediate portfolio replacement.
  - Do not count registry automation as CAGR/MDD improvement.
  - Do not overwrite an immutable same-date registry after any input changes.
- Evidence files:
  - `docs/run287_exact_packet_input_source_bundle_contract.json`
  - `tools/build_run287_exact_packet_input_registry.py`
  - `tests/run287_exact_packet_input_registry_smoke.py`
  - `docs/CODEX_RUN287_EXACT_PACKET_INPUT_REGISTRY_RESULT_20260714.md`

### 2026-07-14 - Premium estimate metadata is not PIT or sample entitlement

- Agent: Codex
- Branch/run:
  - `codex/run287-nasdaq-zeeh-sample-20260714`
  - local `20260714_local_preflight`
- Context:
  - Historical analyst-consensus revisions remain the principal external-data
    gap after the accepted-time SEC management-guidance source lane failed its
    preregistered precision gate.
  - Nasdaq Data Link exposes public metadata for the premium ZACKS/EEH history
    table, whose primary key includes `obs_date`, but a prior keyless data
    request returned HTTP 403.
- Attempt:
  - Added a secret-safe probe limited to two HTTP requests and 50 returned
    rows, with append-only raw evidence and SHA-256 provenance.
  - Registered fail-closed checks for row limits, future dates, duplicate
    provider keys, exact timestamp coverage, stable identity, delisted fields,
    ADR identity, and immutable collisions.
  - Ran the local preflight without a configured provider key.
- Result:
  - The local status was `BLOCKED_CREDENTIAL_MISSING` with exactly zero HTTP
    requests and no provider charge or trial activation.
  - Fixture validation passed for missing-key, entitlement, 50-row, date-only,
    future-row, row-limit, redaction, idempotence, and collision paths.
  - Full local PR validation passed `170/170` in `214.76` seconds.
  - Return joins, source screen, portfolio A/B, book mutation, orders, fullrun,
    production, and live trading remained prohibited.
- Failure or caveat:
  - No entitled sample has been received, so actual EEH columns, stable-ID,
    delisted, ADR, and exact timestamp coverage remain unverified.
  - A date-only `obs_date` cannot satisfy the existing 100% exact-timestamp
    source gate and must not be promoted by assigning a synthetic time.
- Root cause:
  - Public premium-table metadata proves the dataset identity, not data access
    or Run287's PIT and historical-universe requirements.
- Reusable lesson:
  - Separate schema-review readiness from source-screen readiness.  A 50-row
    response is evidence for procurement only until exact availability and
    historical security identity pass the frozen audit.
  - Missing credentials should make zero requests; entitlement failures should
    stop after one bounded attempt and never leak the key into artifacts.
- Next action:
  - If an existing self-service ZEEH-entitled key becomes available, run one
    bounded sample probe and audit its real columns.  Do not authorize a paid
    purchase from metadata alone.
- Do-not-repeat:
  - Do not retry the same keyless ZACKS/EEH data request.
  - Do not coerce `obs_date` to a fabricated exact timestamp.
  - Do not infer stable delisted or ADR identity from a current ticker.
  - Do not join returns or run portfolio A/B from a schema sample.
- Evidence files:
  - `docs/run287_nasdaq_zeeh_sample_contract.json`
  - `tools/probe_run287_nasdaq_zeeh_sample.py`
  - `tests/run287_nasdaq_zeeh_sample_smoke.py`
  - `docs/CODEX_RUN287_NASDAQ_ZEEH_SAMPLE_PROBE_RESULT_20260714.md`
  - `outputs/run287_nasdaq_zeeh_sample/20260714_local_preflight/`
  - `outputs/run287_exact_packet_input_registry_20260714_local/`

### 2026-07-14 - Risk warnings need resolved downside and recovery outcomes

- Agent: Codex
- Branch/run:
  - `codex/run287-risk-outcome-strengthening-20260714`
  - local `run287_risk_outcome_archive_20260714_local`
- Context:
  - The exact-close held and candidate risk watches produced review states, but
    every archived candidate row remained `UNRESOLVED` and there was no tool to
    learn whether warnings predicted additional weakness or a strong rebound.
  - Converting the 2026-07-13 semiconductor shock directly into a stop, exit,
    resize, cluster cap, or cash rule would repeat rejected hindsight tuning.
- Attempt:
  - Added a separate append-only outcome archive for held and proposed-candidate
    risk observations.
  - Frozen adjusted-close/SPY outcomes at 1, 5, 21, 63, and 126 sessions, with
    signal-close and next-close-actionable metrics kept separate.
  - Added return, excess return, maximum drawdown, maximum gain, and trough
    recovery so downside protection and right-tail CAGR cost are both visible.
  - Wired an unresolved-only daily price queue with a 150-ticker hard cap,
    GitHub persistence, and Google Drive persistence when configured.
- Result:
  - The first 2026-07-13 capture recorded 26 immutable observations: 19 held
    and seven candidate rows across six ALERT, nine WATCH, and 11 NORMAL states.
  - The bounded queue contains 22 securities plus SPY.  Forward outcomes are
    correctly zero because no session after the signal close had elapsed at
    the fixed as-of date.
  - Missing initial source safely skips; restored prior signals continue to
    resolve even when a later exact packet skips.
  - Targeted risk, archive, workflow, and direct-fullrun tests pass.
  - Full local PR validation passed `171/171` in `216.25` seconds.
  - No book, cash, order, historical CAGR/MDD, fullrun, production, or live
    trading state changed.
- Failure or caveat:
  - The first 1D outcome is unavailable until the 2026-07-14 close; the first
    63D endpoint is 2026-10-09.
  - One week and zero resolved outcomes cannot select an execution mechanism.
- Root cause:
  - Warning generation and performance evidence were separated by a missing
    outcome-resolution step.  Without recovery metrics, a naive MDD defense
    could discard right-tail winners and reduce CAGR.
- Reusable lesson:
  - Evaluate both maximum subsequent drawdown and recovery/right-tail return
    before proposing a defensive action.
  - Preserve old unresolved observations even when today's upstream packet is
    absent; a source skip must not stop elapsed outcomes from resolving.
  - Separate signal-close predictiveness from next-close tradability.
- Next action:
  - Continue bounded daily collection.  Review 1D only as a diagnostic, 21D as
    early direction, and 63D only after the frozen 12-week and sample gates.
- Do-not-repeat:
  - Do not claim the watch avoided the loss that occurred before it was built.
  - Do not tune thresholds from the 2026-07-13 shock.
  - Do not turn one warning or one horizon into a stop/exit/resize/cash rule.
  - Do not zero-fill missing or delisted price paths.
  - Do not count forward outcome evidence as seven-year CAGR/MDD proof.
- Evidence files:
  - `docs/run287_risk_outcome_archive_contract.json`
  - `tools/resolve_run287_risk_outcomes.py`
  - `tests/run287_risk_outcome_archive_smoke.py`
  - `docs/CODEX_RUN287_RISK_OUTCOME_ARCHIVE_RESULT_20260714.md`
  - `outputs/run287_risk_outcome_archive_20260714_local/`

### 2026-07-15 - Restored candidate artifacts do not reopen a failed source lane

- Agent: Codex
- Branch/run:
  - `codex/run287-next-ab-readiness-20260715`
  - local `run287_next_single_ab_readiness_20260715_local`
- Context:
  - The next Main or Concentrated experiment must preserve the source-screen,
    fixed-book, then generated-book sequence while avoiding another expensive
    OOS-negative arm.
  - The current checkout did not visibly contain the large original candidate
    CSVs under its own `outputs/`, which made the Concentrated blocker
    ambiguous.
- Attempt:
  - Located the official run `28725350727` artifacts in the existing local
    workspace and independently hashed the raw candidate book, SEC-enriched
    candidate book, selector metadata, target-generation manifest,
    long-crisis payload, and long-crisis thresholds.
  - Added a fail-closed readiness audit that accepts at most one preregistered
    arm, checks the do-not-repeat registry, and distinguishes source-data,
    source-screen, fixed-book, generated-book, and forward mechanism-review
    gates.
  - Audited current public Alpha Vantage, Intrinio, and Nasdaq Data Link
    documentation before authorizing any paid data action.
- Result:
  - All six local artifact hashes exactly matched the frozen evidence manifest;
    generated-book substrate status is `READY`.
  - Historical A/B status is `BLOCKED_NO_ELIGIBLE_SINGLE_AB`: both SEC lanes
    are terminally closed and no external PIT source has passed both the data
    gate and a separate alpha screen.
  - The SEC guidance keyword scout was added to the machine-readable
    do-not-repeat registry after its 81.25% precision missed the 90% gate.
  - Public vendor schemas do not yet prove exact historical availability plus
    stable delisted/ADR identity. No email, signup, purchase, provider request,
    return join, A/B, backtest, or fullrun was performed.
  - Full local PR validation passed `173/173` test files in `230.81` seconds.
- Failure or caveat:
  - Restoring candidate artifacts removes a reproducibility blocker but creates
    no new alpha. It cannot override a failed source screen.
  - The current forward risk archive has only one decision week and no elapsed
    63D sample, so it cannot select an execution mechanism.
- Root cause:
  - Artifact availability and signal validity are independent gates. Treating
    an absent copy in one `outputs/` tree as the portfolio blocker obscured the
    actual terminal SEC evidence.
- Reusable lesson:
  - Verify frozen hashes across preserved local workspaces before declaring a
    generated-book substrate missing.
  - A schema sample can open only source screening; source alpha must pass
    before fixed-book, and fixed-book must pass before generated-book.
  - Paid request capacity is irrelevant when the schema does not prove exact
    point-in-time availability and historical security identity.
- Next action:
  - Continue the bounded forward archive. If an already-entitled ZACKS/EEH key
    appears, run exactly one 50-row probe; otherwise accept only a zero-cost
    provider sample against the frozen contract.
  - After a provider reaches `READY_FOR_SOURCE_SCREEN`, run one preregistered
    single-source screen. Only one winning arm may open the fixed-book gate.
- Do-not-repeat:
  - Do not run the rank/RS/revenue candidate replacement audit; it matches the
    rejected `rank_rs_or_revenue + replacement_rule` family and uses forward
    labels to choose a best rule.
  - Do not reopen SEC filing quality or retune the SEC guidance keyword scout.
  - Do not buy Alpha Vantage, Intrinio, Nasdaq, FMP, or another feed before a
    free 50-row exact-time and identity sample passes.
  - Do not treat forward 1D or 63D review evidence as historical CAGR/MDD proof.
- Evidence files:
  - `docs/run287_next_single_ab_readiness_contract.json`
  - `tools/audit_run287_next_single_ab_readiness.py`
  - `tests/run287_next_single_ab_readiness_smoke.py`
  - `docs/CODEX_RUN287_NEXT_SINGLE_AB_READINESS_RESULT_20260715.md`
  - `docs/CODEX_RUN287_PIT_PROVIDER_COST_SCREEN_20260715.md`
  - `outputs/run287_next_single_ab_readiness_20260715_local/`

### 2026-07-14 - A forward ledger needs an explicit first seed

- Agent: Codex
- Branch/run:
  - `codex/run287-first-risk-outcome-20260715`
  - failed scheduled run `29305572139`
- Context:
  - PR #290 made risk outcomes append-only and persistent, but the most recent
    daily workflow had failed before any validated paper state could be saved.
- Attempt:
  - Inspected the failed GitHub Actions job and traced the first hard error to
    `FileNotFoundError: missing bootstrap account for main`.
  - Added a fail-closed one-time seed from the unchanged target books and exact
    completed-session adjusted closes, with fixed USD 100,000 research notional,
    integer shares, 25 bps contract metadata, and residual cash.
  - Kept historical broker replay and fullrun out of the daily workflow.
- Result:
  - The bootstrap can start the review-only next-close ledger even when no
    `outputs/broker_replay/*` artifact was restored.
  - Existing state wins; a frozen bootstrap is reused exactly; partial event
    evidence without account state blocks instead of resetting history.
  - No target book, target weight, production state, order, or live-trading
    path is changed.
  - Full local PR validation passed `172/172` in `216.31` seconds.
- Failure or caveat:
  - The seed is a current-close starting assumption, not an actual historical
    fill record. Only subsequent next-close events are true-forward simulated
    fills.
  - Historical CAGR/MDD remains unchanged; this repair only enables the
    evidence archive needed for a later mechanism review.
- Root cause:
  - The scheduled workflow implicitly depended on a fullrun-produced broker
    account that was absent from both restored state channels.
- Reusable lesson:
  - Forward paper systems need a labeled genesis state that is independent of
    optional historical artifacts, exact-close verified, and never recreated
    after an event chain begins.
- Next action:
  - Validate the focused smoke and full PR suite, publish a draft PR, and run
    the completed-close workflow after the 2026-07-14 settlement buffer.
- Do-not-repeat:
  - Do not describe the bootstrap as an actual fill.
  - Do not backfill trades or use a prior-session price to force initialization.
  - Do not reset a paper ledger because its account file is missing.
  - Do not count this operational repair as historical CAGR/MDD improvement.
- Evidence files:
  - `tools/bootstrap_run287_daily_paper_accounts.py`
  - `tests/run287_daily_paper_bootstrap_smoke.py`
  - `docs/CODEX_RUN287_DAILY_PAPER_BOOTSTRAP_RECOVERY_RESULT_20260714.md`

### 2026-07-15 - The first forward horizon must be visible but cannot become a rule

- Agent: Codex
- Branch/run:
  - `codex/run287-risk-1d-diagnostic-20260715`
- Context:
  - The archive already froze and resolved 1D outcomes, but automatic group
    summaries exposed only 21D and 63D results.
- Attempt:
  - Added contract-driven 1D, 21D, and 63D warning-versus-normal summaries.
  - Labeled 1D as diagnostic-only and kept the mechanism review gate fixed at
    63 trading days.
  - Added report and smoke assertions that 1D next-close actionable metrics
    remain not applicable.
- Result:
  - The first completed 1D close can now be reviewed without an ad-hoc
    spreadsheet or threshold change.
  - The change affects measurement output only; no stop, exit, resize, cash,
    order, target-book, selector, backtest, fullrun, production, or live path
    is changed.
- Failure or caveat:
  - One decision week and one trading-day outcome are underpowered and cannot
    establish a CAGR or MDD improvement.
- Root cause:
  - Outcome capture and early-horizon diagnostic visibility were implemented
    separately, leaving the first frozen endpoint out of the summary.
- Reusable lesson:
  - Expose preregistered early diagnostics automatically, while keeping their
    inability to promote a portfolio mechanism explicit and test-enforced.
- Next action:
  - Resolve the 2026-07-14 close after the settlement buffer, review the 1D
    warning-versus-normal direction, and continue collecting toward the frozen
    21D direction and 63D mechanism-review gates.
- Do-not-repeat:
  - Do not tune risk thresholds from the first 1D cross-section.
  - Do not treat same-close 1D evidence as an actionable next-close return.
  - Do not use 1D direction to change portfolio weights or cash.
- Evidence files:
  - `docs/run287_risk_outcome_archive_contract.json`
  - `tools/resolve_run287_risk_outcomes.py`
  - `tests/run287_risk_outcome_archive_smoke.py`

### 2026-07-15 - Vendor entitlement failures need evidence-specific cost control

- Agent: Codex
- Branch/run:
  - `codex/run287-estimate-entitlement-circuit-20260715`
  - audited scheduled artifact `29304288757`
- Context:
  - The valid 993-name incremental queue selected 150 names but the collector
    stopped after 36 because 102 raw vendor errors exhausted `max_errors=100`.
- Attempt:
  - Added a run-scoped, repeated-signature circuit for global estimate endpoint
    authorization failures and split raw errors from the collector safety
    budget.
  - Initially considered 401/402/403 equivalent, then rejected that design
    after the real artifact showed valid FMP estimate rows in the same batch as
    repeated FMP 402 rows.
- Result:
  - Only identical 401/403 endpoint signatures across three distinct tickers,
    with zero accessible responses from that vendor, can open the circuit.
  - FMP 402 remains visible as a warning-only coverage miss and cannot stop the
    queue; valid partial FMP rows remain discoverable.
  - Summary, archive manifest, and append-only index record circuit decisions,
    raw versus budget errors, warning-only errors, and avoided requests.
  - Focused collector, queue, and manifest smokes passed. Full local PR
    validation passed `173/173` in `219.26` seconds. No live provider run was
    dispatched.
- Failure or caveat:
  - The next scheduled artifact is still required to measure the real avoided
    request count and verify all 150 selected names are acknowledged.
  - This is forward-data infrastructure, not historical alpha or a CAGR/MDD
    change.
- Root cause:
  - A single undifferentiated error cap treated partial symbol coverage and
    global endpoint denial as the same failure, repeatedly spending calls on a
    globally denied endpoint while stopping a partially useful vendor early.
- Reusable lesson:
  - Never infer a global provider block from a status code alone when the same
    run contains successful rows from that provider.
  - Keep raw errors immutable, but use an evidence-specific operational budget
    so expected coverage misses do not starve a bounded universe queue.
- Next action:
  - Let the next scheduled archive run validate the circuit without a manual
    paid/provider dispatch, then audit selected, attempted, acknowledged,
    estimate-row, and avoided-request counts.
- Do-not-repeat:
  - Do not persist a global vendor disable from one run.
  - Do not trip on FMP 402 while partial successful symbols exist.
  - Do not hide warning-only coverage misses from the archive.
  - Do not describe queue completion as CAGR/MDD evidence.
- Evidence files:
  - `tools/collect_earnings_estimates_finnhub.py`
  - `tools/build_earnings_estimate_archive_manifest.py`
  - `tests/collect_earnings_estimates_smoke.py`
  - `tests/earnings_estimate_archive_manifest_smoke.py`
  - `docs/CODEX_RUN287_ESTIMATE_QUEUE_COST_CONTROL_RESULT_20260715.md`

### 2026-07-15 - Exact daily packets need a portable upstream source bundle

- Agent: Codex
- Branch/run:
  - `codex/run287-exact-source-bundle-orchestrator-20260715`
  - local portable validation for the 2026-07-13 close
- Context:
  - The exact registry, selector/risk producer, append-only observation archive,
    and outcome resolver existed, but the daily workflow never created their
    required twelve-path source bundle.
  - Frozen selector manifests referenced 363 exact historical parquet files
    whose hashes differ from current cache files.
- Attempt:
  - Added a ten-stage, explicit-path, bounded upstream orchestrator and an
    immutable source-bundle publisher.
  - Built a deterministic hash-indexed static archive, uploaded it under the
    Drive `research_static` folder, added collision-safe restore logic, and
    cached the archive after its first workflow download.
  - Added same-date validated reuse so a retry performs zero provider calls.
- Result:
  - Static archive SHA-256 is
    `66ca4b6a6a61cb7e9a3a47e2f6d26aa42f30a9b96a25d07699c6cdeb8faf1d84`;
    it contains 387 verified files including all 363 frozen price sources.
  - Isolated real-data portability produced a READY input registry with zero
    contract failure and all 363 price hashes matching.
  - A no-network preflight found all inputs for the 993-name universe and
    estimated 25 price batches.
  - Full local PR validation passed `175/175` in `218.29` seconds.
- Failure or caveat:
  - This automation creates forward evidence; it does not improve historical
    CAGR/MDD by itself and does not reopen either failed historical SEC lane.
  - The first scheduled completed-close artifact is still needed to verify the
    Linux runner's real stage counts and first automatically archived packet.
- Root cause:
  - Downstream fail-closed consumers were automated before their expensive,
    path-sensitive upstream manifests and frozen price substrate were made
    portable.
- Reusable lesson:
  - Preserve frozen evidence by exact hash; never substitute a same-name current
    cache file for an old source manifest.
  - Put large immutable research anchors in a verified archive with a fixed
    hash, then cache it; keep dynamic same-close inputs outside that archive.
  - A same-date retry should revalidate and reuse immutable evidence with zero
    calls, not create a second data cut after seeing the first result.
- Next action:
  - Let the next post-settlement scheduled daily workflow produce the first
    automatic exact packet, then audit stage statuses, request counts, registry,
    observation archive, and resolved 1D diagnostic without changing a rule.
  - Continue waiting for the existing 21D direction and 63D mechanism-review
    gates and for a separate historical PIT source-screen winner.
- Do-not-repeat:
  - Do not discover a selected book's source inputs by latest directory or
    basename.
  - Do not replace any of the 363 frozen price files with a newer cache byte.
  - Do not manually dispatch before the market-close settlement buffer or rerun
    a valid same-date bundle.
  - Do not call this infrastructure change a historical CAGR/MDD improvement.
- Evidence files:
  - `docs/run287_exact_packet_upstream_plan.json`
  - `tools/build_run287_exact_packet_source_bundle.py`
  - `tools/run_run287_exact_packet_upstream.py`
  - `tools/build_run287_exact_static_archive.py`
  - `tools/restore_run287_exact_static_archive.py`
  - `tests/run287_exact_packet_source_bundle_smoke.py`
  - `tests/run287_exact_packet_upstream_smoke.py`
  - `docs/CODEX_RUN287_EXACT_PACKET_UPSTREAM_RESULT_20260715.md`

### 2026-07-15 - Scheduled evidence needs one explicit same-session fail-closed gate

- Agent: Codex
- Branch/run:
  - `codex/run287-next-scheduled-gate-audit-20260715`
  - negative control estimate artifact `29304288757`
- Context:
  - Estimate queue, exact packet, observation archive, and risk outcome each
    had local contracts, but no single audit proved that their next artifacts
    were complete, same-session, safe, and ready for the first 1D review.
- Attempt:
  - Added an explicit-path auditor for the estimate manifest plus seven daily
    evidence files. No latest-directory discovery is permitted.
  - Froze `150/150/150` queue acknowledgement, the 993-name universe shape,
    the 401/403-only circuit, exact session dates, row-level close coverage,
    component READY states, and portfolio-safety flags.
- Result:
  - Missing artifacts are pending; present invalid artifacts are blocked; a
    valid chain with no elapsed 1D is pending rather than failed.
  - The old real artifact was correctly blocked at `36/150` acknowledgement
    and also exposed its missing new circuit evidence.
  - Six focused gate scenarios passed, related subsystem smokes passed, and
    full local PR validation passed `176/176` in `232.42` seconds.
- Failure or caveat:
  - The next scheduled post-settlement estimate and daily artifacts have not
    yet arrived, so `150/150` and the first real 1D direction remain unproven.
  - A completed 1D result is diagnostic only and cannot establish historical
    CAGR or MDD improvement.
- Root cause:
  - Independent READY labels do not prove cross-artifact date consistency,
    completeness, or that an older partial artifact was not selected by hand.
- Reusable lesson:
  - Pass evidence paths and expected dates explicitly; never infer the current
    research cut from a latest directory.
  - Separate `pending because time/data has not arrived` from `blocked because
    present evidence violates contract`.
- Next action:
  - Audit the next scheduled artifacts after the settlement buffer, review the
    1D warning-minus-normal diagnostic without tuning, and continue collecting
    toward the frozen 21D and 63D gates.
- Do-not-repeat:
  - Do not accept selected count as proof that all names were attempted.
  - Do not treat FMP HTTP 402 as a global vendor circuit.
  - Do not combine artifacts from different NYSE sessions.
  - Do not use 1D direction to change a rule, cash, weight, or target book.
- Evidence files:
  - `docs/run287_next_scheduled_artifact_gate_contract.json`
  - `tools/audit_run287_next_scheduled_artifact_gate.py`
  - `tests/run287_next_scheduled_artifact_gate_smoke.py`
  - `docs/CODEX_RUN287_NEXT_SCHEDULED_ARTIFACT_GATE_RESULT_20260715.md`

### 2026-07-15 - Active listing coverage is not delisted coverage

- Agent: Codex
- Branch/run:
  - `codex/run287-delisted-coverage-truth-20260715`
  - successful collection artifact `29064427303`
- Context:
  - The free-data coverage summary labeled a 990/993 ticker match as
    `active/delisted listing lifecycle`, while the underlying Alpha Vantage
    artifact had 14,140 active rows and zero delisted rows.
- Attempt:
  - Classified non-CSV provider bytes before parsing, preserved and hashed the
    two-byte `{}` response, and split active versus delisted evidence in the
    coverage table, summary, and report.
  - Re-audited the real 993-name universe and current downloaded estimate
    snapshots without any new private-key provider request.
- Result:
  - Active current-universe reference coverage is 990/993; delisted source
    rows and current-universe delisted matches are both zero.
  - Forward estimates increased from 13 to 17 true-estimate names, about
    +0.40pp, below the frozen +5pp repeat threshold.
  - Full local PR validation passed `176/176` in `219.97` seconds.
- Failure or caveat:
  - The official docs expose a delisted query, but both the actual keyed run
    and the official historical demo currently returned `{}` rather than CSV.
  - Current active identity coverage does not solve historical Russell
    membership, delisted outcomes, or symbol-predecessor joins.
- Root cause:
  - The coverage audit reduced a mixed lifecycle file to one ticker set and
    discarded `source_state`, so active-only bytes could inherit a broader
    lifecycle label.
- Reusable lesson:
  - Preserve source-state semantics through coverage reporting; row presence
    must never prove a component that the response did not contain.
  - A syntactically successful HTTP response can still be unusable evidence;
    classify content before parsing and retain the raw hash.
- Next action:
  - Keep the historical A/B gate closed, continue bounded forward archives,
    and accept only a 50-row exact-time PIT sample with real delisted and ADR
    evidence before joining returns.
- Do-not-repeat:
  - Do not call active listing matches survivorship or delisted coverage.
  - Do not coerce `{}` into an empty but successful CSV source.
  - Do not rerun a failed source arm for a +0.40pp coverage change.
  - Do not use current identity snapshots as historical universe membership.
- Evidence files:
  - `tools/collect_alphavantage_listing_status.py`
  - `tools/audit_free_historical_data_coverage.py`
  - `tests/free_historical_data_backfill_smoke.py`
  - `docs/CODEX_RUN287_DELISTED_COVERAGE_TRUTH_RESULT_20260715.md`

### 2026-07-18 - A successful daily job must not silently replace the forward-paper genesis

- Agent: Codex
- Branch/run:
  - `codex/run287-paper-ledger-continuity-20260718`
  - affected successful run `29554723038`
  - recovery proof runs `29624921914` and `29625744031`
- Context:
  - The 2026-07-16 daily operating job found neither a GitHub paper-state
    cache nor the dedicated Google Drive paper archive and therefore created a
    new $100,000 seed, losing the valid 2026-07-13 forward-performance anchor.
- Attempt:
  - Preserved the displaced 2026-07-16 Drive state both locally and under a
    separate Drive recovery-backup folder.
  - Restored the validated 2026-07-13 review-only ledger to the dedicated Drive
    archive with `rclone copy`; no remote or local files were deleted.
  - Added an explicit `--expected-seed-date 2026-07-13` continuity contract.
    A later session may reuse that frozen seed or a matching restored account,
    but it may not manufacture a replacement seed.
- Result:
  - Source, Drive archive, and Drive recovery backup each contain 20 files.
    `rclone check --checksum --one-way` reported 20 matches and zero
    differences for the restored canonical state.
  - Manual workflow run `29624921914` restored both exact 2026-07-13 account
    hashes with `created_account_count=0`; the new continuity guard therefore
    worked against the real Drive/cache restore order.
  - The same run then failed closed at exact-close coverage because SOXX ended
    at 2026-07-16 while the required session was 2026-07-17. The refresh tool
    had treated a cache exactly two calendar days old as fresh under `age > 2`.
  - Added `--refresh-through-date "$LAST_NYSE_SESSION_DATE"` so every selected
    ticker behind the required market session is refreshed regardless of its
    calendar-age bucket. Focused validation passed `3/3`.
  - Bounded rerun `29625744031` completed successfully with exact-close
    coverage `24/24`, `23` required-session price refreshes, and zero refresh
    failures. Both accounts reported `seeded_this_run=false` and retained the
    canonical 2026-07-13 seed.
  - The 2026-07-17 review-only marks were Main equity `$97,724.6624`, cash
    `1.3988%`, forward return/MDD `-2.2753%`; Concentrated equity
    `$84,279.8008`, cash `0.8472%`, forward return/MDD `-15.7202%`.
    These four-session observations remain `UNDERPOWERED` for CAGR inference.
  - The workflow persisted the advanced 20-file ledger to the dedicated Drive
    archive. A post-run `rclone check --checksum --one-way` found 20 matches
    and zero differences between the artifact and Drive.
  - Subsequent same-session retry runs exposed two additional append-only
    boundaries. Run `29627879721` rejected a duplicate holding-risk event whose
    only change was `available_from`; run `29628711412` then showed that a
    provider/cache revision can also change the recomputed risk payload. The
    retry path now reuses the first verified 2026-07-17 risk snapshot only when
    account hashes, contract hash, stored output hashes, event IDs, and safety
    flags all match. Any semantic input or stored-output change remains blocked.
  - Run `29629644686` passed required-session close coverage and reached review
    output construction, but a same-date provider revision changed Main equity
    from `$97,724.66236877441` to `$97,724.71708679199` (about `$0.055`). The
    ledger correctly rejected the changed 2026-07-17 mark, but the old path had
    already written `account_state_latest.json` before raising.
  - The ledger retry path now validates manifest, target/seed hashes, cost and
    lag policy, account/curve/position consistency, pending counts, and the
    fill/rejection event chain before reusing a same-session mark. A price-only
    cache revision is ignored after the first exact mark; target, seed, policy,
    or stored-state changes fail closed before any portfolio state file is
    written.
  - Focused fixture validation passed, including a deliberately revised same-day
    close and a changed-target negative control. A copied real artifact from
    successful run `29625744031` reused both 2026-07-17 portfolio marks, with
    zero hash differences across all 30 portfolio and preview files.
  - Bounded run `29630940290` exposed one restore-contract gap: the dedicated
    Drive archive intentionally persists the ledger but not disposable
    `account_ledger_preview` files. Reuse validation therefore stopped on four
    missing preview files before reaching the lifecycle scorer. The retry path
    now leaves the verified portfolio state frozen and rebuilds only a missing
    advisory preview from that frozen account; existing previews remain
    byte-for-byte unchanged.
- Failure or caveat:
  - The Google Drive connector could read the archive but returned HTTP 403
    for raw-file replacement because that app lacked file-specific write
    authorization. The already configured local rclone remote completed the
    bounded recovery instead.
  - This repairs forward-paper continuity only. It does not change historical
    CAGR/MDD, target weights, orders, or production state.
  - Run `29624921914` did not advance the paper ledger because exact-close
    coverage correctly blocked on SOXX before review outputs were built.
  - The daily workflow can now advance marks and holding-risk review through
    2026-07-17, but `master` and this focused PR still fail closed at
    `scored_latest`: GTLS has no 2026-07-17 close because its verified cash
    merger ended trading after 2026-07-15. Minimal terminal-lifecycle evidence
    and scorer handling are isolated on stacked draft PR #301; broader research
    changes remain on draft PR #299.
- Root cause:
  - The bootstrap correctly refused partial ledger state but had no canonical
    genesis-date contract. Complete absence was therefore indistinguishable
    from a legitimate first launch.
- Reusable lesson:
  - Persistent paper systems need a pinned genesis identity in addition to
    cache/Drive restore. Missing persistence after genesis must fail closed,
    not reset equity to starting capital.
  - Append-only forward marks need same-session idempotency at the orchestration
    boundary. Provider revisions must not trigger a second valuation write for
    an already archived date, and validation must happen before partial writes.
- Next action:
  - Merge the focused persistence/required-session fix only after review, then
    split the minimal verified GTLS terminal-lifecycle handling out of draft
    PR #299 so the exact selector packet can advance without importing that
    PR's unrelated research surface.
- Do-not-repeat:
  - Do not infer continuity from a successful workflow conclusion.
  - Do not accept a later exact-close bootstrap merely because all prices are
    available.
  - Do not use calendar-age freshness as a substitute for required-session
    close coverage.
  - Do not overwrite a displaced archive without preserving a recovery copy.
- Evidence files:
  - `tools/bootstrap_run287_daily_paper_accounts.py`
  - `tools/run_daily_simulated_fill_ledger.py`
  - `tests/run287_daily_paper_bootstrap_smoke.py`
  - `tests/daily_simulated_fill_ledger_smoke.py`
  - `.github/workflows/daily_operating_selection_refresh.yml`
  - `outputs/run287_daily_pipeline_replay_29305572139/daily_simulated_fill_ledger/`
  - `outputs/run287_paper_drive_backup_pre_recovery_20260718_1006/`

### 2026-07-20 - A forward-paper session is one directory transaction, not two portfolio writes

- Agent: Codex
- Branch/PR:
  - `codex/run287-paper-ledger-continuity-20260718`
  - draft PR #300; issue #306 P0
- Context:
  - Same-session reuse had been repaired, but a new-session run still wrote
    Main files before validating Concentrated. Root summaries, bootstrap
    summaries, and Drive copies also lacked one exact checksum contract.
- Attempt:
  - Compute bootstrap accounts and both portfolio sessions in isolated sibling
    directories, validate the complete candidate, and publish the directory
    bundle through recovery-backed atomic renames.
  - Added a deterministic genesis identity and exact-file SHA-256 snapshot
    manifest. Restore validates before replacement; Drive save writes and checks
    a run-specific recovery copy before syncing the canonical archive.
  - Required exact completed-session closes for held, target, and pending
    securities and rejected duplicate client order IDs and negative cash.
- Result:
  - A 20-business-session fixture retained the original seed and account IDs,
    produced 20 equity observations, and returned a byte-identical state hash
    on same-session retry.
  - A stale Concentrated close failed after Main candidate computation with zero
    durable changes. An injected interruption after the first directory publish
    restored both state and preview hashes exactly.
  - Focused PR validation passed `6/6` in `26.25s`; full Tier-1 PR
    validation passed `177/177` in `475.61s`. No fullrun was executed.
- Failure or caveat:
  - Existing legacy archives have no new checksum. They may be migrated only by
    a successful semantic validation and transactional session; checksum
    mismatch is always fail-closed.
  - This does not improve historical CAGR/MDD and does not authorize production
    or live trading.
- Root cause:
  - File-level append-only checks were present, but the orchestration boundary
    was not a transaction. A later failure could therefore expose a mixed-date
    two-portfolio state.
- Reusable lesson:
  - Durable multi-account paper state needs validate-first/write-second at the
    directory generation level. Same-session idempotency must include the root
    summary and integrity manifest, not only each portfolio subdirectory.
- Next action:
  - Update draft PR #300 and request review. Do not begin P1 until P0 is
    merged or explicitly closed.
- Do-not-repeat:
  - Do not write Main before Concentrated has validated.
  - Do not restore or replace canonical paper state without exact checksums and
    a recovery copy.
  - Do not use a prior close as the current exact-session mark.
- Evidence files:
  - `tools/run287_paper_ledger_integrity.py`
  - `tools/run_daily_simulated_fill_ledger.py`
  - `tools/bootstrap_run287_daily_paper_accounts.py`
  - `tests/run287_paper_ledger_transaction_smoke.py`
  - `docs/CODEX_RUN287_P0_PAPER_LEDGER_TRANSACTION_RESULT_20260720.md`

### 2026-07-20 - Missing quotes are lifecycle states, not permission to delete securities

- Agent: Codex
- Branch/PR:
  - `codex/run287-gtls-terminal-lifecycle-20260718`
  - draft PR #301; issue #306 P1
- Context:
  - The exact-close scorer stopped permanently when a verified cash merger
    ended trading. The isolated draft handled one terminal ticker but did not
    share identity, proceeds, or alias semantics with the paper ledger.
- Attempt:
  - Rebased the isolated change on merged P0 and replaced the ticker-specific
    parser with `run287-security-lifecycle-v1`.
  - Gave scorer and paper ledger the same PIT resolver for stable IDs, aliases,
    exact availability, effective/last-trading dates, verified proceeds,
    source hashes, and review status.
  - Added fee-free cash-merger settlement, pending-order cancellation, residual
    cash preservation, and successor-quote fallback inside P0's atomic
    transaction boundary.
- Result:
  - Generic fixtures cover cash merger, future-known and pre-effective events,
    duplicates, bankruptcy without recovery, ticker rename,
    predecessor/successor, malformed identity/hash, missing proceeds, and an
    ordinary active ticker.
  - A held terminal fixture settled without a future close, cancelled its stale
    pending order, preserved a valid event chain, and changed zero durable
    files on failure.
  - The pinned actual sidecar hash is
    `09e2fd19a127c281dd8f69988d8ac454183133a638752fbb6d7884c947e86f24`;
    the 2026-07-17 decision resolves one terminal event and one identity event.
  - Full Tier-1 validation passed `178/178` in `617.12s`. No fullrun or
    historical backtest was executed.
- Failure or caveat:
  - The local bounded upstream preflight remained skipped because model,
    price-cache, and static-anchor dependencies are not materialized in this
    checkout. The lifecycle source itself existed and matched its pinned hash;
    zero network requests were made.
  - This is not historical delisted-membership coverage and does not make
    `pit_universe_label_clean=true`.
  - P1 does not improve or recalculate CAGR/MDD.
- Root cause:
  - Trading symbols, quote availability, and economic-security lifecycle were
    conflated. Removing the no-quote row could create survivorship bias, while
    retaining it forever could block every exact-close refresh.
- Reusable lesson:
  - Quote absence is evidence of a data/lifecycle problem, never an exit rule.
    Terminal removal requires exact public evidence plus deterministic economic
    proceeds; ticker changes require identity continuity rather than historical
    rewrites.
- Next action:
  - Review and merge P1, then start P2 same-close selector recomputation from
    the merged lifecycle-aware substrate.
- Do-not-repeat:
  - Do not hardcode a real ticker in scorer, selector, or ledger logic.
  - Do not treat active-symbol coverage as delisted/survivorship coverage.
  - Do not set missing delisting recovery to zero or drop the security.
  - Do not apply ticker aliases before their exact `available_from` and
    effective date.
- Evidence files:
  - `tools/security_lifecycle.py`
  - `tools/run_run287_scored_latest_refresh.py`
  - `tools/run_daily_simulated_fill_ledger.py`
  - `tests/security_lifecycle_smoke.py`
  - `docs/CODEX_RUN287_P1_SECURITY_LIFECYCLE_RESULT_20260720.md`

### 2026-07-20 - A current price mark is not a current selector decision

- Agent: Codex
- Branch/PR:
  - `codex/run287-same-close-selector-20260720`
  - issue #306 P2
- Context:
  - The scheduled workflow appended the latest price date to restored targets,
    built paper orders from those rows, and only afterward ran the real
    989-name score/selector path as no-write advisory output.
- Attempt:
  - Added a seven-field timestamp contract and an exact same-close paper target
    gate over selector, model-head, holding-risk, candidate-risk, and source
    hashes.
  - Added a transaction-safe suppressed mark pass so prior orders are resolved
    before risk/selection while bad selector provenance creates zero new order.
  - Ported only the adjusted-close restatement repair needed for candidate-risk
    source continuity; draft PR #299's unrelated changes were not mixed in.
- Result:
  - Restored books now report `RESTORED_TARGET_REVALUATION_ONLY` and
    `same_close_selector_recomputed=false`.
  - A bounded actual 2026-07-16 replay passed all six active model-head and
    timestamp/hash gates after the legitimate dividend restatement repair.
  - Full Tier-1 PR validation passed `179/179` in `555.59s`.
  - The paper target hashes were
    `b771bf9046d113d2780f05954df810577914f6e0660cb29c6e391a97d8a277f1`
    (Main) and
    `0f1bf3afa242825241615606744685e734d387dea0eab39bceea245def5e815b`
    (Concentrated).
- Failure or caveat:
  - The one-date risk intersection leaves Main 46.7804% cash and Concentrated
    88.6000% cash with 93.59%/99.16% one-way turnover. It is shadow evidence,
    not an approved transition or evidence of improved CAGR/MDD.
  - PIT universe membership remains unclean, so production remains blocked.
- Root cause:
  - Valuation freshness, feature freshness, selection recomputation, and order
    eligibility were represented by one overloaded date. A later price could
    therefore make an old decision appear current.
- Reusable lesson:
  - Set `same_close_selector_recomputed=true` only when the feature, score,
    selector, valuation, risk, and target hashes form one date-consistent
    decision bundle. Marking an account and deciding its next target are
    separate transactions.
- Next action:
  - Merge P2, then implement P3's single defense/re-entry state machine. Do not
    tune P2's one-date veto or cash outcome.
- Do-not-repeat:
  - Do not overwrite a restored target's decision date with a current price
    date.
  - Do not create a new order before exact-date selector and risk provenance
    pass.
  - Do not treat adjusted-close dividend restatement as raw-price identity
    failure; compare raw overlap and rebase old adjusted history.
  - Do not tune the risk veto after seeing one date's cash or turnover.
- Evidence files:
  - `docs/run287_same_close_target_contract.json`
  - `tools/build_run287_same_close_target_books.py`
  - `tests/run287_same_close_target_books_smoke.py`
  - `docs/CODEX_RUN287_P2_SAME_CLOSE_SELECTOR_RESULT_20260720.md`
## 2026-07-20 — P3 canonical crisis state, selective defense, and re-entry

- Scope: issue #306 P3, bounded fixed-book research only.
- Canonical implementation: `tools/run287_crisis_policy.py` with eight states,
  fixed component weights, exact `0.40/0.60/0.75` re-entry thresholds,
  `0.25/0.60/1.00` gross multipliers, six Reserve reasons, and lexicographic
  selective sells. Missing components are not renormalized and critical
  missing data enters `DEGRADED_DATA`.
- The legacy uniform noncash scaler was a real implementation gap: behavioral
  flags were computed but not enforced. It is replaced by a compatibility
  facade over the canonical selective policy.
- Exact generated-book zero-yield result at 25 bps/side:
  - Main: `33.5352269% / -25.6526842%` baseline versus
    `22.7350546% / -21.5507252%` P3.
  - Concentrated: `47.6897570% / -23.2216426%` baseline versus
    `31.4554902% / -23.2630311%` P3.
- Verdict: `REJECTED_POLICY_PROMOTION`. Main MDD improved but CAGR lost
  `10.8002pp`; Concentrated CAGR lost `16.2343pp` and MDD worsened slightly.
  Green cash traps and very slow 95% gross recovery also failed the gate.
- Historical selective-sell evidence was underpowered: only low-conviction
  fallback fired (`606` Main, `259` Concentrated); thesis, trend, explicit
  loss/beta/vol, and duplicate exposure fields were absent from the historical
  target books. Do not claim selective-defense alpha from this run.
- `do_not_repeat`:
  `canonical_crisis_selective_defense+fixed_025_060_100_reentry+generated_books+2019-06-03_2026-07-10`.
  Do not retune thresholds or use cash carry to rescue this arm.
- Current 2026-07-16 no-network sidecar v2 passed as canonical GREEN with no
  missing critical component and physically excluded nine future-label
  columns. Same-close operating targets remain champion; the rejected policy
  writes separate shadow targets only.
- Full Tier-1 PR validation passed `181/181` in `576.74s`.
- Fullrun executed: false. Production enabled: false. Live trading enabled:
  false.

## 2026-07-20 - P4 canonical ReserveAssetPolicy

- Scope: issue #306 P4, bounded same-stock-book Reserve comparison only.
- Added one canonical policy for `BROKER_CASH_OR_MMF`, `DGS3MO_CARRY`,
  `BIL_TOTAL_RETURN`, and `SGOV_TOTAL_RETURN`. Historical research defaults to
  DGS3MO; current forward paper remains broker cash/MMF unless explicitly
  changed by a later user-approved migration.
- Zero-yield exact parity passed for Main and Concentrated, including exact
  trade CSV hashes. All completed modes reconciled the six Reserve reasons.
- DGS3MO used past-only daily forward-fill and ACT/365 with zero future-rate
  uses. It produced Main `34.4032% / -25.3629%` and Concentrated
  `49.0968% / -22.9560%`.
- BIL produced Main `33.7965% / -25.8378%` and Concentrated
  `47.8700% / -23.0549%`. Main MDD worsened, and 85 Reserve fills added
  material fees, so BIL is not the common default.
- SGOV returned `BLOCKED_SHORT_HISTORY`: history starts 2020-06-01 versus the
  required 2019-05-31 generated-book start. The endpoint was not shortened.
- `do_not_repeat`:
  `bil_total_return+fixed_generated_books+2019-05-31_2026-07-10+25bps`.
  Do not tune a trading threshold or cite Concentrated alone to rescue common
  BIL adoption.
- Reusable lesson: Reserve accounting can close part of a CAGR gap, but it is
  not selection alpha. A tradeable cash substitute must clear MDD after its
  own fills and fees, and incomplete ETF history must block rather than splice.
- Evidence: `_tmp_tests/p4_reserve_actual_v2_20260720/summary.json` and
  `reserve_mode_metrics.csv` (local untracked research output).
- Repository smoke tests passed `129/129`; full Tier-1 PR validation passed
  `183/183` in `744.61s`.
- Fullrun executed: false. Production enabled: false. Live trading enabled:
  false.

## 2026-11-25 - Compare recorded alternatives on the same exchange sessions

- Independently advancing through each security’s observed bars admitted unmatched entries and maturities. Use the next NYSE close and verify every held interval on both sides before counting a paired return or replacement regret. An older summary’s matching date flag cannot establish complete exchange-session coverage.

## 2026-07-20 - P5 strict leadership persistence was a no-op

- Scope: issue #306 P5, one preregistered generated-book hold/replacement arm.
- Added the exact sell taxonomy `THESIS_EXIT`, `RISK_EXIT`,
  `REPLACEMENT_EXIT`, `LIFECYCLE_EXIT`, and `EXECUTION_RECONCILIATION` to
  order previews and durable paper-ledger events.
- Exact DGS3MO control parity passed for Main and Concentrated, including
  trade count, fees, and trade CSV hashes. Future-return columns were
  physically excluded from the 47,435-row scored-candidate cache.
- The strict arm retained zero incumbents. Main remained `34.4032% / -25.3629%`
  and Concentrated remained `49.0968% / -22.9560%`; every OOS, OOS2, embargo,
  and 25/50/100 bps delta was zero.
- Root cause: `rs_sector_3m` was missing for 506 Main and 259 Concentrated
  departure observations; another 19 and 11 lacked an exact candidate row.
  Missing evidence is not protection and is an execution/data reconciliation
  issue, not a thesis break.
- Holding diagnostics showed 33/32-day median completed holds, zero completed
  365-day holds, and 42/35 exits followed by re-entry within 63 sessions for
  Main/Concentrated. This identifies a question, not profitable alpha.
- Verdict: `REJECT_NO_OP`. Do not tune thresholds or substitute a convenient
  sector proxy after observing this failure.
- `do_not_repeat`:
  `leadership_persistence_v2_strict+generated_books+2019-05-31_2026-07-10+25bps+dgs3mo`.
- Next action: P6 candidate-gate and model-stability audit must repair or
  explicitly neutralize the upstream coverage contract before any new hold
  arm is admissible.
- Evidence: `docs/CODEX_RUN287_P5_HOLD_EXIT_REPLACEMENT_RESULT_20260720.md`
  and `_tmp_tests/p5_hold_exit_actual_v2_20260720/summary.json`.
- Repository pytest passed `129/129`; full Tier-1 PR validation passed
  `185/185` in `280.63s`.
- Fullrun executed: false. Production enabled: false. Live trading enabled:
  false.

## 2026-07-20 - P6 candidate-gate audit and rejected sector-RS repair

- Scope: issue #306 P6, candidate-funnel/model-stability diagnosis plus one
  preregistered input remediation. No threshold grid or second arm was run.
- The 47,435-row candidate artifact had 0% `rs_sector_3m` coverage although
  `mom_3m`, sector, industry strength, and the other momentum inputs were
  complete. A same-date sector residual sidecar restored 100% coverage without
  future-return use.
- Current bounded score-stack audit passed six of six finite, nonzero,
  nonconstant prediction heads with no silent-zero fallback or suffix
  collision. The prior four-head constant-zero snapshot is not a valid drift
  reference, so distribution drift remains `UNDERPOWERED` until another active
  six-head snapshot exists.
- All 989 current candidates used at least one missing-neutral model feature
  and had a critical field missing; complete-versus-neutralized performance is
  therefore underpowered. Missing values remain neutral rather than passing a
  quality gate by exception.
- Existing selected names beat nearest-score-rank controls in both portfolios,
  all Full/OOS/OOS2 windows, and 21/63/126/252-session outcomes. The selector
  has useful nonlinear selection evidence even though raw short-horizon score
  IC is weak.
- Stability is a material operating bottleneck: adjacent-month score Spearman
  was `0.6358`, top-10 overlap `33.57%`, and top-30 overlap `42.62%` across 84
  pairs. P7 must co-display rank stability, turnover, costs, and outcomes.
- The repair changed 44/85 Main and 35/85 Concentrated decisions and reduced
  average cash, but failed. At 25bp, Main dCAGR/dMDD was
  `-0.67pp / -1.20pp`; Concentrated was `-1.74pp / -1.99pp`. OOS and OOS2
  dCAGR were negative for both, and 100bp plus turnover-cost gates failed.
- Verdict: `REJECT_OOS_AND_COST`. The repair is not active in the daily
  selector and the official `34.4032% / -25.3629%` Main and
  `49.0968% / -22.9560%` Concentrated baselines are unchanged.
- `do_not_repeat`:
  `canonical_sector_relative_strength+materialize_missing_rs_sector_3m+alphaops_vnext_regenerated_main15_concentrated5+2019-05-31_2026-05-29`.
- Evidence: `docs/CODEX_RUN287_P6_CANDIDATE_GATE_STABILITY_RESULT_20260720.md`,
  `_tmp_tests/p6_candidate_gate_actual_v2_20260720/summary.json`, and
  `_tmp_tests/p6_sector_rs_broker_ab_20260720/summary.json`.
- Repository pytest passed `129/129`; full Tier-1 PR validation passed
  `187/187` in `730.57s`.
- Fullrun executed: false. Production enabled: false. Live trading enabled:
  false.

## 2026-07-20 - P7 canonical private operating scorecard

- Scope: issue #306 P7. Added one private/review-only command that aggregates
  validated P3-P6 artifacts by reference and emits JSON plus Markdown without
  copying source archives.
- Every metric records source path, SHA-256, as-of date, metric mode, evidence
  class, and availability. Historical, current paper, and true-forward lanes
  cannot overwrite one another.
- Actual headline historical evidence is `TRUSTED`: Main
  `34.4032% / -25.3629%`, Concentrated `49.0968% / -22.9560%`. The evidence is
  through 2026-07-10; the 2026-07-20 generation date is not a July 17 market
  refresh.
- Current durable paper execution is `UNAVAILABLE` because its summary and
  checksum manifest are absent locally. The P0 transaction tests are not used
  as a substitute for a real current account.
- True-forward evidence remains `UNDERPOWERED`: 10 distinct tickers and zero
  resolved 21/63/126-day outcomes as of 2026-07-10; 252-day evidence is not in
  the current contract and is `UNAVAILABLE`.
- Attribution shows positive selector-versus-matched-control evidence, short
  32/33-day median holds, underpowered exit counterfactuals, rejected
  crisis/re-entry shadow policy, positive Reserve carry that is not selection
  alpha, and material 25-to-100bp CAGR drag.
- Historical mean Reserve is 29.31% Main and 40.80% Concentrated and is almost
  entirely `capacity_unallocated`, not crisis defense. This explains why high
  Concentrated cash cannot be described as an active volatility call.
- Ten redundant P3-P6 results are registered as `ABSORBED_SOURCE`. Their files
  remain in place; the scorecard stores provenance and values only.
- Fixture tests prove that missing sections remain null/`UNAVAILABLE`, a paper
  account reset makes headline performance `NOT_TRUSTED`, and metric-definition
  changes require a migration note.
- Evidence: `docs/CODEX_RUN287_P7_OPERATING_SCORECARD_RESULT_20260720.md` and
  `_tmp_tests/p7_operating_scorecard_actual_v3_20260720/operating_scorecard.json`.
- Repository pytest passed `129/129`; full Tier-1 PR validation passed
  `188/188` in `479.59s`.
- Fullrun executed: false. Production enabled: false. Live trading enabled:
  false.

## 2026-07-20 - P8 canonical CI fixture and fail-closed artifact contract

- Scope: issue #306 P8. Repository/CI/artifact hygiene only; no alpha arm and
  no historical artifact deletion or Git history rewrite.
- The tracked tree measured 6,838,888,405 bytes across 11,737 files; existing
  `cloud_results/` represented about 6.81 GB. These legacy bytes are preserved.
- Replaced the roughly 581 MB Tier-1 canonical rebuild dependency with a
  deterministic 26-file fixture: 4,629 payload bytes and about 9.4 KB including
  its exhaustive SHA-256 manifest.
- Fixture replay passed AutoLearning v2, orchestrator replay, portfolio goal
  search, and Portfolio System Guard with zero guard hard errors.
- Arbitrary manual baselines now fail explicitly as
  `UNSUPPORTED_BASELINE_PATH` unless an exhaustive compatible manifest verifies
  every payload file and rejects undeclared files.
- Pull-request validation no longer also runs on every non-master branch push,
  removing one duplicate same-SHA validation while preserving PR coverage.
- PR sparse checkout no longer includes `cloud_results/`; a merge guard blocks
  new runtime blobs, dated/failed output bundles, and ordinary Git blobs over
  2 MiB without deleting them.
- Core hidden dated baseline dependencies are zero. Active versus historical
  evidence labels are registered in `docs/run287_evidence_status_registry.json`.
- This work improves the trust and cost of later CAGR/MDD research; it does not
  change official Main `34.4032% / -25.3629%` or Concentrated
  `49.0968% / -22.9560%` metrics.
- Evidence: `docs/CODEX_RUN287_P8_REPO_CI_ARTIFACT_HYGIENE_RESULT_20260720.md`
  and local `_tmp_tests/p8_repo_ci_hygiene/repo_ci_hygiene_audit.json`.
- Repository pytest passed `129/129`; full Tier-1 PR validation passed
  `189/189` in `348.21s`.
- Fullrun executed: false. Production enabled: false. Live trading enabled:
  false.

## 2026-07-20 - P9 single promotion and rollback gate

- Scope: issue #306 P9. Governance and long-forward-paper state contract; no
  alpha arm, fullrun, production activation, or live orders.
- Added the single state vocabulary `RESEARCH_ONLY`,
  `SHADOW_OPERATION_READY`, `FORWARD_PAPER_VALIDATING`,
  `FORWARD_PAPER_REVIEW_READY`,
  `PRODUCTION_CANDIDATE_USER_APPROVAL_REQUIRED`, and
  `BLOCKED_OR_ROLLED_BACK`.
- Canonical state is `RESEARCH_ONLY`. No accepted challenger exists,
  PIT/delisted evidence remains incomplete, and 63/126D outcomes are unresolved.
- Fixed forward minimums before further outcomes were inspected: 60 completed
  sessions, 12 decision weeks, and 200/100/50 resolved 21/63/126D outcomes.
  Low signal frequency extends time and never lowers these thresholds.
- Fully passing evidence changes only `maximum_evidence_supported_state`; it
  never mutates the canonical state. A hash-bound authorization still requires
  a reviewed state-pointer change.
- Champion and challenger require separate account IDs and ledger roots with
  identical data/close/cost/Reserve/lifecycle contracts and paired dates.
  Collision or mismatch fails closed.
- Rollback triggers restore the champion policy pointer, preserve forward paper
  history, and require separate review for any code rollback.
- Daily workflow, private operating scorecard, public dashboard, and
  user-current report now consume the same effective state. Legacy local
  promotion labels cannot authorize production.
- The downloaded July 16 runtime overlay showed 1 completed session, 1 decision
  week, and 0 resolved 21/63/126D outcomes: `RESEARCH_ONLY / UNDERPOWERED`, no
  rollback. This is not a July 17 performance refresh.
- Current user approval packet is `NOT_ELIGIBLE`; production activation and live
  trading are false.
- Evidence: `docs/CODEX_RUN287_P9_PROMOTION_ROLLBACK_GATE_RESULT_20260720.md`
  and local `_tmp_tests/p9_runtime_overlay/promotion_gate.json`.
- Repository pytest passed `129/129`; full Tier-1 PR validation passed
  `190/190` in `260.48s`; P9 gate fixtures passed `9/9`.
- Fullrun executed: false. Production enabled: false. Live trading enabled:
  false.

## 2026-07-21 - Issue #315 G0/H1 review and paper-transaction hardening

- G0 merged as `0ab5b2f203ba7efb93ebcbb3ee170040e4b26012` after two
  current-head review findings were corrected. `master` now requires strict
  `validate`, `portfolio_guard`, and trusted `review_complete` checks, resolved
  conversations, stale-review dismissal, and administrator enforcement.
- The review gate accepts only an exact `/review-complete <40-char head SHA>`
  attestation from a write-authorized actor after a trusted head observation
  and clean current-head Codex review evidence. A GitHub-rejected personal-token
  bootstrap attempt was recorded and not bypassed.
- H1 binds each paper preview to exact account, source/effective target,
  normalized target, order, weight, date, mode, and next-close eligibility
  hashes. Mark-only now emits explicit `NO_NEW_ORDER` evidence instead of an
  absent preview.
- Same-session behavior is deterministic for
  `MARK_ONLY -> SELECTED_TARGET -> MARK_ONLY`; missing or stale previews are
  rebuilt from the frozen account, and the final mark-only pass leaves durable
  ledger bytes unchanged.
- A separate preview-only crash journal is recovered before staging the next
  run. A synthetic interrupted publish restored the prior preview exactly and
  removed both the uncommitted sentinel and recovery journal.
- When preview-only and later full-bundle recovery journals coexist, recovery
  runs oldest/smallest scope first and lets the later full-bundle backup win;
  otherwise an older preview can overwrite the preview paired with the restored
  ledger.
- Main and Concentrated public operating targets publish atomically with ledger
  and preview state. Injected failure after the second published item rolls all
  four destinations back. `accepted_publication.json` binds the accepted files
  and uses portable repository-relative paths where possible.
- A legacy same-session snapshot is semantically attested at most once and is
  byte-identical on the next rerun. Failure/evidence artifacts exclude
  executable targets, user order reports, previews, and ledger state; accepted
  paper state is uploaded/synced only after success and integrity verification.
- H1 fixture, Python compilation, workflow YAML parse, repository pytest
  (`129/129`), and full Tier-1 PR validation (`191/191`, `591.30s`) passed.
- Official historical evidence is unchanged: Main
  `34.4032% / -25.3629%`, Concentrated `49.0968% / -22.9560%`, through
  2026-07-10. This work is not a July 17/20 performance refresh.
- Evidence:
  `docs/CODEX_RUN287_G0_H1_TRANSACTION_HARDENING_RESULT_20260721.md`.
- Fullrun executed: false. Durable daily catch-up executed: false. Production
  enabled: false. Live trading enabled: false.

## 2026-10-01 — Opening price coverage is not pre-auction order intent (Evaluation E1)

- Native parquet/replay fixtures reproduce missing Open being filled from Close
  and later same-session Close changing an opening rebalance quantity. Keep the
  legacy weekly loader fallback separate from strict observed-Open admission.
- The existing target book supplies weights, not precommitted auction quantities.
  Fail `next_open` closed after price coverage until a separately defined order
  intent contract is available. Replacing future Close with realized auction Open
  would still backdate a quantity and is not an integrity fix.
- This correction redacts performance/account artifacts for blocked runs and
  preserves the official `broker_ledger_next_close` behavior. It adds no alpha,
  execution policy, durable mutation, migration rerun, or promotion authority.
- Missing current Drive access prevents current frontier/accepted-head claims;
  successful historical Actions receipts are not a fresh durable-state readback.

### 2026-10-03 - Clear all replay evidence before blocked reruns

- PR567 review found a completed replay's `reserve_reason_audit.json` surviving
  a blocked opening rerun because conditional exports were absent from cleanup.
- Clear every generated evidence file before any prerequisite can return.
  Test completed-to-blocked and explicit-to-default transitions against the
  complete export set, while preserving caller-owned files and nested archives.
  Price/intent guards alone do not invalidate evidence from a prior replay.

### 2026-10-03 - Blocked replay status must survive research callers (#567 P2)

- Audit both direct replay callers and CLI consumers when a native result
  becomes blocked. Missing, nonfinite or redacted performance is unavailable,
  not zero. Cost sweeps require every requested level to complete; comparisons
  require a usable baseline, resolved after all levels have been read.
- Preserve DO_NOT_USE through grid selection and render unavailable crisis
  metrics as N/A. Clear only caller-owned root summaries before retrying;
  retain unrelated files and nested archives. Optional shell orchestration
  success does not certify the individual replay artifact.

### 2026-10-03 - Caller preparation must invalidate its owned replay evidence (#567 P2)

- Native broker cleanup cannot protect a wrapper that returns before replay.
  Crisis holdings/policy/schema failures retained eight old native exports and
  both generated target files. Clear the native registry and wrapper targets
  before preparation; clear partially written targets when preparation fails.
- Test the complete owned export set, actual early input failures and successful
  retries while preserving original holdings, caller files and nested archives.

### 2026-10-03 - Opening guards must cover independent replay engines (#567 P1)

- Inventory price-loader consumers and independent order loops, not only calls
  to the shared ledger. Observed Open cannot admit quantities formed using
  fill-day equity or auction prices; block unsupported next_open models.
- Reject resolved target/output-owned-name collisions before completing any mode.
  Preserve the colliding caller bytes and links while clearing other owned exports.
  Clear each engine's complete owned exports before other prerequisite returns;
  retain unrelated files and nested archives. Blocked metrics stay null/N/A and
  CLI status stays nonzero. Disjoint same-name inputs remain valid.
- Keep weekly proxies and advisory opening features separate from observed-open
  execution admission; their source-level caveats do not become economic proof.

### 2026-10-03 - Preserve declared inputs through every owned writer (#567 P2)

- Validate resolved original and explicit auxiliary CSV paths against the whole
  known requested output contract before reading, cleanup or publication. Protect
  input bytes and links even at report names; clear only other exact owned files.
  Include dependent grid variants and declared outer event sources; disjoint
  nested archives and safely unlinked hardlinks remain valid.
- A cost sweep needs its exact normalized requested baseline and usable native
  baseline evidence. Near-equal costs cannot alias it; missing baselines block
  without adding an experiment, and unavailable comparisons remain null.
- Propagate actual portfolio and prerequisite status through inner helpers,
  outer summaries and CLI exits. Bound native failures, redact blocked metrics,
  and render N/A without changing fitting, order or cost formulas.
- The native /review-complete signal must be exactly one command line; put
  explanations elsewhere. A prose-bearing signal failed the actual gate.

## 2026-08-03 - Fullrun session, producer order, and champion authority

- A latest-close fullrun must start from one explicit approved UTC decision
  timestamp, resolve one completed NYSE session, and pass that same date to the
  selector, clean-window preflights, broker evidence, and published artifact.
  A default date in any one stage creates a mixed-period result.
- A gate cannot require an output before its producer runs. Give every
  producer boundary an explicit artifact scope, validate the available scope
  there, and validate expanded scopes only after their producers complete.
- Close-derived features become available at the actual scheduled exchange
  close, including half days, not at calendar-day midnight. Preserve later
  filing or membership timestamps so future-data defects remain visible.
- A comparison table generated inside a run is research output, not a champion
  pointer. It cannot select N, weighting, or cadence for that same run. Use an
  accepted immutable pointer or an explicitly registered static contract and
  validate its exact values downstream.
- Adding parseable provenance fields is not equivalent to completing the
  bitemporal PIT layer. Missing SEC-enriched evidence and a restored-target-only
  latest selector remain blockers; they must not be waived by a successful
  structural smoke test.
- Fullrun executed: false. Production enabled: false. Live trading enabled:
  false. Automatic promotion enabled: false.

## 2026-07-31 - exact-close shock/rebound pattern memory

- A violent one-day rebound after a drawdown is an observation, not proof that
  the damaged trend has repaired. Preserve the prior-day and current-day
  return signs, two-day compounded return, prior-loss recovery fraction,
  true-range/ATR, volume, volatility, range, trend, benchmark, and VIX context
  without tuning a threshold to the observed episode.
- Persist pattern observations and outcomes as separate append-only hash
  chains. Resolve 1/5/21/63/126-session outcomes only when the exact archived
  NYSE target session exists; never substitute a later price.
- Carry every unresolved ticker through its last registered horizon even after
  it leaves the portfolio or selector. Resolve the origin and target close
  from one target-session adjusted-history snapshot so later splits and
  dividends cannot corrupt returns, and require both exact SPY endpoints for
  every resolved security outcome.
- Persist immutable parent-linked accepted-head manifests and verify that a
  restored archive is an exact chain and byte-prefix descendant. An internally
  valid older prefix or fork is a rollback blocker, not a fallback.
- Freeze the full source-kind/ticker cohort after a session head is accepted.
  Retry-generated outcomes must also be reconstructed and economically
  compared before an existing event ID is treated as idempotent.
- Use producer-exact feature names in the archive allowlist; inverse aliases
  silently discard PIT context. Treat every NYSE session from the immutable
  forward launch date as required: a missing session remains in accepted-head
  provenance and suppresses all directional statistics and proposals.
- Count accepted rows with missing origin closes as matured-but-unresolved;
  never remove them from coverage. Allow a hash-valid unaccepted first-session
  suffix to reach the archive recovery path, reject every pre-launch date, and
  replace stale READY summaries/reports with an exact-session BLOCKED marker
  immediately when either sidecar stage fails.
- A finite close does not make a `data_ready=false` observation resolvable.
  Proposal power must come from a security aggregate, never benchmarks alone,
  and immutable acceptance must occur only after the human-readable report is
  durable so report failure leaves an unaccepted resumable suffix.
- Never roll an unaccepted session suffix into a later accepted head: require
  the original exact session to be retried first. Preserve its source summary
  and resolved outputs as a content-addressed bundle before appending events,
  so a delayed retry can revalidate the first-attempt evidence without creating
  a new observation timestamp. Match the recovery bundle to the unaccepted
  suffix's stored summary hash; multiple prior attempts are not ambiguity when
  exactly one has the required provenance. A legacy outcome-only suffix can
  match its stored source/benchmark endpoint-payload hashes instead. Do not
  change a hash-pinned contract without an explicit chain migration; workflow
  hardening that does not alter event semantics stays in code and this ledger.
  Invalidate pattern READY before the first fallible same-close or ledger
  command, and keep that BLOCKED marker untouched while recovery advances the
  durable head or returns a recovery failure; the preservation-mode exception
  path must not call a public-file writer. A deferred recovery validates and
  stages only; it does not advance the accepted head. Missing rows completed
  during retry retain the bundle that actually supplied their evidence, and
  subsequent recovery selects one bundle satisfying all suffix summary and
  endpoint identities. Equivalent legacy endpoint bundles may be
  deterministically deduplicated only when their complete endpoint signatures
  match. Only the post-ledger call may publish READY. First publish and verify
  an exact-session BLOCKED summary/report/last-attempt set, durably stage the
  immutable final report, materialize that report publicly while BLOCKED is
  still visible, then commit the accepted pointer immediately before exposing
  READY through `summary.json` as the last visibility commit. A hard stop
  after pointer commit requires the same accepted session to finalize its
  public summary; a later session must preserve that blocker rather than
  advancing the chain, and the pre-ledger record command must return nonzero
  so the portfolio transaction cannot run past it. READY/publication parity
  includes the actual public report bytes as well as the accepted pointer.
  Provenance validation may preserve an existing marker only after proving it
  is already fail-closed; stale READY is replaced with BLOCKED. A hard stop
  anywhere
  earlier therefore leaves either a resumable unaccepted suffix or a committed
  head with a BLOCKED public marker; it never exposes an uncommitted READY.
  If the scheduled run is later than the pending session, publish that exact
  recovered session first after the ledger boundary and suppress
  current-session pattern construction unless it commits successfully. The
  atomic accepted pointer is the sole durable head commit marker: a validated
  descendant manifest left by process interruption remains an unaccepted
  exact-session suffix until the pointer is advanced by retry.
  When recovered D is committed during a D+1 run, commit only the immutable
  head and retain D+1's BLOCKED summary, report, and last-attempt bytes until
  D+1 finishes. Never accept D+2 while D+1 is absent: the first observation
  must equal the contract launch session and every later new observation must
  be the immediate NYSE successor of the accepted head. Validate all historical
  manifest prefix hashes by streaming each append-only chain once and comparing
  digests at declared byte boundaries; rehashing from byte zero per manifest is
  quadratic and eventually becomes an operational availability defect.
  A chronological guard is incomplete without a reachable catch-up route.
  Manual older-session dispatch now restores only the operator-pinned prior
  daily artifact, revalidates its GitHub/workflow/repository/commit lineage,
  rebuilds the pattern sidecar from that exact-session packet, tags the delayed
  materialization, and accepts one immediate NYSE successor per dispatch while
  paper operation stays replay-only with zero new orders or targets. A copied
  manifest is not a materialized dependency: catch-up must also restore the
  immutable SHA-pinned research-static archive that owns all 363 frozen price
  histories, and fail before ledger work when those exact bytes are unavailable.
  Paper catch-up before the immutable pattern launch session skips both
  pattern-memory mutation and static evidence while still completing the
  independent mark-only portfolio replay.
- Direct JSONL append can tear after a runner power loss. Before parsing,
  verify the pointer-committed byte prefix and SHA, retain every complete
  unaccepted JSON object, and atomically discard only a malformed final tail.
  Never truncate an accepted byte or repair an interior malformed row.
- Invalidate restored pattern READY before the first mark-only ledger call,
  stale-output cleanup, or holding-risk build. A producer-success guard is too
  late because any earlier `set -e` exit would otherwise republish stale
  proposal eligibility.
- Recovery-bundle equivalence includes the complete stable observation payload
  set as well as outcome endpoints. Equal empty endpoint files do not make two
  launch-session attempts equivalent when only one reproduces every observation
  already present in the unaccepted suffix.
- An exact current close is insufficient when the prior/current transition
  sessions are nonconsecutive. Propagate the transition-specific reason into
  `data_ready=false`, keep its outcomes unresolved, and activate the global
  observation-coverage blocker.
- Publish counts and missingness only until a pattern/horizon has at least 30
  resolved observations and 100% exact-target resolution coverage for every
  matured observation in that group. This prevents exited or disappeared
  names from creating survivorship-biased pattern results. Forward memory may
  propose research after the session/week gates, but it cannot automatically
  update a model, champion, target, order, or cash policy.
- Pattern-memory failure is isolated from the accepted portfolio ledger. Do
  not retry a partial ledger mutation; resume by event identity and chain
  validation on the next run.
- The 2026-07-30 mark remains `RESEARCH_ONLY` while the official durable
  account head is blocked after 2026-07-23 by the explicit legacy
  risk-outcome-parent migration gate. Do not silently jump sessions or use
  stale fallback evidence.
- Fullrun executed: false. Durable daily catch-up executed: false. Production
  enabled: false. Live trading enabled: false.

## 2026-07-29 - OHLCV location timing must remain confirmation-only

- A range low, range high, or Fibonacci retracement is a location coordinate,
  not an independently validated alpha signal. Freeze every level before
  forward outcomes exist and publish all levels so a later analyst cannot
  select only the level that happened to work.
- VIX is non-directional expected S&P 500 volatility. A high VIX observation
  alone must never generate a stock exit, entry block, cash floor, or portfolio
  mutation. Require contemporaneous SPY/QQQ damage and security-specific price
  damage before an exit-review label can appear.
- High proximity alone is not a sell rule and low proximity alone is not a buy
  rule. Entry confirmation needs a support-zone reversal, trend support, and
  volume confirmation; exit review needs stock breakdown, confirmed market
  damage, and the independent held-security risk watch.
- Use adjusted close to place Open/High/Low/Close on one economic scale, but
  compare overlapping raw closes when verifying immutable and provider
  snapshots. Provider adjusted closes may legitimately restate after a
  dividend; rebase only the older frozen adjusted history and preserve provider
  share volume.
- Compute thresholds and percentiles from prior rows only, exclude all rows
  after the valuation close, and require the exact completed close. Store the
  current event as `UNRESOLVED`; do not backfill future returns into live
  features or call an unresolved observation learned evidence.
- The daily OHLCV location artifact is a non-gating research sidecar. It may be
  archived for forward resolution but cannot feed same-close target books,
  orders, cash, champion selection, accepted paper state, production, or live
  trading.
- In a `set -u` workflow, a sidecar added after a paper transaction must reuse
  the exact defined as-of variable. A spelling-only variable drift can strand
  an already-mutated session before integrity and durable publication.
- Missing SPY/QQQ context is not evidence of a benign market. It must suppress
  entry confirmation and produce a data-insufficient review label.
- OHLCV validation must require finite positive Open/High/Low/Close and finite
  nonnegative volume. Filling missing volume solely for validation or allowing
  a zero low can create invalid Fibonacci endpoints and false READY evidence.
- Write forward observations to staged files, rehash inputs before and after
  publication, and remove every run-local data output before a BLOCKED summary.
  A non-gating workflow still archives its directory, so conflicted files left
  beside a BLOCKED marker are not harmless.
- Write the human report before the READY summary commit marker. If report
  finalization fails, remove every run-local data artifact and publish only a
  BLOCKED summary.
- Reject a nonfinite or nonpositive latest VIX observation instead of silently
  treating invalid volatility context as benign. A prior valid row cannot
  substitute for the audited latest date.
- A forward event needs a registered launch anchor and a bounded same-close
  acceptance window. An old hash-valid packet rerun after outcomes are visible
  is historical replay, not an unresolved forward observation.
- If one daily outside bar contains both the range high and range low, OHLCV
  does not reveal their intraday order. Mark the swing ambiguous and exclude
  directional Fibonacci confirmation.
- Do not trust a caller-supplied forward acceptance timestamp. Bind it to the
  observed invocation clock within a small tolerance, and use the official
  NYSE calendar close so half-day sessions remain valid.
- Tied extrema are ambiguous even when `idxmin()` and `idxmax()` choose
  different first occurrences. Directional anchors must be unique and must
  not share any session.
- Downstream research sidecars must enforce the producer schema, accepted
  status, and `exact_packet_ready=true`, not merely one status string.
- Never rebase a frozen adjusted-price prefix from a single overlap row. Use a
  minimum stable initial adjustment regime, its median factor, and a bounded
  dispersion check.
- A forward acceptance window must match the workflow's actual start and
  runtime, including early-close sessions. Keep it bounded before the shortest
  forward outcome can exist; do not register a window the scheduled producer
  chain can never meet.
- Do not take the maximum of availability timestamps after silently dropping
  missing inputs. Every consumed selector, price, macro, VIX, and applicable
  holding timestamp must parse before READY.
- A 252-session return needs 253 observations. A fixed feature family must
  require enough history for every registered return and range rather than
  changing definitions for younger listings.
- When the minimum-history contract changes, update feature-specific regression
  fixtures as well; a 252-row ambiguity fixture correctly became
  `history_underpowered` after this gate was raised to 253.
- Fullrun executed: false. Historical challenger replay executed: false.
  Production enabled: false. Live trading enabled: false.

### 2026-07-29 - Repository-wide GitHub agent operating standard

- Agent: Codex.
- Branch/PR/run:
  `codex/run287-agent-github-operating-standard-20260729`; no workflow
  dispatched.
- Context: Connected GitHub capabilities were available to agents, but the
  repository did not define a shared policy for choosing the connector, local
  git, `gh`, review actions, CI recovery, or optional collaboration plugins.
- Attempt: Added root agent instructions, a detailed GitHub operating
  standard, a PR checklist, and an enforced Tier-1 contract smoke.
- Result: Every future repository-aware agent now receives the same canonical
  source map, exact-head review/merge contract, worktree-preservation rules,
  and Run287 safety boundary.
- Failure or caveat: GitHub's failed-job rerun restarts the job. It is unsafe
  as a generic recovery mechanism for workflows that may already have produced
  targets, orders, fills, ledger mutations, or accepted publications.
- Root cause: Repository guidance previously described individual workflow
  contracts but not a tool-level policy shared across agent implementations.
- Reusable lesson: Tool automation must be classified by side effect. Use
  selective reruns only for proven side-effect-free checks; recover
  transactional work through explicit session, accepted-state, idempotency,
  and durable-publication contracts.
- Review follow-up: A keyword-only policy smoke can pass after a prohibition is
  reversed. Safety enforcement now checks the complete normalized prohibition
  clauses for fullrun, production/live trading, champion auto-promotion,
  transactional reruns, auto-merge, worktrees, PIT backfill, and external
  plugin actions.
- Next action: Build the U0-v2 GitHub census exporter and CI incident evidence
  packet under this standard; add one approved Slack or Teams alert route only
  after the user identifies the project's actual collaboration system.
- Do-not-repeat: Do not remotely overwrite local worktree files, blindly rerun
  transactional jobs, treat notifications as canonical state, enable
  safety/promotion auto-merge, or merge a head not covered by the exact review.
- Evidence files: `AGENTS.md`,
  `docs/RUN287_GITHUB_AGENT_OPERATING_STANDARD.md`,
  `.github/PULL_REQUEST_TEMPLATE.md`, and
  `tests/run287_agent_github_operating_standard_smoke.py`.
- Fullrun executed: false. Durable daily catch-up executed: false. Production
  enabled: false. Live trading enabled: false.

## 2026-07-21 - Issue #315 H2 security-lifecycle correctness

- Unified the scorer, exact-packet evidence, paper ledger, and order preview on
  one point-in-time lifecycle contract. Verified predecessor prices apply
  through `last_trading_date`; successor prices apply only after that date.
- Fixture-first tests reproduced four real defects: a pre-terminal eligible
  fill was skipped, a ticker change marked `80` instead of successor `120`,
  final-stock removal left `CASH=0.5`, and lifecycle-hash-free same-session
  reuse was accepted.
- Pending fills now resolve before terminal settlement, subject to the terminal
  last-trade cutoff. Remaining ineligible orders are then cancelled by the
  lifecycle action.
- Terminal proceeds remain fail-closed. Non-USD proceeds now use the dedicated
  status `BLOCKED_NON_USD_LIFECYCLE_PROCEEDS`; no unverified FX assumption is
  made.
- Removing the last eligible stock materializes explicit `CASH=1.0`.
- Same-session reuse and exact source bundles require lifecycle source and
  snapshot hashes; changed source bytes invalidate reuse.
- Replaced the fixed 989-name assumption with the dynamic invariant
  `pre_lifecycle = excluded + post_lifecycle`, anchored to the independent
  upstream plan's expected pre-lifecycle count. Missing remains neutral and no
  PIT-membership or survivorship-clean claim is added.
- PR review found five valid gaps: scorer cutover was not wired, empty targets
  could become `CASH=1.0`, preview could cross the cutover on fallback, the
  dynamic count was not externally anchored, and proceeds were absent from the
  snapshot hash. All five received regression fixtures and fail-closed fixes.
- Exact-head re-review found one additional valid cutover gap: an existing but
  stale successor cache could still return a prior successor quote. Successor
  rows are now filtered to the effective-date side of the boundary and the
  preview requires the exact requested successor session close.
- Final exact-head review found four more valid integration gaps: future-only
  successor caches could fall back to account basis, preview orders retained
  the untradeable predecessor ticker, restored `data_static` lifecycle paths
  were not portable, and standalone CLI preview calls did not load lifecycle
  links. All four now fail closed or use the verified successor, with focused
  regression fixtures and workflow invocation coverage.
- A subsequent exact-head review found four further execution-boundary gaps:
  successor-symbol sells could miss predecessor-keyed ledger positions,
  legacy sidecar previews supplied lifecycle evidence without an exact
  decision timestamp and hid failure behind `|| true`, `--target-date` could
  use a later snapshot's decision timestamp, and a canonicalized successor
  target could bypass exact-close enforcement. Preview orders now carry both
  execution and ledger tickers, pending fills retain both identities, manual
  workflows require an explicit UTC decision time and fail loud, snapshot
  selection is shared, and target pricing follows the audited logical link.
- The next exact-head review found three caller/safety gaps: Phase A/B quick
  rescore did not pass the now-required decision timestamp, standalone preview
  ignored verified terminal lifecycle tickers, and the script-style smoke had
  gained a CI-unavailable `pytest` import. Quick rescore now requires and
  forwards UTC decision time without masking sidecar failure, standalone
  preview fails closed before emitting terminal-ticker orders, and the smoke
  uses a stdlib assertion context manager.
- A further exact-head review found four PIT/audit gaps: arbitrary older refs
  could reject the new quick-rescore CLI flag, explicit decision time could
  disagree with target metadata, resolved events lost the broker execution
  ticker, and old cutovers downloaded only a recent successor overlap. The
  workflow now feature-detects the flag, explicit/embedded timestamps must
  match, event rows durably retain both ledger and execution symbols with
  legacy hash compatibility, and lifecycle-linked successor history starts at
  the verified cutover and fails closed on a material post-cutover gap.
- The final date-ordering review found that a stale restored account date could
  be paired with the latest target before lifecycle resolution. Preview now
  infers valuation as-of from explicit input or available holding/target
  prices first, reselects the target at that cutoff, and only then resolves the
  matching decision-time lifecycle snapshot.
- The next exact-head review exposed the remaining circular edge: resolving
  lifecycle only after as-of inference meant a predecessor cache ending on the
  last-trading date could hide an exact successor close and pull standalone
  preview backward. Preview now derives a requested session floor solely from
  account/selected-target/decision evidence, resolves verified lifecycle links
  before price inference, and re-resolves at the final cutoff. The dedicated
  regression and repository pytest passed (`129/129`).
- Focused H2 tests passed `52/52`, repository pytest passed `129/129`, and full
  Tier-1 validation passed `191/191` initially in `692.56s` and again on the
  reviewed head in `582.37s`; the exact-successor follow-up passed `191/191`
  in `499.92s`, and final CLI/symbol/archive integration passed `191/191` in
  `464.10s`.
- The four execution-boundary regression fixtures passed, repository pytest
  remained `129/129`, and the first local Tier-1 rerun passed `190/191`; its
  sole failure was the existing structural test counting the four fullrun
  approval inputs after the new non-approval decision-time input was inserted
  inside that block. Moving the input to the normal execution-input section
  restored the structural suite to `129/129`; exact-head CI remains required.
- Official historical evidence remains Main `34.4032% / -25.3629%` and
  Concentrated `49.0968% / -22.9560%`, through 2026-07-10. This is not a July
  17/20 performance refresh.
- Evidence:
  `docs/CODEX_RUN287_H2_LIFECYCLE_CORRECTNESS_RESULT_20260721.md`.
- Fullrun executed: false. Durable daily catch-up executed: false. Production
  enabled: false. Live trading enabled: false.

## 2026-07-22 - Issue #315 H3 risk and Reserve correctness

- Legacy crisis aliases now terminate at explicit input adapters; downstream
  consumers operate on canonical states only.
- Missing and unknown crisis states are fail-closed `DEGRADED_DATA`, source
  stale flags are parsed strictly, and re-entry cannot regress without a new
  worsening risk state.
- Residual cash is explicit, Reserve reasons carry a stable source hash through
  target/preview/ledger/account, and conflicts fail closed.
- Position metrics now split total, equity, and Reserve counts. Explicit
  tradeable Reserve replays remain research-only and invalid for production.
- Integrated broker replay is clamped to the stock evidence end date.
- Focused H3 tests, repository pytest (`129/129`), and full Tier-1 validation
  (`191/191`, `452.77s`) passed.
- Evidence:
  `docs/CODEX_RUN287_H3_RISK_RESERVE_CORRECTNESS_RESULT_20260722.md`.
- Fullrun executed: false. Durable daily catch-up executed: false. Production
  enabled: false. Live trading enabled: false.

## 2026-07-23 - Issue #315 H4a scorecard/runtime trust

- A tracked `verified` or `scorecard_trusted` boolean is not trust evidence.
  Runtime trust must recompute file hashes from the directory-level integrity
  manifest that contains the claimed paper summary.
- Evidence-lane failures must remain local: a current-paper checksum failure
  blocks current-paper and global operating trust but must not rewrite a
  separately verified historical headline as untrusted.
- Required scorecard inputs must not depend on ignored `_tmp_tests` paths.
  Small immutable evidence should be committed with a source-id/path/hash
  bundle manifest; larger restored evidence must use the equivalent checksum
  restore contract.
- A fixed absorbed forward summary is also an immutable input: leaving it under
  ignored `outputs/` breaks clean-checkout scorecard reproduction even when all
  historical fixtures are committed.
- A bundle is not verified by agreement between two declarations. Hash every
  referenced source file's committed bytes, and pin hashes after line-ending
  normalization; otherwise manifest and registry can agree on the same stale
  CRLF digest while the LF blob differs.
- Bundle integrity errors must retain the affected source id and evidence lane.
  A true-forward-only provenance fault must block true-forward/global trust
  without poisoning independently verified historical headline evidence. This
  includes path/hash faults and missing/duplicate source-set members.
- Do not return on a bundle-manifest raw-hash mismatch before parsing its
  members. A stale/tampered manifest hash can otherwise erase the affected
  source id and turn a lane-local true-forward defect into a false historical
  integrity failure. Preserve global fail-closed behavior for parse or
  structural faults.
- The bundle manifest hash is a required root of trust, not an optional
  optimization. Even perfectly matching member declarations and file hashes
  cannot produce `VERIFIED` when the registry's expected manifest SHA-256 is
  absent.
- Required absorbed evidence must be identified by its contract fields, not by
  an already-trusted path prefix. Resolve both registry and manifest paths and
  reject traversal outside the canonical bundle root.
- Directory-manifest verification attests only files in that directory. Bind
  the exact loaded paper summary path and hash to the verified manifest before
  using its metrics or setting runtime paper trust.
- A diagnostic producer's explicit blocked/invalid absorption state outranks
  stale companion artifacts. Suppress those metrics and mark the source lane
  untrusted even when all file hashes are internally consistent.
- Lane trust alone is not enough to fail closed: remove bundle-rejected
  absorbed sources from the usable payload set so downstream builders cannot
  publish their values as `AVAILABLE`. Likewise, a companion CSV is unusable
  whenever its required semantic summary is missing, corrupt, or unparsable.
- Verify a paper summary's exact manifest path and hash before extracting any
  values. Recording a later integrity error does not undo metrics that were
  already emitted, so extraction must occur only after successful binding.
- A verification result and an object loaded before that verification are not
  an atomic snapshot. Re-read one byte buffer after manifest verification,
  compare its hash to the returned manifest, and parse that same buffer for
  metric emission and provenance.
- Rebind the manifest bytes too. If a concurrent publish is supported, leaving
  a pre-verification manifest SHA beside a post-verification snapshot hash and
  summary SHA creates an internally inconsistent trust record.
- Availability and trust blockers must use the rebound payload as well. It is
  inconsistent to emit verified metrics from a post-verification snapshot but
  retain `UNAVAILABLE` or a blocker from a transient pre-verification read.
- Rebound verification must start from the registry path, not from whether the
  initial source loader happened to parse the manifest. Atomic directory swaps
  can make an optional file briefly absent and then restore a complete snapshot.
- Immutable evidence must not embed private machine paths. Rebind committed
  companions to repo-relative paths and explicitly label uncommitted historical
  companions as external with null paths while retaining their hashes.
- Bundle source scoping applies only to members governed by the bundle. If an
  unregistered member id collides with a non-managed registry source, it is
  still a global bundle fault and must not be routed to that source's lane.
- Missing model heads are an expected fail-closed operating condition, not an
  unstructured crash. Emit a blocked report with input hashes and suppress all
  downstream outcome evaluation.
- Focused H4a tests, promotion gate `9/9`, repository pytest `129/129`, and full
  Tier-1 validation (`191/191`, `532.21s` on the final local follow-up head)
  passed.
- Evidence:
  `docs/CODEX_RUN287_H4A_SCORECARD_RUNTIME_TRUST_RESULT_20260723.md`.
- Fullrun executed: false. Durable daily catch-up executed: false. Production
  enabled: false. Live trading enabled: false.

## 2026-07-23 - Issue #315 H4b workflow/promotion trust

- Promotion evidence must be constructed after the accepted transaction and
  must bind to the exact verified paper snapshot; merely running integrity and
  scorecard steps in the same workflow is insufficient.
- Runtime overlays must clear tracked trust and outcome counts first. Otherwise
  a missing runtime artifact can inherit stale positive evidence from source
  control. The reset must precede even the missing-paper early return and must
  include session and decision-week counts.
- Horizon outcome counts must be mapped independently from the ready runtime
  archive. Reusing a single historical count for 21D, 63D, and 126D can make an
  immature challenger appear promotion-ready.
- Publication is part of the transaction boundary: accepted artifacts must
  require both ledger mutation success and all post-gate operating checks.
- Automatic promotion remains prohibited. A complete evidence packet is a
  review input, not authorization to replace the champion.
- Focused H4b tests, repository pytest (`129/129`), and full Tier-1 validation
  (`191/191`, `389.94s` after merging the final H4a branch head into the local
  H4b branch) passed.
- Evidence:
  `docs/CODEX_RUN287_H4B_WORKFLOW_PROMOTION_TRUST_RESULT_20260723.md`.
- Fullrun executed: false. Durable daily catch-up executed: false. Production
  enabled: false. Live trading enabled: false.

### 2026-11-21 — Emit the exact paper catch-up frontier before daily trading research

- The November 20 daily run restored seven verified immutable paper heads and a July 27 terminal, then failed while requesting November 19 (BLOCKED_SESSION_GAP, next required July 28). Current exact-close price availability was not evidence of chronological paper continuity.
- After restoring the authoritative Drive immutable head, run a read-only NYSE-calendar preflight before current-session price refresh, candidate selection, or simulated account mutation. Record the terminal hash, as-of date, next missing session, and backlog depth; stale/forked/non-Drive heads must fail closed.
- This preflight supplies actionable failure diagnostics only. It does not create price evidence, backdate decisions, batch-authorize sessions, satisfy an owner scope attestation, repair historical pattern evidence, or alter Actual Broker/Approved Target. Preserve the one-session-per-authorization contract until a separately reviewed protected batch authority is explicitly approved.

### 2026-11-21 KST — Expired catch-up artifact must block owner scope before posting

- A historical capture workflow run can remain SUCCESS after all its named artifacts are absent. Live Actions run 36989287810 completed successfully on October 2, yet the November 21 artifact listing returned total_count=0. The previously recorded artifact ID/digest is historical evidence only; it is not proof of a currently retrievable approved input.
- Make the existing owner attestation helper verify the exact producer run/attempt and matching, unexpired artifact name/digest **before** checking secret-scope metadata or posting #324 authorization. A missing original must stop and route to the existing capture-only workflow, not a fabricated digest, old cache, or expired approval.
- The capture-only workflow requires force_run=false, its requested session to equal the latest completed NYSE session, and all economic mutation inputs blank/false. Secret-name metadata HTTP 403 remains an owner-connection repair, not a reason to weaken the attestation, publisher, or ledger gates. Only exact-session accepted Drive readback advances paper chronology.

## 2026-07-24 - H4b chronological catch-up and durable publication hardening

- A historical market session is not a normal forced daily run. It must be a
  separate replay-only transition that suppresses target recomputation,
  same-close selection, new orders, outcomes, scorecards, and promotion.
- Exact replay prices must become immutable files inside the accepted paper
  snapshot. A pointer to an external cache or a manifest alone is insufficient
  because later cache replacement can silently change historical evidence.
- Replay equity marks must never inflate forward promotion sample counts.
  Recompute eligible sessions from verified `FORWARD_MARK` rows after excluding
  every session in the durable replay-evidence registry.
- Preserve anomalous source OHLC instead of silently repairing it. Record the
  anomaly and allow only the independently valid field required by the narrow
  replay contract; explicitly mark the reference OHLC as execution-ineligible.
- Validate APIs against actual response shapes. GitHub's compare response has
  `base_commit`, `merge_base_commit`, `ahead_by`, and `behind_by`, but no
  `head_commit`. Tests should include captured real payload shapes, not only
  invented fixtures.
- Artifact provenance is a tuple: exact run and artifact IDs, API/ZIP digest,
  repository, workflow identity, branch, SHA lineage, event, terminal state,
  timestamps, and a closed metadata schema. Self-asserted booleans or a digest
  without origin identity are not sufficient.
- Cross-mode continuity requires one shared cache containing the complete
  immutable chain. Separate normal/catch-up caches or terminal-only caching
  lose mode transitions and cannot recover safely from multiple offline runs.
- Append-only CSV acceptance is byte-level, not merely dataframe-equivalent.
  Re-serializing prior floating-point rows can break a valid descendant, so
  retain the frozen header and append bytes without rewriting the prefix.
- Default-branch validation only at workflow start leaves a TOCTOU window.
  Recheck the remote SHA immediately before data/marker writes, canonical and
  accepted publication, cache save, and once more after final publication.
- Real pinned artifacts for 2026-07-17, 20, 21, and 22 produced a four-head
  replay-only chain with zero new orders/fills and terminal
  `f2c95d8c1ca3b1f1fe1fd76f25a65be42734ab5238722222d02a6b8d88b79ebf`.
  All four observations were excluded from promotion counts.
- Pre-H4b workflow reruns cannot be retroactively protected by new YAML. The
  master-only `run287-paper-durable` environment exists and the daily job
  declares it, but isolation is incomplete until fresh Drive credentials are
  added there and the repository-level copies are deleted.
- Focused tests, actual artifact v2 replay/consumer validation, YAML and Bash
  syntax checks, read-only security audit, and final full Tier-1 validation
  (`196/196`, `857.13s`) passed.
- Evidence:
  `docs/CODEX_RUN287_H4B_WORKFLOW_PROMOTION_TRUST_RESULT_20260723.md`.
- Fullrun executed: false. Durable daily catch-up executed: false. Production
  enabled: false. Live trading enabled: false.

### 2026-10-03 - Recover committed July27 publication without replaying its transaction

- Producer run 37002957966/1 at 30915e05 remains CANCELLED: transaction and
  integrity succeeded, persistence was cancelled, and accepted artifact/cache
  steps were skipped. Physical seven-head chain ends at 761cf62e; keep the
  original run, source, bytes and consumed comment 5951667349 as historical
  evidence. Do not relabel that run successful or reuse its transaction scope.
- Ordinary daily inputs are a strict historical eleven-key contract. A bounded
  manual-only recovery publisher calls unchanged native physical verifiers;
  its fresh owner/current-master/environment authority is separate from the
  original producer. No ledger writer, head install, next session or new order
  belongs in publication recovery. Publication/cache approval defaults false.
- Full original capture/diagnostic ZIPs, 7-head payloads and canonical aliases
  passed local preparation and independent bundle revalidation in normal and
  optimized Python. These are LOCAL_READ_ONLY_PREPARATION receipts with
  publication_ready=false, not a remote publication or investment approval.
- Artifact readback must bind the actual new publisher and every ZIP byte.
  Clear only the two verified staging directories before exact-key cache
  restore; otherwise leftover local files can mask missing cached members.
- Related local physical/scope checks passed. The unchanged broad artifact
  smoke hit a Windows separator comparison in the capture-config fixture
  (forward slash versus backslash). Record that limitation and check Linux CI;
  do not weaken the fixture or the ordinary capture/publication gate.

### 2026-10-03 - Job env cannot use the runner expression context (#570 P1)

- Head 669f34a4 used runner.temp in three job-env definitions. The official
  context table and runner job-env schema exclude runner at that location;
  YAML/Bash parsing and the old Linux CI success did not catch this defect.
- Initialize the same paths from RUNNER_TEMP in an earlier shell step and
  append to GITHUB_ENV. New values reach subsequent steps, not that shell;
  job-env strings containing $RUNNER_TEMP do not expand recursively.
- Reject the old expression placement, check every consumer's ordering and
  execute normal/space-path and missing/empty-temp offline shell fixtures.
  Preserve unrelated env entries/files and fail before writing on empty temp.

### 2026-10-03 - Prior publication retries require a complete attempt census (#570 P2)

- Jobs API filter=all alone is not completeness proof. Require total_count
  parity, positive non-bool prior attempt N, exact prior run/publication job,
  unique job IDs and step numbers, and one exact accepted-upload step for each
  relevant attempt 1..N. Unrelated jobs need not share that attempt census.
- Retention cannot erase a prior SUCCESS duplicate-publication guard. A retry
  requires every complete unique upload step SKIPPED and the prior run completed
  with failure/cancelled, alongside all existing fresh authority/state gates.
- Native before-patch regressions exposed 38 unsafe acceptances. The corrected
  focused suite passes normal and optimized Python; truncated run/job/artifact
  censuses still block even when all relevant attempt identities are present.
- Outer recovery and active-writer censuses also require unique positive
  non-bool run IDs and consistent supplied current-run identity metadata.
  Require the separately observed live publisher exactly once in its own
  recovery history before exclusion; an empty or omitted-current listing is
  not evidence of no prior publication. Share identity validation across the
  census paths so duplicate rows and numeric aliases cannot mask missing runs.

### 2026-10-03 - Skipped recovery dispatches require whole-run no-op proof (#570 P2)

- A default-false job condition reports success without executing the publisher.
  Permit only complete unique attempts 1..N with every authoritative job/step
  completed/skipped and a complete empty artifact census. Empty skipped-job
  steps are valid; mixed execution, ambiguous metadata and accepted upload
  success still block. Failure/cancelled upload-skip retry rules remain unchanged.
- Recovery queue:max retains pending work when this producer joins the shared
  group. Other producers retain their own pending policy; the 100-run queue cap
  and waiting-time FIFO do not replace native writer/chronological checks.
  Official queue semantics are server-side; YAML checks are not runtime proof.

### 2026-10-03 - Checksum aliases must preserve every supplied digest (#570 P1)

- Support documented MD5/SHA-1 and rclone SHA-256 aliases as well as retained
  lowercase names. Validate every supported digest; malformed or disagreeing
  aliases must not hide behind a favorable checksum. Unknown-only still blocks.
- Retained original inventories already used lowercase names and passed the
  native boundary. Distinguish synthetic spelling compatibility from those
  original byte receipts; offline reuse is not a fresh Drive read or publication.

### 2026-10-03 - Match native review evidence and active branch rules (#570 integration)

- Read review_complete's native evidence surface: PR root reactions, not
  reactions on the review-request comment. Bind the intended exact review/head.
- A classic-protection 404 is not absence of protection. Inspect active rulesets;
  Protect master enforces strict validate/portfolio checks and resolved threads.
- Keep the repository review_complete gate even when the server ruleset omits it.
  Correct coordinator evidence collection; do not weaken gate implementation.

## 2026-07-24 - H4b freshness-to-ledger fail-closed boundary

- Setting a strictness input or environment variable is not enforcement. The
  invoked tool must receive its strict flag, and the workflow must reject any
  operator attempt to disable a mandatory target-mutation gate.
- A freshness report is not sufficient evidence for a target builder unless
  the builder consumes it. Bind the exact status and snapshot hashes, source
  run, commit, branch, artifact, session date, and blocker state at the
  same-close materialization boundary. A restored pre-refresh score is
  diagnostic; mutation authority belongs to the attempt-specific exact scorer.
- Candidate coverage needs a declared semantic denominator and fields. Run287
  now uses the post-lifecycle candidate count and requires 98% completeness for
  price, score, 1/3/6/12-month momentum, relative strength, valuation cutoff,
  and feature availability. Ranking eligibility flags are validated separately.
  Duplicate, placeholder, substituted, unexpected, wrong-date, and
  future-available rows fail closed.
- Hashing only the gate JSON leaves a TOCTOU gap. Bind the actual scored-file
  SHA and ticker-set SHA, reconcile it with the decision context, use streaming
  hashes even above 50 MB, and reverify every mutation-bound file immediately
  before target bytes are written.
- A source bundle is not an internally consistent packet merely because each
  member independently has a valid status/date/hash. Verify the downstream
  manifests' recorded upstream SHA edges so same-date artifacts from different
  attempts cannot be spliced into one registry.
- Data identity is not code identity. Freeze one self-hashed Git HEAD/tree plus
  normalized workflow/builder byte identity before upstream work, carry it
  through the immutable source bundle and registry, and compare it with the
  current checkout again at every READY boundary. Otherwise a same-date
  immutable data bundle can be reused under different executable logic.
- Count equality is not universe identity. Freeze the exact universe,
  pre-/post-lifecycle ticker-set hashes, fixed scorer inputs, and consumed
  historical price-cache fingerprints before network work; bind the scorer
  back to that attempt and rehash before publication. Normalize absent-cache
  fingerprints so a legitimate first download is distinct from mutation but
  remains portable across fingerprint implementations.
- Row-level availability must move when exact-close features move. Advance
  refreshed feature rows to at least the scheduled NYSE close while keeping
  score-completion and ingestion timing separate; malformed or future
  holding-watch timestamps must never inflate the effective selector time.
- A ratio allowance for missing alpha values must not relax PIT integrity.
  Invalid tickers, wrong valuation dates, and future availability timestamps
  are absolute blockers even when 99% or more of rows are otherwise complete.
- Every benchmark read by relative strength is an input. Validate and isolate
  SPY, QQQ, and SMH from the macro audit, retain SOXX's separate manifest
  binding, and rehash both original and isolated bytes after selector use.
- Immutable reuse must repeat the fresh-build transitive checks. A matching
  top-level registry/selector/status hash does not excuse revalidating manifest
  outputs, price-map source files, or the final input snapshot. Bind the exact
  producer contract and all non-generated packet inputs, including the holding
  watch and code builders, before accepting an existing selector/risk packet.
- Generated outputs need the same treatment as inputs. Freeze the exact selector
  and candidate-risk output key sets, canonical packet paths and filenames,
  symlink policy, byte sizes, and SHA-256 values; revalidate them after each
  dependent stage and immediately before fresh or reused READY publication.
  `risk_history.jsonl` is part of that contract, not an incidental side file.
- Boolean readiness alone is not a type contract. The target builder must
  require the producer schema and exact READY status as well as
  `exact_packet_ready=true`.
- A skipped downstream builder must still invalidate restored READY markers and
  run-local outputs. Clear the known same-close materializations before the
  chain and emit a current BLOCKED marker when upstream, registry, or producer
  is unavailable.
- A blocked rerun must remove only prior run-local target materializations and
  its READY marker. Accepted paper ledger and canonical state remain untouched.
- Rehash materialized targets after all writes and pass the exact same-close
  status SHA plus both target SHAs into the ledger. The ledger must validate
  that handoff before processing and immediately before atomic publication;
  workflow step order alone is not an integrity boundary.
- A blocked freshness step must precede even the mark-only normal-session
  paper transaction. Historical catch-up remains a separate replay-only path
  and never enters same-close target materialization. Catch-up must also clear
  any restored run-local target bytes before emitting its replay-only marker.
- Fullrun executed: false. Durable daily catch-up executed: false. Production
  enabled: false. Live trading enabled: false.

## 2026-08-03 - Fullrun source identity and cadence-challenger boundary

- A syntactically valid SHA input is not source approval. The workflow must
  resolve the approved hash to a safe, regular, Git-tracked manifest and verify
  its exact dispatch scope, tracked-input hashes, Git head, and resolved market
  session before expensive or stateful work.
- An enriched artifact cannot certify its own prerequisites. Policy replay must
  require each raw PIT store independently, rehash every recorded source, bind
  the candidate and output bytes, and reject a stale artifact after any source
  changes.
- Calendar end-of-day is not market availability. Form4, 13F, ETF, candidate,
  and price evidence must be filtered at the actual scheduled NYSE close,
  including half days; after-close evidence belongs to a later decision.
- Latest-close reporting needs a computation-boundary proof, not a date label.
  Verify the complete scored cross-section, latest candidate slice, both target
  proposals, and exact-close price coverage against the single approved
  session, then publish their hashes.
- A/B/C/D is one multiple-testing family, not four opportunities to pick a lucky
  result. Keep A as the accepted monthly reference; decompose weekly cadence and
  20-session timing in B/C; let D combine only bounded behavior. In D, weekly
  leadership may update the watchlist or fill an already valid vacancy, but it
  must not churn a healthy holding before the normal monthly rebalance.
- Fullrun executed: false. Broker comparison executed: false. Production
  enabled: false. Live trading enabled: false. Automatic promotion enabled:
  false.

## 2026-08-22 - Exact-head local Git evidence must retain API provenance

- A local repair must not erase why the remote evidence was incomplete. Keep the
  GitHub PR-files cap flag true even when an exact local diff supplies the full
  path set, and expose both sources in the artifact contract.
- Rename-aware evidence is incomplete when Git silently skips exhaustive rename
  detection. Pin a repository-independent rename limit and fail closed on the
  skip warning; record the applied limit with the normalized row.
- Preserve GitHub's declared PR commit count before replacing the working count
  with local `base..head` enumeration. Publish both counts and block the row when
  they differ.
- Validate fallback policy on the largest known historical PR, not only on a
  tiny fixture. PR #11 produced 13,414 paths and 131 local commits, matching the
  131 commits declared by GitHub under the pinned 20,000 rename limit.
- Fullrun executed: false. Broker comparison executed: false. Production
  enabled: false. Live trading enabled: false. Automatic promotion enabled:
  false.

## 2026-08-18 - Official Q2 13F refresh and CUSIP coverage boundary

- A fresh submissions index is not sufficient proof that 13F scores are
  publishable. The first official master run (`32138071806`) found 30 Q2 base
  filings for 34 selected managers, but the substantive per-filing mapping gate
  correctly blocked publication at 26/34 managers.
- Treat a parsed information table and a scoreable information table as
  separate states. Four valid public securities were parsed correctly but
  failed the filing-level mapped-value threshold because the curated CUSIP map
  lacked `TPL`, `QQQ`, `HPE`, and `EGO`.
- Do not lower the 80% manager or 50% filing-value thresholds to make a run
  pass. Add only issuer-verified CUSIP/ticker mappings and lock them with a
  regression test. Replaying the failed Q2 artifact with those four mappings
  raised substantive coverage to 30/34, mapped-row coverage to 56.22%, and
  mapped-value coverage to 78.70% with no blocker.
- Failed collection must retain diagnostics but must not sync the canonical
  Drive lake or trigger downstream Smart Money scoring. This run demonstrated
  that the fail-closed publication boundary works as intended.
- Fullrun executed: false. Broker comparison executed: false. Production
  enabled: false. Live trading enabled: false. Automatic promotion enabled:
  false.

## 2026-08-18 - PIT manager cohorts must not project the next refresh date

- The official Q2 post-disclosure artifact exposed a future
  `latest_cohort_date` of `2027-02-01` even though the newest accepted filing
  was `2026-08-14`. The cohort generator had appended one refresh interval
  beyond the newest observed disclosure month.
- A scheduled refresh date is not an observed PIT state. Generate cohort dates
  only through the newest observed disclosure month; later events can continue
  using the most recent prior cohort until a new observed month exists.
- This boundary did not alter the Q2 13F or Smart Money score and did not assign
  current events to the phantom cohort, but it made the research report's
  "latest" cohort misleading. Lock both the cohort output and summary date with
  a regression test.
- Fullrun executed: false. Broker comparison executed: false. Production
  enabled: false. Live trading enabled: false. Automatic promotion enabled:
  false.

## 2026-08-18 - A green 13F refresh was replaying restored submissions metadata

- Agent: Codex GPT-5.6
- Branch: `codex/run287-sec-13f-freshness-20260818`
- Context: The scheduled 13F workflow reported success after the official
  2026 Q2 filing deadline, but its artifact still ended at 2026 Q1.
- Result: The 2026-08-18 artifact contained zero rows for period end
  `2026-06-30`; filings, holdings, mapped tickers, and Smart Money Top 30 were
  unchanged from the prior run. A bounded live SEC submissions check found 30
  of 34 selected managers had filed 2026 Q2 reports, proving the source was
  available and the durable collector was stale.
- Root cause: The workflow restored `data_raw/sec/submissions` and invoked the
  collector without a refresh flag. The collector therefore reused every
  cached current CIK submissions JSON while still returning success.
- Reusable lesson: Refresh small current submissions metadata on every 13F
  collection, retain large historical archives in cache, and bind downstream
  scoring to an official-deadline freshness manifest. A green workflow is not
  current-data evidence without the expected reporting period and manager
  coverage.
- Next action: Merge the focused fix, run the 13F refresh, verify the due-period
  manifest and artifact, then allow the success-triggered Smart Money and
  post-disclosure research chain to recalculate confirmation scores.
- Do-not-repeat: Do not use a broad archive refresh to solve current-metadata
  staleness, publish stale scores after a due-period failure, auto-promote a
  13F result, or treat 13F as a same-day buy signal.
- Review hardening: Metadata coverage alone is insufficient. Canonical 13F
  publication also requires due-period parsed-holdings coverage, exact
  `available_from` enforcement, the reviewed full manager universe, a trusted
  default-branch source identity, and successful durable publication. A
  current-submissions refresh failure aborts instead of replacing a manager's
  history with an error-only row.
- Exact-head follow-up: Parsed coverage means at least one mapped holding per
  manager, every indexed due-period amendment must parse, and the rebuilt
  institutional signal set must be nonempty. Chained workflows pin checkout to
  the triggering SHA and treat required SEC Drive restore as fail-closed.
- Publication quality is filing-level, not merely manager-level: require
  substantive mapped row and market-value coverage, retain amendment type, and
  replace the base snapshot for `RESTATEMENT` while unioning only later
  `NEW HOLDINGS`. Filing-month Smart Money runs must originate from the
  successful SEC chain; the weekly SEC cadence runs only outside filing months.
- Immutable-chain rule: A downstream `workflow_run` consumes the triggering
  run's artifact, verifies run ID, head SHA, branch, index hash, and holdings
  hash, and never relabels a mutable Drive snapshot. Apply the PIT as-of cutoff
  before amendment replacement, and reuse the same amendment-normalization
  function for institutional scores and post-disclosure events.
- Snapshot-removal rule: Dropping rows that disappear from a newer complete
  manager snapshot is not enough. Emit a zero-share exit tombstone at that
  snapshot's PIT availability time; otherwise latest-per-manager scoring can
  fall back to an older quarter and resurrect a position removed by a regular
  filing or `RESTATEMENT`.
- A `NEW HOLDINGS` amendment is additive, not a complete snapshot. It may add
  evidence but cannot create exit tombstones for omitted names. A late
  restatement of an older period also requires the corresponding later-period
  exit to be timestamped no earlier than the evidence it negates.
- Event learning must retain every disclosure version in availability order.
  A later restatement replaces current state but does not erase the base filing
  events that were observable before the amendment became public.
- Weighted Smart Money publication must carry nonempty Form 4 and ETF inputs in
  the same immutable upstream artifact as 13F, record their hashes, and verify
  those hashes downstream. Missing weighted sources are a blocker, not a zero
  score silently substituted into a 35% or 20% component.
- Bind Form 4 and ETF hashes in the upstream SEC manifest and verify them before
  scoring; recording hashes only in the downstream result cannot prove which
  weighted inputs were accepted. Required evidence must also survive ticker
  normalization and contain finite score/confidence fields, not merely have a
  nonzero raw row count.
- When a late amendment changes an older period after a newer complete filing
  is already public, derive the amended transition against that newer snapshot.
  A newly disclosed old holding that the newer filing omits produces a
  same-availability exit, never a fresh positive candidate.
- The later-snapshot reconciliation also applies when a late `NEW HOLDINGS`
  amendment is the first usable filing retained for its old period. Because it
  is additive, reconcile only its disclosed tickers; never infer anything from
  names it omits.
- Safety: Fullrun executed false; production/live trading enabled false;
  automatic promotion enabled false.

## 2026-08-11 - U0 acceptance freshness and candidate-discovery boundary

- A default-branch SHA is not a complete GitHub census identity. Branches and
  pull requests can appear or move while `master` remains unchanged, so a
  historical-fit gate must bind the observed repository namespace and compare
  it with a fresh live namespace before fitting.
- A recovery layer cannot declare a census complete when upstream changed-path
  discovery was truncated. Omitted paths can hide an experiment candidate, so
  the upstream discovery blocker must survive recovery and block acceptance.
- An accepted multiplicity floor is valid only for the registry at acceptance.
  Read the registry from the exact running Git commit, compare its canonical
  content with accepted evidence, and also require the exact Git blob bytes to
  remain unchanged from the audited acceptance commit.
- Fullrun executed: false. Broker comparison executed: false. Production
  enabled: false. Live trading enabled: false. Automatic promotion enabled:
  false.

## 2026-08-05 - U0-v3 conservative legacy-trial recovery boundary

- A metadata collector that hard-codes every candidate as unmapped is a useful
  fail-closed U0 input, but it can never by itself complete the census or open
  a preregistered challenger.
- Separate experiment identity from performance eligibility. Canonicalize one
  legacy trial per exact code-head SHA, deduplicate aliases, and leave missing
  PIT, parameter/data, target-book, cash/cost, and daily-return evidence
  explicitly missing.
- Unknown historical candidates remain in the multiple-testing population.
  Conservatively add distinct candidate code heads and published-attempt lower
  bounds when overlap is unresolved; never impute a zero return or derive a
  daily series from summary CAGR/MDD.
- Registry and capability evidence must be unioned across every alias sharing
  a code head. Otherwise the chosen primary alias can silently lose the
  stronger do-not-repeat or blocking evidence attached to its duplicate.
- Classification completeness is not backtest permission. Publish U0-v3 first,
  then separately bind acceptance and the challenger statistical contract to
  its conservative trial count.
- Fullrun executed: false. Historical challenger executed: false. Target,
  order, ledger, production, live trading, and champion state mutated: false.

## 2026-08-05 - U0-v3 acceptance and expected-return multiplicity boundary

- Canonical U0 acceptance must independently recompute the recovery census
  from the exact source census, registry inventory, and fixed recovery
  contract. Merely copying a diagnostic summary into an approval envelope is
  insufficient.
- The conservative historical trial-count lower bound is dynamic. Bind the
  exact accepted value into the expected-return input manifest, summary, and
  metrics; never hard-code the latest observed count.
- Acceptance can authorize a preregistered historical model fit without
  authorizing a broker-ledger backtest. Keep broker simulation, target/order/
  ledger mutation, live/production use, automatic promotion, and fullrun as
  independent false flags.
- The expected-return runner must require the exact source census, recovery
  census, and acceptance evidence from one successful current-master workflow
  artifact, and reject missing, duplicated, hash-mismatched, stale, or
  authority-broadened inputs.
- Fullrun executed: false. Historical broker backtest executed: false. Target,
  order, ledger, production, live trading, and champion state mutated: false.

## 2026-08-05 - Daily freshness and exact-packet phase boundary

- A pre-selection freshness gate must not require artifacts that are produced
  only by the later attempt-specific same-close chain. Doing so creates a
  circular dependency that blocks every current-session recomputation even
  when price and macro watermarks are exact.
- Deferral is not a bypass. The daily pre-selection status and snapshot must
  carry an explicit `exact_packet_preselection` marker, and the target builder
  must reject any other marker before it validates the current universe, PIT
  timestamps, source hashes, 98% candidate coverage, and risk intersection.
- Restored targets and their SEC enrichment remain diagnostic inputs. They may
  establish continuity and price coverage but cannot certify a current target,
  generate an order, or set `same_close_selector_recomputed=true`.
- Fullrun executed: false. Production enabled: false. Live trading enabled:
  false. Automatic promotion enabled: false.

## 2026-08-04 - Immutable approval bytes and pre-computation data identity

- Parse an approved manifest from the exact committed Git blob used for its
  digest. A later worktree mutation must not be able to change runtime group
  semantics under the unchanged approval hash.
- When collection is allowed, split collection from computation: collect,
  bind the resulting mutable inputs, then run the engine with collection
  disabled. If `skip_collector=true` was approved and caches are absent, fail
  instead of silently changing the approved execution mode.
- Candidate-gate provenance labels are mandatory data. Blank labels block just
  like synthesized audit fallbacks; column presence alone is insufficient.
- A static broker contract must govern the latest selector itself. Do not label
  an N=4/N=5 same-run grid winner as N=3, and do not let broker filtering fall
  back to an older N=3 decision when the current row is incompatible.
- Universe health is a required completed prerequisite for policy replay. Its
  command must run strictly, and a missing audit artifact is a blocker rather
  than an implicit pass.
- Values written through `GITHUB_ENV` are runner-process environment on later
  steps; do not re-declare them through an unavailable expression context and
  accidentally replace them with an empty string.
- `--no-collector` alone does not prove a network-free engine. A hash-bound run
  must install an outbound-network guard and set refresh budgets to zero so a
  pipeline-side cache repair cannot occur after identity capture.
- A Python socket monkeypatch does not stop native curl-cffi/libcurl clients.
  Put the entire post-binding engine process in an outbound-isolated network
  namespace and retain the Python guard only as defense in depth.
- Ranged requirement declarations are not a resolved runtime identity. Capture
  the installed Python/package versions before binding mutable inputs and retain
  that file in every official artifact profile.
- Candidate replay validation must annotate the exact effective construction
  gate, including registered overrides. Re-running only a base gate can erase a
  legitimately selected override and audit the wrong population.
- No-refresh budgets must include indirect Yahoo repair lanes such as market-cap
  proxies, even when their call sites pass hard-coded per-call limits. Cap those
  limits with a shared runtime budget and force it to zero after binding.
- Latest ranking eligibility must use the same effective gate and prerequisite
  overlays as historical construction; otherwise an override can be audited as
  valid yet removed before the current target is built.
- A post-engine price refresh must not redate an older selector beyond the
  approved session. Cap operating-book construction at the resolved session and
  require the source target itself to come from that exact session.
- PIT event aggregation ends at the scheduled exchange close, not civil-day
  midnight. Validate derived top-manager availability again at enrichment time
  so stale cached producers also fail closed.
- Broker evidence and its runtime identities are one durable publication unit.
  Drive modes that retain ledgers must require both runtime manifests, source
  verification, and the resolved dependency inventory.
- Candidate-gate Boolean and label form one contract: passing rows use only the
  registered pass labels, rejected rows use `rejected`, and unknown Boolean
  encodings fail closed before completeness is computed.
- Fullrun executed: false. Broker comparison executed: false. Production
  enabled: false. Live trading enabled: false. Automatic promotion enabled:
  false.

## 2026-08-03 - Portable fullrun approval and final pre-broker boundary

- Approval digests for tracked files must use exact Git blob bytes. Hashing a
  translated checkout makes the same commit acquire different identities on
  Windows CRLF and Linux LF runners. Record the worktree digest separately and
  use `git diff` semantics to reject real modifications.
- Code identity does not bind restored data. After every cache/Drive restore and
  required refresh, publish a deterministic manifest of the actual mutable
  files, sizes, and SHA-256 values tied to the approved commit, market session,
  decision time, and workflow run. Capture a second identity when a later stage
  refreshes prices or replaces target books.
- Readiness and freshness gates belong after the final mutation-capable target
  hook. A gate that runs before the selected policy replaces operating books
  certifies the wrong inputs. A failed strict prerequisite must prevent the
  sidecar and broker replay rather than merely leave diagnostic artifacts.
- Registered predicates are conjunctive contracts, not best-effort hints. A
  missing filter column or absent expected value must block; otherwise an N=5
  book can be reported under an N=3 champion label.
- Selecting a sidecar profile in an approval manifest also selects its evidence
  obligations. If 25/50/100 bps are required, that exact profile must execute
  both portfolios at all three levels and fail if any replay is incomplete.
- Fullrun executed: false. Broker comparison executed: false. Production
  enabled: false. Live trading enabled: false. Automatic promotion enabled:
  false.

## 2026-08-03 - Fullrun publication, proposal, and completeness boundary

- A passing-progress Tier-1 run can still be cancelled by an undersized job
  timeout because checkout and setup consume the same budget as tests. Keep the
  complete validation set and size the bounded timeout from observed runtime.
- Mutation-safe sidecars are insufficient when cloud, Drive, or commit-based
  publication still uses unconditional execution. Canonical mutation and every
  publication surface must require the full validated path to succeed.
- Target readiness is more than a matching session label. Validate normalized
  unique tickers, scored eligibility, PIT availability, and exact-close coverage
  for every proposed equity position before broker replay.
- Required 25/50/100 bps cost evidence must be generated and retained on every
  canonical artifact surface; a report that is omitted during packaging is not
  durable evidence.
- Runtime/source identities must accompany broker evidence on every durable
  surface, including the committed minimal cloud-results bundle as well as
  Actions and Drive artifacts. An allowlist fix on only one publisher leaves
  the remaining canonical copy unverifiable.
- A 98% candidate contract applies to complete rows over the registered field
  set. Invalid tickers, non-positive prices, and invalid PIT timestamps remain
  zero-tolerance integrity failures even when aggregate coverage exceeds 98%.
- Runtime identity must bind every restored cache that can influence the engine,
  including optional caches when they are present, rather than only the required
  minimum input groups.
- Tier-1 structural tests must respect the workflow's sparse-checkout contract.
  When an approved tracked file is intentionally outside the checkout cone, read
  the exact `HEAD:<path>` Git blob instead of assuming a worktree file exists.
- An orderable target proposal must retain decision-session provenance at its
  producer boundary. A downstream validator must reject missing provenance, not
  synthesize fields that make an otherwise unverifiable proposal appear valid.
- Completeness ratios use the post-gate candidate population and the columns
  actually exported by that contract. Complete rejected rows cannot dilute
  missing score or momentum among admitted candidates.
- Exact-close coverage means a finite, strictly positive close on the approved
  date. Likewise, a missing ranking-eligibility column is a schema failure, not
  permission to treat the whole scored universe as eligible.
- A failed candidate-gate computation must never synthesize passing rows. Mark
  every row blocked, retain an explicit fallback label, and make downstream
  preflight reject that label even if a Boolean field was later altered.
- Contracted decision artifacts require `rebalance_date` explicitly; a generic
  feature or as-of date is not a substitute for the orderable session identity.
  Exact-close evidence also requires one unambiguous session row because replay
  row selection can diverge when duplicate dates remain in a cache.
- Fullrun executed: false. Broker comparison executed: false. Production
  enabled: false. Live trading enabled: false. Automatic promotion enabled:
  false.

## 2026-08-22 - Continuous learning requires an outcome ledger before RL

- A successful daily data refresh does not prove that selection learning is
  operating. On 2026-08-22 the free-data update was green while the daily
  AutoLearning scan failed on a missing `pandas_market_calendars` dependency and
  the operating-selection path stopped at an explicit durable-state boundary.
- Training only from executed trades creates selection bias. A usable learning
  loop labels every eligible alternative after its horizon matures and preserves
  the exact decision state, action, reason, costs, model/config/data hashes, and
  availability timestamps.
- Do not describe a deterministic backtest feedback loop as reinforcement
  learning unless action support, behavior probabilities, delayed outcomes, and
  off-policy evaluation are present. Until then, use supervised walk-forward
  challengers and counterfactual measurement with no automatic promotion.
- Separate stock selection, entry timing, and exit policy into different causal
  experiments. A single portfolio-return reward hides whether an apparent gain
  came from alpha, cash, turnover suppression, or risk exposure.
- Fullrun executed: false. Broker comparison executed: false. Production
  enabled: false. Live trading enabled: false. Automatic promotion enabled:
  false.

## 2026-08-23 - Local recovery requires object databases and worktree bytes

- Agent: Codex GPT-5.6.
- Branch: `codex/p0-1-local-recovery-20260823`.
- Context: Issue #369 required preservation of every recoverable local R1000
  lineage before any folder cleanup.
- Result: 23 worktrees mapped to eight common Git directories. Eight bundles,
  eight Git-directory snapshots, 12 dirty/untracked TARs, and one loose R1000
  TAR were created outside Git and bound by SHA-256. All eight bundles and all
  13 TARs passed their applicable validation.
- Caveat: `db03_codex_dev2_alternate` already lacked three parent commits.
  GitHub direct-SHA fetch did not recover them. Its verified bundle therefore
  contains 18 healthy refs; 108 incomplete refs remain preserved only in the
  exact Git-directory snapshot and raw reports.
- Reusable lesson: A bundle preserves reachable refs, not worktree bytes,
  staged indexes, reflogs, or unreachable objects. Recovery needs one bundle
  and one Git-directory snapshot per distinct object database plus a
  path-preserving dirty/untracked snapshot. Verify a bundle against its matching
  object database because an unrelated verifier can lack prerequisites.
- Validation caveat: The complete local fast suite passed `217/221`. Two OHLCV
  tests read CRLF working-tree bytes under `core.autocrlf=true` while their
  pinned SHA-256 correctly matches the LF Git blob. The current-crisis and
  advisory-selector tests could not resolve historical commit `15176b...` in
  the publication clone's object database. None of the four failures touches a
  changed recovery path. Archive-specific validation passed `21/21`.
- Exact-head review follow-up: The restore contract now rejects an existing
  destination, recomputes every Git-directory and raw-report member hash with
  exact missing/extra detection, maps every advertised bundle head into an
  explicit recovery namespace with atomic fetch and native exit checks, requires
  a zero-missing usable db03 restore, and compares exact status plus staged
  object inventories. The 23 worktree and 18 object-DB raw reports are bound by
  two new external per-file manifests and one tracked hash index.
- Second exact-head review follow-up: The verifier now requires an out-of-band
  accepted GitHub commit SHA and checks the repository root, canonical origin,
  exact HEAD, and clean `recovery/` controls before trusting any local index.
- Next action: Review and merge the P0-1 manifest PR, then begin P0-2 canonical
  SHA and `CURRENT_STATUS.md` work without deleting any recovered path.
- Do-not-repeat: Do not assume `H:/codex` is the R1000 repository, create only
  one bundle for multiple common Git directories, or treat incomplete refs as
  mergeable history.
- Fullrun executed: false. Target/order/ledger mutation executed: false.
  Production enabled: false. Live trading enabled: false. Automatic promotion
  enabled: false.

## 2026-08-23 - Workflow success, data freshness, and paper completion are separate facts

- Agent: Codex GPT-5.6.
- Branch: `codex/p0-2-current-status-20260823`.
- Context: Issue #382 required one source-of-truth status snapshot for the US
  engine without changing alpha or durable state.
- Result: The observed source snapshot base, registered champion source,
  tracked metric source (`UNVERIFIED FIXTURE EVIDENCE`), aggregate scheduled-run
  head claim (`UNVERIFIED`), and P0-1 recovery publication were separated in
  root `CURRENT_STATUS.md`.
- Caveat: P0-2 did not record an exact head SHA for every inspected run, so no
  aggregate scheduled-run source-head identity is accepted by this snapshot.
- Caveat: A green data workflow can retain stale or partial semantic coverage.
  The 2026-08-21 free-data run completed while reporting a common coverage end
  of 2026-07-02; the 2026-08-22 estimate collector covered only 1/6 requested
  names. Record output-level dates and coverage, not just job conclusions.
- Caveat: Monitoring success is not operating completion. Crisis and
  after-close macro/regime jobs succeeded for data through 2026-08-21, but the
  daily selector stopped before price refresh, target construction, macro
  freshness validation, and the simulated-ledger transaction.
- Reusable lesson: Source publication, champion policy, tracked metric fixture,
  per-run execution head, data freshness, and accepted paper state require
  distinct identities. Until a hash-bound accepted metric packet and each
  run's exact head SHA are recorded, the fixture and aggregate head claims stay
  unverified. A workflow name such as `Live Extension` is not evidence of live
  broker use,
  and executable paper-broker utilities are not authorized merely because they
  exist in the repository.
- Next action: Complete the P0-3 authority census and P0-4 artifact inventory,
  then repair the daily operating failure under issue #357 in an isolated P0-5
  change. Never blindly rerun the transactional workflow.
- Fullrun executed: false. Target/order/ledger mutation executed: false.
  Production enabled: false. Live trading enabled: false. Automatic promotion
  enabled: false.

## 2026-08-25 - Authority census completeness is multidimensional

- Agent: Codex GPT-5.6.
- Branch: `codex/p0-3-authority-census-20260825`.
- Context: Issue #371 required a hash-bound census of every visible branch,
  pull request, and workflow before any cleanup or authority consolidation.
- Result: 297 branches, 372 pull requests, and 40 workflows were inventoried at
  exact master `916a02ac0612d64d41f71690cf667a90dfd0531a`. One official target and
  simulated-fill ledger writer was identified; no live broker or automatic
  promotion writer was authorized.
- Caveat: Review-thread resolution was not bulk-collected for the 372-PR source
  snapshot, so open PR review status remains fail-closed rather than accepted.
- Caveat: Changed-path evidence is truncated for PRs 5, 6, 11, 16, 49, 62,
  147, and 212. Their identity and disposition rows are retained, but they are
  not complete recovery inventories and grant no merge or promotion authority.
- Reusable lesson: Record completeness separately for namespace coverage,
  review-thread evidence, and changed-path coverage. A count-complete census is
  not path-complete. Bind workflow analysis to the audited Git blobs, retain the
  exact compressed source, and fetch the frozen audit commit explicitly in
  shallow CI before validating historical hashes.
- Reusable lesson: Live namespace guards must bind the normalized full branch
  protection and matching-ruleset configuration as well as name and head SHA.
  Generated evidence must record canonical repository
  paths independently of temporary staging locations. A diagnostic workflow
  with a conditional canonical dataset upload must disclose that write scope
  and its exact manual-dispatch condition even when it has no target or ledger
  authority.
- Reusable lesson: Mutable GitHub protection evidence needs its own repository,
  audit-SHA, namespace-hash, and observation-time binding. Do not backdate a
  corrected protection/ruleset snapshot to an older PR or branch supplement
  timestamp, and do not treat omitted API fields as empty authority lists.
- Reusable lesson: A successful check name alone does not satisfy branch
  protection. Bind required contexts to their GitHub App IDs, reject duplicate
  protection-contract rows and ambiguous duplicate results from the same App,
  and collect the Check Suite App separately when the primary PR rollup omits
  it. Request `filter=all`, preserve each REST run ID, status, and conclusion,
  and require REST/rollup result agreement before matching; never collapse
  multiple runs into a provider set or discard runs omitted from the rollup.
  Require explicit REST `status` and `conclusion` fields, preserve null only
  for non-completed runs, and reject invalid status/conclusion combinations.
  Serialize the complete REST set into before/after evidence. Keep legacy
  status contexts or provider-less historical rollups explicitly unverified;
  `NOT_COLLECTED` evidence must have both a null App ID and an empty App slug,
  otherwise an unrelated producer can silently upgrade a blocked PR's
  disposition.
- Reusable lesson: A frozen compressed source is already an immutable artifact.
  Validate its decompressed canonical hash, but copy its authenticated archive
  bytes during regeneration instead of recompressing them; zlib implementation
  differences can otherwise change gzip hashes across operating systems even
  when the JSON content and Python package pins are identical. Frozen replay
  must reject uncompressed substitutes even when their JSON hash matches, and
  must reject legacy archive schemas that lack an authenticated compressed
  digest. Authenticate compressed bytes before decompression.
- Next action: Merge the reviewed P0-3 census, then begin P0-4 artifact inventory
  without deleting branches, dispatching workflows, or mutating durable state.
- Fullrun executed: false. Target/order/ledger mutation executed: false.
  Production enabled: false. Live trading enabled: false. Automatic promotion
  enabled: false.

## 2026-08-25 - Artifact completeness must be proven outside the declared registry

- Agent: Codex GPT-5.6.
- Branch: `codex/p0-4-artifact-inventory-20260825`.
- Context: Issue #372 required a read-only inventory connecting US data,
  models, durable paper state, target outputs, and operational evidence at
  exact master `0f34de9a2747059b7bb808cb070a86261e119f95`.
- Result: 24 dataset classes, four model objects, eight durable-state objects,
  and 20 artifact/infrastructure objects were normalized into 56 hash- and
  provenance-bearing Parquet rows. Mutable aliases are verified or explicitly
  blocked; four fixed recommendation/target paths and four mutable paper archive
  directories are required independently of the source object's declarations.
  The nine-file Drive feature folder is represented by nine concrete file
  aliases plus a non-mappable folder census object; the complete mutable paper
  directory, risk-outcome accepted-head directory, and 15-file operational
  macro cache are also explicit aliases.
- Operational blocker: The latest three scheduled operating-selection runs
  stopped at `Restore verified risk-outcome accepted head`. Exact run/job IDs,
  terminal excerpt hashes, exit code 2, and skipped target/ledger/persistence
  steps are frozen in `docs/run287_p0_4_artifact_inventory/`. This evidence
  authorizes no dispatch, bootstrap, target write, or ledger mutation.
- Reusable lesson: Completeness cannot be proved only by iterating objects that
  a source already declares. Census fixed writer paths and mutable aliases from
  the frozen authority/workflow contracts, then require the registry and alias
  map to cover that external set. A mutable alias is never `NOT_APPLICABLE`.
- Reusable lesson: A reproducible evidence bundle pins the source publication,
  generator inputs, dependency versions, and row-level source provenance. It
  stages the complete bundle before replacement, includes the actual source and
  dependency contract, rejects generated-path symlinks, dirty generator code,
  and custom-source writes to the canonical destination, and freezes the audit
  commit range so unrelated future commits do not invalidate the snapshot. The
  protected-publication constant is verifier code and becomes trusted only
  through external exact-head review plus the review-complete gate.
- Reusable lesson: One mutable alias must name exactly one addressable path.
  Directory state and its independently mutable manifest require separate
  objects and mappings. A `VERIFIED_IMMUTABLE` mapping must equal its object's
  full immutable location, and that location must use the namespace actually
  written by the frozen baseline workflow; a descriptive abbreviation or a
  legacy folder name is not restoration provenance.
- Reusable lesson: A group of objects that claims one atomic durable snapshot
  must extract and share the same immutable head hash, not merely a path prefix.
  Each mutable child must also equal the expected path beneath the canonical
  mutable root. A container census must independently require every declared
  child and reconcile its file count and total size; deriving completeness only
  from objects that remain in a supplied source lets omissions pass silently.
  Preserve and hash the direct-child names, provider IDs, sizes, and modified
  timestamps, then bind each concrete object to that authenticated parent
  manifest; aggregate count and byte size alone are not reproducible evidence.
  Canonical regeneration must authenticate every copied input, including the
  dependency contract, require live-head lineage verification, and reject any
  output destination that is the repository or an ancestor of it.
- Reusable lesson: Atomic publication has a commit point. A backup-cleanup
  failure after the new directory is installed must report that publication
  succeeded and retain the backup for later cleanup; raising an ordinary build
  failure at that point invites an unsafe retry against already-changed state.
- Reusable lesson: Restoring a Drive directory and saving a GitHub Actions cache
  are different authorities. Do not label a restore-only workflow as the Drive
  writer; leave the Drive producer unbound and register the ephemeral provider
  cache publication separately. Canonical source provenance also authenticates
  the renderer, even when exporting to a noncanonical destination.
- Reusable lesson: Authenticate dependency bytes before the first package
  installation command. A later generator check can block publication, but it
  cannot undo code already installed or executed from a dirty requirements file.
- Reusable lesson: Provider evidence must name only paths present in the frozen
  writer step; a plausible neighboring cache path is not publication evidence.
  Read source bytes once, authenticate those captured bytes, and parse that same
  buffer so a concurrent path replacement cannot split provenance from rendered
  rows.
- Reusable lesson: A provider cache object that represents one multi-path save
  must enumerate every published path, not only the paths relevant to the
  immediate finding. Run-addressed pre-commit recovery and repair-quarantine
  namespaces are durable publications too; census their writer and retention
  boundary even when live contents and hashes remain blocked. Reject negative or
  non-integer physical counts, and invoke every security regression from the
  registered direct smoke entrypoint as well as pytest discovery.
- Reusable lesson: Protect committed renderer semantics against descendant
  commits, allowing only the visible protected-publication pin to advance after
  the reviewed bundle commit. Every `VERIFIED_IMMUTABLE` claim needs an exact
  immutable location and at least one authenticated content, manifest, or data
  hash even when it has no mutable alias. Inventory paper-state and continuity
  caches as noncanonical provider state, and inventory accepted paper
  transactions separately from recovery namespaces with manifest-last semantics.
  Dependency installation must consume the captured authenticated Git blob, not
  reopen the worktree path after verification.
- Reusable lesson: Shallow CI history must deepen through every commit used by
  verifier ancestry checks, including the oldest frozen inventory baseline;
  stopping at a newer publication commit leaves a future boundary window where
  the registered test fails despite the publication itself being reachable.
- Reusable lesson: On pull-request CI, a synthetic merge commit can make the
  baseline reachable through the base parent and a publication reachable
  through the PR parent while their direct ancestry is still absent. A shallow
  history gate must verify every ancestry edge consumed by the validator, not
  merely that each endpoint is independently an ancestor of `HEAD`.
- Reusable lesson: A 64-hex string is not authenticated provider evidence.
  Every `VERIFIED_IMMUTABLE` object must be registered independently with its
  provider kind, exact provider location, immutable location, digest field, and
  expected digest; custom sources cannot create new verified identities.
- Reusable lesson: Provider copies are separate census objects. The immutable
  research-static ZIP, its Drive path, and its evictable Actions cache are three
  different authorities; the accepted GitHub transaction artifact is distinct
  from its manifest-last Drive publication; and the always-run diagnostic
  artifact is distinct from a best-effort, possibly partial Drive copy.
- Reusable lesson: Atomic regeneration must start from an empty staging
  directory. Copying the previous output tree into staging preserves obsolete
  evidence files after schema changes even when all current files render
  successfully. Document a native PowerShell rebuild when Windows is claimed
  as supported; changing only the interpreter path does not translate POSIX
  temporary-file, trap, quoting, or variable semantics.
- Reusable lesson: A native PowerShell process returning nonzero does not throw
  automatically; check `$LASTEXITCODE` after every dependency capture,
  environment creation, install, build, and test command so a later successful
  command cannot hide an earlier failure. A provider allowlist must compare its
  declared provider identity as well as locations and hashes. Outcome-specific
  publications also require separate objects: census both the accepted and the
  blocked chronological catch-up artifacts with their exact conditions, path
  sets, missing-file policy, retention, and noncanonical authority.
- Reusable lesson: A documented POSIX rebuild must enable fail-fast behavior
  before its first check; otherwise a later smoke can hide a rejected build.
  When reproducibility pins intermediate publication commits by ancestry, the
  publication path is merge-commit-only. Use an expected-head merge call and
  prohibit squash/rebase so the source and protected commits remain ancestors.
- Reusable lesson: Atomic directory replacement must reject every repository
  descendant except the one canonical bundle path; otherwise a caller can turn
  an unrelated source/docs directory into the replace-and-delete target. A
  reproducible rebuild must also clear its dedicated virtual environment before
  installing pinned requirements so stale modules and `sitecustomize.py` cannot
  survive into generation or testing.
- Reusable lesson: Repository-boundary checks do not protect user-owned
  directories elsewhere. An existing external regeneration destination must be
  empty or contain a complete, schema- and source-hash-authenticated bundle,
  with no linked, directory, or special-file entries, before atomic replacement
  may rename and delete it. A name-only allowlist is not an ownership marker.
  Before clearing a reusable virtual environment, reject POSIX symlinks and
  Windows reparse points so `venv --clear` cannot follow a link into user data.
- Reusable lesson: A known storage provider must not inherit an `UNRESOLVED`
  default merely because an older source row omitted a redundant field. Apply a
  reviewed storage-kind-to-provider map during normalization, preserve stricter
  explicit verified-provider identities, and test the published Parquet column.
- Reusable lesson: Provider inference must also reject conflicting explicit
  values for known storage kinds. Every mutable-alias map row must point to a
  nonblank mutable alias; coverage in only one direction permits synthetic
  blocked rows that are not aliases.
- Reusable lesson: Expiring workflow publications are independent provider
  objects even when their local source trees overlap. Census each artifact name,
  exact condition, path set, missing-file policy, and retention directly from
  the frozen workflow. Rebuild dependency versions require distribution hashes
  and a pinned interpreter/platform contract, and canonical regeneration must
  prove the complete tracked bundle remains byte-clean before its smoke can pass.
- Reusable lesson: Distribution hashes define a platform allowlist as well as a
  package allowlist. Fail before installation unless the interpreter ABI and
  operating platform exactly match the hashed wheels; a generic POSIX command
  must not imply macOS or ARM support when only Linux x86-64 is covered.
- Reusable lesson: `actions/cache` publications are provider objects even when
  the workflow names the step as a restore. A successful cache miss can publish
  the complete path set at job completion, while restore prefixes can select an
  older mutable object; record keys, prefixes, paths, and noncanonical status.
- Reusable lesson: One manifest-driven Drive sync can expose multiple authority
  surfaces. Census valid master mutable outputs, valid run-addressed research,
  failed master runs, and failed branch runs separately. The remote transaction
  is complete only when the allowlisted copies finish and the manifest is
  published last; a missing final manifest grants no accepted authority.
- Reusable lesson: Atomic replacement must inspect the canonical destination too.
  A tracked-byte diff cannot detect deletion of an untracked note or ignored
  directory, so reject every unexpected, linked, or non-file entry before the
  old directory is renamed and later removed.
- Caveat: Historical Russell membership remains not proven PIT-safe; the price
  cache view is incomplete; mutable macro, feature, and model objects lack
  complete immutable lineage; and the shared rclone Drive client is a 2026
  operational dependency risk. None of these caveats is cleared by green
  sidecar or readiness jobs.
- Next action: Merge the reviewed P0-4 inventory, then repair issue #357 in an
  isolated P0-5 change. Do not blindly rerun or dispatch the transactional
  operating workflow; first prove the accepted risk-outcome parent and exact
  durable-state transition.
- Fullrun executed: false. Target/order/ledger mutation executed: false.
  Production enabled: false. Live trading enabled: false. Automatic promotion
  enabled: false.

## 2026-08-26 - A one-time state authorization needs a durable preflight receipt

- Agent: Codex GPT-5.6.
- Branch: `codex/p0-5-risk-outcome-preflight-20260826`.
- Context: Issue #357 originally suspected remote review/comment drift, but the
  retained failed-job log and read-only Drive evidence proved that the daily
  operating workflow stopped at the intentional legacy risk-outcome-parent
  authorization boundary.
- Result: Failed run/job `31071342439` / `92519747130` had zero committed
  remote risk-outcome heads, exact legacy summary SHA-256
  `5a57e4becef19668dce45803eb77185bc6c60bcf9b58522df939e9a48a56654c`,
  and a separate verified paper terminal
  `65fa6f5b4b12729811b72a90661fc744320826dfe868ec6da2632768b1ec02a7`.
  The schedule correctly exited `2` because
  `allow_quarantined_legacy_outcome_parent` was not explicitly authorized.
- Attempt: Added a read-only preflight that validates authoritative accepted-
  head absence, the byte-exact registered legacy summary or true genesis
  absence, verified paper integrity, mutually exclusive bootstrap modes, and
  the matching `workflow_dispatch` input. It writes an atomic diagnostic
  receipt before returning READY or BLOCKED.
- Reusable lesson: A Boolean workflow input is not sufficient migration
  evidence. Bind the event type, source commit/run/attempt/job/session, exact
  remote absence, exact legacy bytes, current durable-paper identity, requested
  mode, blocker, and complete false safety envelope in a run-addressed receipt
  before any stateful parent-anchor step.
- Reusable lesson: Observability must not widen authority. The preflight may
  authorize continuation only to the existing one-time parent-anchor boundary;
  it must not create an accepted head, genesis, target, order, ledger event, or
  promotion state itself. Scheduled execution remains fail-closed.
- Reusable lesson: A paper-ledger head and a risk-outcome accepted head are
  separate chains. A valid paper terminal cannot substitute for the missing
  outcome root, and a legacy outcome summary cannot inherit paper authority.
- Validation: parent-preflight fixtures `7/7`, focused boundary regression
  `9/9` test files, workflow artifact/order smoke, Python compilation,
  workflow YAML parse, and `git diff --check` passed. Complete registered PR
  validation passed `222/224` test files in `754.71s`; the only failures were
  the same two pre-existing Windows CRLF OHLCV contract-hash tests recorded on
  `2026-08-23`. The LF Git blob still matches pinned SHA-256 `30c1e172...`,
  while the translated worktree is `dd8b9a79...`; P0-5 changes neither path.
- Next action: Finish complete validation and exact-head review of the isolated
  P0-5 change. Migration remains separately user-authorized; chronological
  catch-up is a later, separate one-session-at-a-time approval.
- Do-not-repeat: Do not add a scheduled fallback, infer authorization from the
  existence of the legacy summary, use true genesis while legacy bytes exist,
  or blindly rerun the transactional workflow.
- Evidence files:
  - `tools/build_run287_risk_outcome_parent_preflight.py`
  - `tests/run287_risk_outcome_parent_preflight_smoke.py`
  - `docs/CODEX_RUN287_P0_5_RISK_OUTCOME_PARENT_PREFLIGHT_RESULT_20260826.md`
  - `docs/CODEX_R1000_END_TO_END_CONNECTION_AND_BOTTLENECK_PLAN_20260826.md`
- Fullrun executed: false. Workflow dispatched or rerun: false. Drive,
  target, order, and ledger mutation executed: false. Production enabled:
  false. Live trading enabled: false. Automatic promotion enabled: false.
- PR follow-up: Draft PR `#386` exact head `bb8569e0...` passed the new
  preflight test and every P0-5-adjacent Linux CI test, but the first Tier-1
  run `32921956857` finished `223/224` because P0-4 correctly rejected the
  registered-test change as
  `post_publication_protected_delta:tools/run_pr_validation.py`. Do not remove
  a new critical test from the fast registry to bypass this guard. Preserve
  the protected-publication protocol: commit and review the causal protected
  path change first, then advance only
  `FROZEN_PROTECTED_PUBLICATION_COMMIT` to that exact ancestor in a follow-up
  verifier commit. Regeneration, a synthetic merge SHA, or an uncommitted
  worktree hash grants no trust.

## 2026-08-29 - Ten-axis macro diagnosis must remain separate from portfolio policy

- Agent: Codex GPT-5.6.
- Branch: `codex/chameleon-macro-risk-v2-20260829`.
- Context: Chameleon Engine v2 requires ten-axis risk, extreme fear recovery,
  and extreme greed detection, while earlier fixed VIX/cash floors and the
  canonical crisis/re-entry policy lost substantial OOS CAGR.
- Result: Added a decision-time PIT, five-year trailing-percentile,
  report-only engine with exact 10-axis weights, an 8/10 plus breadth/VIX/
  credit readiness gate, two-session entry, five-session release, ordered
  fear recovery, greed hysteresis, immutable source hashes, truth classes, and
  a complete nonexecution safety envelope. The omitted red-axis definition is
  preregistered at risk percentile 80 before real outcome inspection.
- Reusable lesson: Diagnosis and action are different causal families. Missing
  axes may freeze new buys for review but must not fabricate or carry a risk
  score; a single VIX event cannot create defense. A new multi-axis state must
  accumulate report-only evidence before any cash, hedge, target, or order
  A/B, and current-vintage macro data cannot become historical PIT evidence by
  labeling.
- Exact-head review follow-up: Caller-supplied session ordinals and a hash
  string are not a calendar contract. The engine now consumes the hashed XNYS
  artifact itself and validates the complete date/time/ordinal slice. Context
  evidence now carries the same observation/source/truth provenance as metric
  evidence. Alternating severity labels confirm the lowest continuously
  breached entry boundary, while greed release resets unless the below-three
  condition is consecutive. Strict JSON null normalization, canonical
  contract semantic pinning, explicit-as-of failure, and date-only snapshot
  schemas close the remaining audit gaps.
- Next action: Build a separate provenance-complete FRED/ALFRED, Cboe,
  breadth, credit, options, and cross-asset normalizer, then collect shadow
  states. Portfolio routing, holding exits, and 13F/Form 4 discovery remain
  separate one-family changes.
- Do-not-repeat: Do not connect the new state directly to fixed VIX cash
  floors, broad gross floors, the rejected crisis/re-entry policy, stock-alpha
  scores, target books, orders, or ledgers. Do not tune red or state thresholds
  after inspecting 2020/2022 outcomes.
- Evidence files:
  - `docs/run287_chameleon_macro_risk_contract.json`
  - `tools/build_run287_chameleon_macro_risk.py`
  - `tests/run287_chameleon_macro_risk_smoke.py`
  - `docs/CODEX_RUN287_CHAMELEON_MACRO_RISK_REPORT_ONLY_RESULT_20260829.md`
- Fullrun executed: false. Workflow dispatched or rerun: false. Target, order,
  TradeIntent, ledger, accepted-head, production, live trading, and automatic
  promotion state mutated: false.

## 2026-08-29 - Chameleon macro inputs are FREE_PROXY until PIT publication evidence exists

- Agent: Codex GPT-5.6.
- Branch: `codex/chameleon-macro-input-shadow-20260829`.
- Context: The report-only ten-axis engine needed reproducible source
  normalization before any portfolio-policy experiment.
- Result: Added an isolated FRED current-vintage, official Cboe history,
  explicit-universe breadth, and local daily-bar normalizer with immutable
  raw/source/calendar hashes, source lineage, strict missing-data omission,
  and a report-only shadow-engine handoff.
- Reusable lesson: FRED graph history and free close caches remain
  `FREE_PROXY`; they do not prove the publication-time vintage needed for a
  historical A/B. Each breadth component needs its own valid-history
  denominator. Same-day closes from 500 symbols do not make a 200-day breadth
  signal ready when fewer than 500 symbols have the required lookback.
- Shadow evidence: The `2026-06-22` common-coverage run reached report-only
  readiness with 8/10 axes and all mandatory axes, while options sentiment and
  the complete cross-asset set remained unavailable. The later `2026-07-02`
  request correctly exposed stale broad-universe coverage rather than carrying
  a prior breadth state forward.
- Next action: Acquire archived options inputs and provenance-complete
  point-in-time macro vintages before historical evaluation. Keep market-state
  routing, holding exits, fear/greed allocation, and ownership discovery in
  separate causal changes.
- Do-not-repeat: Do not alphabetically truncate an oversized universe, accept
  mislabeled FRED columns, collapse timezone-aware bars into another NY date,
  use current-vintage history as PIT, or allow a blocked shadow engine to
  publish a READY normalizer manifest.
- Evidence files:
  - `docs/run287_chameleon_macro_inputs_contract.json`
  - `tools/build_run287_chameleon_macro_inputs.py`
  - `tests/run287_chameleon_macro_inputs_smoke.py`
  - `docs/CODEX_RUN287_CHAMELEON_MACRO_INPUT_SHADOW_RESULT_20260829.md`
- Fullrun executed: false. Workflow dispatched or rerun: false. Target, order,
  TradeIntent, ledger, accepted-head, production, live trading, and automatic
  promotion state mutated: false.

## 2026-09-02 - Raw integrity manifests and verifier receipts are separate contracts

- Agent: Codex GPT-5.6.
- Branch: `codex/run287-paper-integrity-contract-h1-20260902`.
- Context: Scheduled run `33476672130` restored the verified 243-file,
  six-head paper terminal `65fa6f5b...e02a7` but the risk-outcome parent
  preflight rejected it as `paper_integrity_contract_invalid`.
- Root cause: The v2 producer correctly forbids extra raw-manifest keys while
  the preflight incorrectly required raw `status == VERIFIED`. The existing
  smoke fixture encoded the consumer bug by adding `status` and omitting the
  producer-required file map/count.
- Reusable lesson: A raw integrity manifest describes content identity; a
  verifier receipt describes a successful validation event. Never insert a
  verifier status into an exact-key raw schema or delete the status gate.
  Recompute a separately typed receipt from the canonical verifier, bind it to
  the raw byte hash, complete file-map hash/count, and verified immutable-head
  selection receipt, then exact-compare its canonical bytes at the consumer
  boundary.
- Reusable lesson: Receipt generation failure must not suppress the durable
  blocked preflight receipt. Preserve the verifier log, remove any incomplete
  receipt, and let the preflight emit its fail-closed diagnostic before the job
  exits.
- CI follow-up: Failed diagnostic artifacts must never include an accepted
  paper-state directory or file directly. Copy the exact preflight manifest
  bytes into a diagnostic-only path, verify source/copy SHA-256 and byte
  equality before and after verifier receipt generation, and keep preflight
  validation pointed at the canonical accepted-state source.
- Independent-review follow-up: Never accept an immutable-head selection
  receipt as self-authenticating. Reopen the physical head root, verify every
  committed manifest/file map, prove one content-continuous chain, exact-match
  the selected terminal to canonical state, and reject missing heads or any
  symlink-backed component even when the linked bytes hash identically.
- Independent-review follow-up: Diagnostic receipt writers must use unique,
  exclusively created temporary files and must reject output paths inside the
  accepted state. Ordinary daily workflows must never convert compatibility
  inputs into risk-outcome genesis/quarantine authority or forward their
  flags; reject them before checkout. That authority belongs only in a
  separately reviewed migration-only workflow.
- Exact-head review follow-up: An out-of-state diagnostic destination is not
  automatically safe. It must also differ from every evidence input file and
  remain outside every immutable evidence root. Recheck these boundaries at
  the atomic writer immediately before replace so a diagnostic receipt cannot
  overwrite the selection receipt, add a file to a committed head, or replace
  a tracked head file.
- Exact-head review follow-up: No-follow evidence reads must cover every
  existing ancestor component, not only the leaf. A byte-identical verifier
  receipt reached through a symlinked parent directory is unsafe and must fail
  closed before parsing.
- Exact-head review follow-up: Verified evidence stored below `outputs` must be
  anchored outside that tree before any explicit `latest_run` hydration.
  Restore the physical immutable heads from the verified anchor, rerun the
  public selector, and exact-compare the regenerated path-bound selection
  before Drive discovery or preflight. Never trust an unanchored head tree
  supplied by the hydration source.
- Exact-head review follow-up: Every diagnostic writer, including a byte-copy
  helper, must protect all evidence inputs and immutable evidence roots at the
  final atomic replace boundary. Being outside the mutable accepted-state
  directory alone does not prevent overwriting a selection receipt or adding
  or replacing a file beneath a committed physical head.
- Exact-head review follow-up: Cache ledger/head equality is not authoritative
  until all durable sources have been discovered. An explicit latest-run
  ledger can validly descend from an older cached physical terminal; defer
  that comparison until Drive supplies a verified descendant chain and require
  content-continuous installation. If the authoritative source is unavailable
  or cannot prove the extension, the final verifier receipt must still fail
  closed.
- Validation: Real producer fixture with 243 files and a six-head lineage,
  six physical head directories, missing/extra/changed-file checks, forbidden
  raw status, missing/forged/hash-mismatched receipt checks, missing head and
  parent/terminal/chain mismatches, state/head/output symlink attacks,
  deterministic receipt replay, workflow artifact/order smoke, Python
  compilation, YAML parse, and `git diff --check` passed.
- Next action: Merge H1 alone, confirm the scheduled/read-only preflight reaches
  `BLOCKED_ONE_TIME_LEGACY_QUARANTINE_AUTHORIZATION_REQUIRED`, then design a
  separately reviewed migration-only workflow and fresh exact-SHA approval
  packet. Do not authorize migration through the ordinary daily workflow.
- Fullrun executed: false. Workflow dispatched or rerun: false. Migration,
  quarantine, Drive, target, order, ledger, accepted-head, production, live
  trading, and automatic promotion state mutated: false.

## 2026-09-04 - Historical as-of labels do not prove historical price selection

- Agent: Codex GPT-5.6.
- Branch: `codex/run287-catchup-evidence-capture-20260904`.
- Context: The verified paper terminal is 2026-07-24 and chronological catch-up
  begins 2026-07-27, but retained daily artifacts do not contain one exact,
  hash-bound close snapshot for every missing session.
- Root cause: The daily snapshot builder accepted an as-of label while still
  selecting the final row in each cache file. A cache containing later bars
  could therefore create a future-row historical snapshot. Separately, both
  portfolio target inputs share the basename `effective_target_latest.csv`, so
  a basename-keyed source map silently replaced one portfolio with the other.
- Reusable lesson: An as-of field is metadata, not a time boundary. Filter the
  physical observation set at or before the requested session before choosing
  a row, then require every used ticker to equal that session. When multiple
  inputs can share a basename, source identity must include a stable parent
  namespace and tests must prove both inputs survive.
- Reusable lesson: Historical catch-up evidence should be captured once as a
  closed, read-only multi-session tree, while each transactional run consumes
  exactly one independently revalidated slice. Bind the complete NYSE session
  sequence, all file hashes, source-cache manifest, paper terminal/head chain,
  workflow SHA/run/attempt/job, and exact artifact file set. Reject reruns,
  gaps, future rows, missing closes, extra files, and any Drive write command.
- Evidence files:
  - `tools/build_run287_catchup_price_capture.py`
  - `tools/build_run287_catchup_price_evidence.py`
  - `tests/run287_catchup_price_capture_smoke.py`
  - `tests/run287_catchup_price_evidence_smoke.py`
  - `docs/CODEX_RUN287_CATCHUP_PRICE_EVIDENCE_CAPTURE_RESULT_20260904.md`
- Fullrun executed: false. Workflow dispatched or rerun: false. Migration,
  quarantine, Drive, target, order, ledger, accepted-head, production, live
  trading, and automatic promotion state mutated: false.

### 2026-11-25 — Bind scheduled OHLC to the workflow run clock

Run 45338721207 started after midnight in New York and skipped the completed November 23 session. Use the workflow creation time to identify the weekday 22:30 UTC slot, permit up to 12 hours of runner delay, and use the actual request clock for publication and revision validation. Holiday slots and expired runs are skipped. This binds the intended research session without admitting the underlying source or advancing portfolio authority.

## 2026-09-04 - Price catch-up and historical pattern evidence are separate contracts

- Agent: Codex GPT-5.6.
- Branch: `codex/run287-catchup-evidence-capture-20260904`.
- Context: Exact-head review found that the closed multi-session capture
  intentionally contained prices but the existing post-launch catch-up path
  expected seven first-attempt pattern-evidence directories from a legacy
  single-session daily artifact.
- Reusable lesson: Exact historical close evidence does not authorize
  reconstruction of historical selector or pattern inputs. Bind the artifact
  layout explicitly. A price-only slice may support a chronological paper
  mark, but it must publish an exact-session pattern failure marker and keep
  directional statistics and proposals blocked. Only an independently pinned
  first-attempt artifact may enter the legacy historical pattern path.
- Reusable lesson: When a protected validator pin advances, update every
  executable regression constant to the same exact causal ancestor and prove
  it is in the live head lineage with no later protected-path delta. A green
  unrelated smoke subset does not excuse a stale protected-publication test.
- Validation: Workflow YAML and shell parsing, pattern-layout separation,
  paper-ledger transaction safety, artifact topology, and targeted P0-4
  protected-publication lineage checks passed locally. Full PR CI and a new
  exact-head review remain required.
- Fullrun executed: false. Workflow dispatched or rerun: false. Migration,
  quarantine, Drive, target, order, ledger, accepted-head, production, live
  trading, automatic promotion, and pattern backfill state mutated: false.

## 2026-09-12 - OAuth privacy URL must point to published content

- A proposed Pages URL is not a deployed privacy policy. Add the actual page
  under docs/public and link it from the homepage; keep the Actions-only Pages
  source so internal docs are not published.
- Disclose the broad Drive OAuth scope separately from the configured research
  folder, and distinguish revoking future access from deleting retained copies.
- GitHub Actions artifacts follow repository access rules; do not describe all
  research artifacts as private solely because the public dashboard filters them.
- Policy source preparation does not prove Google verification, production
  publishing status, token validity, or successful Pages deployment.


### 2026-09-12 — Pages sparse validator runtime must match its imports

- Run `34672956065`, job `103497669610`, failed to publish the accepted
  privacy page because the sparse checkout omitted `run287_paper_ledger_integrity`
  and the validator's transitive test/runtime imports. Full-checkout PR checks
  did not reproduce this deployment-only environment.
- Include repository Python modules, tools and tests in the build checkout and
  install the validator dependencies. Keep the uploaded artifact restricted to
  `docs/public`; retain the existing completed-session artifact publication gate.
- Reproduced the public smoke in an isolated sparse source snapshot and verified
  success after restoring the runtime. The registered workflow smoke now guards
  checkout/dependency availability and the public-only artifact root.

## 2026-09-12 — Public quote freshness must not claim account completion

- Context: Public snapshot remains at July 10 while the daily account restore
  fails at legacy risk-outcome authorization; Pages consequently skips.
  A separate September 12 data sync fails with Drive unauthorized_client.
- Lesson: A current job timestamp is not a current observation. Keep public
  quote dates separate from portfolio/metric dates, require exact-session
  finite closes, and hide stale proposals. Quote-only publication must restore
  the last deployed portfolio so the older tracked seed cannot overwrite it.
- Build lesson: Sparse checkouts must contain transitive imports, including
  root engine helpers reached by the replay-price evidence verifier.
- Evidence: docs/PUBLIC_DASHBOARD_FRESHNESS_20260912.md. Changes do not authorize
  a legacy migration, accepted-state update, chronological fullrun, or orders.

- Exact-head review correction: preserve a newer deployed session, but retain
  reviewed default-branch corrections when the portfolio date is unchanged.
  The same-date regression proves those corrected bytes are not overwritten.

- Subsequent review correction: the public quote HTTP client rejects all
  redirects so Alpaca headers cannot cross origins. A local HTTP redirect
  server regression proves the destination is never reached. Yahoo class-share
  symbols are normalized to its dashed convention while public identities stay
  unchanged; the provider-symbol regression covers BRK.B/BRK-B.

- Publication follow-up: retain a private working copy of the public snapshot
  and reapply its newer session after daily-artifact ingestion, so delayed
  successful workflow events cannot regress the published account date.
  Yahoo responses must explicitly identify daily granularity. Both invariants
  are covered by the existing registered public/workflow smoke paths.

- Final freshness review: an absent or invalid quote packet is not proof that
  recent targets remain current. Public target display now requires a matching
  session and a live freshness deadline at the next NYSE close. Calendar tests
  cover weekends and Labor Day; Node VM tests cover null/malformed packets,
  one-day-old targets, and deadline expiry. The quote smoke also runs directly
  after adding the repository-root import setup.

- Open-tab expiry review: schedule a render at the freshness deadline and
  recheck on tab visibility/focus, so already-rendered targets disappear
  without user interaction. The browser runtime regression fires the captured
  deadline timer and verifies both expiry and suspended-tab recovery.

- Incomplete-quote/cache review: target freshness requires COMPLETE exact-session
  coverage, not just a valid collection timestamp. Restoring the public snapshot
  uses a unique request URL and explicit cache revalidation so an edge-cached
  older deployment cannot undo a newer account date. Runtime status-matrix and
  local HTTP cache/nonce regressions cover both paths.

- Custom-domain review: use configure-pages canonical base_url for snapshot
  restoration rather than following public redirects. Keep credential-bearing
  request redirects disabled. CLI and workflow regressions verify the configured
  custom path is restored before publication.


## 2026-09-12 — Connect research output without advancing the portfolio clock

- Public Pages previously consumed only successful daily account artifacts.
  Reuse the hash-verified research monitor for independent project results,
  and distinguish source execution, observation dates and accepted portfolio dates.
- When adding workflow_run producers, explicitly restrict the account artifact
  downloader to the Daily Operating Selection Refresh workflow name; a generic
  success condition is no longer sufficient.
- Actual September12 after-close artifacts contain NaN SPY/ETF closes and a
  September9 theme input date. Do not promote collection timestamps, neutral
  missing-return defaults or legacy top-ticker lists into current recommendations.
- A 33-name research watchlist is not the whole1118-name financial cohort.
  History workflow success is not accepted catalog/coverage evidence.
- Regressions cover public field allowlisting, numeric zero, stale/future/missing
  scores, failed producers, duplicate identities, account event isolation,
  DOM escaping, open-tab expiry and missing-file recovery. No ledger/targets,
  fullrun, broker calls, Drive writes or promotion are part of this connection.
- Evidence: docs/PUBLIC_PROJECT_RESULTS_20260912.md.

- PR421 review corrections: authenticate workflow_run repository and allowlisted
  trigger events, reuse the existing full quote validator against a separately
  verified dashboard, reject nonpositive diagnostic closes, and omit the optional
  PR420 history card until its workflow exists on the checked-out master.


## 2026-09-12 — Project results validator must be present in its sparse runtime

- PR421 deployment run34684874631/job103530013295 successfully collected real
  project results (2026-09-11,33rows), then failed the newly registered workflow
  regression because .github/workflows/pages_deploy.yml itself was excluded
  from sparse checkout. Full-checkout local/PR tests did not expose this.
- Add that exact workflow file to the build checkout and assert its presence in
  the sparse patterns. Reproduce the complete public smoke from a temporary
  source snapshot containing only those declared paths, rather than relying on
  a full checkout again. Public artifact root remains docs/public only.
- Do not remove/skip the regression or weaken source/account publication gates.
  No account, model, target, durable state or broker change is needed.

## 2026-09-13 KST — Shared durable research access and historical pack integrity
- Reconstruct PR420 research collection on current master; do not import its stale branch stack or overwrite current Pages changes.
- Catalog hashes alone cannot prove SEC recovery after source304 responses. Restore now verifies the union of pack/member dependencies across historical catalogs and at publication boundaries; local caches cannot hide remote loss.
- Expose docs/RESEARCH_DATA_ACCESS.md and docs/research_data_access.json from AGENTS.md so other chats/agents resolve current catalog/execution evidence and retain coverage/PIT limitations.
- Offline regression additions reproduce nine failures on prior code; revised history suite has35checks. Register the three research suites directly in Tier1.
- Full retained-pack scans currently imply roughly3.02GB reads per unchanged workflow cycle at the prior503MB inventory; measure actual runtime/bytes before claiming efficient operation. No account/target/fullrun/model promotion is enabled.

- PR423 review follow-up: storage restoration alone does not prove a completed consumer cycle. Shared readers now require a hash-verified execution receipt for the exact commit/catalog and verified linked reports; expose PARTIAL/study status before using rows.
- Preserve missing dates outside a rolling price window together with retained raw lineage. The window begins at the first returned date including missing values, so a new leading gap cannot resurrect an old price. Added four regression cases; history suite now has 39 tests.
- PR423 Tier-1 run 34715585754 rejected the newly registered research suites with post_publication_protected_delta:tools/run_pr_validation.py. Following the existing protected-publication protocol, advance only verifier/regression pins to causal ancestor 346d93c713eaa539db7d10ebd0fb34b0d54626b9, reviewed by Codex in review 5187824659. Keep all protected paths, frozen artifacts, hashes, registered tests, and mutation rejection rules unchanged.
- Further PR423 review found the same leading-missing price boundary in the separate macro cycle. Carry provider_window_start and missing dates from source collection; refuse ambiguous fresh boundaries, retain only earlier rows/gaps, and mark legacy missing-date evidence incomplete. World Bank coverage now compares every requested country/year, including entirely omitted countries and boundary years, rather than counting only returned nulls. The research suites pass 40 history + 17 cycle + 14 source tests.

## 2026-09-20 — Legacy score freshness needs producer and consumer checks

- Audited master f20410549464e3f2557ae6d90ba8b20ee8bcc42e still fabricated
  missing model scores, fixed $10B caps and TTM-as-forward PE. Reconstructed
  the relevant PR415 bridge capability on current master, without its stale
  collector stack, then extended it under issue462.
- Preserving a previous output on failure is insufficient: consumers may
  silently read it. Start builds with a blocked receipt, publish successful
  output hashes last, and validate the exact read bytes plus row observation,
  pricing and availability dates at legacy consumers.
- A recent run or price does not refresh an old model score. Explicit
  valuation/corporate-action rejection must survive downstream loaders.
- The legacy Layer4 bridge has only RS and holding age; it cannot justify a
  sell. Its suggestion API/CLI now reports BLOCKED rather than actionable swaps.
- 58 distinct offline checks passed; new suites run through the already
  registered freshness smoke without modifying frozen publication gates.
- No live coverage, financial adapter, fullrun, target/account/Drive mutation
  or production activation is established. See docs/INPUT_INTEGRITY_FIX_20260920.md.

- Publication outcome: automatic approval review rejected the issue462 branch
  push as insufficiently authorized source/document egress. The local code
  commit f29d585 remains preserved; no alternate route was attempted. The
  remote branch did not exist at that check. The user explicitly authorized
  publishing this prepared patch, PR review, gated merge and post-merge
  verification on 2026-09-20; the authorization blocker is now resolved.

- PR463 Codex review found that receipt protection must survive artifact and
  repository transport. Require bridge receipts at readers, copy CSV/receipt
  together, validate the pair before a single publication, and reserve an
  explicit mode for direct legacy sources. Check score availability separately
  from feature availability. Update the existing behavioral regression when
  retiring RS-only evaluation; focused suites alone missed its old wiring rule.
  Five added cases bring focused checks to63. The full local smoke cannot stand
  in for CI when sparse fixtures or optional dependencies are absent.

- The second PR463 review followed the packet through two additional Drive
  transports and found the same missing sidecar. Update every allowlist and
  exercise round-trip/interruption behavior, not only publisher text. Intentional
  no-action retirement belongs in scheduled diagnostics, while execution CLI
  failures remain nonzero. Ignored generated outputs require explicit forced
  staging. A historical membership union is not a current cohort even above
  the size floor; reject that fallback in the current bridge. Seven more focused
  regressions pass (70 total), including a real temporary Git staging probe.

- The third review traced admitted scores into advisor serialization: propagate
  their genuine dates into each target and bind target bytes to a receipt, rather
  than blocking every newly generated proposal or restamping old observations.
  Keep archive transport hash validation separate from current admission.
  Retire every scheduled caller of the RS-only execution path, including the
  monthly manual-execute option; disabled diagnostics cannot claim execution
  completed. All75 focused checks pass, including three serializer round trips.

- Target receipt revocation must occur at advisor entry, not only during save:
  a missing input or ranking exception can happen first. A regression exercises
  all three actual CLIs with missing sources and proves the retained CSV cannot
  be consumed. Focused checks total76 and pass.

- A target's date alone does not bind the price used for sizing. Persist the
  admitted execution reference price, require it at admission, and never replace
  it with historical cost basis or a later quote. Require generation time across
  every executable producer, including core/concentrated latest exports, while
  preserving historical observation dates. A failure receipt left only in an
  ephemeral workflow runner cannot revoke a retained remote success: publish
  revocation from a clean remote tree without any pending success CSV changes.
  Four new regressions cover these boundaries; all80 focused checks pass.

- Receipt requirements must cover core/concentrated targets and the entire
  outer producer lifecycle, not only advisor serialization. Revoke at build
  entry, keep nested outputs blocked, and release only newly written targets
  after successful completion. Missing source directories and absent packets
  must revoke retained Drive destinations. Preserve explicit no-ranking flags
  and upload success artifacts only after durable publication succeeds.
  Early/late failure and missing-source regressions pass; focused total85.

## 2026-09-20 — Theme source admission is not company evaluation

- Reuse the monitor's authenticated GitHub artifact path and the existing strict
  runtime. Hashes and VERIFIED/reviewed booleans cannot certify economic truth;
  business approvals need separately reviewed event/document pins.
- Whole-base candidate accounting must retain a missing evaluator receipt for
  every ID. A queue preview is not a company evaluation or a completed live cycle.
- Runtime V1 keys membership by security and sorts ETF snapshots by availability.
  Until separate fixes are reviewed, block multi-theme histories and decreasing
  holdings-as-of sequences rather than silently erasing links or reversing time.
- The authenticated 2026-09-18 monitor report still has a failed operating source
  and 1/6 estimate coverage. Adapter success on 1,118 synthetic base IDs plus one
  candidate does not repair these real dependencies or authorize account recovery.
- See docs/THEME_ETF_SOURCE_BRIDGE_20260920.md for contracts, hashes, tests and
  pending #445/#451/#459 interfaces. No target/account/fullrun/champion change.
- Independent review: join relationships by security ID, never ticker reuse;
  require ready receipt states as well as member presence; validation cannot
  predate its data and review cannot predate its documents. Use the runtime's
  canonical fund IDs/availability order and reject NaN/Infinity numeric strings
  before serialization. These boundaries now have explicit regressions.
- Follow-up review: match the runtime's ETF revision tie-breaker and require
  an explicit portfolio scope; retain distinct raw members per component.
  Optional recovery receipts need affirmative ready/authorization semantics,
  decision and validation times cannot precede their authenticated producer,
  and whitespace variants of document IDs must not inflate evidence counts.
- Check both ends of provenance: a decision cannot postdate its already-created
  artifact, and a copied recovery receipt must match the current authenticated
  dispatch/commit/run/attempt/job/session and decision timeline. Fix all component
  data/receipt namespaces to prevent cross-role raw aliases. Canonicalize every
  security-reference boundary and reject same-date ETF revision regression/reuse.
- Identity_verified=true alone allowed boolean issuer/ticker fields into a
  synthetic admitted queue. Require nonempty canonical text as well as the
  verified flag; the reproduced case and whitespace variants now block.
- Python accepts basic/week ISO dates as well as YYYY-MM-DD. The former spellings
  split one ETF holdings date into separate revision histories and admitted a
  regressing revision in a reproduced case. Require canonical dates at admission.
- Final review reproduced coerced non-string fund IDs and deep JSON escaping
  the optional reader, which erased required monitor evidence in its outer
  error handler. Require typed provenance identities and isolate all optional
  reader failures; malformed optional data must not suppress primary evidence.
- V1 checks full-snapshot identity only for COMMON/ADR/ETF. A boolean/unknown
  instrument bypassed that predicate. Admit only those supported ETF-row types
  here; cash/derivatives need a separate reviewed semantics extension. Preserve
  unverified supported rows as incomplete, never discard them for completeness.
- PR463 merged during review. PR metadata still exposed the old base SHA while
  an append-only shared-ledger conflict prevented pull_request CI from starting.
  Read the live master branch; preserve both full ledger additions and validate
  against the merged baseline. Exact-head observation alone does not prove CI ran.
- Required upstream/recovery JSON still used permissive last-key-wins parsing.
  Share strict duplicate-key/nonfinite decoding across both evidence boundaries,
  keeping authority rules separate. Business review pins also require a typed,
  nonempty canonical reviewer identity rather than a truthy label.
- Recovery-ready labels can contradict observed accepted-head discovery/count
  and legacy/genesis mode. Validate those invariants and coherent paper verifier
  metadata without claiming a new durable account verification.
- Upstream status/date/ready labels are not the producer contract. Read the v3
  receipt, bound bundle, exact successful stage manifests/logs, dynamic outputs
  and lineage; check fixed policy hash pins without opening portfolio inputs.
  Same-close reuse retains original paths and must bind the same dated bytes.
- A matching sum of request counts can still exceed the producer's plan. Archive
  and rehash the exact plan and bind its canonical identity before enforcing
  total/per-stage caps and matching stage counts to source manifests.
- Partial dependency checks miss decision benchmark/SEC/Companyfacts and score
  stage substitutions. Bind every declared inter-stage manifest edge to its
  audited stage and require the existing score handoff reader before admission.
- A preflight cutoff precedes computation and is not prerequisite availability.
  Record stage/final completion after evidence production, enforce monotonic
  completion within the authenticated artifact timeline, and bound Theme
  decisions by that final completion. Legacy receipts lacking this proof block.

### 2026-09-27 — Re-enabled Pages can have no reachable prior JSON

- Pages run 36244943903 attempt 2 passed `configure-pages` after the owner
  enabled Actions publishing, then failed restoring the prior public dashboard:
  its canonical URL returned HTTP 404 before the first new deployment.
- A general 404 fallback would silently reset a newer published portfolio to
  the tracked July 10 seed. Permit this restoration only while the latest
  successful Pages run remains 34915947526 and the tracked public JSON bytes
  match the pinned SHA-256; the next successful deployment closes the exception.
- Non-404 fetch errors, changed source bytes, and unsafe public JSON remain
  failures. This repairs site bootstrapping, not the stale paper ledger or
  portfolio/performance evidence.

### 2026-09-27 — SEC ticker mapping changes require both issuer archives

- A current CIK can coexist with a distinct CIK in verified prior SEC ticker
  mappings. Choosing the current one alone silently drops the old issuer's
  Companyfacts history. Queue both CIKs, label the old one history-retained,
  and require lifecycle review even when both fetches succeed. Mapping history
  is collection evidence, not proof of security identity or historical PIT.
- If that ticker subsequently disappears from the current mapping, retain all
  verified prior CIKs for collection. Record multiple alternatives as an
  explicit ambiguous identity gap instead of stopping their archive refresh.
- A persisted historical source hash that cannot be read or validated is a
  provenance failure, not an empty mapping. Propagate it before replacing the
  cohort catalog; otherwise a transient read error destroys the source list.
- A later ambiguous current mapping also must not stop verified prior CIK
  collection. Preserve those archives as history-only while blocking current
  issuer admission and lifecycle certification for that ticker.

### 2026-09-27 — Mission verdicts need semantic identity, not prior PASS flags

- A stored target or full-pass boolean can survive a changed mission objective.
  Bind current acceptance to a canonical hash derived only from
  `PORTFOLIO_MISSION_TARGETS`, the official broker metric mode, and the
  versioned semantic contract; recheck finite broker CAGR/MDD before promotion.
- A historical Fullrun or publication manifest without that hash remains
  historical. Its raw broker metrics may be reevaluated for diagnosis, but its
  old PASS flag cannot certify current acceptance or A0 reuse.

### 2026-09-27 — Materialized state must not attest its own freshness

- Bind A0 consumption to a separately refreshed canonical intake, not the saved
  state's own source hashes. A new master, mission or durable execution revokes
  old-state reuse even when the generated JSON remains locally intact.
- Preserve workflow failure, verified durable readback and PARTIAL_COVERAGE as
  independent facts. Mixed-frequency observations have no fabricated common date.
- Missing accepted books stay UNKNOWN; an unadmitted receipt stays BLOCKED until
  its domain verifier is bound. Model research is not current holdings, approved
  targets, A5 readiness or any economic mutation permission.
- Receipt equality is insufficient for identity: validate both code SHAs before
  comparing them so missing values cannot agree. Restore commands must carry new
  consumer inputs, and CLI/module imports must share contract exception identity.

### 2026-09-28 — Consensus revisions require identity and available vintages

- #450 H1 source repair: recommendation balance is not analyst EPS revision
  breadth; vendor current surprises are not frozen pre-announcement consensus.
- Missing currency/basis/security/unit metadata must block revision computation,
  even when same-period averages are present. Preserve nulls and explicit zero.
- Same-day overwrite destroys pre-event evidence. Retain available versions and
  reject unreadable archives; a historical fetch-date label cannot backdate a
  current observation. Unknown causal links must not count as independent events.
- Existing earnings workflow has a downstream paper-overlay consumer. Source V2
  needs an admission block there while L0 H2 approval is absent; changing source
  semantics alone must not activate the research signal.
- Latest inspected Drive execution/quality hashes confirm PARTIAL_COVERAGE;
  local source tests do not fix G0 or reopen the CLOSED guidance experiment.
- See `docs/EARNINGS_CONSENSUS_SOURCE_V2.md`. Local sparse validation must use
  runner `--only`; `--include` appends to the complete suite and reports absent
  unmaterialized tests as failures, not product regressions.
- Independent A6 counterexamples showed that latest-null frozen consensus must
  invalidate earlier values, current timestamp ties need the same conflict gate
  as prior boundaries, FY views cannot select historical annual rows, and
  recommendation endpoint errors must not change estimate coverage states.
  These are now explicit regressions; source precision metadata is preserved.
- Codex boundary findings: normalize accepted representations before causal
  hashing, verify stored content hashes when reading (not just when writing),
  recheck UTC partition identity during long collections, and apply the maximum
  known clock even when unknown publication precision prevents admission.
  A review with findings cannot approve a corrected head; retain the gate when
  a task limits review requests rather than reusing stale evidence.
### 2026-10-01 — CUSIP CSV boundaries must preserve lexical security identity

- Numeric inference changed `037833100` to `37833100` before manual mapping;
  blank cells also became synthetic `NAN` identities. Read the mapping builder's
  CSV inputs and the parser's CUSIP-map CSV as text with blank cells preserved.
  Do not reconstruct missing leading zeros or change existing Parquet semantics.
- A live issuer-name lookup could mask the broken manual key by supplying the
  same ticker. Use an offline, conflicting cached issuer fixture and require
  manual-override provenance, CSV/Parquet round-trip identity and native CLI
  output parity. New unittest checks remain effective under Python `-O`.
- This is source-identity plumbing only. No issuer-history/PIT certification,
  investment score, target, paper/broker state, scheduler or orders are changed.

### 2026-10-01 — A bound Drive secret can still fail before authentication

- Read-only capture run `36873299244` at master
  `b297eafc6b2b1c1a7332c10c408106757970a38a` failed before credential-file
  creation: installer metadata `RCLONE_VERSION=1.75.0` collided with rclone's
  Boolean `--version` environment option. The masked runner environment showed
  a bound durable rclone secret; secret presence is not authentication success.
- Restore existing PR #394 on current master using `RUN287_CAPTURE_*` and
  `RUN287_PREFLIGHT_*` installer names. Keep the exact rclone version, archive
  checksum, read-only scope, receipt fields, and every state gate unchanged.
- Real pinned-rclone fixtures execute each workflow's version command: both old
  environments fail Boolean parsing and both scoped replacements return
  `rclone v1.75.0`. Source-file hashes bind those fixtures to the reviewed fix.
- Transactional refresh, canonical download, and artifact upload were skipped;
  cleanup passed and zero artifacts were produced. Inspect these boundaries
  before any further execution. Do not consume a second capture dispatch under
  the master contract's one-dispatch authorization or rerun an attempt-1-only job.

### 2026-10-01 — GITHUB_ENV does not configure a command in the current step

- Approved additional read-only capture `36885093509` attempt1 at master
  `07538aef715551f746f4a1be6b1144acd61f2fc8` passed the rclone ZIP checksum
  and printed `rclone v1.75.0`, confirming the installer-variable fix. It then
  failed before Drive authentication because `lsd gdrive:` read the default
  config path instead of the freshly written temporary config. The secret
  was bound and its `[gdrive]` header check passed; do not blame this failure
  on credential absence or ask the owner to replace a secret without evidence.
- GITHUB_ENV publication applies to later steps. Export RCLONE_CONFIG in the
  current shell too, reusing the existing recovery-preflight pattern. Retain
  the later-step publication, readonly scope, credential cleanup and every
  capture/default-head/session/state gate.
- Execute the actual config-writing shell in offline regressions for both
  credential branches and with missing or conflicting inherited config.
  Check current-command selection, file permissions and later-step handoff.
  A separate checksum-verified rclone1.75.0 local-alias fixture validates the
  real same-step `lsd` command without credentials or Drive operations.
- Refresh, canonical download and artifact upload were skipped; cleanup
  succeeded and zero artifacts were produced. The approved extra dispatch
  was consumed. Source correction does not authorize another runtime capture,
  migration, paper catch-up, owner attestation or protected durable mutation.

## 2026-10-03 — No-op admission and multi-file transfers need complete evidence

- A bound latest snapshot does not verify older archived files. Actual no-op
  planning/publication admitted unreadable, modified V2 and unknown older rows;
  collection rejected the same inputs. Validate every vintage with positive
  schema/content admission before no-op publication and bound queue rewrites.
- Separate best-effort Drive copies exposed a new transaction marker before
  bound signals/summary/queue finished. Four failed transfer fixtures returned
  success and stranded a mixed generation. Stage one immutable file census,
  verify fresh remote bytes, publish its commit manifest last, and advance the
  accepted head only after full readback. Propagate transfer/readback failures.
- Restore a complete generation into temporary storage before local replacement.
  Confirm head absence before legacy fallback; an unavailable or invalid head
  is not absence. Do not infer runtime repair permission from source tests or
  overwrite an accepted generation to repair a failed upload.
- Dispatch no-op verification by the publication requirement, not only by the
  current state label. An accepted selected queue cannot become a no-op through
  changed metadata hints; require the complete zero-selection parent proof.
- Census generic ancestor-directory writers before placing a new accepted head.
  Free-data daily uploads all data_pit/events and can replay an older pointer
  independently of earnings concurrency. Keep earnings authority under its owned
  research_state namespace. A real stale-tree regression rejected the old layout
  and verifies the latest accepted head/producer survive the compatibility copy.
- Authenticated review of8eb found ticker-only unknown-publication filtering
  misses a renamed security with the same economic identity. Match full canonical
  identity independently of ticker while preserving known-ticker ambiguity and
  pre-event clock guards. Owner registered old-head regression fails four rename
  cases; unrelated identity/provider and older/post-event positives remain valid.

### 2026-10-03 - Common bytes require a separate pin and leave semantics unverified

- The prepared 13-role comparison prototype omitted three requested identities.
  Native v2 requires all 16 roles and a caller context pin independent of either
  arm; partial options must block before legacy metric reads.
- Bound actual flat-file reads, descriptor identity, links and byte budgets.
  Windows cross-descriptor timestamps require explicit birth time, not deprecated
  ctime. Matching supplied bytes cannot certify provider/PIT or executed policy,
  fix a conflicting legacy window claim, or grant economic/fullrun/book authority.

### 2026-10-03 - Immutable admission includes output geometry and cached tails (#571 P2)

- Reject report/input physical overlap before admission or legacy reads, even
  when options or pins already block. A blocked report must never overwrite
  pinned input bytes. Include symlink/junction and multiply linked report aliases.
- Cache hits retain snapshot obligations. Revalidate the native root and every
  returned leaf after the final read, including an entirely cached second arm.
  Native receipts count actual unique-ID reads including preloaded arm files;
  in-memory callable APIs count only their actual reads. Byte identity still
  grants no provider/PIT, economic, fullrun or book authority.

### 2026-10-03 - Resource and geometry guards must preserve their API contract (#571 P2)

- A final unsafe-output guard must return a bounded blocked result to direct
  callers as well as CLI users, without retrying publication or retaining rows.
- Cap actual reads by observed size and both remaining byte allowances; charge
  each return even before a later error. Final identity checks detect growth.
- Bind physical endpoint/ancestor identities when path spelling can alias.
  Preserve disjoint missing outputs; label POSIX spelling simulations separately
  from actual Windows fixtures and do not claim macOS execution.

### 2026-10-03 - Report publication needs native anchors and held inode ownership (#571 P2)

- A final path check does not secure later mkdir/open/write. Anchor components
  and write only new inodes; return bounded direct API failures as well as CLI2.
- Test reached phases, native Windows locks, CREATE_NEW gaps and held-handle
  deletion. Never retry cleanup against a raced new occupant after releasing
  the old handle. POSIX cannot conditionally unlink an inode; retain incomplete
  names on error. Install summary last and distinguish prior receipts on retry.
- Do not claim three-file atomic publication or substitute old QA for new races.

- Final installed names need inode and expected serialized-byte checks,
  including the summary. Unverified retained names are not current receipts.
  Stdout failure is telemetry only; never retry a failed publication to hide it.

### 2026-10-04 - Residual witness entries forbid legacy downgrade (#571 P2)

- Formal review of a622 found that stripping every publication indicator and
  changing/removing the version let plain summaries bypass a remaining witness.
  Twelve actual reader/queue counterexamples per mode still promoted those rows.
- Probe the witness directory entry without following dangling links; any entry,
  denied probe or observed path inconsistency must disable historical fallback.
  Keep strict generation/hash validation on the same capped raw summary bytes.
- Preserve true no-witness legacy and current witnessed positives. Assert actual
  race reach and queue outcomes; native POSIX parent/FIFO cases need Linux, and
  snapshot observations do not guarantee permanent absence or an OS sandbox.

### 2026-10-05 - Keep rejected-root reports separate from admitted root anchors (#571 P2)

- Formal review found that anchoring a rejected file/link root replaced the
  original admission error and prevented a safe separate blocked receipt.
- Anchor only the native resolver identity, including later blocked arm/byte
  failures. Keep declared geometry checks for pre-root failures and publish
  their original bounded reason with empty candidates and closed authority.
- Completed blocked-report acknowledgement is not comparison admission. Test
  actual four-file witness/consumer parity, API/CLI2, aliases and root moves.
- A native counterexample moved the declared input directory after a pre-root
  pin/options rejection. Retain observed endpoint/ancestor geometry apart
  from admission and reject it before output mkdir/leaf adoption. Verify
  phase reach and the entire moved input census, including witness leaves.

## 2026-10-03 — Close SQLite handles after blocked materialization

- A SQLite connection context manages commit/rollback and does not close the
  connection. Wrap every statement after connect in try/finally; early source
  or historical-vintage rejection must release Windows file handles too.
- Keep real connection objects alive in tests, then verify closed API behavior,
  same-process reopen/rename, rollback on later failures and clean positive
  materialization. Do not rely on GC or weaken source/PIT/cutoff gates.

## 2026-10-04 — Registered provider secrets require explicit source wiring

- FMP_API_KEY2 and EODHD_API_KEY registration did not change the existing
  collector. The latest October 3 workflow requested 60 securities and returned
  estimate-positive rows for 10; green workflow status did not prove coverage.
- The collector now permits explicit secondary FMP selection; the bounded probe
  reuses accepted H1 normalization and selects one secret without fallback or
  pooling. It reserves failed HTTP attempts and EODHD's 10-call Fundamentals
  cost, and reports unknown identity separately. No raw account response,
  forecast value, key, or key fingerprint leaves the probe process.
- Offline regression caught a wrong H1 builder argument and a test that ignored
  the API_KEY2 suffix. Test the exact builder and registered H1 wrapper. A parsed
  sample or secret registration is not durable collection, usable coverage or
  consumer admission. Merge/dispatch and real credential validation remain pending.
- See docs/EARNINGS_ESTIMATE_SOURCE_PROBE.md for scope, budgets and limitations.

## 2026-10-04 — Source-only diagnostic output must isolate file inodes

- Independent A6 reproduced an output-isolation breach at initial source-key
  head 19b348bc: a permitted report.json hardlink caused direct write_text to
  overwrite another operational inode, even when missing keys made HTTP zero.
- Resolve/path admission alone does not protect hardlinks. Write a new file in
  the admitted directory and atomically replace its directory entry; never
  truncate an existing report inode. Preserve unrelated user/agent ledger bytes.
- The regression preserves an operational fixture byte-for-byte, separates its
  inode from the new diagnostic, checks cleanup, and runs under normal and -O.

## 2026-10-04 — Provider quota schemas need documented string fixtures

- Formal Codex review of b55cc61c found a P1: EODHD documents apiRequests and
  dailyRateLimit as optional strings; integer-only fixtures incorrectly blocked
  valid account usage before any estimate request. Registration alone is not a
  real-schema access test, and an earlier CLEAN A6 cannot replace formal review.
- Normalize bounded ASCII digit strings and integer counters before existing
  quota checks. Continue rejecting booleans, signs, decimals, whitespace,
  non-ASCII digits, missing or oversized counters, and uncertain dates.
- Documented string/mixed counters now reach the fixture estimate endpoint;
  malformed counters spend no data units. Existing bonus exclusion, last-active
  counter subtraction and pre-send budget reservations are unchanged.
- See https://eodhd.com/financial-apis/api-limits. This second source correction
  changes the exact head; prior-head formal review is not current-head evidence.

## 2026-10-04 — Preserve terminal probe access failures and provider identity

- After formal review 5403673788 and independent normal/-O counterexamples,
  the user explicitly authorized fixing the two defects first. This narrow
  third correction supersedes the earlier stopped-cycle state; conditional
  merge and the single bounded EODHD sample still require all review gates.
- A successful FMP sample followed by 401/403 now retains its earlier data
  while ending with PROVIDER_AUTHORIZATION_REJECTED/nonzero CLI status. It
  stops later requests, keeps one chosen key, and preserves partial 402 success.
- EODHD security_id is preserved only from response metadata. Its absence stays
  null/UNKNOWN even when other identity fields are present; supplied identifiers
  are not overwritten. Never manufacture ticker-to-security identity for counts.
- Four new fixture cases cover both FMP aliases and 401/403 through real CLI,
  missing identity with otherwise complete metadata and explicit identity across
  annual/quarterly EPS/revenue. The registered H1 wrapper passes 107 normal/-O
  tests. Fixture success does not prove real entitlement or usable data growth.

## 2026-10-04 — Propagate bounded probe failures and register the actual CI entry point

- Formal review 5403789017 on PR575 head 05d7dc0 found that the accepted
  collector's catch-all swallowed local ProbeBlocked failures and could retain
  SAMPLE_PROBED after partial data. Offline real-CLI counterexamples reproduced
  request/unit exhaustion, redirect, oversize and wrong-symbol failures in both
  aliases and normal/-O modes; malformed schemas and network errors also need
  a terminal outcome. Only security-specific FMP 402 may continue.
- The user explicitly authorized one narrow fourth correction and one new-head
  formal review. The bounded adapter reuses the accepted low-level JSON fetch
  and FMP parser without catch-all recovery; earlier observations remain in the
  diagnostic, later tickers stop, and the CLI exits nonzero for fatal failures.
- Importing a suite into a wrapper does not register it in required validation.
  The earlier 'registered H1' wording was inaccurate: DEFAULT_TESTS omitted
  both wrapper and probe suite. Register the H1 wrapper explicitly and verify
  selection through the real Tier-1 runner, not only unittest module execution.
  Required-runner H1 and optimized H1 pass 113 tests including 38 probe tests.
- These fixtures certify code behavior, not account entitlement or data growth.
  Existing exact-head review/merge gates and the one bounded EODHD approval
  remain in force; no real provider request or operational write has occurred.

## 2026-10-04 — Review the protected runner ancestor before advancing its verifier pin

- PR575 head e77f434 passed independent A6 and formal Codex review, but required
  CI run 37169189570 passed only 232/233 files: the P0-4 verifier rejected the
  newly registered H1 wrapper as a later protected runner delta. Repeating CI
  or removing the critical registration would not repair the publication gate.
- After explicit human approval, this follow-up advances only the two executable
  FROZEN_PROTECTED_PUBLICATION_COMMIT constants to that reviewed causal ancestor.
  The generator algorithm, protected paths, frozen artifacts and registration
  remain unchanged. Existing dirty-generator, protected-delta and pin-only
  fixture regressions pass locally. Full live-HEAD P0 validation remains a CI
  gate because the shared native checkout belongs to a separate owner branch.
- The new final head still requires independent A6, a fresh formal Codex review,
  green required checks and the exact-head review-complete gate before the
  already authorized expected-head merge and bounded EODHD source-only sample.
  This verifier repair makes no entitlement or coverage-growth claim.

## 2026-10-04 — Execute explicit head preflight and inject only the selected probe key

- Formal review5403970938 on PR575 head6353c040 found that job-level exact-head
  filtering could produce a skipped/Success result and that one selected-provider
  process received all three provider credentials. Green CI233/233 and the
  pin-only A6 review did not close these two workflow findings.
- The human accepted the root plan including exactly these two corrections and
  one fresh final-head review. The existing source writer applied the prepared
  two-file patch: repository/master/SHA assertions now run first and fail before
  checkout or credential injection; only the selected provider secret is nonempty.
- Current-head offline workflow counterexamples failed and the prepared fix
  passed. The actual registered H1 wrapper now passes115 cases, including40
  source tests, in normal and optimized child processes with real HTTP blocked.
  These tests cover wrong repo/ref/SHA/empty or hostile expected-head strings and
  all provider selections without any credential value or real provider request.
- Protected runner registration, verifier pins, data/consumer contracts, budget,
  concurrency and operating workflows remain unchanged. Fresh exact-head A6,
  formal review, green CI and unresolved0/review-complete still precede the
  previously approved expected-head merge and single bounded EODHD sample.

## 2026-10-04 — Isolate the selected FMP account in the existing daily collector

- PR575 final3deadc4 passed independent A6 and required CI37174383317
  (233/233 files), but formal review5404140253 found one further P2:
  both FMP credentials were injected while the CLI selected a single account.
- After direct human approval, this sixth narrow correction conditions both
  FMP secret expressions on the same effective fmp_key_name as the existing
  CLI. Schedule/default still selects primary; manual secondary stays explicit.
  Missing or unknown selection exposes no unrelated FMP account. Vendor order,
  mode, quota, schedule, CI registration and protected pins are unchanged.
- The prepared offline25-scenario regression reproduced17 old failures and
  passed after repair. Its first actual-H1 harness caught a missing method-local
  re import hidden by a standalone harness; the proposal fixed it before source
  application. Actual registered H1 now passes116 cases including41 source cases
  in normal and optimized children, with real provider HTTP forbidden.
- The first full wrapper run exposed an old workflow-wiring assertion that
  required the formerly unconditional secondary secret. Update that expectation
  to the new conditional expression; retain the behavioral isolation cases and
  CLI/default/no-fallback checks instead of weakening or skipping the test.
- Candidate publication compares normalized Git bytes: Windows fixture CRLF
  must be normalized before exact proposal matching; raw owner bytes stay intact.
- Reuse the accepted source/provider research and existing READ_ONLY A6. One
  fresh final-head formal review and current CI remain required; previous-head
  CLEAN/green evidence cannot authorize this changed head. The already approved
  single EODHD sample remains bounded to3HTTP/20daily units/no bonus/no retry.
  No operational daily dispatch, purchase, durable data or consumer activation.

## 2026-10-05 — Adopt pure source libraries without their activation surface

- Preserve the original core124/all eight producer cases and 203 unchanged
  library cases in durable native units; name all 53 unadopted CLI/provider cases
  separately. Reuse the registered H1 wrapper and full native #388/H1, not fixtures.
- Status/expiry branches must not hide backward source clocks. Numeric string
  validation must return copied normalized rows; public input domains must match
  their actual parser/register, including signed and null conventions.
- Numeric canonicalization can change digest bytes. Parser compatibility and
  local tests do not authenticate producers, certify PIT, activate Calendar,
  complete SEC actual extraction or authorize economic/ER/A5 consumption.
- Nonempty SEC isolation must prove content/extraction review and selected-source
  repair without optional Calendar modules, keys, HTTP or optimized-away assertions.

## 2026-10-05 - Keep context completion and reuse bound to consumed evidence

- An observed market row is not usable breadth without valid returns or an
  eligible non-null metric. FINRA venue activity cannot replace CFTC positioning.
- Keep a consumed security map's canonical hash and availability clock in both
  the final context and its semantic reuse identity, even if paired values match.
- Generic contract/index identity changes do not prove a narrow affected scope;
  revoke every current candidate's thesis slices while keeping review authority closed.
- SEC accession prefixes identify submitters, including filing agents. Preserve
  raw/issuer/membership checks; do not impose an incorrect issuer-prefix gate.
- Optional documentation can be SHA-pinned by accepted U0 inventory: restore
  only owned conflicting bytes, without repinning or weakening its audit. Verify
  approved wrapper AST and exact scoped deltas rather than stale byte expectations.

## 2026-10-05 - R3 review ordering and represented observation reuse

- Initial filing-content/extraction review belongs to A3 after A1; metadata is
  not leadership, extracted actuals or a reason to wait for those later ER inputs.
- Equal source clocks with changed semantics must fail before status/expiry
  repair. Correct the two inconsistent clock-positive inputs, retaining their
  assertions, unchanged/advanced positives and backward/conflict negatives.
- Omit only known transport-hash aliases from reuse; retain consumed map hash
  and clock. Mixed requests keep the existing agent-wide dependency union.

## 2026-10-05 - Preserve each consumed mapping through context compaction

- Calendar symbol-to-theme provenance is distinct from vendor-to-native identity.
  Retain each map hash and UTC clock even for empty, unmatched or stale pairs;
  transport-only churn cannot replace a changed consumed mapping.
- Validate supplied mapping identity before compaction; canonical UTC/key-order
  controls reuse context. Format/clock checks do not authenticate a producer or PIT.

## 2026-10-05 - Distinguish proven review-only history from publisher attempts

- A failed push can contain only nonrunner review checks. Preserve the history
  and classify it separately only with complete strict attempts, exact owner/run/
  repository/job identities, zero artifacts and the historical workflow bytes
  fetched at that immutable head. Current YAML or empty jobs alone is no proof.
- Bind the returned source ref/path and actual Git blob hash; unknown/manual,
  partial or ambiguous histories remain blocked. This source fix neither clears
  active-writer conflicts nor grants fresh publication/cache/durable authority.
- A stale run can remain active/queued in canonical API reads while cancel
  returns HTTP 409. Failed cancellation is not clearance; retain the conflicting
  writer gate and report the service-status contradiction as an external blocker.
- API workflow_name is normally a historical display name, while a failed
  legacy compile may return the exact verified path. Bind every job to the
  authoritative run name and immutable source; do not rewrite real metadata
  or let per-job aliases hide mixed evidence. Synthetic API-shaped fixtures
  must cover both observed fallback and documented normal contracts.
  Preserve the existing registered TestCase/main; new boundary methods must
  actually enter that suite rather than remain an unregistered sibling class.

## 2026-10-05 - Execute the prepared NAV contract through an owned child

- Prepared E2 math stayed unimplemented without an execution child and sole
  caller/lesson lease. Bind the child to current source and fresh native tests;
  archived oracle passes do not prove caller integration.
- Admit untouched rows against independent closes, prefill/predecessor NAV,
  actual interval RF and zero-flow evidence. A valuation receipt cannot replace
  an observed clock; generated weekly unit capital is not net account evidence.
- Research status alone cannot protect orphan curves: separate every output
  name, reject input/cache aliases before cleanup, and clear partial exports.
  Preserve genuine cost-failure redaction without redacting valid execution.
- Runner registration must retain the reviewed protected-publication boundary;
  advance only the two pins after the real causal ancestor is reviewed.
- First-freeze review exposed three finite boundaries: enforce resource budgets
  before file/JSON/frame allocation; bound every research OS-error stage and
  disclose incomplete cleanup; protect the actual selected input cone before
  export invalidation, including default rates and reverse cache aliases.
  Preserve legacy/programming-error behavior and actual cost-failure redaction.
  Local Windows alias/FIFO injections do not prove POSIX or privileged symlinks;
  keep supported Python3.12 fallback and platform coverage limits explicit.
- Suppressed path predicates are not absence evidence: only FileNotFound may
  clear a leaf; denied lstat must return blocked/incomplete cleanup telemetry.
- Eight exact-head findings exposed caller admission gaps despite local passes:
  selected read/stat errors must not become empty/inferred inputs; refusals must
  disclose retained generations without overwriting protected input bytes.
  Project/bound only consumed frame cells before copying; every valuation point
  must precede receipt availability/cutoff before slicing, and OOS needs a real
  predecessor. Reject undeclared weekly evidence keys; scope trade counts and
  preserve fixed NAV mode separately from genuine execution-cost redaction.
- The first hosted-fix freeze exposed remaining target/rate/slippage IO
  suppression: make selected reads strict at the actual helper, preserving
  default constructor/cost normalization. Rejected weekly package shapes have
  no eval date; only four own freshness expectations change to unknown, with
  all blocked/null/no-curve assertions retained. Record failed freezes honestly.
- Zero-flow absence receipts must cover the scope end, including empty/zero
  events. RF aggregate availability must cover actual row clocks, while valid
  early RF rows and independent anchor/grid remain eligible. Preserve cutoff
  bounds and supplied clocks; never restamp receipts to clear admission.
- Full valuation provenance must bind the original rows, reference identity/clock
  and cutoff before slicing; a rows-only hash loses consumed evidence. Use the
  exact offline NYSE schedule for historical closes, not modern hour/weekdays.
  Predecode JSON budgets must count actual values/containers like encoded,
  excluding object keys from nodes while preserving byte/depth limits.
- Caller review exposed four opt-in boundary failures: blocked broker windows
  must replace full/sibling performance, empty weekly portfolios need blocked/null
  schema, selected context reads belong before cleanup authorization, and every
  research diagnostic export must be finite without zero-cost substitution.
  Preserve independent weekly diagnostics and genuine E1 DO_NOT_USE redaction.
  Bind additive upstream lessons and original assertion bodies; use scoped index
  entries rather than a slow global stat scan. An interrupted own verifier lock
  is removable only after exact identity and a no-live-Git census are recorded.
- IS starts at caller row zero even with a non-null upper-only range. Bind
  PREFILL kind and actual initial capital to the admitted first selected session,
  not tuple syntax or labels; interior slices keep their actual predecessor.
  Rehash changed NAV/kind counterexamples so stale hashes do not mask this guard.
- Selected raw decoders can fail outside OSError: normalize only proven format
  errors at strict readers, retaining finite cause codes and cleanup disclosure.
  Validate consumed JSON objects and exact invalid-date conversion explicitly;
  keep programming errors, default absence and cost/date formulas unchanged.
  Match helper arity and frozen import namespaces in negative harnesses; separate
  harness failures from real input failures and bind corrected evidence explicitly.
- Parquet metadata can decode as valid JSON yet fail in native attrs conversion.
  Bind the exact read/__setattr__/setter code chain, distinct engine and paired
  DataFrame/value/consumed metadata before normalizing; native successful coercions
  remain valid. Re-raise unmatched programming/backend errors, inspect transiently
  without a second source read, and record dependency/platform limits explicitly.
- Frame-locals proxies need fixed-key membership across Python versions;
  bind negative link expectations to actual input preservation and caller rules.
- Public path-loader flags must activate both the caller research namespace and
  its IO guard before selected reads, cleanup or output. CLI dummy objects can
  conceal direct-API fallback; test both real call signatures, selected-file
  precedence and None-path refusal while preserving unselected legacy defaults.
- A healthy CLI fixture must supply evidence for every requested default window
  or use its documented opt-out; fix the fixture, never relax admission.

## E2 atomic publication and native path recursion (2026-10-06)

- A refused aggregate must not retain completed sibling/window performance in any published metric view; keep labels, reasons, null metrics and separate finite execution diagnostics.
- Normalize recursion only from the actual installed pathlib code/receiver/handled OS context; message-like programmer errors remain visible. Windows missing-leaf ancestor parity and genuine self/two loops are different evidence.
- Check helper signatures and healthy optional metadata before attributing author failures; exception chaining may break a context cycle when the original OS error is rethrown. Preserve those author diagnostics separately.
- Fresh redaction must retain a failed child's precise reason when top admission succeeded, and the causal top reason when it did not. Restore only the three fixed safe weekly proxy diagnostics; the old sibling-COMPLETE expectation required an explicitly authorized one-leaf contract correction.
- Stop owned validation at a failed phase boundary and preserve failed-source evidence. Separate product reason/diagnostic regressions and fixture conflicts from author signature/census/CRLF errors or C3 V1's wrong-alias mechanical check; the latter is a verifier diagnostic, not a product defect.

## 2026-10-06 — Native-origin fixtures must preserve actual call frames

- A selected real symlink loop must reach unpatched pathlib directly. A test-local
  delegated resolver adds a forbidden traceback frame; retain wrappers only for
  controlled output/cleanup OSError injection and keep wrong-origin negatives.
  Local 3.14 or nav-only 3.12 coverage does not replace broker/weekly 3.12 CI.

- A runpy audit launcher must preserve the native script-directory import path;
  missing helper aliases are harness failures, not candidate failures.

## 2026-10-06 — Validate selected holdings headers before normalization

- A readable nonempty selected CSV can omit required date/ticker/weight headers.
  Check both raw books before normalization or cleanup, then disclose retained
  publication as incomplete without fake weights or catching programmer errors.
  Preserve genuine empty inputs and ordinary normalization behavior.

## 2026-10-06 — Windows inventory fixture byte boundaries

- The Windows full 37-test inventory run stopped at README because seven tracked text fixtures are CRLF while the unchanged generator emits LF. All eight generated outputs matched HEAD Git bytes; Parquet bytes matched exactly.
- Preserve fixtures and gates. Record full normal as failed and full -O as NOT_RUN; report focused pin controls and their plain-assert limits separately. Require exact-head Linux full inventory and all required CI before acceptance.

### 2026-11-25 — Keep weekly publication failure visible

Run 45302593087 retained the weekly artifact but exhausted four rejected GH013 pushes and reported success. Advance the repository publication step only after successful producers and upload. Distinguish no change, confirmed push and unconfirmed or rejected push; inspect the remote branch and retained artifact before any retry.

## 2026-10-06 - Bind weekly evidence before annualization

- Generated weekly NAV needs zero missing holding prices and exact native weekly
  cadence. A terminal endpoint cannot grant its own partial week; use cutoff.
  Validate selected nonempty slippage header groups before silent normalization.
- Two old weekly-positive subcases used daily or sparse fixtures. Preserve the
  broker branches/assertions and bind separate genuine weekly fixtures. A new
  diagnostic-field assertion can fail on old output; retain that test-side error
  separately from product tracebacks and completed new-head validation.
- Author positive controls must include every intervening week and actual caller
  valuation binding; incomplete controls are test diagnostics, not product defects.

## 2026-10-06 - Preserve execution refusal while binding actual weekly sessions

- Zero missing-price count does not make mixed constituent price sessions current.
  Research marks must bind each actual holding session to the admitted aggregate;
  coherent native partial, Saturday, holiday and early-close controls stay valid.
- Canonical non-execution refusal and genuine E1 failure are distinct. Keep E1
  audit/DO_NOT_USE/redaction and add a separate null measurement admission;
  only exact empty OOS2 end means None, never other falsey types.
- Compare raw and trimmed evidence hashes by their declared convention. New
  test controls must use date-only clock inputs, the actual package key shape
  and existing refusal reason location; retain failed author diagnostics.

### 2026-10-06 E2 broker held-price session admission

- An aggregate NAV clock cannot certify constituent prices. Opt-in replay refuses a
  nonzero held mark from another session or an unavailable price; keep legacy
  valuation/cost math and genuine E1 redaction unchanged. New-test import and late
  E1-envelope assumptions are author diagnostics, not reasons to widen E1 output.
- Check pin claims at the exact reviewed head: aa67's canonical 4f17 ancestor
  check passed with no protected-path delta, so retain the pin rather than refresh
  it from a review assertion that contradicts the actual source evidence.

### 2026-10-07 E2 selected Parquet CLI native-abort diagnostics

- A Windows blocked-return control does not diagnose a Linux child signal. Keep
  return code 2 and all admission/preservation assertions; capture exact argv,
  stdout/stderr, completion phase and child faulthandler output before changing
  a reader, backend or policy. Separate fixture setup calls from the single CLI.

## 2026-10-07 — Product analytics must start with a non-transmitting privacy contract

- A static public Pages surface does not by itself provide an approved private analytics collector. Keep collector_endpoint null and transmission disabled until hosting/provider, privacy-policy, consent and retention requirements are separately approved.
- Pre-auth product-value measurement can be deterministic without persistent identity: use consented ephemeral sessions, strict event/property allowlists, usable-data qualification, dedupe and fixed timezone/session rules. Do not convert missing signup/user identity into zero D1/D7/D30 retention.
- Keep raw behavioral events out of the public repository, reject free text and account/broker fields, and leave autocapture/session replay/ad tracking off. Browser instrumentation is a later B-side task, separate from investment logic and publication authority.
- Qualification and denominator state must use the same whole-session rule: one degraded/stale/incomplete/blocked event makes the segment non-usable and non-qualified. Never filter bad-state rows away only for the numerator.
- A selectable contract file is input, not authority. Pin every frozen privacy-critical v1 invariant in code so a same-schema custom contract cannot enable user IDs or forbidden fields.
- Bound offline analytics input bytes, event count, JSON depth and node count before expensive aggregation; normalize recursion/oversize failures to finite contract errors, and keep these regressions in Tier-1 validation.
- Resource budgets apply to the whole export, not independently to each JSONL row; revalidate the assembled row set so individually valid rows cannot bypass the cumulative node cap.
- UTC syntax validity is not enough for calendar aggregation. Normalize timezone conversion overflow at the KPI-day boundary to a finite ContractError instead of crashing the batch.
- Validate KPI-timezone convertibility for every admitted event clock, not only the first row later chosen as a session-day anchor; a later row can overflow while remaining inside the inactivity window.
- Bound JSON integer token length explicitly at decode time so interpreter-specific oversized-integer ValueError cannot bypass ContractError handling.
- Identifier-free analytics output must not publish a stable digest over raw event/session identifiers. Hash the redacted aggregate payload, not identifier-bearing source rows.

## 2026-10-08 — G6 regime execution requires validated producer inputs

- A 200-row frame is not 200 usable closes: check raw non-boolean finite positive
  prices before conversion/mean and distinct ordered dated observations before
  publishing an alpaca source label. A skip-NaN mean or duplicate dates must not
  authorize legacy paper execution. Weekend/future/date-shape checks do not
  certify full NYSE-calendar coverage, source freshness or historical PIT.
- Reject future/nonfinite/boolean cache clocks and old producer cache versions.
  Otherwise a previously computed positive aggregate can bypass the new raw
  checks. Preserve the one-hour TTL and valid-source regime thresholds.
- An invalid source is unavailable, with an error action; it cannot become a
  benign regime or an execute override. Preserve dry-run visibility and the
  existing valid HALT_NEW override; execute+skip and pre-flight errors refuse
  before target loading, broker construction, orders, alerts or audit writes.
- Reuse the verified PREP executor patch on exact master. Native tests must use
  actual pandas/producer/history/cache code, with all network and broker/order
  boundaries mocked; register normal/-O through the existing smoke wrapper.
  Frozen master AST checks preserve target normalization and the execution tail.
- A local partial clone can lack an unrelated blob even when checkout returns
  success. Require a clean diff before applying code; restore only exact bytes
  verified against the missing Git object SHA. Preserve the source worktree.

## 2026-10-09 — frozen Reader formal-review corrections (#591)

- Charge retained Python objects as well as expanded JSONL bytes across the
  whole generation. Bound a line before decoding so malformed nested input
  cannot allocate an unbounded intermediate row; normalize allocation failure.
- A same-date availability clock cannot certify a daily close. Reuse the
  existing offline NYSE holiday/half-day schedule, compare original row time
  to that session's actual close and preserve delayed publication. Unsupported
  calendars fail closed for training/backtest; this grants no source admission.
- Dependency minimums are executable contracts: test actual PyArrow 15, 20
  and 23 and omit unsupported optional keywords. A small batch does not bound
  native pre-yield allocation; retain the isolated 512 MiB process guard.
- Verify immutable Lake inventories once per restore/publication boundary,
  rather than once per partition. Keep chain/hash/report validators unchanged.
- Bind test counts and independent verdicts to the reviewed revision. The
  original A6 PIT matrix missed a licensed REAL_SOURCE pre-close branch;
  supersede its CLEAN verdict when a later independent counterexample appears.
- Registering a suite through an existing entrypoint also changes every narrow
  workflow using that entrypoint. Reproduce its exact sparse file inventory and
  offline scripts; preserve collector triggers, credentials and execution steps.
- An optional restore destination cannot become mandatory for pinned Lake
  reads. Use a temporary cache with refusal-path cleanup, expose verified
  commit/catalog/execution/quality/report evidence and require completed study.
- Normalize US symbols for collision comparison while preserving original
  immutable bytes. Freeze returned row/receipt mappings recursively and expose
  canonical JSON bytes; a frozen dataclass alone does not protect nested values.

## 2026-10-11 — Secondary Twelve Secret registration needs explicit selection

- Add a bounded master-only choice between TWELVE_API_KEY and TWELVE_API_KEY2;
  inject only the selected credential and refuse missing/unknown selections
  before any provider request. Secret names may be reported, never key values.
- Registration does not establish an independent account quota or permission to
  combine accounts. Twelve terms2.3(h)/(i) prohibit exceeding rate limits and
  circumventing technical limitations; quota/auth stop remains terminal with
  no fallback or retry while account-scoped permission is unverified.
- An existing private Drive storage contract and recovery canary do not bind a
  production collector. Keep retained history, Receipt, Immutable Generation
  and Shared Reader E2E separate from this non-retaining credential preflight.
- Offline loaded-workflow tests cover second-key selection, absent selected
  key with another key present, unknown selection and quota/auth refusal in
  both directions; fixtures do not authenticate either live account.

## 2026-10-11 — Private Twelve capture must verify decoded credentials and the whole restore

- User permission to store research data does not establish vendor rights.
  Bind the current account's documented Basic quota/category and conditional
  internal noncommercial terms before capture. Subscription/third-party
  restrictions and termination deletion still apply; perpetual retention is
  not asserted. Unknown account/quota or Drive ownership/capacity stops capture.
- Initial upload readback does not prove a subsequent archive restore. A6
  reproduced a valid ZIP with changed capture.json rights metadata passing
  CRC, price-member hashes and normalization. Verify the complete restored
  ZIP hash and length plus all original members before publishing success.
- Literal credential bytes can be absent while a JSON string contains the
  key through Unicode escapes. A6 reproduced this inside an allowed metadata
  field. Inspect decoded JSON keys and values before any provider raw upload.
- A restored four-symbol history pilot is not Russell cohort coverage,
  historical security identity, certified session completeness, PIT, source
  admission, Alpaca raw/split concordance or Immutable Reader E2E. Preserve
  these separate gates and keep bulk capture disabled until its cohort binds.
- Final Codex review requires documented lowercase Twelve order values and
  Drive files.create ignoreDefaultVisibility=true. Post-upload owner checks
  detect unwanted domain-default sharing too late to prevent exposure; bypass
  that default at creation and keep private-parent and readback gates.

# Bind every advertised reuse capability, not only a specialist playbook (#593)

- A1 Reader pins do not protect an L0 packet selecting the same Reader from the
  reuse catalog. Verify the consumed imports and default registry at that second
  boundary as well, including unselected rows after complete hash rebinding.
- Inspect every currently advertised Python capability together. Preserve an
  independently reviewed local-input recipe for each entrypoint, including
  stdlib-only leaves, and refuse unreviewed Python recipes supplied by a row.
- Refresh only exact hash/time/master metadata for unchanged source. A fresh
  PREPARE_ONLY packet still means NOT_RUN proofs and no worker/economic action.
- When an ephemeral Native resource disappears, recover only the same approved
  path and reviewed Git tree, verify one worktree/clean status/actual inputs, and
  rerun successor validation. Record the incident and exact dependency versions.
- When a stronger outer contract rejects an old negative fixture first, retain
  that early-refusal case and supply a valid reviewed closure to reach the
  intended inner refusal. A different error is not proof of the inner guard;
  test its actual API/CLI rejection and a permitted control before full reruns.

## 2026-10-11 — Bind actual subprocess targets as well as Python imports (#593)

- A static import inventory missed the risk-grid's subprocess entrypoint.
  Follow the actual command target and its mandatory local import closure:
  broker position-risk replay, position-aware replay and historical replay
  library, in addition to the existing ledger/evaluation dependencies.
- Use literal independent path witnesses to reproduce stale acceptance and
  reject fully rebound missing pins, including renamed and grid-only rows and
  unselected catalog entries. A freshly hash-bound PREPARE_ONLY control keeps
  NOT_RUN proofs and grants no worker or economic authority.

## 2026-10-12 — Bind canonical contract reads in the A6 proof procedure (#593)

- Pinning every registered script and Python helper still omits JSON contracts
  read through defaults or fingerprints. Inspect actual registered consumers
  together and retain those canonical paths independently of caller declarations.
- Literal stale-byte and fully rebound omission/deletion controls must reach
  both API and CLI. Fresh complete pins permit PREPARE_ONLY with NOT_RUN proof
  and no worker/economic authority; they do not certify a completed review.
- Recover a lost checkout only at its approved path and exact published Git
  tree. Verify consumed bytes and preserve prior posted evidence as historical;
  do not invent replacement execution logs or a cause for resource loss.
## 2026-10-12 — Separate private capture expansion from historical source admission

- Pin the owner-only target scope and current vendor-reported symbol/MIC/FIGI
  mapping before extending a four-symbol collector. Nasdaq snapshot, SPY
  holdings proxy and an undated IWB seed are distinct source roles; their union
  is a research queue, not certified current or historical Russell membership.
- Current vendor metadata can conflict with issuer labels. Preserve reported
  identities and unresolved targets; do not turn this mapping into verified
  historical lifecycle, corporate-action, PIT or Reader admission evidence.
- Resume only an exact scope/checkpoint hash. Restore each completed receipt's
  whole raw pack, bounded members and normalized bytes once per resume; a
  completed-symbol list or restored_from_drive flag alone is insufficient.
- Persist progress after each bounded group and keep auth/quota errors
  terminal. Reserve daily credits and never rotate to another account. A new
  batch is raw collection, not engine fullrun or source pointer promotion.
- Compare canonical decompressed normalized bytes across runtimes rather than
  regenerated gzip headers. Charge successful private uploads against the
  verified remaining capacity. The CLI and worker must share one refusal type.
- Independent A6 reproduced three resume defects: replacing the initial pilot
  with a newly scoped receipt, requiring uninstalled PyYAML in the sparse live
  runner, and accepting fully hash-rebound none/splits histories with different
  sessions. Require the original pilot file/hash on every resume, keep the
  pre-credential runner stdlib-only, and recheck basis session equality after
  restoring bytes. The corrected independent counterexamples pass normal/-O.
- Reject duplicate JSON keys before decoded credential scanning: otherwise an
  overwritten value containing a Unicode-escaped key disappears from the parsed
  object while its original bytes are still archived. The capture-boundary
  counterexample must refuse before any raw upload.
- The protected P0-4 publication pins the Tier-1 runner bytes. Keep that
  runner unchanged when adding capture-only checks; execute cohort guards in
  the sparse pre-credential capture workflow and independently under normal/-O.

## 2026-10-12 — Bind canonical bundle references and executable A6 instructions (#593)

- A filename-family inventory missed two required absorbed scorecard CSVs even
  after all eleven canonical JSON contracts were pinned. The real canonical
  bundle changed VERIFIED to INTEGRITY_ERROR while stale/rebound A6 packets
  still prepared. Bind every required registry/manifest-referenced input, and
  test the complete reference set independently of extensions and validator lists.
- Execute documented command blocks against both normal and optimized CLI.
  A6 requires an independently supplied implementation review HEAD; generic
  handoff commands alone must not be advertised as the complete A6 procedure.
- Reconcile executable proof inputs when accepted master adds a local helper:
  #602's capture CLI imported twelve_private_cohort before its mocked provider
  call, so a frozen A6 program inventory missed code that changed a registered
  proof. Independently check the consumer's local tool imports and run its real
  offline proof on canonical, tampered, and restored bytes, alongside stale,
  fully rebound omitted-pin, and absent-file packet controls. Sparse checkout
  omissions are environment failures; restore exact Git bytes and keep those
  failed attempts separate from the demonstrated unpinned-code bypass.
- Preserve both reviewed lesson histories when a concurrent master append
  conflicts. Record the exact new base and publish one reconciled, frozen HEAD
  before parallel author/independent A6/CI; correctable P2 pauses approval gates
  while bounded repairs continue under existing authority. Preparation remains
  NOT_RUN/no worker/completion/economic authority, never review-complete proof.

## 2026-10-12 — Numeric refusals must not discard a private capture queue

- Run 38218494591 retained 36 new instruments before BAR_VALUE stopped the
  next four-symbol group. Its checkpoint union is 200 instruments; neither the
  failed group nor a subset checkpoint counter is additional completed history.
- Validate bars unchanged before storage. Persist an exact-scope v2 checkpoint
  holding the entire unretained group with unknown individual culprit, then
  continue within the same bounded batch. Resume excludes completed and held
  instruments; held groups remain incomplete, with no raw body or admission.
- Catch only the fresh capture's constant BAR_VALUE. Authentication, quota,
  credential, identity, storage, checkpoint and prior-receipt restore failures
  stay terminal. Preserve the daily reserve and selected account; no key switch.
- Both the Tier-1 runner and PR validation workflow are protected by P0-4.
  Extend the already registered api_credentials_check_smoke -> private capture
  suite with unittest load_tests for cohort coverage; preserve both frozen
  files. An explicit CI --include workflow delta also violates that boundary.
- A pruned Native checkout can be recovered at its exact original path from
  authenticated Git tree/blob metadata. Require native blob/tree/commit parity,
  preserve unrelated paths and publish only the validated explicit-path diff.
  This is code recovery, not recovery or admission of vendor source bytes.


## 2026-10-14 — Keep archived valuation diagnostics closed and reuse A3 test routing

- A legacy CSV may contain PEG or provider P/E without fiscal/accounting/PIT
  proof. Keep current comparison and ranking authority false; preserve the
  observed value and its uncertainty rather than manufacturing a current input.
- Reuse the existing A3 unittest load_tests hook and retain RegistryTests. The
  current smoke_test CLI has no --only option; scoped PR-runner filtering uses
  tools/run_pr_validation.py --only smoke_test. Preserve runner/workflow pins.
- CSV parsing can fail while DictReader obtains headers, before row iteration.
  Apply the same structured refusal to headers and rows; probe API and CLI in
  normal and optimized Python with a valid control.
- Local Native tests do not replace new-head CI and independent A6 review;
  source-snapshot results alone remain preparation evidence.

## 2026-10-14 — Final-review refusals must preserve provenance and bound reads

- Missing-value source tokens are not provider names. Normalize them before
  assigning P/E provenance; positive-growth estimates still need usable P/E
  before reporting that all forward-PEG numeric inputs are present.
- Validate supplied observation dates even without a cutoff. Use distinct
  stable reasons for malformed observations and malformed cutoff arguments;
  missing dates remain missing rather than becoming current or inferred dates.
- A byte-budget check after read_bytes does not bound CLI allocation. Check the
  opened file size, then limit the read to budget + 1 to detect concurrent growth.
- Structured OS read refusals must not serialize private paths or raw errors.
  Probe real CLI failures and bounded-reader controls, retaining valid controls.
- An earlier A6 CLEAN is bounded evidence, not authority for later review fixes.
  Revalidate the changed head and address actionable final-review threads before
  the review-complete signal or expected-head merge.

## 2026-10-14 — CSV budgets and diagnostics must cover the complete input

- Apply row budgets to all parsed rows before exclusions; CASH rows still cost
  parsing work. Test leading, interspersed and all-CASH overflow plus boundaries.
- Read the producer behind legacy source labels. This repository's finnhub P/E
  label denotes a TTM fallback and must be counted as trailing contamination.
- Preserve FCF amount and yield independently. A missing amount must not erase
  an observed zero, negative or positive yield; keep both metrics unverified.

## 2026-10-14 — Keep historical reuse positives separate from current-code refusals

- A valid code change may deliberately invalidate a historical reuse catalog.
  Preserve that refusal; do not silently rehash/re-certify the historical row.
- Positive preflight tests use exact reviewed dependency bytes only in isolated
  fixtures. Independently check current/changed bytes through API and CLI,
  including a freshly rebound task that retains the old catalog pins.
- Bind any new archived fixture in A6 proof inputs. Canonical Git LF hashes
  and Native CRLF hashes are different contexts, never interchangeable proof.

## 2026-10-14 — Executable proof closure and untrusted CSV inputs need hard bounds

- A load_tests hook adds transitive executable files and fixtures to A6 proof
  inputs. Bind all consumed paths; test real changed proof execution, stale
  packet refusal and omitted-pin refusal even after packet/scope rehashing.
- Bound logical CSV records before cell materialization, including multiline
  headers/data. A byte budget alone does not bound the number of cell objects.
- Open nonblocking and check the opened descriptor's regular-file type before
  reading; FIFOs without writers must refuse promptly and descriptors must close.
- Source-category fields must emit only bounded known labels. Redact unknown
  values rather than persisting arbitrary credential-like input strings.

## 2026-10-14 — Bound archived Manual Foundation fixtures before allocation (#609 P2)

- A post-read byte budget does not bound allocation, including generic setUp
  dependency copies. Route every read of the archive through one bounded helper.
- Open worktree files nonblocking, require a stable regular-file descriptor,
  cap the read at 64 KiB+1, and refuse growth or replacement. For sparse inputs,
  inspect the immutable Git blob size before reading the same OID with a cap.
- Keep the historical decompression/hash pin, catalog classification and actual
  current-source API/CLI refusals. Register regression methods in ManualTests,
  which the existing proof entrypoint actually loads.
- Reusing a clean, already merged Main worktree does not require creating a new
  worktree; record the explicit lane handoff and scoped local lock separately
  from any unobserved global or Windows lease. Linux QA is not Windows QA.

## 2026-10-15 — Distinguish digital storage from physical storage in theme research

- A generic storage substring placed PSA/EXR self-storage REITs in the archived
  memory theme. Require direct business metadata and qualified digital-hardware
  evidence; inherited theme/portfolio labels cannot certify business membership.
- Preserve the existing curated memory/storage issuer set and the shared infer_theme
  consumer boundary. Use token/phrase boundaries and physical/energy exclusions.
- Frozen report composition can prove contamination, but aggregate scores alone
  cannot reconstruct corrected ranks. Recompute from exact row-level metrics into
  separately labeled outputs; preserve original reports and distinguish preparation
  QA from Native/exact-head A6, CI, final review and completed merge.

- Final review: precompile static business matchers rather than rebuilding regex
  alternatives per replay row. Normalize punctuation once for both storage/REIT
  routing and memory evidence; pin inspectable diagnostic files by manifest hashes.
- Singular/plural business labels (REIT/REITs) must resolve to the same canonical
  theme; verify missing-sector industry-only inputs as well as full metadata rows.

## 2026-10-15 - Classify refused Native directory inputs without weakening reads

- Windows may refuse os.open on a directory before fstat can classify it.
  After an open failure, only a successful directory stat may map the refusal
  to INPUT_NOT_REGULAR_FILE. Preserve original non-directory/probe errors,
  successful-open fstat, bounded reads, descriptor cleanup and path redaction.

## 2026-10-15 — Bound finite Source campaigns before side effects

- Successful page/receipt totals omit failed attempts, partial responses,
  orphan uploads, repeated restores and OAuth bootstrap. Reserve before I/O;
  retain uncertain charges and report confirmed data separately.
- A correct local hash-chain prefix can still be an old rollback. Reconcile
  canonical run/nonce history and require a complete exact-run meter before
  releasing a cross-job reservation. Never replay a transactional job blindly.
- An expired built-in OAuth token is not a metered bootstrap. Refuse instead
  of bypassing the meter with rclone or inventing another account/client.
- Explicit LF fixtures may test the Linux seed contract on Native Windows;
  never relabel Native CRLF hashes as deployed Git-LF proof.
- Exercise real HTTPResponse framing over an in-memory transport: read1 EOF
  can leave Content-Length unsatisfied, while a complete response can close
  its socket before another timeout update. Retain partial-response budgets.
- Account permission must cover the whole worker deadline and bind the exact
  verified comment contents/author identity, not just its mutable URL. A
  future workflow floor cannot hide an existing campaign; its first dispatch
  must start at that floor. Normalize short recovery batches to full-batch
  byte/time equivalents before forecasting the remaining campaign.
- Source test registration extends executable proof closure. Keep protected
  Main code unchanged here and hand any missing mandatory Main pins to its
  owner; Source-only A6 is not a whole-Main approval. See
  `docs/ALPACA_SIP_CAMPAIGN_CONTROL_V1.md` for scope and remaining gates.

## 2026-10-15 — Separate report clocks, session counting and delivery authority

- Observation/latest-date is not a publication timestamp. Restore pinned source
  and state history; date-only vintages, unknown clocks and old successful
  artifacts cannot authorize a current report. Missing data is not market risk.
- Intraday and after-close are distinct report slots, but only one completed
  session may advance history. Keep delivery recipient/session/slot keys separate
  from source/code analysis keys. Candidate receipts do not establish delivery or
  canonical history acceptance; scheduled cutover needs a real-input gate.
- Validate actual Chameleon output fixtures through its canonical contract and
  preserve the 8-of-10 plus breadth/volatility/credit gate and 2/5 hysteresis.
  Report-only authority never substitutes for book/ER/downside/cost evidence.
- Native dependencies must satisfy repository constraints: bundled pandas 3 is
  outside pandas<3 and can change datetime equality. Validate with scoped pandas
  2.3, without changing the operating model to accommodate an unsupported runtime.
- A claimed-ready axis must have a finite 0..100 score matching the pinned
  snapshot. pandas sums skip NaN and can otherwise turn absent scores into zero
  risk. Validate missingness before the existing summary reducer.
- Hash agreement is insufficient when all outputs can be rebound together.
  Verify full derivation from inputs and preserve the accepted source-history
  prefix. Cache pure calculations, never admission decisions. Recheck clocks,
  complete safety flags and separately pinned component/context unit expectations.
- Caller timestamps cannot establish current ACTUAL execution. Use host time,
  require evaluation before expiry, and never complete a suppressed duplicate.
- Preserve consumed clock provenance in accepted prefixes and reject gaps in
  completed NYSE sessions. Check upstream readiness as well as hashes/safety;
  enforce immutable input-root separation even on missing-input diagnostics.
- Chronology also applies before the first completion. A zero-count anchor can
  retain partial slot keys; only the current session's provisional key may
  precede genesis. Earlier or opaque unresolved slots require explicit A0
  recovery, never silent skipping, key deletion or a fabricated first completion.

## 2026-10-15 - Keep report-history production within its restore bound

- Producer and loader share the completed-session limit. Refuse a new ready
  completion before emitting an out-of-range history candidate; preserve
  duplicate, intraday and partial reports that do not increment the count.
- Check the last supported increment with an actual load_previous round trip.
  A larger history range requires a separately reviewed migration, never a
  silent counter reset or a weakened restore check.

## 2026-10-15 - Reconcile proof composition without inventing upstream files

- Preserve fixed workflow pins after deletion/rename; a dynamic glob alone
  cannot prove closure. Keep current Main proof coverage separate from an
  explicitly hashed Source-plus-Main composition. Never materialize absent
  upstream programs as placeholders or reapply already-pinned path sets.

## 2026-10-15 - Keep research intake and admitted evidence separate

- Supplied identity, graph hash, REVIEWED labels and exact target calendars
  establish internal research consistency, not independent review, historical
  PIT/rights, canonical CURRENT or economic admission. Keep every authority
  closed, missing ER null, and all unresolved outcomes in the denominator.
- Bound strict JSON before tree allocation and accept only sealed in-memory
  artifact bytes. Compare source families and immutable security identities;
  first-event24h clustering must not chain or multiply ticker aliases.
- Validate nested string/hash/pillar types before set operations; malformed
  lists must yield bounded refusals. Expiry changes require review even when
  both timestamps are future. Native Windows directory-open error categories
  can differ before fstat; preserve baseline failures instead of claiming a
  complete registered-suite pass or silently skipping the failing case.

## 2026-10-15 - Enforce pending receipts and immutable outcome clocks

- Known membership expiry never substitutes for a missing required consumer
  receipt: preserve DATA_PENDING regardless of the supplied queue state.
- A matched matured outcome cannot become available after its immutable source
  artifact. Bind the row's availability to the reference's availability;
  the existing reference check also orders availability, collection and cutoff.
- Reproduce review claims before changing guards. ReferenceIndexError already
  inherits ValueError, so the intake timestamp adapter translates it correctly.
  Keep its refusal contract covered without adding a redundant exception arm.

## 2026-10-15 - Bound numeric tokens and every research preview clock

- Check integer JSON tokens against the finite numeric range before building
  an arbitrary-precision integer; retain exact integers instead of rounding
  them to float. Large ER/outcome inputs must refuse with IntakeError.
- A null-reference reconciliation preview still needs a valid aware cutoff.
  A containing queue check must be at or after every included reason's last
  observation, even if both clocks separately precede the envelope cutoff.

## 2026-10-17 - Code publication is not collection approval

- A Reader or test merge can match a collector workflow's master-push paths.
  Treat that deployment as source/Drive capable until the producer job explicitly
  excludes code-push events; a research-only code review does not authorize capture.
- Preserve the existing repository/master checks, schedule/manual entry points,
  single-writer concurrency, non-cancellation and source admission contracts.
  Keep the full consumed-path push filter: a skipped producer job does not prove
  the workflow-level concurrency queue disappeared or a real collection ran.
- Cover the guard in the existing registered Lake smoke entry. Parse workflow
  syntax with a loader that preserves the `on` key and compare unchanged fields.
  Validate offline rather than accessing providers or Drive to test a trigger.
- Keep the isolated workflow change separate from the approved Source Reader
  paths. Reuse unchanged exact-head evidence; protected deployment and account
  rights remain separate from local tests and a Draft PR.

## 2026-10-17 - Isolate producer queues and select actual history evidence

- A skipped job alone cannot isolate workflow-level concurrency: a code push
  can replace a pending real producer even with cancel-in-progress false. Bind
  the unchanged writer group to the guarded producer job only; preserve its
  master/repository checks and scheduled/manual entry points.
- Public history evidence must exclude push and explicit skipped runs. Query
  schedule/manual streams separately so no-op pushes cannot crowd out real
  producers. Keep the newest real failure, cancellation or pending run visible;
  workflow success still does not certify data or durable Drive completion.
- Parse real YAML and retain the original regression/helper ASTs. Offline queue
  and metadata fixtures do not prove live Actions skip/queue behavior or deploy.

## 2026-10-17 — Separate capture consent and supplier-rights assertions

- A direct request for finite private historical capture is execution consent; do not manufacture account eligibility or supplier retention certifications.
- When the owner waives an internal evidence-document procedure, represent that consent explicitly with supplier_rights_verified=false rather than require unsupported perpetual or post-termination claims.
- Preserve actual owner/key bindings, comment identity and body hash, authorization, seed/checkpoint, cumulative reservations and all existing deadlines; provider entitlement failures remain terminal.
- Finalize deployed code before the first immutable activation/preflight, so a later source change cannot strand an already-started campaign on incompatible pins.
- An approval URL alone is not approval provenance: resolve the real owner comment, validate its finite scope and bind its author and entire body hash into every consuming execution record.
- Approval chronology includes last-update time; an old comment edited to add approval after a directive cannot establish earlier consent. Bind both creation/update clocks and refuse retroactive edits.
- Preserve failed Native QA logs; use the actual repository for relative seed fixtures and a controlled local temporary folder. Temporary-file access errors do not justify relaxing atomic journal writes or recertifying Linux/runtime readiness.


## 2026-10-17 — Bind CLI transport and pre-dispatch recovery to original evidence

- gh2.91 workflow run --json parses map[string]string before dispatch POST. YAML boolean/number inputs still need outer string values; retain the nested authorization's actual JSON types. Test the real CLI on loopback and the registered host boundary rather than treating every mocked subprocess as successful.
- Preserve discarded-original-stderr uncertainty separately from independently reproduced pre-POST rejection. No observed remote run alone is not a generic zero-use refund.
- Close only the named, hash-pinned local rejection after actual bounded-history and OWNER proof checks. Append a typed old-to-new authorization/pin event to the same journal; preserve original auth/reservation/progress snapshot and never fabricate a run, meter or SETTLED.
- Idempotent receipt recovery must conserve scope, limits, counters and original checkpoint. A late original run, proof drift or any prior canonical use stops instead of starting a fresh budget/clock.

- Review recovery at transitions as well as initial proof: recheck full canonical history before dispatch, while discovering the replacement and before settlement. Exclude typed closures from outstanding-reservation reports.
- Keep recovery receipts outside the append-only journal namespace and disjoint from inputs before writing any closure. Bind original authorization raw bytes, and reject unrelated network-recovery IDs instead of persisting invented relationships.
- Put the final canonical-history guard in the common settlement boundary after receipt/checkpoint reads; a watch-only guard misses interrupted-host resume and delayed visibility during those reads.
- An immutable snapshot cannot alias mutable progress. Guard closure after remote pin reads, bind the stored event's actual bytes, and distinguish initial proof acceptance expiry from later reconciliation of an already accepted event; campaign clocks still govern new dispatch.
- On Windows, set TMPDIR as well as TEMP/TMP for controlled Native fixtures; an inherited application-managed temp path can deny atomic replacement. Preserve that failed log and rerun unchanged bytes in the controlled folder rather than weakening exclusive/fsync writes.

## 2026-10-17 — Extend a finite campaign without reinterpreting spent receipts

- Provider rate limits and a project's cumulative transfer/active-time budget
  are separate. A second account cannot replenish the same campaign or erase
  its first canonical48h clock; keep actual owner/key binding unchanged.
- Retain old authorization/source/caps for old meter allowances and journal
  bytes. Apply a narrowly approved cumulative extension only through one typed,
  hash-bound bridge, carrying all earlier usage, time, dispatch and checkpoint.
- Keep the original workflow history floor; raising it to the next dispatch
  hides prior costs. A portable prior authorization lets Linux workers verify
  the same prefix as the Windows host without local-only evidence paths.
- Bind the single new consent-record transition explicitly. Freeze a combined
  budget/capture comment before deriving hashes; embedding a body-derived hash
  inside that same body would create an unsatisfiable cycle.
- Keep failed fixture logs. Metadata preflight leaves authorization bindings
  null while receipts establish real binding hashes; synthetic continuation
  fixtures must model that distinction and actually mutate the prior floor.
- A proof fetch added after a canonical-history guard reopens the same race.
  After all meter/job/proof/pin reads, reconcile fresh canonical runs immediately
  before bridge, reservation and settlement appends; stale observed.runs is
  insufficient even when its five receipts and old ledger hashes are valid.
- Exercise the documented host command through the real serialization
  boundary. When prior authorization bindings intentionally stay null, select
  the verified embedded continuation URL by default; reject a conflicting
  optional CLI reference before locking or appending any campaign event.

## 2026-10-17 — External discovery progress cannot reset finite capture costs

When a verified discovery CSV is outside the fixed IWB seed, keep its input
SHA/task/namespace and checkpoint chain separate, including local zero genesis.
Keep the original workflow nonce family, history floor, first48h, global writer
lock and **all** actual spent counters shared. A new prefix or per-cohort-only
lock can hide earlier spending or permit overlapping reservations. A logical
empty genesis is not a physical Drive checkpoint: the first resume ID/SHA must
both be empty. Read-only validation must refuse a missing original recovery
receipt rather than recreate it. Current asset metadata/404 can support a
sanitized held state only on the narrow metered asset endpoint; auth/quota/network
failures cannot be converted into no-data or eligible history. Freeze a dated
market-cap input and reconcile actual source receipts before its later dispatch.

Independent A6 found three pre-deployment counterexamples: expiry must be
checked against the binding event's actual recorded clock before appending it;
a known completed run must still be imported/settled after expiry (while new
dispatch remains forbidden); and UUID syntax needs exact8-4-4-4-12 hexadecimal
positions rather than a permissive36-character hex/hyphen class. Keep expired
read-only accounting separate from renewed execution authorization.

A6 also reproduced a cross-namespace unknown-POST hole: releasing the original
global lock does not expose a pending cohort reservation to the next namespace
before Actions visibility. Keep a deterministic family reservation journal
under that same lock, outside the immutable17-event prefix. Write shared
RESERVED first, cohort RESERVED second, then POST. Reconcile all family nonces;
missing/orphan/partial or rolled-back registration cannot prove zero POST.
Settle cohort first, shared second, and close an interrupted shared settlement
only with the exact canonical receipt and already settled cohort record.

Hosted review also caught a terminal/recovery mismatch: generic HTTP_ERROR can
include a price404, and NETWORK can occur during asset identity precheck. The
minimal external path stops its entire epoch on every runtime failure and
accepts no legacy recovery flag. Known failed receipts still settle/account;
another attempt requires a separately reviewed A0 recovery contract. Do not
inherit legacy retry authority merely because it shares the same meter.

A6's next frozen-head check also removed the whole family registry while
preserving an uncertain cohort, then tried a different namespace. First registry
creation must check every deterministic `external-cohort-*` sibling under the
original budget parent, not only the incoming namespace. Any existing path is
a conservative blocker; loss of one prefix cannot authorize a fresh budget.

Hosted review found a first-registration proof race too: fetch one consent
snapshot for both the first family binding and its cohort binding. If an OWNER
comment changes between reads, the next canonical proof comparison must stop
before reserving, never combine an old family proof with a newer cohort proof.

The post-Ready hosted review found a relocation race: deterministic names alone
do not bind a registry to the original resolved budget root. Copying or renaming
the complete settled tree can create independent lock files while Actions history
is still unchanged. Persist and verify the normalized resolved original budget
and first cohort roots in the family binding; verify each current namespace path
too. An unchanged original tree remains resumable; relocated copies fail before
another reservation or POST. Preserve the pre-fix two-case failing fixture log.

For later epochs, canonical receipts and a shared journal cannot substitute for
the prior cohort's own complete binding/RESERVED/SETTLED chain. Verify every
earlier fixed-root journal without regenerating missing or truncated prefixes.
For a bounded invocation, count newly durable shared settlements from its entry
baseline. A resumed pending completion or cohort-to-family repair consumes one
batch; a watch and subsequent import must not count twice or trigger an extra POST.

Check a review finding against the called helper before changing policy: a
terminal receipt whose checkpoint hash equals its parent already returns that
parent before any log lookup. Independent AUTH/NETWORK worker-to-host closure
and duplicate-resume probes confirmed this unchanged-parent behavior; preserve
the disposition and avoid inventing a new checkpoint or recovery permission.

### 2026-10-17 — Preserve a partial cohort across a named Source revision

Actual external run39023083535 stopped at120/169 after24 newly verified names,
with a generic HTTP_ERROR and no status/request-phase detail. The120 names and
503006 raw+split rows remain valid private source bytes; the entire failed meter
is charged and settled. Do not infer an entitlement, quota, provider/Drive or
transient cause from the generic label, and do not blindly rerun the workflow.

The separately authorized correction uses one same-namespace auth revision:
reconstruct/hash-check the exact old auth, freeze both13-event raw prefixes,
append one typed recovery binding, retain the registry's original proof/root,
and verify one old→new canonical transition. The first new attempt is explicitly
bound to failed run/meter/CP120 and exactly8/max1; unknown POST consumes the
reservation and every new failure remains terminal. All spent costs and the
first48h survive source-pin changes. A later cohort must verify the revision
journal too. Deduplicate immutable fields rather than raising control-size caps.

Record only allowlisted HTTP status/category/phase/method/debit ordinal at the
transport boundary; never serialize URL/query/header/body/exception text. Legacy
receipt hashes stay untouched. Code/CI/A6 success and Draft preparation do not
authorize protected deployment or actual capture.

Independent A6 counterexamples tightened the portable worker boundary too: a
missing named failure must refuse before the meter, and first COMPLETE means
exactly120→128, not merely a delta of at most8. If diagnostic persistence fails,
raise only a fixed refusal with suppressed exception context; an active HTTPError
may otherwise leak a sensitive URL/reason through an unrelated journal error.
Codex also required max1 across restarts until the first recovery is fully
settled in both journals: importing or repairing that settlement consumes the
one batch, rather than allowing a second ordinary POST in the same invocation.

### 2026-10-17 — A Drive CREATE502 does not prove zero storage side effects

Actual run39032304843 failed at160/169 during DRIVE_CREATE/POST/HEADER_OPEN502.
Keep CP160 and all160/682614 accepted rows; settle its Provider11/Drive332 and
all transfer/storage/time, including the unconfirmed upload reservation.
Do not call it an Alpaca entitlement error or refund unknown storage.

A separately reviewed named9 revision must retain the old120→128 transition,
both old23/22 prefixes, all costs and original48h. Before provider or storage
writes, find both exact existing raw and normalized objects in only the failed
run's bounded owner-only window and verify complete semantics. Missing or
ambiguous normalized storage remains blocked, even after a long wait. Reuse
the original4 symbols' bytes/clocks and separately record new derivation code,
proof, run and time; do not relabel historical bytes as newly collected. Only
after CP164 readback may the original collector request the remaining5 names.
Ordinary source guards, no second retry, max1 and private/PIT limits remain.

Independent A6 reproduced a v3 prior-epoch guard race in normal/-O: reopening
the old-v2 journal fetched its proof again after the final canonical run read.
Pass the already verified epoch-proof snapshot into that last local guard;
missing old-v2 proof must refuse rather than fall back to remote I/O. Keep
the initial remote proof reads before later complete canonical reconciliation.

Hosted Codex then reproduced the missing active-proof selection at settlement:
the preserved v2 revision cannot serve as the new v3 frozen consent. Prefer
the active Drive revision in postwatch/import settlement and test the complete
host169 closure, restart without POST and interrupted family repair in both
modes, alongside the worker/collector boundary.

### 2026-10-18 — Diagnose object roles before interpreting an orphan failure

Run39058081878 charged no provider GET and preserved CP160, but its fixed
`EXTERNAL_ORPHAN_MISSING_OR_AMBIGUOUS` reason did not prove a missing gzip:
the same refusal covered count, role and size. Record a bounded, allowlisted
inventory before those checks. A private folder/time query may also contain
unrelated content-addressed JSONs; those are diagnostic context, not raw bars.
Keep IDs, arbitrary names/responses and credentials out of the public meter.

Gzip object identity and normalized-row identity are separate. Python's gzip
header can vary while rebuilt rows match. Reuse actual bytes only after full
ZIP, asset, normalized and parent-chain checks. Exact-name absence never proves
that an uncertain earlier POST had no side effect. A separately authorized,
normalized-only derivation must retain that uncertainty and all old costs,
record its own actual source/codec/hash/time and use one existing CREATE path.
Do not invent old collection/publication clocks or retry unknown writes.

Every named transition needs the active proof at common settlement and every
older proof in later cohort guards. Test whole-host closure, restart/import,
family repair, malformed/duplicate/paginated metadata, gzip-header drift,
unknown CREATE and CP164 readback failure. No last5 provider request is allowed
until independent CP164 closure. All fixtures remain synthetic and confer no
supplier rights, market-data coverage or Source/PIT eligibility.

The post-Ready639 review found three further boundaries: indexed normalized
objects may be older than the failed window, while original ZIPs may not;
existing/new mode and codec must agree in both directions; canonical reuse
reconciliation must reapply successful inventory closure and object hashes,
not accept a merely well-shaped diagnostic. Preserve actual older server times
without inventing collection/PIT clocks. No runtime or budget policy changes.

Independent A6 also reproduced null canonical evidence clocks being accepted
through `utc(None)`'s runtime-now default. Require actual timestamp strings at
inventory observation, reuse derivation and normalized creation/lookup before
parsing. Preserve the runtime clock helper and incomplete diagnostic-row schema;
never fill missing provenance with the verifier's current time.
The exact-head hosted review also required mode/clock binding to any normalized
inventory row: existing bytes cannot become a new derivation or acquire a
different server-created time during canonical reconciliation.
Canonical reconciliation must preserve live observation order too: inventory
observation precedes lookup in both existing and derived modes, and lookup
precedes derivation. An older object's creation clock is not an exemption for
chronologically conflicting new lookup evidence.
Exact-name fallback is not an escape from a complete inclusive-window inventory:
an existing object created in that window must appear in it. Anchor new inventory
observations to the actual canonical recovery run, rather than accepting a
self-consistent set of receipt clocks that all predate execution. Keep old object
creation separate; synthetic successful fixtures must model the same distinction.

### 2026-10-21 — Preserve gate-log bytes without exposing PR credentials

Source diagnostic39544804083 stopped with NAMED_READ_GATE_LOG before Drive
configuration and RuntimeMeter construction. Preserve its actual215 active job
seconds and one dispatch; an absent meter does not prove zero I/O or authorize
a rerun. The exact deployed call order and positive failure log establish the
pre-meter boundary. Original suppressed stderr remains unobserved. A later
Linux reproduction identified GitHub CLI2.102.0's terminal-escape output guard.

Feature-detect the escape flag and enable it only for a helper-owned private
temporary file. Keep original ANSI/BOM/UTF8 bytes and hashes for the genuine
gate parser, reject oversized output and use static safe errors. A process
timeout and bounded prefix reads are not a hard download or disk byte cap.

Do not pass repository read tokens to contributor-controlled PR code or make
future PR checks depend on expiring historical job logs. Retain one-time
observations separately and keep recurring PR checks mock-only. Complete
campaign history must remain in always-authenticated source code, including
legacy controls; revision-only changes must trigger the specialized checks.

PR660 records the transport correction and exact source/test evidence. Its
code/CI success does not settle the failed run, renew an execution window,
authorize another diagnostic, or establish174 new prices or PIT eligibility.

The follow-up accounting verifier must authenticate historical deployment bytes
separately from current local code. Keep raw BOM-inclusive failure-log hashes
distinct from decoded convenience copies. Compare fresh API security fields
with the retained job proof without depending on avatar or URL serialization.
The failed step's whole-second completion clock includes its final fractional
log second; use only that explicit precision bucket within the job bounds.
Record the observed215 seconds and one dispatch with a distinct idempotent cost
event, never a fabricated RuntimeMeter or permission to retry the failed read.

For a disjoint new cohort, prove the failed source's execution footprint from
the actual last verified checkpoint, meter and synchronous group/readback order.
Keep an uncertain POST charged/quarantined even when its possible symbols do not
overlap the new frozen input; disjointness is not proof of storage absence or
payload identity. A separate cohort needs its own actual authority/window and
checkpoint namespace while carrying all old costs and unresolved outcomes.

Legacy collector callbacks print private checkpoint references. Capture that
output privately and let the next metered worker resolve a content-addressed
checkpoint under the owner-only folder, rather than publishing the reference or
doing unmetered host reads. Preserve semantic readback and count no-data/held
separately from valid prices. Test full sequential batches and interrupted
settlement repair without dispatching an already completed batch again.
Keep adapter error names compatible with the existing meter's strict reason
schema; do not loosen that schema to fit a new route. Unknown exception text
must not reach a public meter, even when it contains only uppercase characters.

An independently reproduced expiry race remained after a successful remote
authority check: the final branch request could finish at expiry, then reserve
and dispatch a run outside its authorized window. Recheck the local clock after
that response and again immediately before POST, including after journal fsync.
Keep any already durable reservation visible when expiry stops the POST.
Do not combine an original account-evidence hash with a later execution grant's
reference. Preserve those lineages separately and keep supplier rights explicitly
unverified; an OWNER execution instruction is not a supplier rights certificate.


## 2026-10-21 RF-optional raw measurements

Explicit RF absence may permit a versioned raw research measurement while RF excess stays null. Partial status must not bypass caller capital/anchor checks or lose bound valuation provenance. Preserve OOS predecessor checks and COMPLETE-only package/publication admission; never turn absent RF into zero or a malformed RF object into absence.

### 2026-10-21 — Refresh current reuse bindings when NAV callers change

Actual E2 PR654 validation39474051977 passed234/235 registered programs; the
agent-board/manual fixture failed with catalog_dependency_changed for the
broker replay caller. The NAV, broker and weekly suites themselves passed.
Current-equivalent catalog bindings must track the exact changed broker/NAV/
weekly bytes as well as the new consumed contract. Reconcile only the six
affected entries, record the actual verification clock and current master
baseline, and retain original PR heads, historical classifications, constraints
and do-not-repeat references. This is byte consistency, not a new economic
approval or promotion of historical/SELECTIVE_PORT entries. Keep stale and
omitted-hash refusal tests, the valid real CLI control and strict verifier
functions; never bypass the dependency check to obtain green CI.

### 2026-10-21 — Keep Source identity separate from unrelated Main integration

Source662 collected96 frozen proxy-gap names in three actual successful runs,
then its whole-master guard correctly stopped on Main654's unrelated merge.
Preserve those prices, originalauth47db, Source662 proof, family86/cohort10,
CP96, exact spent resources and original24-hour expiry. Replacing the old auth,
replaying a completed workflow or silently pinning a new master is not recovery.

A separately reviewed Source adapter and immutable OWNER source-transition
grant can authenticate the historical Source separately from current local
code, then bind the new genuine protected publication and compatible runtime.
Freeze every file actually checked out by the credential-bearing workflow,
including preflight tests and seed, plus review guards and Git attributes.
Runtime7 hashes alone miss changes to executed pre-credential fixtures. Require
complete Git-tree evidence, protected descendant ancestry and actual GITHUB_SHA;
keep the original grant/account evidence and new Source proof in distinct fields.
Append no extra event into an existing reserved batch-index protocol. Bind the
transition in subsequent reservations/meters and keep the first96 byte prefix.
The actual repository recursive Git-tree response is over4MiB. Query only
non-recursive parent trees for the required paths, cache those directories
within the verification and reject truncated/duplicate/symlink entries. Do not
raise metadata limits or scan unrelated artifact trees to prove19 source pins.
Independent A6 found that pinning only root .gitattributes misses ancestor
attributes used from the Git index during sparse checkout. Freeze all six
root/ancestor attribute presence/content records, including absent files. The
same six cached parent trees close this gap without additional API calls.

## 2026-10-21 ER252 supplied-label H1 boundary

Rebase a prepared additive change only after verifying its consumed base blobs; a stale global master pin is not permission to overwrite current Main. The V2 252-session helper checks supplied realized labels with the actual NYSE calendar and the last completed U.S. session. It does not authenticate source/PIT, fit a model, produce expected returns, or authorize A5. Preserve V1 defaults and keep every valid-identity cohort row, including blocked lifecycle rows. A contract newly read by a registered proof must also enter the fixed A6 dependency inventory and its stale-byte/rebound-omission regression.

### 2026-10-21 — Supplied labels need cohort consistency and a real observation bound

PR653's trusted exact-head Codex review found three H1 gaps: conflicting SPY
returns passed independently within one feature date, untrimmed identifiers
escaped duplicate detection, and a caller's future decision time made future
labels appear mature. Validate the existing Candidate Registry identifier
grammar before deduplication, gather all benchmark values before admitting any
row, and bound the decision by one runtime UTC observation snapshot. Retain all
conflicting rows as blocked; historical as-of decisions remain supported.
Calendar tests freeze the runtime clock only as fixtures. No caller-supplied
observation clock, source/PIT authentication, model fit, ER or A5 authority is
introduced. Re-review the new exact head; the superseded review is not approval.

## 2026-10-20 - Keep invalid macro inputs out of portfolio inspection

- Validate every consumed price in MA/z-score windows: one earlier value in an
  incompatible unit can corrupt a finite final reducer and invent market risk.
- Replace the current blocked snapshot atomically before its independent dated
  archive; archive errors must not preserve an old GREEN current pointer.
- Missing/blocked/stale/future macro data never justify cached bull or neutral.
  Share the producer's numeric/session contract and stop before weight loading,
  composition and output. An explicit manual override remains unverified research.
- Keep Native validation HEAD fixed during each identity-bound build. A commit
  during B1 fixtures correctly raises code_identity_mutated_during_build; preserve
  that failed run and rerun frozen bytes rather than relaxing the identity guard.

## 2026-10-20 - Reuse registered smoke programs within frozen validation contracts

- Adding a runner entry changes the fixed Manual proof inventory and the P0-4
  protected publication bytes. A focused test passing alone does not verify
  those registration consumers. Inspect the actual terminal CI failures first.
- Run related consumer regressions through the existing registered macro smoke,
  retain every case and its standalone compatibility entry, and keep the runner
  byte-identical to the reviewed parent. Do not advance frozen verifier pins or
  weaken inventory checks to admit an incidental test-registration change.
- The new consumer runtime still needs its own separately reviewed fixed A6
  dependency pin. Registry count and a passing fixture do not bind an imported
  module that is absent from that inventory; keep proof acceptance pending.

## 2026-10-21 - Install the dependencies consumed by sparse history preflight

- The scheduled history workflow failed before Source/Drive access because its
  native offline regression imports PyYAML but the minimal install omitted it.
  Declare the actual tested PyYAML version in that existing install step; keep
  offline-before-credentials ordering, source gates, schedules and all policies.
- A green daily workflow can skip data work. Record actual executed steps and
  input/receipt/consumer evidence separately from run success. Do not fabricate
  a coverage receipt or silently fall back to old successful inputs.
- Preserve Native environment failures: Windows symlink privileges and POSIX
  mode checks need Linux evidence, not relaxed security assertions. Restore
  absent tracked sparse fixtures from their exact Git blob before revalidation.

### 2026-10-21 — Read the actual transport diagnostic and preserve partial capture

Price174 run39611877699 failed with zero new admitted rows but36 provider calls,
277 Drive calls and1024964B confirmed storage. Its meter explicitly records
DRIVE_METADATA GET/HEADER_OPEN HTTP500; a short public HTTP_ERROR line does not
justify reporting the status/category as unknown when the raw meter has them.
It also does not identify the exact object or establish Google's root cause.
Keep all567 actual job seconds, dispatch and costs in the original journals.

A failed metadata GET after storage is not permission to replay provider prices
or assume the saved object is a complete raw pack. Account for a bounded exact
window inventory and validate raw bytes, original clocks, normalized rows and
prior checkpoint before deriving a new receipt. Missing or ambiguous originals
remain blocked. Keep capture Source and current derivation Source distinct.
The old hardcoded orphan exception belongs to its original incident; add a
separate named proof rather than changing that exception's historical meaning.
Any retry must be limited to explicit idempotent metadata5xx GETs, debit every
attempt and retain the original deadline; never turn unknown POST into retry.

When rebasing a Source PR onto an unrelated protected Main merge, supply the
native committer identity on the rebase itself. Never publish after a failed
Git command: a stopped rebase can leave HEAD at the base with staged Source
changes. Verify successful completion, the expected attached branch, clean
status and exact scoped diff before pushing with an explicit remote-head lease.
Publishing the base can close the PR as empty; preserve/reapply its original
commits and reopen that same PR rather than replacing its review history.

### 2026-10-22 — Missing meter needs positive failure evidence and typed costs

Source665 recovery39659548948 failed in genuine GitHub log retrieval before
RuntimeMeter, with original stderr/HTTP cause unobserved. Preserve its missing
meter. Exact deployed code/import closures plus the original positive failure
log prove only Source-controlled provider/Drive I/O zero; artifact absence is
not zero-cost proof. Retain actual261 job seconds and one dispatch separately
from five existing meter receipts, immutable reservations, CP128 and old costs.

Authenticate an old protected Source independently of new local bytes. Close
the exact refusal once through typed journal counterparts; a partial durable
write must repair idempotently. A current protected publication and fresh
immutable OWNER rebind must separately authorize continuation, binding actual
closure hashes without resetting the original expiry or resource ceilings.

For bounded CLI log retrieval, include feature detection, file-open latency,
backoff and every subprocess in one monotonic deadline. Recompute immediately
before spawn; prefer explicit auth/encoding/size failures over unknown-exit
retry. Emit only safe reason/count/hash diagnostics, and preserve the original
Refused code if even the diagnostic sink fails. Successful mock retries do not
identify the actual old transport cause or prove operational capture readiness.

### 2026-10-24 — Reuse Main H1 against the integrated component Reader

An old clean checkout alone does not transfer ownership. Canonical owner release
comments plus fresh checkpoint/status/lease and remote-head checks supported
A0's explicit sequential reassignment. Preserve the original c0146 checkout,
49 test ASTs and oracle; reconstruct its causal delta on current master and
reuse the pinned remaining patch, rather than merging an old branch stack.
Deduplicate instrument IDs before component requests while retaining each
subject/benchmark role check. An absent optional benchmark must reach the
Reader's local refusal; hash/clock/identity/resource/Lake errors remain global.
Explicit component windows must preserve the retained consecutive-suffix OBV
anchor; reducing to481 rows silently changes a level metric. Synthetic Native
parity and optional refusal prove integration code, not actual Source generation,
research-reference ACK, economic admission or portfolio authority.

The first Main H1 preflight hit a sparse-checkout dependency omission before
arithmetic: aggressive/signals_technical.py was not materialized. Preserve the
failed log and expose the unchanged existing helper through sparse settings;
do not replace the shared arithmetic or alter assertions to fix the environment.

An independent exact83 audit found that Reader-global price guards did not
cover a later consumer identity-proof read: the optional benchmark catch
swallowed proof HASH_MISMATCH and FEATURE_IDENTITY_CLOCK into partial features.
The same defect affected a RAW proof read. Preserve the old passing logs as
limited evidence, add failing-before regressions, and carry proof integrity and
original clock failures through the global refusal marker. Keep verified
optional role/price/coverage refusals local; do not globalize every exception.

The first correction d9b13be1 failed the unchanged original QQQ/Composite test:
putting source-field comparisons inside the global proof guard erased valid SPY
RS. Preserve that failed64-case Native log, move only proof object/schema/hash
and original effective/aware clocks across the global boundary, and keep the
original source-field/role compatibility checks local. Do not alter original
assertions or treat a focused counterexample PASS as the full regression PASS.

An unchanged helper's1MiB SHA read raised MemoryError during d9 independent
optimized QA and268 direct optimized Native. Preserve both failures separately
from product assertions. A same26864-case retry passed with unchanged gates;
external sampling saw minimum free commit2.51GB and peak process private111MB.
Post-failure host commit was about95%; the failed instant was not sampled, so
the transient cause remains unconfirmed. Keep heavy Native and independent QA
sequential, record runtime/head and memory evidence, and revalidate the final
head; neither retry success nor high host commit alone diagnoses the cause.

### 2026-10-24 - Bind a selected archive to its own original run, not a later root

A cumulative capture index identifies retained coverage but does not locate a
selected raw/normalized/receipt group. Exact-ref metadata reuse established MU
and NVDA as5/7-link ancestors of their original finalized32-name run. A later
campaign root and its last group were the wrong anchors. Keep actual group
mapping separate from price recomputation, supplier rights and consumer ACK.

Reuse the existing capture membership rules and pure external logical-genesis
helper inside the reviewed preparation adapter. Trace exact hash/size/ID links
only to the selected group, check own-run parent/count boundaries and all
examined/completed/held/no-data transitions, and read no sibling price payloads.
The existing32-proof/4MiB-each/16MiB-total ceilings include path/parent metadata.
Rehashed counterexamples must still reject omitted nodes and shortcuts; a test
that changes a node but leaves stale parent hashes proves only hash refusal.

An initial external cohort has a logical genesis and a null first previous link,
not a stored empty Drive object. A legacy initial16 capture needs its own actual
execution evidence; a later preflight or a newer code pin cannot supply it.
Rights/identity/CA/clocks remain independent of this lineage correction, and
synthetic trust tests do not create an actual authenticated Source generation.

Independent static A6 found the original parent ID was not compared with visited
final/path IDs. Hash/count checks alone did not reject one immutable ID claiming
two bodies when the selected group followed an earlier unvisited group. Keep
parent-ID alias checks separate from path-cycle checks so a legitimate exact
selected-previous==parent boundary is still accepted; cover all three alias forms.

The first registered203 run correctly blocked an older orphan fixture earlier at
the new parent-ID guard. Preserve that failed receipt and give the orphan its own
distinct ID to test the intended missing-link boundary, rather than accepting
multiple rejection codes or weakening either production guard.

### 2026-10-24 - Preserve transport integrity across optional Reader boundaries

Post-Ready Hosted review found exact owner readback corruption was raised as
BindingError(ValueError), then translated by the Reader into ARCHIVE_UNAVAILABLE.
An optional sibling could therefore be dropped while other components succeeded.
The failing-before five-method integration run retained16 failed subcases;
plain transport already rejected the same-size corrupt bytes as HASH_MISMATCH.

Use the existing Reader ContractError for exact readback size/type and hash
failures, and preserve it before the broad OSError/ValueError availability catch.
Changing only the transport exception is insufficient because ContractError is
also a ValueError. Keep ordinary unavailable-storage refusals local for optional
components and fatal for required ones. Do not remove standalone byte checks,
globalize all availability errors, or bypass the Reader with a custom exception.

The first corrected focused run retained two new reference-size fixture failures:
lowering the declared read limit truncated fake bytes to that size, correctly
reaching HASH_MISMATCH. Declare one extra byte instead to isolate size refusal
without truncation; keep the exact OBJECT_SIZE assertion and production checks.
### 2026-10-24 — 13F storage must bind comparison operands and failed attempts

A parser's `raw_sha256` can identify universal-newline text rather than physical
XML bytes. Preserve both hashes and reparse the originals before trusting a
resealed table/checkpoint. An empty report needs explicit parse proof; an absent
holdings group is not an empty report. Additive amendments and removals need
both current and retained/prior constituent originals, including denominator
evidence. Incremental input must preserve its full verified prefix; missing
history or a changed map/code context must refuse rather than silently reset.

Independent A6 found that a type-only amendment cover could belong to another
manager or period, and that a CLI missing argument could leave old current
success intact. Bind cover filer/period/form/flag plus physical hash; invalidate
only an explicitly named owned store under its own lock. Preserve unowned paths
and another writer's lock. Regressions seed prior success before refusal, and
exercise real serialization/readback in both normal and optimized Python modes.
Fixture check times must precede source generation and decision times; the
first no-new fixture violated this order and was corrected without weakening
the clock guard. Current selected-source storage remains separate from
due-quarter coverage, mapping completeness, fund NAV ranking and system intake.

Native concurrent CLI checks can exhaust OpenBLAS allocation before reaching
application code. Preserve the failed child stderr and rerun the same complete
matrix with explicit BLAS/OpenMP thread ceilings; do not weaken assertions or
report the first attempt as passing. A partial-clone push can also fail with
lazy fetch disabled despite a clean local tree. Allow the existing Git promisor
to retrieve missing objects for that same ordinary fast-forward push; verify
the exact remote head afterwards without substituting a new checkout.

Preserving the last complete snapshot alone is insufficient after a known
incomplete revision. Independent A6 reproduced A10 original, A20 plus an unmapped
constituent in a restatement, then A15 next quarter incorrectly becoming +5.
It also reproduced a later additive report dropping an unresolved earlier
addition yet restoring a complete denominator. Retain the original for audit,
track unresolved revisions separately, and block comparison/additive recovery
until a full verified restatement replaces the period. Bind blocker accessions
as evidence; fixtures must test both refusal and full-restatement recovery.
The existing 33-method consumer suite also caught an overbroad first barrier
that let wrong-parent revisions invalidate an accepted root. Preserve that
negative-case assertion: only lineage-verified incomplete revisions establish
barriers; unlinked review evidence cannot poison accepted comparison state.

Hosted review of SEC PR669 at `42581341` found two additional timeline defects,
independently reproduced in normal and optimized Python with genuine offline
Source serializers and stored readback. Latest-filing presence plus paired-table
parity cannot detect a middle amendment omitted from both tables before the
first commit. Require every observed 13F inside the selected acceptance interval;
retain the separate committed-prefix guard. Also keep verified original identity
apart from complete comparison snapshots: a full same-root RESTATEMENT can
recover an unmapped original, while additive, unknown and wrong-parent reports
cannot. Regressions must distinguish correct -5 after full recovery from the
former null delta and must reject the omitted-amendment false +5. Follow-up
validation uses synthetic stores and immutable prior actual receipts; no fresh
provider calls or actual-store publications are implied by this code repair.

### 2026-10-24 - Reconcile SEC causal scope on the integrated Main base

Whole SEC PR35 and its latest six-path correction are different reuse scopes.
Carry the validated causal implementation without dropping its prerequisite
Form345/intake helpers. Preserve current historical Reader/CRLF positives and
SEC/A3 immutable historical positives together; textual union alone can leave
an empty duplicate helper header. Keep all original test ASTs and hash pins,
and defer current-head execution claims until the final base and GO.

### 2026-10-24 - Verify the existing Native runtime before SEC regression runs

The system Python3.12 launcher lacked pandas and stopped before any SEC test.
Preserve that import failure separately from product assertions. Reuse the
existing Windows research venv after verifying pandas and pyarrow imports;
record its exact executable and versions, then run the full sequential matrix.
A missing Git author identity is likewise a local preparation failure: reuse
the existing Codex identity per command without changing global configuration.

### 2026-10-24 - Preserve SEC source receipts and reject false current success

Hosted review of SEC669 at `9cc35518` found three P2 defects, independently
reproduced in normal and optimized Python before repair. The index glob
`sec_filings_index.*` omits `sec_filings_index_summary.json`; explicitly retain
that source-check receipt in both raw/diagnostic persistence and Actions artifacts,
without changing the separate success-gated accepted-analysis publication.
An empty checked Source bundle can still become stale: CLI success must follow
current eligibility, not only the no-new-filings label. Amendment parents must
match underlying Form3/4/5 as well as issuer/security and original submission
date, including stored lineage on replay. Wrong-family refusal must preserve
the committed Registry manifest while invalidating current-attempt success.
Filesystem restoration, frozen-clock CLI and cross-form controls are synthetic
regressions; they do not imply a fresh actual Source check or data admission.

### 2026-10-24 - Current SEC intake must age Source checks against execution UTC

Hosted review of SEC669 at `fc6852b9` found that a backdated decision revived
four-day-expired empty and nonempty ownership generations. Independent A6
reproduced CLI/API creation and replay in normal and optimized Python before
repair. Retain decision-relative provenance/PIT validation and also evaluate
the same immutable receipt against the captured actual execution UTC before
any current request or replay. Reuse the existing exact 36-hour boundary:
the check is stale at 36 hours, not only after it. Do not refresh original
Source clocks or grant current storage through a historical caller switch.
Historical hash readback remains separate and cannot promote a failed attempt.
Fixed-date synthetic positives must declare an execution-clock fixture; preserve
their original assertions and add counterexamples with actual time later than
both Source and decision. This clock fixture is test-only and grants no actual
data admission. Legacy custody pins must be read from their owning receipt,
rather than assuming every later acquisition receipt copied all older fields.

### 2026-10-22 — Discovery selection is not source authentication or dispatch

Reuse the A2 schema/parser and raw source-graph validator for a bounded
US/KR supplied-byte selection proposal. Bind the original publication and URL
to the selected primary source; retain leading-zero KR tickers, issuer/security
life intervals, exact evidence hashes and existing active caps. A V1/V2 label,
coherent identity bytes or materiality rationale is not authenticated admission.
All candidates keep identity/source authentication NOT_VERIFIED, A1 requests0,
dispatch0 and economic/consumer authority closed until the separate A0 adapter.

Deduplicate by security, issuer, family, primary raw hash and normalized public
clock. Reordering input can preserve the same candidate/dedup result while its
exact input-byte SHA changes; never change the source digest to fit an equality
test. Prior request keys and Registry rows are supplied context, not durable
completion. Register these regressions through the existing Control Plane
caller, preserving every old case and the frozen runner program inventory.

The sparse Source Python environment initially lacked the repository-required
jsonschema/referencing dependencies. Install the existing requirements range
before Native checks; an import failure is not a failed event-validation case.
Keep named price174/993 seed, dates, meter and checkpoints outside this adapter.

Independent A6's negative witnesses found that empty URL userinfo passes a
truthiness test and that a valid/unknown mixed pillar list passes a mere
intersection check. Reject userinfo by presence (including empty values),
reject backslashes and preserve the existing canonical-pillar subset rule.
Keep the prior finding head distinct from the corrected frozen-head evidence.

### 2026-10-23 — Route price-gap preparation through the existing A0 identity

Derive OHLCV proposals only from the hash/time-checked A1 source_inventory and
its bounded child references; replay original Stage2 inputs instead of trusting
a worker's candidate/coverage booleans. Put the derived payload in the existing
A1 task identity parameters so its contents change the existing task key and
V2 completion binding. Reserve that parameter against caller injection, keep
the A1/A2 DAG and global dispatch=false, and make this path dispatch-ineligible.

Rebuild retained prices using the unchanged Source raw/split archive verifier.
Missing Open stays missing. A complete covered prefix supports incremental-only;
internal holes require backfill. Verified no-bars remains NO_DATA without a new
request. UNKNOWN is not absent; a KR close proxy is not US raw/split coverage.
Catalog/calendar/policy assertions and matching hashes are not authenticated
rights, PIT, corporate actions, membership or capture permission. Keep all
consumer/collection authority closed and old campaign budgets/journals intact.

An invalid source_inventory produces the existing BLOCKED diagnostic A1 packet,
not necessarily an empty queue. Verify that the previous derived requests are
revoked and dispatch stays false; do not change the existing failure semantics
to satisfy an empty-list fixture assertion.

Independent A6's Stage3 witnesses also require a receipt's as-of/end to stay
inside the decision cutoff even when raw/normalized reconstruction succeeds.
Reject no-bars windows that contradict any retained price row in the same
lineage. Cap child bytes before hashing or reading the entire file; consume the
same capped snapshot whose hash and descriptor clocks were checked.

### 2026-10-23 — Connect observed research state without inventing registration

The incumbent SEC Main already stores pending MU filing requests. Reuse its
manifest/artifacts read-only instead of building another Registry. A stored
pending/V0 record is not an accepted current candidate or a V1/V2 material event.
Match explicit issuer/security keys when supplied; a ticker-only match stays
unverified. Price-inventory/checkpoint presence is not row coverage (completed
can mean no bars), and absence is only within the inspected scope. Keep those
observations distinct from DATA_READY, collection need and Source/PIT admission.
Preserve original clocks when refreshing transport. Bind lookup/actual event
inputs to the existing A0 task identity, revoke old proposals on failed refresh,
and leave missing news-export input BLOCKED rather than claiming an automated
ChatGPT report connection. Never overwrite another pending A1 request to connect.
Preserve the A3 reference's declared status (missing stays UNKNOWN), rather than
hardcoding pending from record presence. A supplied issuer conflict must fail
even when the security ID is null; ticker-only lookup never repairs that conflict.
Independent A6 also requires the lookup's sealed MemoryArtifacts guard before
any resolver call. Check every explicit input, including subjects and canonical
intake, against output aliases before revoking old output files; fail-closed
revocation must never delete or overwrite an aliased source input.
An existing cache file can be a hard link without being a symlink. Never open
content-addressed cache objects for truncation: reuse only byte-identical files
or create exclusively; a conflicting object stays blocked and original-safe.
Shared ChatGPT report text is an unadmitted handoff, not publisher raw bytes or
an authenticated V2 event. Keep excerpt/export hashes and claimed timestamps
separate, bind references in the existing A0 transport and mark future automatic
delivery NOT_CONNECTED until a real producer/export path has been verified.
The optional Stage3 transport importer must verify the bounded captured bytes
and descriptor clocks directly; calling the generic file-hash verifier after a
capped read reopens the file without that cap and loses same-snapshot binding.

### 2026-10-23 — Validate referenced paths before revocation; preserve A6 closure

A Stage3 inventory outside a scratch output can still name an original child
inside it. Check its complete bounded path set before unlinking reports, then
reuse that captured inventory. For relocated canonical A6 intake, copy immutable
bundle bytes and the known nested bundle closure at original relative paths;
content-addressing only top-level inputs loses descriptor consistency. Use an
input-identity scratch namespace, bounded hash/clock reads and path/prefix/metadata
collision refusal. Stage evidence only after the full closure passes. A valid A6
READY proposal is not an executed job or newly enabled specialist dispatch.
Independent A6 also found post-read count/byte checks could consume a129th
descriptor or oversized final read before refusal. Reserve counts before I/O
and pass the remaining byte budget into the bounded read itself; test actual
read calls rather than checking only the final refusal/status.
Fresh Hosted review also found acquisition/parse failures could precede current
proposal revocation. Unknown inventory children make catch-and-unlink unsafe.
An exclusively created scratch failure marker blocks connect while preserving
all prior/source bytes; only a complete, validated refresh clears a recognized,
unchanged marker. Treat this marker as invalidation, never Source admission.
Invalidate independently of old proposal publication safety: a hardlinked prior
output must not prevent creation of the blocking marker. Preserve the supplied
root symlink check and marker link guards; check other output paths only after
the marker is held, leaving aliased bytes intact on failure.
An unused marker.tmp is another publication path, not part of exclusive marker
creation: its hardlink must not prevent invalidation either.

### 2026-10-23 — Scope no-data to the target; honor artifact-specific entry caps

Unrelated archived bars before/after a fully verified empty requested window
must not create a redundant backfill proposal. Use the already validated target
session coverage; keep identity/basis/cutoff and contradictory no-data guards.
The shared decoder's1,000-entry default can reject an otherwise supported
1,001-row inventory/checkpoint before its own declared limits run. Pass only
the existing artifact-specific10,000/1,500 entry bounds, preserving global byte,
token/depth/count budgets. Ten-field10,000-row data still exceeds50,000 tokens;
do not raise that budget to make a logical entry ceiling practically reachable.
For synthetic archive tests, derive asof via the existing Source mapping_asof
contract when changing end-exclusive; a mismatched fixture clock proves archive
refusal, not the target-window defect. Preserve that initial fixture failure
separately from the corrected old-code reproduction and final passes.
Fresh review also exposed that requiring one full-window empty receipt loses
equivalent proof split across archives. Check the union of verified empty
intervals against every requested session; adjacent/overlapping/reordered proof
must agree, while a requested-session gap remains incomplete. Preserve the
old71 split-window failure independently and never mark it A6 clean.

### 2026-10-24 — Preserve protected SEC freshness when reconnecting Source proposals

Reconstruct the existing13-path Source capability on protected b18, keeping the
current ledger rather than copying its older whole-file version. Check actual
upstream overlaps; in this integration only the shared ledger overlapped. Use
protected Main factories/parser with temporary synthetic stores to prove pending
FILING/V0, hash/identity/clock refusal, replay identity and amendment family/parent
lineage. Historical readback never grants current freshness or OHLCV eligibility.
The first coupled fixture retained an orphan old origin and was correctly refused;
remove only that synthetic origin, retain the failing log and original assertions.
Do not promote historical MU proof or supplier rights from these offline tests.

### 2026-10-25 — Separate examined empty prices from fetch work; retain completions

Hosted1bb review exposed two missing boundaries despite scoped passing QA.
Verified empty sessions remain missing prices, but must not generate new ranges
or provider estimates, including mixed archives and empties between real gaps.
Fully examined mixed windows stay BLOCKED, with no fabricated complete coverage.

Relocating requests also requires their valid standalone completion outputs.
Use the incumbent full V2 schema and public completion planner on a disposable,
bounded captured-byte view before publication. A receipt's claimed key/status
is not enough. Preserve output clocks/paths/hashes and the planner's existing
old-key/unrequested-history behavior without fetching irrelevant outputs. Reject
invalid applicable proof and aliases; reserve count/remaining bytes before reads.
Preflight every existing destination before writing any evidence child; preserve
conflicting originals. A scratch validation view is not a canonical store.

The old two real assertion failures were retained. A first code-byte provenance
comparison encountered Windows CRLF versus Git LF, so the discriminators were
also executed against immutable canonical1bb modules outside Source. No private
evidence normalization or production overwrite was used for that reproduction.


## 2026-10-25 — Validate registered long-history tests in their actual sparse tree

The original786 workflow offline command fails at load_tests before Source or
Drive access: the registered BindingTest module and its helper/runtime imports
are outside the18-file checkout. Add the existing dependency closure to both
sparse paths and push filters; importing a helper does not register its unrelated
campaign tests. Preserve all original registered methods, package pins, the
event_name!=push producer guard, single-writer scope and schedules.

The new regression copies only declared paths into an isolated tree, loads all
three existing suites without executing itself recursively, and rejects direct
Binding, transitive capture-module and push-filter omissions. A complete local
checkout or inherited repository PYTHONPATH cannot certify this workflow. Run
the unchanged three commands there under normal/-O with network denied. Package
bootstrap, when explicitly authorized, is separate test-only setup with its own
request/byte/wheel hashes; it is never a provider/Drive collection or data receipt.
This H1 repair cannot establish g29 execution completion, original source clocks,
rights, PIT, consumer admission or automatic operation.

Windows Native must retain the existing macro-cycle0600-vs0666 failure; it is
not a pass or a new skip. Under A0's explicit substitute proof, the new regression
also runs that unchanged17-case command in its isolated tree only on POSIX,
with network denial and an exit diagnostic. Linux current-HEAD CI must witness
this actual branch before closing the POSIX proof; the three original commands
and their permission assertion remain unchanged.

## 2026-10-25 — Preserve the original envelope while declaring a bounded private view

An exact factor mismatch outside a declared view must remain a full-span
refusal, not trigger a tolerance or automatic shortening. Verify the complete
original archive before selecting every member's identical NYSE grid. Retain
original/selected/excluded hashes, counts and an explicit new anchor; no old
lifetime or economic result follows from a smaller compatible window.

The Feature consumer pairs RAW/SPLIT by real original receipt/run/raw references.
Keep the verified capture receipt as an explicitly documented common origin only
for the opt-in view, and preserve both distinct basis derivations independently.
Typed identity plus halt/volume proof must retain actual source bytes, effective
windows and aware clocks. Missing status never becomes an empty halt list.
A point asset response may contain a real provider ID without proving historical
identity, halts, volume semantics, supplier retention or current admission.

The first new regression exposed an import-boundary mistake: the legacy guard
imports its calendar locally. Import the same existing calendar package in the
new helper; keep unavailable calendars fail closed. A subsequent new assertion
expected a list from the unchanged immutable Reader receipt; retain its actual
tuple contract instead. Preserve both failed logs and every original assertion.
Use external pinned consumer execution for cross-edge proof rather than adding
heavy Main imports to Source's sparse workflow.

Root static review of E0 found that its new path still required excluded-period
identity/lifecycle/factors. Keep complete original-byte/schema/date/membership
verification, while requiring technical eligibility only for the explicit consumed
grid. Never fill unknown old factors or extend a truthful identity window to make
a private view pass. Preserve E0 results separately and revalidate the new HEAD.

## 2026-10-25 — Keep provider-close research separate from physical halt status

A nonzero provider daily bar can support a limited archival price policy without
proving no physical halt. Do not put that witness into legacy COMPLETE/list
fields: they control suspension refusal and whole-date/suffix exclusion. Use a
distinct reviewed type, external trust plus independent expected pin, exact
source/basis/window/clock bindings and physical UNKNOWN. Keep supplied positive
physical facts and their effects in both routes. Hash or consumer name alone
is not reviewer authentication; false output flags are not universal authority.

Use small synthetic Source-to-actual-Reader/Feature cases under normal and -O.
Code acceptance is separate from real generation/MU/store execution and actual
Registry/A3 context. Keep Source's registered tests free of heavy Main imports;
the finite external cross-edge runs the existing calculator without new engines
or a657-session replay. Preserve original methods and assertions.

Native setup failures precede product validation: this Main's partial clone
needed a bounded current-master fetch after ordinary fetch hit missing objects,
and sparse checkout omitted existing source-revision and calculator helpers.
Preserve failed receipts, materialize unchanged dependencies, and verify exact
base/tree/clean scope. Windows subprocess audit supplies a command-line string;
allow only the intended read-only git metadata command rather than treating it
as an arbitrary child or disabling the synthetic network/store guard.

Final self-review reproduced a forged qualified TOTAL_RETURN basis escaping as
KeyError before useful output. Check membership in the qualification's existing
RAW/SPLIT basis map before indexing; preserve unrestricted legacy basis support
and assert the finite scoped refusal through the actual Reader, including -O.

## 2026-10-25 — Batch authoritative close checks within one research invocation

Repeated NYSE schedule construction is a static performance candidate, not a
measured fraction of a real run. Reuse Source's authoritative range pattern
with its bounded calendar envelope inside each Reader call and Feature snapshot.
Keep row checks in their original order, including optional components' global
schema/identity/clock failures. Missing dates, unsupported/oversized ranges and
batch failures must reach the original finite lookup; no alternate calendar,
global cache, smaller history or new eligibility policy follows from batching.

Compare exact Reader rows/files/receipt bytes under both lookup strategies at
the same loaded code pin. Across code revisions, reader_code_sha256 and dependent
receipt/Feature hashes must change honestly. Preserve fixed calculator/Decimal
AST and existing assertions. Small synthetic normal/-O parity and schedule counts
do not establish actual runtime speedup, source admission or economic benefit.
The completed 534.031301-second actual MU baseline and its outputs are historical
evidence only; this implementation does not replay it or call Source.prepare.

Initial new test expectations incorrectly called 2026-07-02 an early close and
omitted the unchanged fixed calculator's grid schedule. Both old/new strategies
agreed: the authoritative close is 20 UTC; November 27 supplies the actual early
close case. Preserve the failed log, correct these new expectations, and count
the existing calculator schedule in the full snapshot observation.

## 2026-10-25 — Preserve the original calendar authority before research batching

PR676 at0232 passed focused parity tests but failed the unchanged registered
Reader backtest calendar-unavailable oracle in CI40158081232 attempt1. Direct
range lookup had bypassed latest_completed_close. This is a deterministic
product regression: preserving original test AST without executing the full
registered Reader/Source family did not establish compatibility. The same
original test was reproduced failing locally before the repair; do not weaken
that oracle or relabel the failure as environment/flakiness/review paperwork.

Restrict the optimization to explicit research. Training/backtest/discovery
retain the original per-date authority, including a failure on a later date.
The research range is lazy: the first actual session must pass _session_close
at the existing row boundary, and its close must agree with the range before
reuse. An anchor mismatch or range failure retains original finite lookups.
Include-time metadata does no calendar work. Keep schema/identity/clock failures
ahead of that first anchor, with no persistent cache or altered public API.

The necessary authority anchors increase the new synthetic schedule counts:
Reader3→2 and Feature conservative21→8, including existing calculator work.
These corrected new expectations preserve every protected original assertion.
Re-run the unchanged failed case, the full registered family and focused normal/-O
parity on the new exact HEAD. Actual Source preparation, MU/Feature execution,
collection, current tail repair and economic/portfolio work remain separate.

The first complete Windows run preserved that repaired original oracle but
failed sparse import because the Source runtime lacks SciPy. Preserve its239-case
failure receipt. Reuse already installed pinned test packages in an isolated
validation environment, without overwriting either owner environment, downloading
packages or adding skips. Retain PyArrow and the existing six Linux-only skips;
Linux native resource coverage still requires the new GitHub CI head.


### 2026-10-25 — Fixed SPY canonical census includes a historical validation stub

The actual pre-capture gate stopped with SPY665_UNKNOWN_DISPATCH before any WorkJournal, provider/Drive I/O or dispatch. The complete historical census includes push39388523155/#98 at284abcb6, outside the39 capture/native dispatches. Its immutable workflow blob93a38491a0180e0ba2b99e3a6086fc79c741c76e (SHA256464ef675a92be21267f8d4663c45ca76c0cc80a4e76e8178241e8626dc83ae68) has invalid YAML and a capture condition restricted to workflow_dispatch on master. Canonical jobs are exactly two runnerless, step-free review checks118514193309/118514203527, not collection jobs. Recognize only that exact immutable run and recheck both exact job identities, clocks and absent execution resources on every observation. Unknown push/dispatch, replay, changed metadata, added steps/jobs or a runner still fail closed. Preserve the original39-row parent,104 journal prefix,40-dispatch limit, charged costs and unknown platform costs; absence of artifacts or logs is not zero-spend evidence.

Separately, the Windows read-only owner lookup initially failed DNS because a minimal rclone child environment omitted SystemRoot/WINDIR. Restore only those OS fields in the local T0 helper; do not modify worker authentication or Source gates. Current original-owner hash matched after the fix. Old nullable owner authorization and new explicit-owner input are distinct contracts. No collection success follows from prepared input or a posted but unexecuted grant.

### 2026-10-25 — Actual SPY Arca identity and completed research sessions

Actual SPY665 capture40183239445 on protectede5de29de returned provider exchange ARCA. Preserve its MIC ARCX rather than relabel it XNYS. The existing Source identity scope excluded ARCX, and standalone Reader research treated that venue as unscheduled. Accept ARCX in Source preparation and apply the existing NYSE completed-session checks to research/discovery with the exact New York timezone/calendar. Preserve the original training/backtest venue support, PIT_PROXY restrictions, rights, physical-halt unknowns and false economic/selector authority. Test original-byte reconstruction separately from Source preparation and consumer ACK; no new collection or dividend/total-return claim follows from this H1.

Exact02d2 general CI40184822034 passed234/235 but exposed one stale Feature test oracle: an ARCX benchmark row available before close now reaches Reader's PRE_CLOSE_AVAILABLE_FROM before Feature's older local check. Clock provenance errors remain global even for optional benchmarks; only ordinary optional absence/data refusal is local. Strengthen the existing cross-edge test to require the global refusal, preserving product guards and the separate valid/absent optional-benchmark tests. Source/Reader-only Native coverage did not cover this Main oracle; include the existing68-case Feature suite in this causal validation. Preserve the original failing CI and require fresh exact-head review/checks after the test correction.

### 2026-10-24 — Locate retained prices before refreshing a separate cache

The existing820-key owner inventory (Alpaca776/Twelve312/overlap268) is a
retained-price locator, not current freshness, identity or rights admission.
A separate scheduled80-symbol yfinance cache can be green while most private
Source histories are not updated. Publish sanitized source/receipt references,
reuse exact original raw/split bytes, and preserve original clocks and budgets.
Drive search can return0 for existing objects; inspect the grounded folder
before claiming absence. Never turn historical counts into a new current audit.

The human revised removal handling to FOCUS -> WATCH -> FOCUS: retain price
tracking and history on removal, and reuse it on re-entry. Bind revisions to
exact previous config bytes, stable events and A0 references; reject watch
drops, duplicate targets and silent ticker remaps. A calendar-based preparation
artifact and GitHub schedule are not an active price collector, authenticated
A0 acceptance or supplier-retention proof. Keep these states explicit.

Keep the private Source offline regression job standard-library-only: it uses
a sparse checkout without the calendar dependencies. Register the managed
roster/calendar cases through the existing full A0 contract test entry instead
of introducing an import dependency into that isolated Source job. Initial
concurrent broad Native attempts ended with explicit OpenBLAS allocation errors;
they are not PASS. Retain those logs, bound local BLAS threads and validate
serially without suppressing any assertions. The bounded20-second diagnostic
interrupted calendar initialization; focused20 cases had independently passed
normal/-O before that diagnostic, so it is not proof of a provider timeout.

The first full A0 run found47 missing-schema setup errors in the existing
sparse Source checkout, not failing roster assertions. Materialize only its
known tracked control-plane contracts from the exact base and retain their
hashes/original sparse flags; remove those owned temporary copies after QA.

A0 tests also invoke nested git commands; pass safe.directory only in the test
process environment rather than changing global trust. Preflight every exact
reuse_candidates path in its existing contract: a sparse absent decisions.py
is not a functional A0 failure. Preserve those setup failures separately from
the final materialized, process-scoped validation.

A public inventory bound by its exact byte hash must survive checkout line
conversion. Pin LF for the new inventory/current policy and disable text
conversion for archived policies; test actual git attributes so Windows CRLF
cannot make an unchanged managed policy refuse its inventory/parent proof.

### 2026-10-24 - Separate an implemented refresh adapter from actual activation

The human asked to continue automatic updates while explicitly confirming no
new account-rights evidence. Implement the guarded runtime in the existing daily
workflow, but keep policy/variable/control disabled and WAIT_OWNER_EVIDENCE.
Reuse the existing capture, immutable writes and RuntimeMeter; do not reset old
budgets, invent a standing numeric grant or claim fixture capture as actual data.
Reserve every finite execution slot including setup/publication time and unknown
attempts. Require original private source bytes, immutable owner scope, protected
deployment, a linked durable reservation and final meter before continuation.
FOCUS and WATCH both track; a last-day bar cannot hide earlier session gaps.

Hosted review found an archived-parent overwrite when malformed inventory failed
before parent-path registration. Protect the entire policy-history namespace
before either success or failure output; also reject runtime meter/input aliases
before meter construction. The first new Native fixture failed only on Windows
cp949 decoding of a UTF-8 workflow; specify UTF-8 explicitly, retain the failure,
and rerun without relaxing assertions. The separate Source offline suite and
original campaign/controller files remain unchanged.

Exact-head review then found ordinary holiday successes lacked resumable
no-capture proof, and already-current bootstrap names could starve an unvisited
tail. Write a typed pre-credential calendar outcome and authenticate it on the
next run; persist reused cutoffs alongside new coverage. Independent A6 also
proved shared concurrency alone cannot account for intervening legacy Source
costs. Fence the complete bounded run/attempt prefix, including older reruns;
any change requires cost reconciliation. None of these fixture corrections
establish supplier rights or approve activation.

### 2026-10-26 - Reconcile managed refresh on the deployed research path

Retained 820-ticker history and PR671 already implement managed incremental
refresh; reuse those exact capabilities instead of adding another collector.
The selected MU657 generation is not the complete retained-price inventory.
Current-master integration must preserve the newly registered SEC/A2 tests
alongside both managed suites. Past rights observations, CI and finite Source
grants do not certify the new head or authorize standing managed maintenance.

Host commit exhaustion made threaded Git and PowerShell fail despite free
physical RAM. A one-thread Git configuration and small sequential cmd/Python
operations recovered local inspection; do not count resource-failed checks
as passes or change user processes/OS settings. A shallow no-merge-base result
was resolved by a bounded history fetch: it was not unrelated ancestry.

After reboot, fresh registered validation completed169 cases with165 passing
and4 import errors because the existing Source environment lacked requests,
already declared in requirements_github.txt. Preserve that exact failure and
reconcile the declared test environment before a new-head PASS claim; do not
remove the newly integrated SEC/A2 compatibility tests to make Source green.
The declared requests dependency was then installed in the same existing test
environment; all4 original failed compatibility methods passed unchanged.

Hosted699 review found that original-to-normalized membership and matching
raw/split date sets do not certify a retained archive's requested session grid.
Before advancing a bootstrap cutoff, reuse the existing complete_grid check
against the receipt's original start/end window. Refuse a required leading or
interior gap before provider calls; do not certify or block an unrequested
sibling merely because it shares the original pack. Regression fixtures use
the real capture/verifier with injected responses, including valid weekends.
- A managed-list size cap is not a requested-symbol selector: the first unvisited alphabetical name wins even when the desired MU data already has exact retained originals. Use an optional immutable control-hash-bound execution subset for a small witness; preserve all820 policy names, the full policy authorization check and original costs. Reject invalid/untracked subsets and foreign restored cutoffs/holds before reservation. Changing scope cannot reuse a populated old-control journal. Older deployed code ignored extra control keys, so a hash-bound field alone is insufficient without new reviewed deployment pins.
- The initial new subset regression had3PASS/1FAIL because its oracle assumed civil-date wire values; a second normal/-O run exposed the same new fixture's incorrect end-bound expectation. Read the existing query serializer: start is UTC00:00:00 and the exclusive civil end is encoded as the prior day23:59:59Z. Preserve these negatives, correct only the new oracle and retain all original116 methods; do not change the collector or weaken the missing-range boundary to fit a fixture.
- Review the whole workflow before dispatching a bounded managed witness: its prior manual managed_refresh flag also started the unrelated legacy daily job. Exclude that legacy job only for an explicit managed-only manual request; preserve the existing scheduled/manual-default behavior and single-writer lock. A clean runtime-only subset review did not certify this cross-job isolation.

### 2026-10-26 — Preserve retained history across managed research derivations

- Managed maintenance produces a different checkpoint/meter chain from the
  original capture campaign. Validate its actual control, deployed head, OWNER
  grant, protected master, job/worker clocks and terminal publication costs;
  never forge a legacy receipt to reuse a parser. A run-created timestamp is
  not the worker start or a replacement for its deadline.
- A refreshed qualification cannot silently extend a supplier's expiry.
  Independent early QA found that nested composition initially dropped the
  inherited supplier expiry and did not authenticate SPLIT provenance bytes.
  Preserve the inherited minimum across generations and bind/bound every
  basis derivation, including its actual derived-file hashes. Keep historical
  review cutoffs and row availability clocks unchanged.
- Matching an overlap close does not establish all historical revisions,
  split-chain completeness or absence of halts. Require fresh external common
  basis review, exact RAW/SPLIT OHLCV overlap and full requested session grid;
  preserve UNKNOWN/null and known positive halt facts. External review is an
  input authority, not an auto-generated trust anchor or economic admission.
- New synthetic regression preparation exposed an incorrect expected clock
  spelling (Z versus +00:00) and a sparse checkout missing aggressive helpers.
  Retain those negative logs; correct only the new oracle and materialize exact
  immutable test dependencies. A local synthetic pass is not actual collection,
  current MU coverage, durable publication, A3 acceptance or ER/A5 validation.
- Subsequent QA rejected detached hash-valid blobs outside a parent's declared
  files/source hashes; byte integrity alone is not lineage membership. Bind
  managed asset precheck clocks to the actual reservation/collection window.
  The first broad Native attempt passed109 Source methods, then was stopped
  during Reader tests for these two final changes; retain its logs without
  calling that a final-byte or current-head validation pass.
- Managed reference evidence also needs the stable provider UUID to match the
  captured asset response, not just matching newly supplied identity/status
  documents. Preserve the second interrupted Native attempt while completing
  this review finding; freeze all repairs before the final broad run.
- Hosted PR685 at606b passed234/235 files but agent_board/manual-foundation
  correctly refused the edited docs/RESEARCH_DATA_ACCESS.md: an existing
  historical catalog pins that file. Local Source/Reader/control/Feature
 454+454 and independent QA did not cover this manual catalog dependency.
  Restore the guide's exact base bytes, keep new API guidance in the existing
  plan/PR/lesson, and validate the affected registered entrypoint. Do not
  regenerate a historical catalog, normalize away a real edit, weaken the
  guard or call the failed whole CI successful. The repaired head needs its
  own Codex/A6/CI/review-complete evidence; unchanged runtime bytes and the
  earlier454+454 remain explicitly scoped historical evidence.

### 2026-10-27 — completed NYSE close and available provider endpoint are separate

- Actual managed run40419688628 failed at ALPACA_BARS403; successful run40436288597
  collected the missing MU tail after UTC midnight. The old403 body was not
  retained, so endpoint timing is a verified request defect, not a proven
  exclusive explanation for that403 or an account-wide entitlement conclusion.
- The retained collector sends the inclusive last civil day through23:59:59Z.
  A23:30 UTC schedule can pass close+120 minutes while requesting a future end.
  Gate this exact endpoint plus the conservative15-minute historical-feed delay
  before credentials/Drive, and replay its immutable no-capture proof separately
  from a calendar skip. Rescheduling the shared event needs the existing00:15
  readiness/01:15 selection dependency review; do not move it independently.
  Holidays, stale sessions, DST and early closes still use the actual NYSE gate.
- A green code test or a no-capture marker is not a completed Source refresh,
  new execution budget, rights renewal, PIT admission or Paper publication.
  Preserve all42 spent Source slots and existing actual MU666 receipts; do not
  run a collector or transactional workflow to validate this code-only fix.
- Official API documentation was obtained with the web tool after the connected
  Firecrawl scraper reported exhausted credits. Do not retry paid retrieval
  with altered parameters or infer provider rights from public API docs.
- Source's existing sparse checkout omits research/, so the first whole-control
  script imports failed before tests. Preserve those diagnostics and materialize
  only the required existing tracked subtree; changing PYTHONPATH cannot restore
  absent files. The focused41 managed methods passed before this environment fix.
- The next186-case attempt reached the tests but99 cases failed on Git's Windows
  ownership check. Use process-scoped GIT_CONFIG safe.directory for this existing
  checkout; do not change product code or global trust to conceal the fixture
  environment. Only the subsequent current-byte pass is validation evidence.
- Independent A6 reproduced a whole-day backward-clock counterexample at the
  first3ff head: both recomputed gates could be READY for a different prior
  session and reach the synthetic provider canary. Keep that negative result.
  The execution API now requires the original preflight explicitly, rejects
  clock regression and session replacement, and records RESERVED/BLOCKED with
  zero provider GETs. Revalidate the repaired head; the prior186+186 pass and
  any earlier Codex/CI evidence do not cover this repair.

## 2026-10-27 — Actual news and archive macro consumer edges

- A news-monitor chat's V2 label is not a typed accepted event. Retain the
  original bytes/hash and actual publication/collection clocks, then call the
  existing A2 API. Oracle's modified timestamp could not replace unknown
  publication time. A retained Amkor original passed only V0 WATCH discovery;
  missing-time and duplicate cases were refused. The initial harness guessed
  DUPLICATE_EVENT, but exact duplicates first fail schema uniqueItems; preserve
  that failed harness and test the actual validation boundary without loosening
  either guard.
- The bounded file caller reuses validate_events and closed authority. It
  checks a pinned request and every selected source hash, requires per-event
  source bindings, bounds local reads and creates a new output only. File/hash
  consistency does not authenticate article claims, rights, identity or PIT;
  this local entrypoint does not establish recurring delivery or A3/ER/A5.
- Resolve a lake object through catalog.locations and its immutable pack;
  searching Drive for the inner object hash can return zero for existing data.
  The retained HY object had786 observations ending2026-10-21, unknown published
  timestamps and no matching g29 completion in the observed execution list.
  Its literal date/value serialization reached the existing A4 parser once,
  but is derived data, not an original FRED graph HTTP response or current PIT
  admission. Do not run the full graph-labelled builder on that serialization.
- Actual crisis run40433254637/artifact12703058297 requires2026-10-26 yet reads
  risk_as_of2026-03-20 and correctly remains DATA_BLOCKED. Artifact upload/Drive
  sync success does not repair stale inputs. Exact FRED membership9/13 also
  leaves4missing, and a similarly named series cannot be silently aliased.
- The first validation command used --include (additive) instead of --only
  (restrictive). Its unintended238-file local run was explicitly stopped during
  the first registered offline credential smoke and is not a validation pass.
  Keep direct focused A2/A3 results separate; use --only with --include when a
  selected file is nested under another registered entrypoint. Include the new
  caller in the existing independent A6 fixed proof dependency set, rather than
  leaving an import needed by those tests outside the copied proof closure.
- Independent A6 found that a direct final-file write could leave success JSON
  after fsync failed. Retain that pre-repair finding. Stage/flush/fsync/close
  before create-only final-name publication; cover fsync, final-link and
  post-publication cleanup failures explicitly. The first finite Native wrapper
  passed215+215 A3 methods but its registered AgentBoard route found a missing
  sparse-checkout test dependency before running; it is not a final validation
  pass. Restore exact current-code dependencies, not a synthetic success.
- A special file must be refused by lstat before opening it: a POSIX FIFO can
  block before fstat. The final caller adds that pre-open regular-file guard.
  The repaired full registered AgentBoard local attempt exceeded its600-second
  bound and its verified orphan test process tree was stopped. Preserve its
 216+216 A3 passes as pre-final-guard evidence; the whole broad run did not pass.
  Use focused final A2/A3 and affected fixed-proof membership tests locally;
  current-head hosted CI remains a separate required completion gate.
- The final focused wrapper preserved217+217 A3 passes but the unchanged broad
  Control Plane normal route reached its180-second bound before completion;
  its optimized route was not run. Do not report that wrapper as all green.
  The affected manual fixed-proof membership/replacement tests and explicit new
  caller omitted-pin/stale-byte attacks passed separately. Keep local scoped
  validation, unrelated broad timeout and hosted required-check status distinct.

- Protected Source PR686 merged at29104d50 while news PR687 was in review.
  Both appended the shared lesson ledger; preserve both exact suffixes when
  synchronizing the protected base. New commit needs fresh exact-head checks;
  earlier59bb reviews are historical, not current-head approval.
- Git emitted pack-index-unavailable warnings during that local merge. The
  named pack/index were absent on fresh inspection; selected required commit
  reads and exact protected/news file comparisons succeeded. Corrupt objects
  were not established. Preserve the warning and scoped readback; no pack or
  object deletion/cleanup was performed as a workaround.

## 2026-10-27 — Match A4's exact macro inputs without replacing history

- A4 requests BAMLC0A0CM, DGS3MO, WDTGAL and RRPTSYD, but the existing Source
  registry omitted all four. Extend that registry and reuse its collector/Lake;
  do not introduce another collector or require a whole-cohort rerun. WDTGAL
  is the Wednesday Treasury balance in millions of dollars, not WTREGEN's
  weekly average. RRPTSYD is distinct from overnight-only RRPONTSYD and uses
  billions. Keep both existing series; never silently alias their values.
- FRED's ICE corporate OAS notes limit the currently available series to three
  years from April2026. Preserve already-held originals, actual returned dates
  and provider terms; a requested six-year window is not six years of data.
  Official metadata: https://fred.stlouisfed.org/series/BAMLC0A0CM,
  https://fred.stlouisfed.org/series/DGS3MO,
  https://fred.stlouisfed.org/series/WDTGAL,
  https://fred.stlouisfed.org/series/RRPTSYD.
- Seal the registry bytes once before collection and retain their hash object.
  An explicit original registry permits historical bundle byte readback; the
  default analysis guard still refuses a changed current registry. Old Lake
  catalogs/objects remain immutable and incompatible analysis stays blocked.
  Update only affected dependency pins in the existing reuse catalog; preserve
  its historical source identities, no-dispatch constraints and strict checks.
- Main currently has another active market-analysis writer. Preserve its lease
  and edits; this change uses only the existing free Source lane. Code and local
  held-byte replay do not certify a new Drive generation, current Regime,
  economic validation, portfolio authority or three normal automated cycles.
- Pin Git-LF code bytes in the reuse catalog, not Windows checkout CRLF hashes.
  The first extra Native manual-proof run found six unrelated CRLF mismatches
  in historical fixtures; preserve those failures and use only hash-verified
  Git-LF fixture bytes for a scoped replay, without weakening runtime guards.
  The separate unchanged macro-cycle suite also fails its POSIX0600 assertion
  on Windows (mode0666). Its last successful lesson command does not turn that
  multi-command session into an aggregate pass; Linux CI must verify the mode.
- The first2898 review did not establish the scheduled checkout's deferred
  A4-contract read. Its isolated regression loaded all modules but executed
  only the macro-cycle suite. Add the exact A4 JSON to both existing push
  filters and sparse paths, execute the real portable macro-evidence suite
  inside that checkout, and prove omission fails without network access.
  Preserve2898's clean scoped review; the repaired head needs fresh gates.

### 2026-10-27 - Unify market context through the incumbent model and consumer

- VIX, NFCI and participant/survey data measure different things. Reuse the
  existing risk contract and source parsers instead of adding a second set of
  thresholds or summing overlapping observations as independent alpha votes.
  Exact WDTGAL/WTREGEN and RRPTSYD/RRPONTSYD identities remain separate.
- An engine and daily consumer connection do not establish a recurring Source
  publication. Require the actual original bundle, immutable request pin,
  per-source collection clocks and current session; never freshen historical
  observations by changing a request timestamp or fall back to an older success.
- The optional NY Fed SCE standardized export preserves mean stock probability,
  not AAII bullish share. Native XLSX acquisition failed DNS again (one attempt,
  no retry); original/conversion verification remains false. No paid fallback.
- The initial repository-inspection script hit Windows cp949 encoding on a
  Unicode doc. Use process-local PYTHONIOENCODING=utf-8; no product-data changes.
- The first engine run completed26 methods with one failed new oracle and two
  sandbox TEMP-cleanup errors. The incumbent risk validator deliberately slices
  to an explicit earlier as-of; the unified request already rejects an earlier
  current session. Correct only the new direct-call oracle to request a session
  beyond the data. Use a process-scoped writable TEMP; preserve the first log.
- Keep the new engine, active umbrella test and runtime-read contract in the
  existing independent A6 fixed proof closure; the unchanged fixed registry
  entry must not import a helper omitted from its isolated verification pack.
- Explicit staging initially refused the two new docs outside Main's sparse
  definition. Keep the existing sparse configuration and use git add --sparse
  for only this task's named paths; no broad staging or new worktree.
- Main had no Git author configured, so the first commit was refused. Use
  per-command Codex author identity, preserving user/global Git configuration.
- Independent A6 reproduced exact22028 non-object price-array elements escaping
  load_report as AttributeError in normal/-O. Retain those original fixtures and
  RED receipt. Require each price row to be an object before use, and move current
  calendar/session resolution inside the same structured-refusal boundary. Cover
  both through actual pinned-file reads; a last report must not survive as a new
  successful assessment. Actual stale Drive propagation was not observed.
- Connect parsed market rows to the existing candidate-reassessment snapshot
  API, preserving source-authentication, dispatch, ER/ranking and canonical-write
  flags false. This is a typed research consumer, not Registry admission.
- The exact22028 whole daily umbrella passed its32 currentness and22 regime
  tests but exceeded a300-second bound during unchanged clock tests. The new
  engine suite was after that boundary and was not reached in this attempt.
  Preserve the timeout and do not relabel it a whole-suite pass. Final repair
  validation uses affected native subsets; hosted whole CI is a separate gate.
- The first added reassessment regression correctly found that native observation
  snapshots do not emit the review-plan CLOSED flags. The wrapper now seals
  those explicit false flags around the unchanged native typed rows; no existing
  bridge schema/dispatch policy was changed. Preserve the31-case failed log.
- Hosted exactb74 Codex found two additional P2 integration failures despite
  the scoped Native/A6 passes. Preserve the reproduced SNAPSHOT_CONTRACT and
  invalid_context_numeric errors. Generic snapshot hash verification did not
  exercise plan_reassessment's exact schema reconstruction. Keep the native
  snapshot unchanged and put review CLOSED flags on the enclosing report;
  test an actual plan_reassessment handoff. Reuse clock.context_table's bounded
  CSV plus incumbent pandas null parsing for blank optional numeric/boolean
  warmup cells. Do not weaken native snapshot or missing-value validators.
- Adopting the byte-identical publication commit refreshed sparse flags and
  omitted the two new out-of-pattern docs. The first repair doc read refused.
  Restore only those exact tracked Git blobs before the focused edit/validation;
  preserve the existing sparse configuration and source files.
- Check input bounds against the actual incumbent producer's full history,
  not only a260-session fixture. The retained partial panel is900221B/2961rows;
  at the same serialized scale42 components x1500 sessions projects19.2MB
  (an estimate, not acquired full data). Use the existing native reader's32MiB
  bound specifically for the metric panel and64MiB total, preserving8MiB for
  ordinary sources, exact hashes and all native semantic/risk validators.
  Reader boundary regressions cover above8MiB, above32MiB and ordinary sources.


### 2026-10-27 — A0 current market-context reuse pin repair

- PR689 exact6d5 fullCI40495168133/job122158677659 passed234/235 programs, then the registered ManualTests correctly refused catalog_dependency_changed:tools/chameleon_market_context_v2.py. Preserve that hosted negative and exact6d5 Native Git-LF two-method RED (errors2); the earlier engine36/mode and fixed-proof3 scopes did not certify the full reuse catalog.
- Update only group_577 dependency hash for the reviewed context Git-LF bytes2127c43f... to dc607900.... Preserve all historical catalog identities, frozen577 SEC witnesses, current guards and test bodies. SEC2 differs from current production bytes intentionally; do not repin frozen historical sources as an incidental fix.
- Source4f and Main6d5 retained evidence already consumes the same four actual originals and original collection clocks. Verified9 runtime Git blobs, ZIP CRC and45 indexed members; replay remains current-vintage/DATA_BLOCKED with empty unadmitted candidate exposure, not accepted Source/PIT or recurring publication. ZIP member paths are not necessarily the flat local proof paths.

### 2026-10-27 — Existing discovery producers are not admitted candidates

- Form4-named parser and daily source workflow already handle Form3/4/5 plus amendments. Reuse the existing ownership events, local filing-request store and A3 pending-reference path; do not implement a second collector or infer verified venue from purchase code P. The authenticated 13F Main consumer remains separately blocked.
- Latest observed Form345 run40436717028 succeeded. 13F run40270200680 persisted Source before combined weighted analysis refused incomplete mapping/parsing/amendment evidence; earnings40455721621 failed before collection with missing_collector_transaction_marker. A successful producer stage, a whole workflow conclusion and accepted consumer eligibility are distinct facts. Do not blindly rerun these workflows or label an old scored table fresh.
- Reuse the existing A2 file caller and candidate-data-queue validator for explicit native CSV selections. Bind full-file and selected-row hashes, retain both candidate/risk-watch reasons and exact security aliases, and leave missing receipts/expiry/currentness pending. Observing an output now is not its underlying source publication clock; native scores confer no direct ER or selection authority.
- The incumbent scored table is7.48MB/705columns, larger than the4MiB JSON-object bound. Give only CSV an explicit16MiB cap within the unchanged32MiB total and keep the original JSON cap/error precedence. The first local58-method run exposed an overbroad cap validation changing FILE_TOTAL_BUDGET to FILE_BYTE_BUDGET; restore shared-total precedence and rerun normal/-O. No production/source guard was relaxed.

### 2026-10-28 — Preserve markerless earnings history without inventing a transaction

- Failed earnings40455721621 stopped before collection because the successful legacy37100587799 archive has an acknowledged checkpoint but predates collector_transaction.json. The retained4478824-byte Actions ZIP matches artifact SHA314f3560..., seven independently compared Drive components and all63 positively validated snapshot files. This proves a legacy baseline, not the current live accepted head or a missing transaction's contents.
- Prepare only a new unpublished local copy through the existing generation helper; preserve70 Source files and the993-row queue byte for byte, exclude unrelated paper outputs and keep the current missing-marker refusal. Do not create a synthetic current collector marker, refresh Source clocks or loosen planner/publication guards. A genuine scoped forward collection and live-base reconciliation remain separate work.
- Original coverage is blocked_partial_coverage (10/60 forward estimates). A successful ZIP/readback or code merge does not admit consensus, ER, A3/A8, historical PIT or A5. Record preparation separately from current Source recovery and consumer acknowledgement.
- A native no-write preflight also proved ordinary --plan-manual-collection refuses the same missing marker before provider calls. Add only an explicit current-code/pinned-byte prepared-baseline entry to the existing collector, with1-5 retained queue tickers and a named current-day attempt. Its local plan is not accepted Source; only the unchanged real collector transaction creates the next marker. Modified/consumed preparations cannot replay this entry. Default planning and publication guards stay intact; actual recovery remains NOT_RUN pending live-base/rights/budget evidence.
- Rebind only group_556's changed-current contract/collector hashes and its newly consumed generation helper in the existing reuse catalog. Preserve original PR identities, historical lessons and all catalog rejection checks; a code pin is not current Source readiness.

### 2026-10-28 — Inspect the actual Source connection without replaying paper work

- PR691 merged661e016f after exact6012 fullCI40587827746/job122483902353 passed235/235,2599.50s, zero threads, Codex/A6 and review_complete122488791908. Integration does not refresh Oct3 Source or grant a provider transaction. Native has no Finnhub/FMP credentials; the existing daily workflow also copies/persists paper state. Do not dispatch it with an invalid date as a diagnostic shortcut.
- Reuse the existing workflow/helper for an opt-in read-only preflight job that skips the entire archive job, uses only existing Source read credentials, binds an independently observed archive folder ID and checks all pinned legacy bytes/head absence in fresh local storage. Never infer the Actions namespace from Native folder names alone or from a successful old archive.
- Preserve actual failure/partial-copy/head-change evidence, upload only diagnostic receipts, keep default schedule/global concurrency and all collector/publication guards. A green read-only preflight is neither current collection nor Source/ER/A5 approval. Its observation is not an atomic snapshot or authorization for a later write.


### 2026-10-28 — Retained submissions can bind current issuer proof without recollection

- MU retained current HTTP JSON physical SHAb50ed951 differs from the Source issuer payload hash6e657411 because the latter is sorted compact JSON content_hash. Recomputing the existing collector canonicalization on those original bytes exactly matches6e657411. Preserve both identities; do not mistake a content/serialization difference for missing source material or recollect the same data.
- Same logical accession/security may retain identical document/event IDs while accepted/available clocks differ by4h. Ordinary same_semantics must still refuse. An explicit narrow immutable clock derivation can preserve the original requests entry, both raw submissions and safety delay while binding current issuer proof and rebuilding pending A2/Registry/A3 refs. This is not an SEC amendment, blanket DST repair or full A3/PIT admission.

- Independent A6 on initial4f324e05 found two P2 boundaries: explicit correction with CHECKED_NO_NEW could return current success without a filing, and rehashed Source receipt clocks could diverge from corrected-event clocks on readback. Preserve the initial findings/receipts. Correction now requires a current filing and exact per-event Source scope; the derived A2 clocks and full pending A3 reference are independently reconstructed/read back too. No general legacy-reader policy or authority was expanded.

- Initial new NO_NEW dispatch regression used an invalid synthetic legacy receipt (null latest acceptance), so existing SOURCE_CLOCK_ORDER correctly stopped it before the intended branch. Both49-test failure logs are preserved; correct only the fixture clock and rerun unchanged product guards. Actual current-generation empty receipts retain their separate verified-manifest contract.


### 2026-10-28 — Preserve the tracked candidate roster before metric screening

- A ranked producer CSV is not the tracked research universe. Explicitly requested, exactly mapped securities may have no row because financial/price/technical data or the score are unavailable. The existing A2 file caller now supports an explicit retain_missing_candidates policy: retain them as DATA_PENDING with empty source-row bindings and MISSING_PRODUCER_ROW request evidence, never a fabricated producer signal or zero metric. Keep the complete intended roster in each request; this is not a persistent registry or implicit union of prior results.
- Default omission/false remains strict. Hash, source clock, malformed CSV, identity and shared budgets still refuse. An absent producer row is not a rejected company, while candidate retention grants no current price, Source/PIT, A3, ER, A5, collection or trading authority.
- Initial65-method local validation correctly refused a1001-element negative request at the lexical ENTRY_BUDGET before the later candidate-count check. Preserve that failure; accept either existing refusal in the fixture without expanding a limit. Reuse the already registered A3/agent-board intake route.
- The resumed Main checkout lacked commit-author configuration. Reuse the existing Codex author identity only for the commit command; do not rewrite the user global Git identity.

### 2026-10-29 — Preserve protected runners when extending an existing suite

- PR695 exacteb78 CI40702991037/job122867511889 passed234/236 programs in3877.50s but refused a duplicate direct intake registration: ManualTests requires the protected235-program list and artifact inventory rejected post_publication_protected_delta:tools/run_pr_validation.py. The new65-method intake and228-method A3 routes had passed; extending existing IntakeTests already reaches the registered A3/agent-board path. Restore the runner's exact protected bytes and keep every new test. Do not change the235 assertion, publication guard, tests or baseline to accept an unnecessary runner mutation. Preserve the failed hosted logs and bind new checks/reviews to the repaired head.
- Native inventory validation first refused frozen_publication_is_not_live_head_ancestor in the existing shallow Main clone. This local graph limitation is separate from the hosted protected-runner failure; complete the commit graph with a filtered fetch before checking the repaired HEAD, rather than altering the lineage validator.
- After restoring ancestry, Native generation passed the lineage guards but full byte-stability refused Arrow26 output against the frozen Arrow23.0.1 parquet. The77x43 logical tables match; writer/schema metadata differ. Preserve the diagnostic and use the pinned CI/runtime for full byte certification. Do not rebaseline the frozen artifact or change the shared Source environment to hide the mismatch.


## 2026-10-28 — Bind a new finite allocation without reviving spent campaigns

- A valid new three-ticker CSV passed the external parser, while changing the
  old authorization's task/date/limits separately failed CAMPAIGN_AUTHORIZATION,
  CAMPAIGN_SCOPE and CAMPAIGN_LIMITS. Preserve those old guards; recognize only
  the separately reviewed one-attempt allocation and keep its own reservation
  in the existing Journal architecture, with an unchanged historical prefix.
- Initial focused preparation had13cases:10passed,2failed and1errored. The
  synthetic Drive lacked the existing content-addressed lookup interface, and
  NEW3-prefixed failure codes violated the meter's unchanged A-Z/underscore
  reason rule, masking the actual error with CAMPAIGN_REASON. Complete the
  fixture and use NEW_THREE failure codes; do not weaken the meter validator.
- Bind one deterministic allocation nonce across control revisions, fsync
  before POST, preserve uncertain reservations and permit accounting-only
  settlement after expiry. Collection success is not licence/perpetual
  retention, historical completeness, Reader/Source/PIT or economic admission.

- Independent A6 found that the new settlement called the real shared receipt
  reader with NEW3_CAPS, but that reader accepted only the two legacy limits.
  The initial test mocked the reader and hid the genuine CAMPAIGN_LIMITS refusal.
  Preserve the failed version; add an exact typed profile/cap pair and bind the
  parsed meter to that same profile. Exercise actual success/failure/overcap
  artifact parsing and idempotent settlement; no arbitrary limit relaxation.
- Early isolated registered runs omitted the unchanged fixed-seed fixture and
  produced setup errors. Preserve those logs as invalid preparation inputs,
  restore the exact original seed bytes, and rerun the registered route. Do
  not alter legacy tests or call the failed fixture snapshot product evidence.
- Print the explicit POST_ACCEPTED_OUTCOME_PENDING host result. A successful
  dispatch command is not a completed collection or a finalized receipt.


## 2026-10-29 — Explicit unused-allocation replacement must remain one attempt

- Preserve the unpublished V3 grant,18Z expiry and closed independent P2. R2
  comes from a new immutable OWNER allocation with the same names/date/caps;
  consistently rebind task/profile/body/nonce/Journal/receipt/archive, rather
  than changing only expiry or presenting the old grant as new authority.
- Reconcile both old local reservations/unknown writer and remote old nonce
  before the new slot. Any actual predecessor attempt or unknown outcome stops
  R2; no counter reset, refund, hidden retry or family renewal is allowed.
- Existing daily-maintenance calendar evaluation at16:15Z returns stale for
  Oct27; at21:45Z it selects Oct28 but is inside its settlement buffer. Neither
  synthetic ready flags nor a later allocation expiry prove an actual gate is
  ready. Report this distinction and require the actual authorized backfill
  calendar/endpoint evidence; do not silently widen max-age or force a session.


## 2026-10-29 — Calendar truth and deployable dependencies are separate edges

- V3/V4 bound an OWNER calendar dictionary but did not recompute the existing
  calendar at runtime. Record this additional cross-edge finding separately
  from the closed receipt-parser P2. An OWNER READY flag is not calendar proof.
- Use the unchanged NYSE helper for close/holiday/DST truth and preserve normal
  daily stale/buffer false results. A narrowly authorized historical collection
  may be ARCHIVAL_COLLECTION_ONLY after actual close+120 and UTC-end delay;
  that result does not change current-price/Source/PIT/ER/A5 eligibility.
- The original sparse SIP jobs omitted that helper and installed no calendar
  packages. Merely importing it in the adapter would fail on the deployed runner.
  Wire the existing helper and minimal declared dependencies in the same workflow,
  test the actual sparse layout and missing-dependency failure, and count all
  setup/validation time inside the original900second allocation. Do not copy a
  calendar engine, weaken daily freshness or hide dependency failures with skips.
- Initial V5 focused35 ran33pass/1failure/1error: the new sparse-layout fixture
  omitted its local regex import, and expiry now correctly refused at the new
  archival guard before the older worker deadline check. Preserve those logs,
  fix the fixture and assert the exact earlier expiry reason with meter0; do
  not broaden the accepted exception or change production time limits.
- R2 elapsed includes queue/setup/validation. Starting only at run_started_at and
  settling only summed job time can omit queue intervals. Use canonical created_at
  for the existing840second collection deadline and retain both active job time
  and full canonical elapsed;901seconds blocks completion without a refund.
- V5 full registered514 produced507pass/2fail/5Windows skips in both modes.
  The two inherited current-workflow layout checks correctly saw the new helper
  outside the frozen price174 set. Do not add it globally: that list participates
  in actual historical tree/transition digests, so a green regenerated fixture
  could hide a broken old receipt. Preserve the exact old19-key module and all
  subsequent tree/blob/hash/origin assertions. Explicitly separate the current
  workflow's one required R2 helper from that frozen set, and prove its exact
  mandatory R2 pin rejects missing/foreign/tampered helpers. No skip or arbitrary
  path exception is introduced; A0 clarification6474990100 supersedes the proposed
  seventh-file change, which was never applied.
- Committed72fb Native516 normal/-O produced509pass/1failure/1error/5Windows
  skips: two new fake GitHub responses encoded native CRLF bytes although the
  control pins used canonical Git LF. The unchanged production drift guard
  correctly rejected the first unchanged CRLF helper, so the targeted calendar
  tamper test did not reach its intended object. Preserve those exact-head logs;
  make only the new remote fixtures represent actual Git LF and exercise all
  local pins with CRLF through the real bounded reader. Do not normalize or
  weaken remote hash verification, change the byte cap, or relabel isolated LF
  snapshot results as a passed current-head Windows check.
- f212 current-head Native516 passed511+5Windows skips in both modes, but a
  separate privacy audit found R2's schema-less control fell through the shared
  job-env path, which excluded only old native/price174 schemas. Collector stdout
  filtering does not protect runner env/CLI logging. No actual R2 dispatch or
  leak occurred. Reuse the existing bounded GITHUB_EVENT_PATH primitive: hide
  recognizable R2 control/private fields, including malformed profiles/nonces,
  reject in that private route, create the temp control under umask077, and
  reconstruct only internal arguments. Prove empty private env/CLI, event/control
  equality and unchanged legacy projection with public sentinels; never print
  real private references or treat the earlier review as privacy completion.
- Initial privacy45 ran44pass/1failure per Native mode because Windows umask
  returns0 rather than applying POSIX022. Compare restoration with the platform's
  measured effective mask; retain the strict0600 assertion on POSIX. The actual
  runner-script test still executes in both modes without an optional skip.
- Independent review of0d694 found the public fixed-R2 nonce hint was still
  inside the nonempty-control guard. Empty/missing control plus that nonce could
  select default env expressions. Actual GitHub input reachability or a leak was
  not demonstrated. Move the nonce classification outside that guard and add
  empty/missing-control sentinel cases; retain private rejection and legacy scope.


## 2026-10-29 — Stored history and final consumer completion have distinct clocks

- Three actual history jobs exceeded the existing 120-minute limit. Original g29
  commit creation preceded cancellation by183.599seconds; neither that clock nor
  PACK_VERIFIED proves remote commit ACK, post-commit verification or execution
  receipt completion. The exact slow subcall remains unobserved.
- Add fixed-name phase BEGIN/END/ERROR, monotonic elapsed and bounded safe counts
  around existing calls before proposing a performance change. Never log raw
  exception text, credentials, provider URLs or private object references.
  A last BEGIN without END is UNKNOWN, not success; diagnostics do not certify
  an execution receipt. Keep every restore/hash/deletion/corruption refusal,
  unchanged timeout and original failed run. Do not blindly rerun or fabricate
  origin-matching completion. Prepare any exact-generation consumer recovery
  separately with actual finite authority/budget and recovery provenance.


V1 prospective QA found that logger BEGIN/END failure could stop the original
operation and ERROR logger ValueError could replace its original exception.
Preserve V1 and its actual counterexample receipts. V2 disables progress for
that phase after an exact ordinary diagnostic build/serialization/output error;
no missing END is interpreted as success. Progress is never an authorization
gate. BaseException cancellation, TimeoutError/InterruptedError and custom
subclasses such as the existing Refused deadline propagate unchanged. Unknown
non-allowlisted logger failures also propagate; no generic deadline suppression
or continuation past cancellation is introduced. Existing operation/hash/receipt
logic and every actual read/write remain unchanged. The synthetic commit-END
broken-pipe counterexample now completes original post-commit verification.
Actual POSIX signal delivery and product CI remain future deployment checks.

- The existing Source host entrypoint is `python -m tools.alpaca_sip_campaign`.
  Direct script invocation failed at module import before controller I/O or
  reservation. Preserve that pre-import failure separately from the one actual
  successful R2 run; no code or budget relaxation was needed to use the module.
- Product validation adds an actual POSIX timer inside the fake log sink. It
  must preserve the genuine Refused deadline, prevent body entry and restore
  the timer/handler. Native Windows skips only this platform-specific case;
  injected cancellation identity and ordinary logger-failure tests still run.
- The current-head focused run reached two historical-fixture setup errors
  because their child Git processes did not inherit a parent command's `-c
  safe.directory`. Preserve those logs and pass the same exact directory through
  process-scoped Git config to descendants; never alter global Git trust or the
  fixture/catalog oracle to obtain a pass.
- Codex P1 on ccac found a wider cancellation boundary: the helper rethrew
  Refused/TimeoutError/InterruptedError, but main's ordinary study-error handler
  caught their ValueError/OSError bases and published reports/execution evidence.
  Native main probes reproduced return2 plus both writes for all three kinds.
  Preserve that RED and explicitly rethrow cancellation before the partial-study
  handler. Test real main through STUDY/LOCAL_STUDY_REPORTS BEGIN/END, including
  actual POSIX sink timers in Linux, same exception and no later durable writes.
  Ordinary study failures must retain partial status and normal publication;
  ordinary logger failures must retain the identical normal business I/O.


## 2026-10-28 — Keep a bounded earnings forward attempt separate from the daily Paper job

- Reuse the pinned legacy preparation and real collector transition. A read-only
 70-file namespace match does not renew Oct3 estimates or manufacture a current
 transaction marker. Explicit MU Source-only mode skips the whole daily/Paper
 job while retaining global serialization and ordinary schedule behavior.
- Collector exit0 can mean vendor entitlement/partial diagnostics. Require the
 actual current request's complete quality, zero errors and genuine transaction
 before the existing manifest/publication path. Recheck original Source before
 publication/head; a failed head readback is uncertain, not proof of no write.
- Fixed execution information and its byte SHA are not a new approval system or
 rights proof. Keep real account/purpose/remaining budget/window NOT_RUN until
 grounded under existing owner authority. A finite rclone reservation is not a
 measured backend API count; retain uncertain costs and reject blind reruns.
- Synthetic transport/provider doubles exercise unchanged collector/publication
 code, not actual market-data access. Initial local editing encountered template
 interpolation/indentation errors before tests; they changed no remote state.
 Preserve failed test logs and correct the code before claiming verification.

- Native unittest harnesses must import canonical tests.* modules and select
  classes defined in the named suites. A first harness also collected imported
  TestCase aliases, producing542 cases per mode and one class-identity failure;
  both original logs remain. Correct the harness instead of changing product
  registration or weakening the identity assertion.


- PR694 exact706ebca Codex found two finite-provider-bound gaps: inactivity
  timeout does not interrupt a slowly delivered chunk, and Requests prepares
  redirect _next by consuming its body even when allow_redirects=false. Use a
  real POSIX wall deadline through body completion and an early status hook;
  preserve foreign timers and close rejected responses before body iteration.
  Reuse actual Session.send with an adapter double, not a Session.send double
  that skips the failing library machinery. Separate controlled preparation
  clocks from the real blocked-body timer; Windows refusal/doubles are not
  POSIX proof. Linux/-O checks must use explicit raises, never removable assert.

- Independent A6 static review highlighted cost loss after an oversized chunk:
  recording only after reservation can report0 for65 observed bytes at cap64.
  Persist observed yielded bytes before refusing, preserve the cap reservation
  and incomplete/exceeded state; wire cost remains unknown. No new budget is
  created, and failed collection/publication remains blocked.

- A6 also identified request/response ticker confusion: a MU query alone does
  not bind an explicit AAPL response to MU. Check every declared symbol/ticker
  before the unchanged normalizer, retain missing identity as unverified, and
  never turn a ticker match into security/issuer certification.

- H1 transport diagnostics crossed two sanitizers: the checkpoint formatter
  emitted fixed colon-delimited categories, but history safe_error accepted only
  alphanumeric contract codes and erased every category. Preserve the failing
  producer-to-consumer counterexample. Reuse the ordered category/verb definitions
  in a strict bounded formatter validator; never broadly allow colons or raw
  stderr. Keep the legacy alphanumeric branch and typed HTTP/timeout handling
  distinct, and preserve all transport/retry/hash policy. Earlier restore success
  and a later process failure are not evidence of permanent object loss or a
  confirmed quota cause. Synthetic non-disclosure tests grant no Source recovery.


## 2026-10-30 — Freeze every dependency of a historical positive fixture

- PR698 CI40963485965 passed234/235 files; agent_board reported28 nested
  errors, with only its final traceback retained. The focused original
  ManualTests reuse-positive case reproduced the checkpoint dependency-hash
  refusal on exact8f. Do not infer all28 causes from that one traceback.
- Historical catalog groups423/591 require checkpoint SHA62438ff8; their
  temporary fixture froze Lake/Reader/SEC/A3 but still copied current
  checkpoint code. Reuse the bounded hash/size/gzip reader to restore exact
  reviewed Git-LF checkpoint bytes only in each fresh temporary positive.
  Keep the production catalog and current-source refusal unchanged. Existing
  generic positive, tamper, archive-bound and changed-input tests cover the
  added tuple; full current-head CI remains necessary for overall closure.

## 2026-10-30 — Separate a shared Source benchmark from the stock inventory

- Adding SPY to Source FOCUS makes821 tracking targets, while the retained
  stock inventory and research candidate cohort remain820. Archive the exact
  previous policy and preserve revision1/revision2 test oracles; test the new
  delta separately. Old control/roster scope must refuse before journal I/O.
  Policy membership supplies neither price coverage nor an execution grant.
- A finite private prep stopped after local meter publication left a fixed
  sibling `.tmp`; the final save raised FileExistsError and masked the first
  exception. Preserve both snapshots and the full allocation, not an inferred
  final actual HTTP total. Concurrent Windows readers may obstruct replace,
  but the original cause remains unknown without its traceback. A later
  separately authorized wrapper should use numbered append-only step/meter
  receipts and preserve the primary error; never retry or refund implicitly.

## 2026-10-30 — Keep observed provider versions distinct

- A bounded readback wrapper incorrectly searched only ZIP `originals/`
  members although the accepted rights document referenced the entire immutable
  ZIP. Preserve the failed attempt/allocation; compare the actual reference
  shape and exact whole-object hash/size before assuming missing rights.
- Two retained MU captures had different integer volume at the same session
  in both bases. Original response -> normalized -> stored comparisons were
  exact; this was not a reason to add a rounding tolerance. The supplier's
  correction reason/publication clock remained unknown. Keep the default
  OHLCV anchor refusal and require an external exact pin for any separately
  reviewed stored-version selection, retaining both originals and their clocks.
- The registered Lake suite already loads ReaderTest and BindingTest once.
  A missing direct DEFAULT_TESTS entry is not an unregistered suite; inspect
  `load_tests` before duplicating the validation workload.
- The first full related normal validation hit a360s harness timeout and lost
  partial captured stdout; it was neither a test PASS nor a confirmed product
  failure, and -O had not run. Persist per-method progress before waiting.
  Inject a no-op pause only into explicitly fake-provider fixture calls; leave
  production RPM/backoff/deadlines unchanged. The subsequent two-suite native
  normal/-O runs each completed212 cases, with206 passing and6 platform skips,
  network0. Linux-only resource checks still require hosted CI evidence.
- Subsequent owner/A6 review found a malformed revision source-document list
  could raise TypeError during membership before the list validator ran. Check
  the list type before membership and retain a finite ContractError regression.
  A targeted post-fix run and a213-method inventory are distinct from the prior
  full212-method execution; unchanged paths do not need another whole-suite run.
- Windows evidence helpers must specify UTF-8 for both file reads and stdout.
  A sealing helper failed before writing the new packet; correct any premature
  completion message and publish hashes only after successful seal/readback.
  Preserve the failed attempt and earlier immutable review packets.
- Hosted Codex found that composition preparation bound the revision sidecar
  but not all of its nested proof references in the qualification. Synthetic
  omission cases returned generations that the unchanged Reader refused. Before
  returning a generation, reuse the common reference helpers to compare every
  nested SHA and byte size. Retaining bytes in proof_objects alone is not a
  reviewed qualification binding. Preserve the old HEAD/CI evidence separately.

## 2026-10-30 — Preserve real UTC dates when moving a shared Source slot

- A completed NYSE session does not make its inclusive UTC23:59:59 endpoint
  historical. Move the one shared slot after the unchanged endpoint+15-minute
  boundary rather than weakening gates, sleeping inside the job or adding a
  duplicate trigger. Keep the prior US session across the UTC weekday rollover.
- A shared schedule also moves the legacy caller's real UTC date. Its existing
  default price end advances one day and a D-2 cache can become stale at age3
  under the unchanged age>2 rule. A0 accepted those effects explicitly; retain
  real macro decision/archive clocks and distinguish requested end from actual
  bars. Unchanged80-ticker/batch40 bounds do not prove unchanged request costs.
- The workflow is an exact Source deployment pin. An old workflow hash must
  refuse before deployment metadata or collection; a code-only clock fix is
  not a new standing grant, capture activation, budget or purpose extension.
  Readiness/selection cron offsets do not prove Source publication, consumer
  acceptance or three normal runs plus a recovery.

## 2026-10-30 — Search independent workflow contract expectations

- PR702 HEAD3ba passed its12 focused native cases but Linux run41063367670
  passed234/235 files: workflow_artifact_smoke still required the previous cron.
  Its exact standalone function reproduced the failure locally. Search all
  active contract references when changing a shared workflow, preserve dated
  historical snapshots, and change only the obsolete expected token.
- Focused validation and an exact-head scoped review do not certify the whole
  required suite. Keep the failed head/logs, require fresh new-head CI/review,
  and do not count bare Python assertions under -O as assertion coverage.

## 2026-10-31 — Bind an optional benchmark to its own generation and trust

- Per-asset Source generations cannot be consumed by silently assuming a joint
  stock/benchmark manifest. Pass explicit per-label generation hashes through
  the existing roster/Feature path, batch all roles in each generation, and keep
  the same cutoff and each instrument's explicit original window. A distinct
  benchmark must receive its own externally supplied qualification and trust;
  the subject's SPLIT/RAW pins do not authenticate it. Conflicting pins for one
  generation refuse before reads.
- A stock SPLIT/RAW pair plus separate SPY SPLIT adds a third public component
  call and requires a fresh finite data grant. Synthetic arithmetic, refusal and
  replay checks are code evidence only. Preserve global provenance refusals,
  local optional absence, PIT_PROXY RS nulls and the whole unranked candidate
  roster; this interface change grants no actual Source/PIT, A3 or Registry state.
- Exact-head Codex review4430042482 found a combined case missed by the initial
  scoped review: an absent optional component raised before its generation's
  external qualification checks. Validate generation trust independently of row
  success, then apply local absence. Keep actual public Reader fixture negatives
  for missing pins, wrong digest and wrong binding with absence, plus valid-trust
  absence and roster stop-before-output controls. Preserve the earlier review
  and CI as historical evidence, not approval of this successor head.

## 2026-10-31 — Preserve unknown identities outside the strict A2 subset

- Unknown identity and missing Source generation are distinct. Retain every
  original requested ordinal, null identity and unclassified group in a bounded
  research observation; route only the one-to-one supplied-assertion subset
  through the unchanged strict Reader/Feature/A2 helper. All-unknown inputs make
  no Reader/Feature/A2 calls. Never invent IDs, weaken ambiguity/refusal gates or
  label supplied assertions and unassessed finances independently verified.
- Group native adjusted-price returns over the full requested denominator,
  preserving negative/zero/missing/stale states and observed-subset medians.
  Explicit comparison sessions and fresh file timestamps cannot certify latest
  market currentness. Keep adjusted-price facts separate from total return,
  official benchmark RS, ER and portfolio authority; legacy scored inputs remain
  a selected subset. Actual Source consumption needs a separate finite grant.
- Independent A6 found the new full-observation tail could expose the final name
  before completion and return an intended-byte hash after an unchecked short
  write. Its synthetic 18-byte/17-byte counterexample is contract evidence, not
  an observed OS fault. Reuse the existing create-only A2 publisher rather than
  adding another store. Public-wrapper regressions inject short writes and
  flush/fsync/close failures, check final absence and no successful return, and
  verify collision preservation and successful actual-file hashes with zero
  Source/Reader/Feature/A2 preparation calls. Preserve old-head reviews and test
  receipts; require fresh successor-head evidence.

## 2026-11-01 — Batch fresh pack copies without weakening restore evidence

- Repeated retained-pack verification is a process/transport cost, not proof
  that remote bytes may be replaced by a warm cache. Keep every restore and
  publication boundary fresh, including remote presence, SHA256, ZIP/member CRC
  and member hashes; only group up to four packs in disposable 80 MiB staging.
- Preserve partial/failed-copy observations and reservation separately from
  unknown backend requests/wire bytes. Count the Python copy attempt even when
  it fails, never refund budget from a small partial stage, and preserve the
  original cancellation if diagnostic inspection or cleanup also fails.
- Synthetic parity/fault tests cannot establish current Drive durability,
  completed analysis, a measured speedup or a 120-minute runtime guarantee.
  Keep the existing consumer, source parser identity and scheduling contracts;
  product CI and independent exact-head review remain separate evidence.

## 2026-11-01 — Preserve financial archive semantics across the shared Reader

- A price-only Reader cannot consume SEC facts by relabeling columns or changing
  a registry alone. Add an explicit dataset/schema branch while retaining old
  price registries, manifests and their original identity/meaning; new Reader or
  registry hashes legitimately change read-receipt provenance.
- Reuse R9 equality only for the same raw/normalized hashes, extraction code and
  original config/window. Keep zero, losses, nullable fields, units, periods and
  amendments. Period-end range filters are not exchange-session completeness.
- Pure quality/preparation cannot claim an actual producer execution or future
  publication. New reuse receipts preserve the old failed/missing execution.
  Local research consumption and owner-private durable readback are distinct;
  neither supplies Source/PIT, current-filing or economic admission. Unknown
  supplier expiry is not unknown-purpose permission or an invented deadline.
- Freeze implementation before a full suite with cached exact-code trust
  fixtures. Editing the adapter during that run invalidates cached review pins;
  preserve that failed run and revalidate in a fresh process at the frozen head.
- Exact-head A6 found two P2s after the first green tests: replay reset its
  effective allowance despite Reader-held metadata, and bind trusted a frozen
  carrier's mutable assembly without checking exported bytes. Carry one residual
  budget before decode/copy and revalidate object/Q/context/row linkage at bind.
- Issuer financial facts require SEC issuer/CIK provenance, not a historical
  stock-class/MIC qualification. Keep that market binding explicitly unverified
  and all market-join/valuation/ER/A5 permissions false; preserve price guards.
- A public explicit residual allowance must also be at most the global ceiling
  minus prior charges; accepting any value below the ceiling alone resets it.
- Registry/schema additions can break independently registered historical manual
  positives even when focused Reader checks pass. Restore their exact original
  hash/size-bounded bytes only in temporary fixtures; retain accepted catalog
  pins, current product bytes and changed-input refusal. CI41238471861 passed
  234/235 files; a focused positive/negative fixture experiment isolated both
  missing snapshots without changing the production guard or rerunning the suite.


## 2026-11-01 — Native financial unit and fiscal-context closure (H1)

- Preserve field-bound native units, accession/context, original availability basis
  and parent lineage as real panel columns through pivot, TTM, joins and disk
  readback. A filed-only clock remains UNVERIFIED; typed facts do not admit a
  source, authenticate an issuer/security binding or establish current Registry.
- Prefer an actually reported USD fact with its original foreign alternatives
  retained in provenance. Reject undeclared currency/value/context conflicts
  independently of input order; literal shares excludes USD/shares and pure.
  Select whole source rows when combining panels: groupby.first splices values
  and evidence from different rows and revives explicitly refused nulls.
- YTD subtraction needs compatible measure/unit/FY start, contiguous fiscal
  periods and available parents; equal accession numbers are not required.
  Short FY cannot masquerade as annual without explicit reviewed fiscal-grid
  proof. Preserve 52/53-week years, 14-week Q4, losses, real zero and missing.
- A sidecar-only valuation check is insufficient when later recompute/fillna
  rebuilds the result. Reapply evidence guards in Main and live valuation: price
  currency/clock, reviewed share basis, explicit ADS ratio and directional,
  timestamped valid FX. Missing evidence nulls affected derivations, preserving
  original financial values and requested candidates, including unknown issuers.
- Validate synthetic positive and refusal paths in normal and optimized Python;
  assertions alone disappear under -O. No real cohort recomputation, collection,
  fullrun, Source/Paper/Registry write, admission or economic authority follows
  from these checks. Independent exact-head review and required CI remain gates.


## 2026-11-01 — PR709 exact-head review: preserve evidence across every consumer

- Independent A6 reproduced a global sparsity leak: adding eight all-null
  issuers switched five valid-date rows into positional CAGR and revived a
  JPY-to-USD comparison. Typed rows always use per-issuer actual dates/context;
  missing peers must change neither valid USD results nor currency refusals.
- Unit equality alone cannot authorize cross-field FCF, equity or ratios.
  Compare issuer/entity dimensions and actual period/TTM lineage while allowing
  different legitimate measure tags. Persist the computed window as field-bound
  metadata and retain native parent proofs; missing/conflicting context is null.
- A correct producer/guard is insufficient if feature-store projection drops
  evidence, if forward_ps_final keeps the pre-FX value, or if repeated guards
  leave stale status/reason/reference columns. Exercise projection, CSV/Parquet
  readback and actual normalization, valid-invalid-valid transitions, and the
  value consumed by the unchanged score formula. Metadata is not a model feature.
- Refill paths must include GP/assets and every guard-owned output. A 300-day
  Q3 YTD remains a native cumulative observation, not a standalone annual TTM;
  annual fallback requires actual full-fiscal-end evidence. Keep 53-week FY,
  14-week Q4, losses and real zero.
- The old 3cf5729c A6/Codex/CI cannot certify the corrected head. Its obsolete
  nontransactional CI was canceled by Root, not counted as success or failure.
  Focused synthetic tests do not establish real cohort/market-join impact,
  Source admission, runtime performance, current Registry or ER/A5 authority.


## 2026-11-01 — PR709 FFD review: invalidate derived state and verify original periods

- Reapplying a guard must clear derived FCF, unit/context/provenance and dependent
  values when either current OCF or CapEx is missing/nonfinite. An earlier FCF60
  is not fallback evidence. Test valid-to-missing-each-parent-to-valid, including
  real zero/loss controls; preserve original component observations and proofs.
- A cached financial_context cannot overrule contradictory original periods.
  Reconcile selected native spans and the actual rolling-four/annual-plus-YTD
  date algebra before accepting the derived window; do not require all legitimate
  parent dates to equal a TTM window or request new raw data to resolve a cache.
- EPS and GP need derived context/provenance before lag and ratio consumers.
  Keep EPS in native NI/reported-share units across its CAGR and listing guard.
  GP fallback validates both parents and remains DERIVED_NOT_OBSERVED even if
  an explicit marker is lost; a unit alone never grants direct-fact exemption.
- Dividend payout validates its actual denominator: absent earnings may use
  compatible FCF. Invalid dividend/share/denominator evidence cannot leave a
  stale payout or score contribution. Existing score weights/thresholds remain.
- Batch guard outputs and use only operation-local reuse keyed by current native
  operands, original proof/period and price/share/FX/reference inputs. A changed
  proof, source reference, share basis or null transition must invalidate reuse.
- One synthetic pass per size, same Python3.12.10/pandas2.3.3 environment: 50 rows
  1.503s to0.744s; 200 rows5.809s to2.686s. These are measured bounded helper
  samples, not 100k extrapolation or full-pipeline/cohort attribution. Runtime
  package/kernel IO is unmetered, not zero. SOURCE control remains UNISSUED;
  no real Source/API/Drive/price/Book/fullrun or economic authority follows.


## 2026-11-01 — PR709 A1 review: refresh bundles, caller histories and historical fixtures

- Reuse only intrinsic valuation outputs. Every cache hit must compare the
  current value/unit/context/proof/reason bundle and invalidate current-schema
  FCF/EPS dependents on changes or refusal. Added/deleted/reordered columns and
  duplicate-index candidate rows must match an uncached call; unchanged valid
  histories remain valid. Never cache caller-owned history or policy columns.
- FCF needs the same validated parent derivation evidence before lag as at
  valuation. Native shares identity/scope and a nonfuture financial period are
  prerequisites for market cap itself. Liability synthesis validates full parent
  entity/scope/segment evidence before it can satisfy core coverage.
- Explicit malformed dividend unit/basis objects are refusals, not legacy nulls.
  Preserve dividend metadata/proof through production projection and CSV/Parquet
  normalization without adding model features. Null text follows the documented
  legacy-null contract; currency/basis mismatches still clear payout and score.
- A refused rolling-quarter window must not hide an independently valid annual
  observation. Original direct GP evidence can reset stale derived markers;
  derived provenance cannot grant itself direct-observation exemption.
- Historical group_577 positives must use the exact reviewed dependencies in a
  temporary fixture. Current product/catalog guards remain intact; rewriting
  accepted catalog pins to make a historical positive pass would recertify code.
- The local agent_board entrypoint exposed missing sparse metadata plus two
  separate Readiness failures. Do not label its partial run green or repeat the
  entire suite while the same cause remains. A Windows temporary-fixture broker
  CLI exit2 does not explain the Linux -6 failure; the cause remains UNKNOWN.
  Fresh exact-head independent review/required CI remain Root-owned. SOURCE
  control is UNISSUED; no real data collection, Book, fullrun or merge occurred.
- Concurrent Native validation also produced MemoryError under low available
  commit memory. Preserve the failed attempts and their cost; serialize bounded
  checks and distinguish resource failures from financial or broker defects.


## 2026-11-01 — PR709 912 review: row-local provenance and current derivation parents

- Financial metadata is a row value, not a frame-wide column switch. Partition
  the existing TTM/panel/lag calculation by native/legacy mode and source; an
  unrelated typed-null issuer or another source for the same issuer cannot
  erase legacy diagnostics or splice its history. Legacy stays UNVERIFIED;
  unsupported explicit metadata stays UNKNOWN, with no admission upgrade.
- Every derived GP refresh validates the current revenue/cost value, currency,
  original scope/period and proof, including cached calls. A changed or missing
  cost recomputes/refuses the bundle and margins; independent direct GP remains
  observed. Keep OCF minus abs(CapEx) consistent before every valuation guard so
  a transient sign error cannot delete valid unchanged FCF history.
- Optional proof/context checks depend on non-null evidence in that row. Null
  columns added by another issuer must not revoke a legacy payout. Explicit
  malformed/conflicting evidence still refuses. Serialize malformed scalar
  evidence as text at disk projection so mixed Parquet columns retain the same
  refusal rather than failing during Arrow conversion.
- Validate full native identity/entity/scope/segment before quarter cumulative
  addition or subtraction. Use the canonical native scope in parent identity,
  including nullable metadata equivalence. Refusing synthesis must preserve an
  independent direct quarter or annual cumulative observation and block false
  five-component core readiness.
- Separating source histories exposed a legacy missing-field scalar in SAGE
  derivation: missing optional metrics need indexed missing Series. Preserve
  unidentified candidates as separate rows and retain precise unknown reasons.
  Unknown-CIK-only groups also need indexed transform for rolling statistics;
  an empty group is UNKNOWN, not an exception or a fabricated issuer.
- Initial combined43-case verification recorded two errors (legacy missing GP
  scalar and mixed proof Parquet types), followed by the unknown-CIK empty-group
  probe error; preserve all logs/costs. Native runs
  remain sequential under low commit-memory headroom. No actual data/fullrun,
  Source control, T2 consumer execution or canonical/economic write is implied.


## 2026-11-01 — PR709 pre-push A6: current ratios have distinct semantic parents

- Scoped43-case and earlier family passes did not cover changing only revenue
  while FCF stayed60. A6 actually observed stale margin0.12 after500-to1000
  revenue; its Rule40 expectation was initially static, not observed output.
- FCF CAGR depends on FCF history; current FCF margin depends on current FCF and
  revenue values/units/scope/period. Recompute the existing clipped margin ratio
  with its own denominator evidence. Zero/missing/incompatible revenue is null
  with a reason; valid signed observations retain the existing arithmetic.
- Rule40 uses existing current revenue growth + current margin with unchanged
  clipping. Growth is refreshed on every cache hit; missing growth is UNKNOWN.
  Revenue/growth changes alone must not delete unchanged valid historical CAGR.
- Preserve9c62 checkpoint/private seal and failed A6 evidence. Add an actual
  direct/cached/Main regression for0.06 margin/0.16 Rule40 plus unit/scope/period,
  growth-only, missing/zero/negative cases. No Source/data/T2/fullrun/Book action.

### 2026-11-02 — Preserve row modes and malformed evidence across public consumers

- PR709 exact3d CI41316800847 completed SUCCESS, but its exact-head review
  still found five actionable edges: public guards deleted legacy history;
  null primary proof cells hid valid aliases; YoY omitted issuer/scope checks;
  mixed malformed text aborted Parquet; guarded forward P/S changed the
  existing growth clip. CI success does not resolve those findings.
- The existing writer stopped at a usage limit before editing. Root verified
  its failed/idle state, clean exact3d checkout and existing checkpoint, then
  archived and reassigned the same seven-path exclusive lease. No new
  worktree or parallel product writer was created.
- Reuse the same row mode and original proof validators at public boundaries.
  Preserve legacy observations as UNVERIFIED without typed admission. Apply
  YoY context checks before downstream growth consumers. Serialize malformed
  textual scalars with a reserved marker that cannot become a verified
  reference; retain numeric price/valuation features as numeric columns.
- The new mixed public-path test caught heterogeneous block assignment
  changing float columns to object and breaking numpy isfinite. Per-column
  restoration preserves dtypes. Initial test startup used Python environments
  missing requests; the existing A1 virtual environment supplies dependencies
  without installation. These failed attempts are not successful validations.
- Independent static A6 on89b07d39 identified three remaining type-role edges:
  container references could become valid nonempty strings, and already valid
  numeric CIKs/numpy datetime clocks could become malformed markers. Preserve
  the existing accepted identity/clock types, and allow JSON containers only
  for structured proof/context roles. The intermediate55 normal/-O successes
  do not supersede these independent findings or certify the replacement head.
- The6fca9511 delta review also rejected date objects converted into nonempty
  reference strings. ISO conversion belongs only to clock/date roles; all
  supplied non-string scalar/container reference types remain malformed.
  Root's attempted early stop found multiple Python launcher owners and
  refused without terminating anything; the6f local suite completed normally.
- Current d3 Codex found two further public edges despite scoped local/A6
  passes: feature projection omitted top-level entity and per-field _entity,
  removing an original identity contradiction; rolling margin stability was
  computed before invalid operating margins were masked. Preserve every
  validator-consumed identity and validate ratio operands before history or
  score consumers. Refusing a current margin also invalidates retained margin
  stability/trend on direct/cache paths. Prior scoped success is not global
  completion. Superseded side-effect-free CI41373001629 was requested cancelled.
- The new identity regression first exposed a related nullable selected-field
  case: field-level identity contradictions must be checked even without a
  separate scope witness; absent selected cells must coalesce to the owner
  just like absent proof aliases. Preserve conflicting supplied values and
  valid mixed-row readback controls together. Two initial synthetic failures
  were retained before the corrected two-case pass; no actual Source read.
- A6 then identified and Root reproduced a cross-period margin-scope gap:
  consolidated and subsidiary ratios were individually valid but the10th
  quarter's rolling statistic mixed1old+3new contexts and returned-0.1.
  Bind ratio value/unit/context/proof together, persist it through projection,
  and retain the original last8/min4 formula only within the current context.
  Equal ratios after a parent-scope change still invalidate old history.
  The small reproducer first had a whitespace SyntaxError, corrected before
  reproduction; no data or Source execution occurred. Prior6a57-case normal/-O
  successes remain earlier-head evidence, not proof of this new scope edge.
- Real financial-only consumers R1/R2/R3 actually reused the same11 local
  objects597798B each, Reader16700 rows/same generation+rowset, existing B002
  and issuer-only partial snapshots. They finished29.344/20.422/21.296s,
  with38081/45301/55617B owned outputs; Source/PIT/current/ER/A5 stayedfalse.
  Expanding the already retained SEC index8→37 using the existing parser
  raised the8x18 finite-cell count46→64, not144/144. No new provider calls.
- The retained actual TTM proof showed mixed direct-quarter/YTD alternatives
  and an implicit nested cumulative derivation. Native context refused that
  ambiguous lineage while the amount remained observable. Emit explicit
  selection/add/subtract proof roles with separately verified native, flow
  and cumulative date spans; never accept a changed period without an original
  matching proof or invent missing quarters. Earlier R1/R2/R3 remain immutable.
- Current bb Codex also found late ROE validation leaking into trend/turnaround
  composites, and undated Companyfacts placeholders replacing valid FSDS/cache
  latest rows. Validate native equity/ROE/debt before their histories and
  preserve compatible parent proof bundles. Prefer dated consumer views while
  retaining undated candidates with no history; do not erase stored candidates
  or trigger broad collection because NaT sorted last. Superseded PR CI
  41376473570 was cancelled, not passed/failed; no transactional workflow ran.
- Two preparation reviews exceeded wall budgets: financial caller T2 240/180s
  and host-output-boundary review187/90s. Both retained their artifacts/costs
  and stopped. These are not cap-compliance evidence or Source executions.
  General-host explicit control/object counters exclude unmetered registry,
  schema and package/DLL I/O; whole-process RSS is NOT_CERTIFIED, never zero.
- The first full60-case closure attempt exposed one direct-GP positive
  regression: new period-selection/add/subtract proof roles were treated as
  cross-measure financial derivations. Preserve valid direct GP and keep
  economic revenue-minus-cost lineage distinct from validated period-only
  operations; all unknown derivation roles remain conservative. The corrected
  four affected regressions passed before the new frozen-head full validation.
- Independent A6 on4f05 reproduced refused FCF/ROE plus an OCF unit/proof
  contradiction leaving old cashflow and union turnaround flags positive.
  Validate positive leaf signals against their current native parent, then
  rebuild aliases/unions; preserve a valid independent OCF signal when only
  CapEx/FCF is refused. Projected aliases without selected leaves require all
  possible parents. The4f60-case normal/-O passes precede this added edge.
- The87074 delta fixed those aliases but independent A6 also reproduced null
  OCF units and infinite amounts retaining a positive signal. Native context
  alone permits absent units; a positive signal additionally needs a finite
  non-boolean amount and an explicit three-letter monetary unit.
- Current a79 review found a second historical consumer rebuilding refused
  comparisons in monthly trends, plus legacy payout losing valid income/FCF
  when market cap was missing. Reuse native/source partitions and context
  comparisons before trend differences, adjacent acceleration and composites.
  Native payout uses guarded converted denominators; legacy payout retains
  original reported income/FCF without a market-cap dependency. Preserve A3
  checkpoint b2be2a7b and close its writer before resuming the financial lane;
  superseded side-effect-free CI41384200304 was cancelled, not passed.

### 2026-11-02 — Issuer partial references are separate from full A3 research

- Existing R13 and financial-only outputs are not full A3 packets. Keep full
  Methodology/Moat/market/scenario requirements unchanged; bind the actual
  archival result, financial Reader receipt and issuer snapshot through an
  additive partial-reference replay. No security crosswalk or Source/current/
  ER/A5 authority follows from internally matching bytes. Expired/unknown
  declarations remain visible and are never renewed by replay.
- Saved partial results contain immutable upstream references too. Preflight
  those IDs before row errors; a changed financial hash mixed with its old
  result is an identity conflict, stronger than the initial regression's
  expected row-local replay mismatch. Preserve the failed expectation.
- Root's R4 PowerShell preparation converted ISO text into UTC DateTime, then
  DateTimeOffset.Parse lost the offset through string conversion and falsely
  reported future expiry as expired. It stopped with Native0/Source0. A typed
  DateTimeOffset cast preserved the original GO/host and completed Native1 in
  29.046s. Never fix clock handling by extending expiry or rewriting old times.
## 2026-11-03 — Bind Codex issue-comment receipts without bypassing review gates

- A clean bot issue comment is absent from the PR review-submission endpoint.
  Exact-head E3 reviews therefore remained blocked despite actual clean receipts.
  Keep all three required checks, maintainer attestation and trusted default-
  branch execution; add only a separate authenticated comment protocol.
- A mutable summary's null finding flags are not evidence of no findings. Pair
  the latest completed full-SHA summary with an unedited explicit clean receipt,
  trusted Bot/user/App IDs, same repository/PR scope, original API clocks, unique
  commit-prefix expansion and complete exact-head resolved-thread pages. Record
  both body hashes and refuse newer findings, pending state or partial pages.
- The compatibility PR cannot run its own gate implementation to approve
  itself. Preserve bootstrap failure and obtain review through the currently
  trusted gate; never force a check success or relabel a failed gate as passed.
- Keep existing outer v2 schemas for strict Source/census readers; version the
  added receipt payload separately. Publish one final evaluator JSON in the
  workflow log so an internal legacy-then-comment probe does not look like two
  conflicting accepted evaluations. Other consumers retain their own admission.
- Independent A6 on3c828ae5 reproduced order-dependent PASS for tied latest
  clean/pending summaries or clean/invalid receipts, and arbitrary priority
  claims inside the permissive clean-line/footer pattern. Reject every latest
  timestamp tie and accept only observed fixed clean text/cheers and the exact
  About Codex footer (whitespace variations only). Earlier scoped passes did
  not cover these negative cases and are not proof of the corrected head.

## 2026-11-03 — Clear current ROIC when a selected native parent is refused

- Exact F6 Codex review on PR709 reproduced eight synthetic quarters with a
  final same-unit/scope asset conflict: assets became null, but unconditional
  ROIC carry retained 0.07181818181818182 through the public valuation guard.
  Stop attestation/merge; side-effect-free CI41498142054 was cancelled, not
  passed. Previous E3/F6 checks did not cover this current-parent refusal.
- Recompute native ROIC from finite, non-boolean, non-refused current amounts
  and compatible original evidence in both panel and public/cache paths. Bind
  the actual selected current liabilities (including zero), or the explicit
  30% total-liabilities proxy, through cache and feature-store readback. Keep
  zero/negative operating income and legacy research formulas; clear only the
  refused contribution, without removing the candidate or its other evidence.

## 2026-11-03 — Separate clean review evidence from bounded decoration

- The first compatibility parser pinned two complete cheer lines. Genuine
  exact-head receipts later used Breezy!, :tada: and :rocket:, blocking delivery
  despite the unchanged explicit clean assertion. Preserve those failed gate
  observations and the cancelled financial checks; do not re-review to fish for
  a favorable phrase or treat a clean local probe as a protected gate PASS.
- Keep the complete receipt fullmatch and every existing Bot/App, immutable
  body, full-SHA summary/API, clock, newer-finding and resolved-thread condition.
  Only the decoration slot gains the observed exact Breezy! literal and one
  bounded lowercase ASCII shortcode. Arbitrary prose, multiple/combined tokens,
  overlength names, modified footers and priority/finding markers still refuse.
  No observation-clock or attestation-authority change is part of this fix.
- This PR must bootstrap through the currently trusted default-branch gate.
  Its new parser cannot approve itself; financial57bf and partialA3 checkpoints
  remain separate, with a fresh current-base head/checks after integration.

## 2026-11-03 — Validate original proof identity independently of optional scope

- Actual PR709 review on315664dc found another-issuer original shares proof
  without scope keys could be hidden by the persisted context. Reproduce the
  shared validator and public valuation, not just a caller: contextCIK1,
  market cap1000 and EP0.05 incorrectly survived original proofCIK2.
- Compare every used original identity independently of scope presence. Keep
  explicit selected source scope distinct from stored derived context; stored
  context alone cannot replace missing original scope. Preserve actual unit/tag
  selection and existing fiscal-period algebra, zero/loss and legacy behavior.
- Preserve the first diagnostic harness: Series.update did not add missing
  price-evidence keys, making its public-valuation result inconclusive. The R1
  dictionary-merge fixture reproduced the finding without Source/provider reads.
  Prior315664dc CI success is not evidence for the corrected HEAD.
- Independent static review then found a same-boundary wrapper shortcut.
  On312ad47b, parents:[], parents:[null] and a malformed parents value were
  reproduced as incorrectly retaining the stored scope; native_proof:null in a
  list already refused. Preserve the initial strict-JSON diagnostic failure
  (a refused value was NaN) and its corrected null-valued R1 output. Child-key
  presence is not wrapper evidence: recognize only existing period-valid
  derived structures/native batches and validate their actual original leaves.
- Independent readback QA found a prior false refusal in both315664dc/5dc54304:
  an absent selected flat scope cell became NaN in a mixed frame, then None in
  projection/Parquet and was misread as an explicit dimensions:null assertion
  conflicting with valid original dimensions:{}. CSV only passed because it
  reinterpreted None as NaN. Normalize transport-missing selected cells only;
  preserve actual selected{} and original proof null/{} semantics. Keep both
  good rows in one mixed-frame/CSV/Parquet regression. CI41553259226 was
  cancelled, not passed; prior good-fixture failure and diagnostics are retained.

## 2026-11-03 — Pin authenticated completed review receipts without word lists

- Immutable clean receipts used Hooray! and Delightful! after the earlier
  decoration fix. Keep these current-head observations separate from a clean
  machine finding flag: the flags remained null, and only an actually completed
  full-SHA summary can accompany a clean immutable receipt. No stale-running
  override or favorable-phrase review retry is an admissible repair.
- Add an optional exact receipt-ID/raw-UTF8-body-SHA maintainer command, bound
  to a same-PR immutable GitHub comment and its actual event/API actor, clocks
  and current write permission. Only this pinned route permits one bounded
  ASCII alphabetic decoration token; preserve the fixed clean assertion, exact
  footer, trusted Bot/App, latest-unique receipt selection, full-head binding,
  all clock/security/finding/thread guards and existing evidence/schema names.
  Explicit bad pins fail closed even if a legacy review or reaction exists.
- Preserve financial9c and its seven file hashes/lease separately. This scoped
  gate PR must still bootstrap using the currently trusted default gate, never
  its own code or a fabricated bot reaction/check. Source/account/Fullrun0.

## 2026-11-03 — Isolate incomplete baseline components without admitting them

- Scheduled managed refresh41593690605 stopped before any provider GET on
  `MANAGED_BOOTSTRAP_INCOMPLETE_GRID`. Root's bounded retained-date diagnostic
  found38 of53 components complete for their own receipt windows and15 with
  missing earlier prefixes. That is not a lifecycle certificate for those15
  names: a first observed bar does not establish an IPO, and the local/hosted
  calendar versions differed. Do not identify the hosted failing ticker from
  a generic error or rewrite receipt dates to manufacture completeness.
- Keep strict bootstrap callers failing closed. A typed incomplete-coverage
  refusal may expose verified complete/held partitions only after every
  selected original/normalized archive passes existing integrity checks.
  The managed component consumer holds incomplete grids before identity,
  provider or backfill work, including names explicitly listed for backfill.
  Hash/bytes/schema/malformed rows/raw-split mismatches remain global failures.
- Preserve prior holds and WATCH history. A partial producer completion must
  separate held/reused/updated counts; zero eligible updates/reuse must leave
  a BLOCKED journal and meter and return non-success. Synthetic regression
  proof is not current market coverage, account-rights evidence, permission to
  replay the spent control, recurring activation or Source/PIT admission.
- The private-capture smoke also registers imported campaign suites. A bounded
  author check must select its own defined test classes explicitly; loading
  every exposed class silently widens the run. Preserve the interrupted broad
  attempt as NOT_COMPLETED and do not count it as a validation PASS.
- Tier1 launches absolute test-file paths. Bootstrap the new smoke's repository
  import path explicitly and verify that entrypoint with isolated Python;
  a developer shell's PYTHONPATH must not be its hidden CI prerequisite.

## 2026-11-03 — Preserve original null scope across selected metadata transport

- Actual PR709 CI41555546135 failed two positive financial controls despite
  the earlier focused identity/readback QA: annual1000 and cumulative350 became
  NaN. Preserve that failed run; 234/235 scripts passed, not the complete gate.
- On unchanged financial9c plus protected master, both failures reproduced.
  Selected flat None had correctly become missing, but its remaining partial
  scope was compared as a complete witness against original dimensions:null.
  Coalesce only missing selected scope keys from the actual original proof,
  before reading persisted derived context. Keep original null versus {},
  explicit selected conflicts, owner identity and original-source conflicts
  distinct; stored context cannot supply the missing authority.
- Apply existing selected currency/tag filtering before accepting a nested
  context-shaped proof as a scope witness; an excluded alternative cannot fill
  missing original scope or become a new operand through coalescence.
- Retain the original1000/350 expectations and negative scope cases. Exercise
  cached public valuation, zero/loss and CSV/Parquet alongside the two actual
  failed tests before one fresh-head hosted CI; never mask this as an infra retry.

## 2026-11-03 — Select scope witnesses with the actual native operand period

- Actual Codex4452057560 on9603 found that a lower-ranked YTD retained for
  audit could erase a selected direct-quarter flow. Direct Q2 alone returned
  selected300/context/flow300; adding a differently scoped January-June audit
  alternative kept the selected300 and empty slot refusal but nullified context
  and flow. Preserve this repro; CI41597703728 was cancelled, not passed.
- Reuse the existing proof_span selection hints for raw alternatives only.
  Preserve standalone period failures and all same-selected-period conflicts.
  Native selection wrappers and native/flow/cumulative batch operands each carry
  their existing period hint; actual YTD arithmetic parents retain their own
  input spans and must all agree on scope/issuer even outside the output quarter.
  Unknown/malformed spans are not sufficient evidence to discard an operand.
- Share the existing batch hint calculation with period validation rather than
  introducing a second fiscal algorithm. Test both audit input orders, native
  batch hints, real YTD subtraction/addition, same-span/foreign-owner conflicts
  and no matching operand. Keep all audit provenance and the original values.
- Before checkpoint/publication, parallel static QA found the first hint repair
  could hide the previous operand in the existing bare nested-list YTD form.
  Reproduce scope and foreign-issuer false acceptance, preserve the private
  65-case results as superseded evidence, and mirror proof_span's own-hint /
  previous-no-hint rule. No unsafe private version was pushed or approved.

## 2026-11-03 — Bound pinned review decoration by token and terminal punctuation

- Financial573 had current CI success, independent QA and an immutable clean
  receipt with completed full-head summary, but the observed Bravo. token failed
  the pinned grammar's exclamation-only terminal. Null flags remain nullable;
  no maintainer signal, merge or favorable-word review retry repaired that gap.
- Extend only the existing pinned single ASCII alphabetic token (1..32 letters)
  to one terminal ! or .; add no word allowlist. Preserve bare/unpinned/dispatch,
  fixed clean assertion, authenticated pin, raw hash, head, clocks and all guards.
- Reproduce the actual bot body in a clearly synthetic maintainer test fixture;
  local acceptance is not live authentication or gate approval. Preserve573
  financial bytes/CI/QA and710 separately; bootstrap from the trusted default.

## 2026-11-03 — Close registered Source proof dependencies and reviewed lineage

- Source715 hosted CI41621414559 failed234/236 although the new managed smoke
  passed. Its new registry member was absent from A6's independently fixed
  proof closure, leaving the temporary proof root incomplete and the explicit
  235-program oracle stale. Pin the actual new program and both managed/prepare
  helpers, with exact-once236 and omission/changed-byte negatives. Copying only
  the fixture or deriving mandatory trust from mutable runner rows is insufficient.
- P0-4 correctly rejected the changed protected runner after frozen4f17. Root
  explicitly reviewed the sole registration-line delta and authorized the fixed
  anchor05a9 in both verifier and independent test. Preserve protected paths,
  ancestry, dirty-state checks, frozen source/bundle/requirements and the existing
  generator pin-only rule. Advancing this literal is reviewed verifier code;
  the failed05a9 CI remains failed and the new exact head needs fresh review.
- Prepare and validate this correction locally while Main is frozen; publish
  only after the coordinated final master is accepted. No canonical bundle
  regeneration, old100/169-suite replay, provider capture or runtime activation.
- The Native Source environment serializes PyArrow26.0.0 while the frozen P0
  contract pins23.0.1; the original P0 check also exposes Windows README CRLF.
  Preserve both failed byte comparisons as ENV_PIN_MISMATCH/BLOCKED. Separate
  the Foundation closure checks from canonical P0-byte acceptance; never
  rewrite the bundle, requirements or verifier to turn environment drift into
  PASS. Final exact-head hosted required CI must still run the complete checks.

## 2026-11-05 — Reconcile managed coverage at one exchange session

- A verified refresh checkpoint can describe a partial batch. Keep its existing
  status and report policy scope separately from the current, held, pending and
  outside-scope counts. Count only exact-session coverage from the verified
  checkpoint and validated prior chain. A held component takes precedence.
- Test a capped batch with prior same-session coverage and stale SPY, a subset
  that leaves SPY outside scope, held siblings, and complete reuse. Keep the
  aggregate diagnostic in the result and preserve checkpoint and meter bytes.

## 2026-11-03 — Separate legacy TTM completeness from admission readiness

- Actual Codex4454143038 on ebd2 found that clearing legacy readiness flags
  also disabled the existing age-bounded monthly TTM fallback. With panel
  forward fill disabled, four complete quarters produced revenue400, but a
  later missing quarter made the monthly join null; restoring only the old
  numerical signal restored400. Preserve that repro and cancelled CI41627870774
  as CANCELLED_NOT_PASS, rather than treating its earlier checks as completion.
- Preserve a separate numerical-completeness signal for the legacy fallback.
  Keep legacy ready/raw flags zero and evidence UNVERIFIED; retain the old
  cache witness, acceptance-time/maximum-age limits and native/unknown exclusion.
  Coalesce only truly missing old/new-cache cells; explicit zero or invalid
  signals cannot use an older ready flag. Retain the signal through feature
  projection/normalization and test zero/loss income and CSV/Parquet without
  granting Source or ER authority.

## 2026-11-04 — Publish failure when review evaluation never completed

- Actual review gate41644493411 attempt1/job125946147847 hit HTTP503 after
  recording the PR head, then failed before evaluator outputs existed. The
  publisher's loose missing-output/zero comparison nevertheless posted green
  check125946240966 with no review evidence. Preserve that failed attempt and
  rejected false green; only the later real evaluator success permitted merge.
- Derive publication from successful context and evaluator outcomes, exact
  zero/status/evidence outputs and the matching current-head evaluator result.
  Missing, skipped, malformed or contradictory evidence must publish failure
  on the known head, replacing any old green. Keep the trusted default checkout,
  all review/attestation/clock/thread gates and the three evidence types.
- Execute the actual publisher script against the captured no-output shape and
  existing accepted evidence paths. A local synthetic payload is not a GitHub
  review, a posted check, Source admission or permission to execute a portfolio.

## 2026-11-04 — Parse FSDS report dates as calendar values at ingress

- A bounded retained SEC 2019q2 sample reproduced 48 report dates becoming
  1970 because generic pandas conversion interpreted integer YYYYMMDD as epoch
  nanoseconds. Bind the actual sub.period and num.ddate member-prefix hashes
  and verify the restored dates against their original tokens.
- Preserve the two raw TSV date columns as text so a blank cell cannot make
  valid dates look like decimal numbers. Accept exact YYYYMMDD and ISO dates,
  coerce invalid tokens to missing, and keep the existing accepted timestamp
  conversion. A prefix replay does not reprocess the archive or validate
  historical publication clocks or point-in-time admission.

## 2026-11-06 — Batch one verified Form345 generation into the existing review store

- Parse the same Source bytes that were hashed. A second read from the live
  sync path can race the next generation. A recent window can bisect an
  accession if event clocks differ. Hold the whole accession in that case.
- The retained November 5 Drive generation produced five actual Form4
  requests and 39 pending A3 references in an isolated store. Preserve the
  original source and exact identity assertion hashes. Supplied assertions
  and local readback do not establish scheduled identity approval.
- One actual 13F store contained 179 events across two quarters. Read one
  latest directly reported share position into the existing pending A3
  reference with the raw hash and exact CUSIP. Preserve incomplete snapshot
  status, unverified supplied identity and an unchanged store inventory.
  Complete comparable manager coverage is a separate requirement.
- Require an explicit owned output for batch attempts before touching the
  shared Registry. A late 13F amendment for an earlier quarter must never
  displace the latest report period for a current review.
- Actual pending A3 references read back locally while the A0 lookup refused
  the 46,345,847-byte Source receipt at its 4 MiB file cap. The original
  generation carries a large replacement-scope proof. Preserve the original
  hashes and validate a bounded filing projection before wiring scheduled
  A0 transport.
- Scope A0 readback to the exact request IDs, so older receipt chains do not
  consume the current batch's memory. Pack the original Source leaf in
  bounded compressed parts. Verify both transport and original hashes,
  the original Source clock and per-event XML binding on readback. Validate
  eligibility at the recorded Source generation and require the original
  request decision to precede expiry, even when the later read is historical.

## 2026-11-04 — Bind Forward replay to the scheduled NYSE close

- An observed 2026-01-05 cutoff replay changed a missing required BBB fill into
  a pending fill when only a 2026-01-06 row was added. Synchronous one-session
  delay could also pass the lag check. Future prices must not change a required
  transition's eligibility at a fixed cutoff.
- In an explicit-cutoff next-close research replay, schedule the next NYSE
  session first. A later scheduled session is pending; a due session requires
  one valid close on that date for each entry, rebalance and exit. Apply the
  same rule to coverage and fills, and bound prices, cost inputs and marks.
  Retain the existing lag-only, inferred operating-cutoff and other fill modes.
- Check both completed future-tail variants as well as refusal parity. Verify
  that a final cash target liquidates held names at the exact due close even
  when that target contains no ticker to supply the last marking period.
- Independent QA reproduced a malformed explicit cutoff falling through to
  legacy delayed execution and production-valid metrics. Validate a supplied
  Forward close date before pricing and redact results on invalid dates,
  while preserving protected output cleanup and the omitted-cutoff contract.
  Check Pandas and NumPy NaT before conversion; the generic NumPy NaT can
  raise even with errors=coerce and previously bypassed stale-output cleanup.

- PR720's first hosted validation (run 41845931219, job 126629292460) passed
  the broker replay smoke and 235 of 236 registered programs. The agent-board
  proof refused the changed replay bytes because five current-equivalent
  catalog entries still pinned the old dependency. Rebind those exact Git
  bytes under the reviewed 43a00000 base and preserve historical source
  references, classifications, negative checks, and the failed CI record.


## 2026-11-06 — Read the SEC raw 13F amendment cover

- Run 41963243732 / artifact 13388404682 parsed at least one required-quarter
  filing for 30 managers. Five of 34 satisfied the per-accession CUSIP mapping
  thresholds. Keep source parsing, mapped coverage and weighted publication
  distinct. The due-period parse failure was accession 0001104659-26-104387.
- SEC presents the same cover as rendered HTML at the xslForm13F_X02 path and
  as a separate raw XML document. Resolve the raw URL first, preserve any
  historical viewer cache, and restore both explicitly named cache paths.
  For a viewer alias, validate complete XML and bind filer, quarter and form
  before caching. Independent review reproduced truncated XML and viewer HTML
  containing the type tag, which passed the legacy type-only regex.
- SEC's filing page identifies this amendment as a restatement. Local direct
  raw and complete-submission requests returned HTTP 404. The isolated cache
  recovery and standalone reader tests do not certify hosted SEC retrieval
  or repair the independent CUSIP coverage gate.


## 2026-11-05 — Separate daily rotation review from the After-Close Paper result

- In After-Close run 41957430178, ETF and theme steps completed before the Paper
  dry-run failed. Verify a rotation receipt against its exact run, attempt,
  exchange session and artifact hash. Keep the parent failure and other monitor
  evidence intact when the independent research receipt is valid or malformed.
- Require the same 22 settled exchange dates and adjustment basis for current
  and prior relative strength. A missing peer can suppress a cohort rank but
  must not erase valid stock vs SPY research. Price-only requests need stable
  stock/session IDs and private byte readback; they grant no A3/ER completion.
- The full local workflow-artifact smoke passed the 92 monitor cases, then
  hit the unchanged daily-capture test's Windows path-separator expectation
  (test line 2381: Bash / versus pathlib backslash). Keep this local failure;
  do not change capture code or weaken the test. The required hosted Linux
  validation remains the integration gate.

## 2026-11-07 - Reuse frozen FRED recovery on current Main

- The existing Source owner froze 30385b1f on November 5 and released its
  Native slot with product writes disabled. Reconstruct that reviewed causal
  change on current Main without modifying the Source worktree or its lease.
- Use authenticated current FRED JSON when a key exists, retain keyless graph
  CSV and immutable archived CSV reads, and reject keyed HTTP 200 CSV early.
  Original current-vintage rows retain the actual retrieval availability clock.
- Refresh only the two current-equivalent Reader/Lake catalog dependency sets.
  Historical test bytes and pins remain isolated temporary fixtures. A local
  POSIX 0600 permission assertion also failed on the protected Windows base.
- This parser repair leaves the missing A4 request producer, current coverage,
  JSON-to-CSV derivative lineage and completed Drive execution verification
  to separate actual evidence. Stored history alone is not current admission.
- Manual Foundation's script entry ignores unittest name arguments and starts
  its entire suite. One unintended local full run was stopped and preserved.
  Load the six selected methods explicitly for focused verification.


## 2026-11-07 — Retry only incomplete daily rotation windows

- Scheduled run 42328840376 persisted its exact private ETF object and three
  A3 review requests. The actual scope was 37/42 ETFs and 17/24 watch stocks.
  Preserve that PARTIAL receipt and the separate parent Paper failure.
- One bounded local lookup of the 12 held symbols returned complete 22-session
  adjusted windows. Local yfinance was 1.2.2 and hosted was 1.8.0, so the probe
  proves a current scoped recovery and leaves hosted recovery unverified.
- Reuse the existing download-batch helper for one missing-only retry in small
  batches. Recheck exact sessions and adjusted values after every attempt.
  Valid windows stay reused and persistent gaps stay explicit.

## 2026-11-07 - Finalize the committed Source generation after timeout

- Actual Source run 42356911398 at c1796cff collected 1,155 datasets with no
  provider failure, including all 13 A4 FRED identities. The quality report
  retained two SEC coverage gaps and unverified historical PIT/completeness.
- The run wrote generation 30 at commit 1b490a54 / catalog e5d7004f before
  its 120-minute timeout during POST_COMMIT_RESTORE. Collection, commit,
  completed readback and an execution receipt are separate facts.
- Finalize the exact stored commit/catalog and original collector code through
  the existing workflow. Preserve full remote pack checks, recheck before
  receipt publication, and separate the actual finalizer run from the original
  cancelled source run. Reuse data without another provider call or data commit.
- Keep missing, invalid, ambiguous and existing incomplete executions distinct.
  An already completed receipt is reusable, while a second receipt would make
  the generation ambiguous. Preserve cancellation and partial-quality exits.

## 2026-11-07 - Parallelize the existing four-pack read stage

- Actual Source run 42356911398 spent about 18 to 20 minutes in each full
  retained-pack verification. It stored generation 30, then timed out during
  post-commit verification. Provider collection and remote read time differ.
- Use four read transfers and checkers inside the existing four-pack fresh
  stage. Preserve TPS 2, the 80M/HARD setting, per-file and stage size checks,
  full remote pack/member hashes, independent publication rechecks and one writer.
- Completion order cannot affect acceptance. Keep partial-file costs and cleanup
  on errors, timeouts and cancellation. Concurrent buffers and internal retries
  leave wire bytes unknown. Offline tests do not establish an actual speedup.

## 2026-11-07 - Preserve explicit missing releases in current A4 inputs

- A synthetic DGS10 source with November 3 valid and November 4 missing selected
  the November 3 value for the November 6 decision. The normalizer and release
  aligner both discarded explicit nulls before backward alignment.
- Preserve missing rows in the normal A4 build. After their proxy availability
  clock, omit affected metrics until a new valid release. Keep ordinary gaps
  between releases and the public helper's default nonmissing reader behavior.
- Independent QA also found HY context dropping the current null and comparing
  two earlier values. Require a valid current HY observation before widening.
- Resolve equal availability clocks by observation date. Retain current-vintage
  FREE_PROXY, actual Source collection clocks and the historical-AB prohibition.
- The first private gen30 A4 read reached the public consumer with twelve macro
  inputs but lacked one sparse-checkout contract file. Materialize only its
  unchanged protected Git bytes and repeat the consumer on the same request.
  Keep the failed attempt; do not rerun provider collection or the Source restore.

## 2026-11-08 - Reuse original scoped asset evidence during managed refresh

- The managed bootstrap already verifies scoped capture archives, including
  matching receipt/manifest asset responses. Reuse those verified original IDs
  instead of requiring separately uploaded copies. Legacy archives still need
  standalone evidence, and explicit null, malformed or conflicting references
  retain their hold/refusal behavior.
- Coverage restored from a completed journal does not establish identity.
  Reverify selected original identity on later sessions without replacing the
  newer cutoff or certifying another historical grid. Publish no partial ID
  sink before all selected archives pass integrity. Keep incomplete-grid holds
  and fresh metered provider-ID comparison for every missing window.
- Clock-format validity is not timestamp causality, current freshness,
  historical issuer identity, supplier rights or PIT admission. This offline
  change grants no collection, upload, budget reset or activation authority.
- The first synthetic consecutive-session test omitted required meter identity
  fields and failed before its second session. Complete the fixture rather than
  weakening the meter; verify linked final meters and journal state on retry.
- The private-backfill module's `load_tests` also adds the campaign suite.
  Normal discovery therefore runs that larger registered set. Select named
  archive/identity classes for the optimized check instead of repeating it.
- PR731 CI at c653b768 passed 235 of 236 files. The registered agent-board
  failure came from a bootstrap mock lambda rejecting the helper's new explicit
  identity keywords, reproduced in the focused 70-case managed control suite.
  Accept and assert those arguments in that mock while preserving its coverage,
  tail selection, update and provider-call expectations. Keep runtime unchanged
  and revalidate the registered control-plane main plus focused normal/-O suites.
- The first local registered-main check hit checkout ownership errors in child
  Git commands. Preserve that failed log and pass safe.directory through the
  test process environment only; do not change persistent Git settings or
  product checks to repair the local validation harness.

### 2026-11-08 Main cohort Reader consumption

- Repeated one-security feature calls repeat generation validation and common
  benchmark work. Use one invocation-local union component read per generation,
  retain original per-security row hashes, and release decoded batches after
  their last consumer. A cached transport alone is not a Reader consumer ACK.
- Preserve the entire requested roster and explicit missing rows. One observed
  technical feature is coverage, not ER eligibility or an investment score.
  A later global hash/proof/resource failure must clear earlier cohort values.
- The legacy transport read interface returns bytes before a caller can reject
  their size. A strict cohort budget therefore needs a bounded-read transport;
  use an exact local allowlist and pre-open size check rather than claiming a
  post-read byte counter prevents I/O. Reader charge counters are not wire/RSS
  measurements, and a failed operation may have unreturned decoded work.
- Independent draft review found optional-benchmark identity conflicts outside
  the global proof handler, post-read hash failures missing from byte counters,
  and retained raw files omitted from resource charges. Treat proof conflicts
  globally, meter reads in a finally block and reserve encoded plus decoded
  work. A checkpoint reference without child-membership proof stays explicitly
  unverified; it is not an accepted-cohort binding.
- Exact-head review found qualified-generation pin validation depended on which
  role first populated the cache. Require external qualification pins for every
  qualified cohort generation before caching, independently of subject/benchmark
  order. Synthetic subject-first and benchmark-first cases must both fail closed.
- The first optimized suite caught a QQQ role fixture changing ticker without
  rebinding its synthetic identity evidence. Rebind that honest QQQ fixture and
  keep its Nasdaq/SPY substitution refusal; do not weaken global identity checks.
  Preserve the failed receipt separately from the corrected HEAD's checks.
- PR732's first full required CI passed 235/236 suites; the registered Agent
  Board wrapper failed because the extended Shared Reader document's catalog
  dependency digest still named the prior bytes. Reconcile the exact document
  pin in the existing reuse catalog, preserve all runtime/safety pins, and test
  the full current REUSE_NOW inventory plus the original missing/changed-byte
  refusals. Focused feature tests alone do not check this shared dependency.

### 2026-11-08 Original A3 ER to independent model inputs

- A3's `validated_er` result is a horizon summary, not the original evaluator
  object. Replay original packet/result references, resolve `validated_er_ref`
  and preserve its full model/scenario/cost/clock object for separate policy
  admission. A reference-only index never grants economic or A5 authority.
- Keep the full requested security scope, including missing/unmapped rows, in
  coverage and feature identity. Do not shrink it to registry intersections or
  let an existing manual evaluation bypass a failed requested A3 reference.
- A valid A3 snapshot can still disagree with current runtime prices/RS. Compare
  actual session, price, return basis and horizons before using its ER. Negative
  fixtures must remain internally consistent enough to reach this cross-edge
  check; the original A3 RS formula and duplicate-input guards stay intact.
- Reusing the A2 loader also adds its code and JSON-schema dependencies to the
  executable closure. Cover that closure in source receipts and PR environments.
  A code push must not implicitly collect providers; reuse the existing normal
  daily-monitor or explicit manual capture path.
- Independent draft review found a model ER pin cannot authenticate current A3
  selection, thesis review or domain admission. Preserve the Registry's current
  reference/independent-review blockers, expose original candidates separately,
  and keep admitted ER/rank/proposal/last-success closed until that boundary is
  actually connected. A caller boolean is not a substitute.
- Tier-1's runner is a protected publication path with an exact 236-suite
  fixture. Avoid changing that anchor for this adapter; extend the already
  registered standalone multi-asset normal/-O matrix. Any later Tier-1 change
  needs its own exact fixture and verifier-pin update, without weakening guards.
- Native Windows validation exposed a source-closure path bug: Git object paths
  use forward slashes, whereas `str(relative_path)` supplies backslashes. Use
  `as_posix()` for exact Git blob lookups and receipt keys on every platform;
  retain the byte-for-byte claimed-commit check. Preserve the failed receipt.
- Reconcile accepted-master lesson additions by preserving both causal sections.
  Windows Git capture needs explicit UTF-8 and per-command author identity for
  merge preparation too; keep failed harness output and persistent settings intact.

## 2026-11-09 — Current A3 reference review is not replay or global readiness

- Original Registry/ER replay does not authenticate current A0 selection or an
  independent reviewer. Bind the complete original task/completion/QA graph and
  principal identities in a separately reviewed policy; never derive trust from
  incoming candidate flags, a summary-only QA artifact, or a model name.
- A purpose-specific forward reference may reuse the existing completion and
  original-domain verifiers while the global materializer remains BLOCKED.
  Keep historical PIT, Source admission and account authority separate. Omit
  only the review profile from its base-policy hash to avoid a pin cycle while
  preserving all original model, cost and risk pins. Preserve every requested
  stock and its held reason after final runtime price/ER refusal.
- A branch switch can remove a manually hydrated tracked sparse dependency.
  The first five synthetic checks stopped at the native A4 verifier because
  its market contract was absent. Restore only the exact current Git blob
  create-only, verify bytes/hash and diff zero, and preserve the failed log;
  do not change DATA_BLOCKED or the positive test's expected native result.
- Independent review found that pinning raw review bytes alone left descriptor
  clocks/expiry caller-renewable. Pin the entire binding as well, then check
  graph creation after original QA/completion and expiry within original bounds.
  Reuse the original context's cutoff string when replaying a byte-bound report;
  equivalent Z/+00:00 timestamps do not make its raw content hash identical.
- Include optional artifacts nested in the original QA bundle in the same
  transitive count/byte/identity preflight before the planner hashes them.
  A bounded top-level inventory alone does not bound the reviewer's operands.

## 2026-11-09 — Label maturity belongs to training, not the decision universe

- The existing walk-forward kernel filtered the entire frame by complete
  forward labels before enumerating test months. This silently removed recent
  valid feature rows and could make stale holdings appear to be a current
  reevaluation. Keep label-free decisions separate from strictly matured
  training rows; unknown future outcomes are not zero or a reason to invent
  a future price. Keep performance labels out of adaptive learning until mature.
- Full-period market-cap coverage, dollar-volume maxima and compact-universe
  sample thresholds can let future cohorts change old eligibility and fits.
  Derive those statistics from the actual anchor-as-of training snapshot and
  freeze them for its predictions. Test independent nonempty fit/predict runs
  after future feature/label/coverage mutation, not two blocked runs or reused
  caches. Preserve explicit availability and the evidence-end boundary.
- Bump the incumbent reuse epoch for the changed modeling contract. Keep raw
  sources and old artifacts intact; code tests do not certify their historical
  PIT, authorize a Fullrun, or change the registered Main/Concentrated policy.
- A late-published row for a previously absent historical month can shift an
  index-based retraining anchor even when its own prediction is refused.
  Determine observable decision months at their own cutoff before assigning
  anchors; test the real fit/predict schedule after inserting a late-only month.
- The separate legacy `9b23` audit found that a fixed 126-day separation alone
  cannot prove maturity of 12/24/36-month targets, including latest-model
  fallback paths. Preserve the newer exact-endpoint F0 maturity policy; the
  effect on any historical published CAGR has not been measured. Independent
  current-kernel audit receipt SHA-256:
  `410dfadf83454644c991db654ac1d4a29e9d0ba959f83c20ac367c7a2d4f4a5a`.
- A present-day 820-stock roster, current YF market-cap history fallback, and
  adjusted-close absolute price/liquidity filters do not prove historical
  membership, valuation or execution PIT. Those Source/basis holds remain
  separate from this H1; use identical integer-share/DGS3MO cash contracts for
  both portfolios, with no claim of actual backtest readiness or returns.
- Keep invalid/non-session decisions fail-closed, but resolve a final evidence
  boundary on a weekend/holiday to its actual prior completed NYSE close.
  Reusing a strict decision-date guard for final reporting can erase otherwise
  mature history; compare Friday/Saturday and pre-holiday/holiday outcomes.
- The upstream universe builder also used full-window market-cap coverage and
  discarded the original proxy collection clock. Evaluate the same cap/DV
  fallback at each observable month; a later month must not change which old
  month receives the degraded-latest fallback. Keep clocked proxy snapshots
  separate from historical Source/PIT admission, and never renew their time.
- An ADR ratio derived from the final raw price/share row cannot normalize all
  earlier dates. Use only original USD operands observable at the row cutoff;
  unknown ADR cap stays null and does not become a fabricated zero. Preserve
  the candidate through the incumbent missing-cap route where applicable.
- Independent H1B review found a forward liveness regression: latest cap
  coverage below 25% still needs the old bounded 1200-name retry when the
  observed frame's cap-mode threshold was met. Keep whole-frame coverage only
  for this fetch optimization, never for historical selection. Test the real
  universe call trace at 0%/24% after an insufficient initial600, and reject
  future proxy values even when the retry runs; all-history0% adds no retry.
- The first combined H1 full CI passed234/236 suites. Its starvation test still
  asserted removed local variable names, and its historical manual positive
  demanded that a current catalog pin equal an old feature hash. Replace the
  lexical guard with actual monthly selection/future-append behavior; reconstruct
  fixed original Git bytes and their pins only in the temporary historical
  fixture. Verify current/modified bytes are refused there and the live catalog
  is unchanged. This does not admit new production or historical reuse inputs.
- A shallow checkout may not contain an old pipeline object after its current
  pin advances. Preserve only the exact public tracked original as a bounded
  compressed test fixture, verify compressed and raw sizes/hashes, and test
  the missing-object path plus corrupt/oversize refusals. Never substitute
  current source for historical positive evidence or fetch missing history.
- The first shallow-fixture check wrongly assumed the reviewed feature module
  still matched HEAD; the real current blob differed and seven setups failed.
  Preserve that failed run, then bind both fixed public originals explicitly,
  use no-lazy-fetch local Git or their bounded archives, and verify each
  missing-object positive without recertifying the current source.
- The compatibility rerun's full local smoke was133/140, with seven unrelated
  sparse-checkout failures (missing notebook/aggressive modules). Preserve it
  as an environment-blocked full suite, not PASS. The current historical
  positive/negative manual subset passed in both modes; keep that scope
  distinct from hosted full CI and from the unchanged earlier engine tests.
- After exact sparse-input restoration, full local smoke was139/140: the
  untouched G6 executor test's frozen AST digest differed on Python3.14.
  Preserve the failure and version; earlier b86 hosted3.12.16 G6 success is a
  clue, not proof of environment causality. Do not change the protected
  executor/digest or label the full suite PASS; require current hosted CI.
- Label-free scored rows must not count toward downstream adaptive activation
  or displace mature target months from its lookback. Apply the outcome gate
  in the existing shared helper before month selection, covering both latest
  consumers while keeping recent decision rows intact. Test5mature+7unknown
  inactive and6mature positive weights invariant under unknown-tail append.
- Runtime attribution correction: the original b86 validate used CPython3.12.16,
  not the separate3.11 contract job. Keep old receipts immutable and the local
  3.14.4 G6 failure distinct; a version clue alone does not waive current CI.
- The first adaptive-maturity fixture omitted required12/24/36-month label
  provenance columns and the existing F0 gate refused it. Preserve the failed
  two-case result and declare unavailable long outcomes null/NaT in the fixture;
  do not weaken the full provenance contract to make a short-history test pass.
- Independent review found a later unclocked bundle fallback could undo the
  latest maturity gate. Compute current adaptive/regime weights once from the
  same strict mature history and share them across both apply paths; a cached
  future-active snapshot is not evidence to reactivate a five-month history.
- Reindexing filtered outcomes by duplicated row labels can multiply rows.
  Use one eligibility mask with positional assignment; preserve valid zero,
  negative outcomes and duplicate-index generic API behavior.

### 2026-11-25 — Preserve missing mandatory momentum before early-cycle scoring

The early-cycle gate gave identical positive credit to missing and observed-flat three-month momentum. Preserve missing values through its existing availability mask. Downstream feature-store/model artifacts carry the updated reuse version. A 595-row archived research snapshot had no missing three-month inputs; the controlled native consumer regression establishes the defect independently of any historic performance impact.

## 2026-11-10 - Causal next-close state is a synthetic rebaseline

- Reuse one incumbent ledger for fills, strict marks, cash/NAV and immutable
  monthly decision state. Following-session outcomes cannot update prior hold,
  turnover, sleeve or risk decisions; later executed NAV must still respond.
- Keep the fixed C0 policy binding explicit, including consumed sleeve regime
  maps and strict nested types. Neither a policy-off result nor a later intended
  weight is an actual filled holding. Synthetic basis grants no Source/PIT,
  physical-share, account, historical-backtest or economic admission.
- When the current broker dependency advances, preserve historical/selective
  catalog pins. Test their exact typed stale-dependency refusal and the intact
  classification refusal separately; update only current reuse pins.
- Exact-head review found two sizing controls bypassed a prefix-based C0 guard.
  Bind the actual consumed policy names explicitly and audit transitive/local
  imports; distinguish source/report/runtime inputs and lexical comment hits.
- A current raw signal sleeve must not overwrite a held allocation's risk
  threshold. Advance allocation metadata only after its matching actual fill;
  keep current risk observations, and do not promote pending or integer-no-op
  target labels into holdings. Preserve full-exit/reentry episode identity.
- The first sleeve fix protected risk but left proposed roles in partial-hold
  state. Restore the same actual filled portfolio/map before every decision
  and after queuing. Test the unchanged core1/future2/early1 cadence in both
  directions: a no-fill label must neither preserve a due holding nor remove
  an allocated sleeve whose rebalance is not yet due.

## 2026-11-09 - Scope ALFRED collection and project every feature at its own cutoff

- Native's exact CPILFESL/PPIFDG/SAHMREALTIME IDs were absent from the protected
  Source registry. Stop before implementation under a read-only registry scope;
  register only the three separately approved official identities. Keep PPIFDG
  unadjusted, unknown vintage coverage explicit, and old normal collection intact.
- Reuse the existing bounded fetch/parse/Lake publication path. Its fetch has no
  per-page injection hook, so reserve the full20-page/320MiB ceiling per series
  before I/O, without retry/refund. Returned bodies are not failed wire usage.
  Smaller grants must refuse rather than silently execute an unmetered fetch.
- A later revision can shorten raw realtime_end before the successor becomes
  available under the conservative next-New-York-midnight clock. Do not erase
  earlier eligible features using that future end-date knowledge. Retain original
  raw intervals and preserve null/withdrawal versions at the proper boundary.
- A2026 as-of projection is not a historical feature panel. Query each feature
  row at its own decision clock using the same immutable raw generation offline.
  Observation-date resampling cannot prove historical publication. The Source
  projection API does not connect the native Main adapter or grant PIT admission.
- The first metadata packet exceeded its180-second bound (214.885s); preserve
  that non-PASS and its costs. A later synthetic test allowance does not refund it.
- The first commit stopped because this host had no Git author configured.
  Reuse the existing Source author with command-local Git settings; preserve the
  failed attempt and avoid changing global user settings or unrelated commits.
- Hash current dependency pins from exact Git blob LF bytes, and record raw
  Windows checkout hashes separately. A clean Git diff does not establish byte
  equality across CRLF conversion. Preserve immutable historical fixture pins
  and the production hash refusal; a timed-out optimized check is not a pass.

## 2026-11-10 - Native macro features require their own eligible prefix

- A full-series robust median/MAD can change old feature values when future
  observations arrive. Preserve the original mathematics on each feature's
  same-cutoff observation window and attach only its final row; never join
  earlier intermediate rows recalculated with later vintages.
- Keep current-vintage reporting separate. A historical feature join, including
  one past date, must block without explicit Lake projection and price prefixes;
  current FRED or a stale cache is not its fallback. Preserve date-archive/PIT
  limits, original lags/ffill/unknowns and all candidate rows. Computation alone
  grants no Source, Reader, rights, historical-PIT or backtest admission.
- Check missing historical inputs before other acquisition, and include the
  macro-prefix policy in the incumbent cache fingerprint so an older feature
  store cannot bypass the new join boundary. Retain old cache objects.
- An explicitly disabled macro recipe preserves rows with every macro field
  unknown and clears stale macro provenance. It grants no admission and does
  not relax the fixed C0 profile's enabled-macro policy binding.
- Independent verification found nonempty price frames with invalid indexes
  reached upstream I/O before their later prefix check. Reuse the same index
  contract in common preflight, and check the incumbent close-column selector
  before any upstream work; retain the original failed run and valid spellings.
- A second independent case showed `dropna` retains infinity. Check every
  nonmissing selected ETF close is a finite positive real price before I/O;
  never hide invalid values through coercion, dropping, a zero fill or a
  lower-priority column. Preserve genuine NaN alongside usable observations.
- Bind historical acquisition to the native formula's actual consumed series,
  not a broader current-report registry. Assert the13-name set against pure
  calculation reads so unused archives cannot become false prerequisites;
  keep the existing current-report15-series wrapper separate.
- After Source integration, test the real Lake receipt replay and public
  projection with disposable synthetic originals. An old missing-API refusal
  is not current integration evidence; retain null/vintage boundaries and
  reject missing or corrupted original receipts without granting PIT admission.
- Full CI exposed a universe-only retry fixture that inherited enabled macro
  defaults and stopped at the new input gate. Disable macro only in that
  selection-boundary fixture; retain every retry/causality assertion and run
  the registered aggregate, not only the new macro test class.

## 2026-11-10 - Bind managed cadence to external roles and exact weekly sessions

- Oldest-first across all tracked names does not prioritize holdings. Preserve
  role then coverage order through actual provider groups, not just selection:
  mixed-role windows can otherwise pull WATCH ahead of an ETF in another window.
- A positions hash without its independently reviewed exact ticker set does not
  authenticate Actual holdings. UNKNOWN is not empty; a CSV locator, NaN-to-zero
  normalization or empty model positions must not become an Actual empty account.
  Keep independently verified ETF/candidate work and partial holdings explicit.
- A holiday Friday needs a separately pinned week/session catchup contract.
  Preserve actual session labels, close/endpoint buffers and the ordinary age
  guard; an unchanged Tue-Sat schedule does not provide Sunday/Monday slots.
- An exact roster hash is not dynamic roster automation. Replacement requires
  the existing OWNER/A0 rebind and continuation accounting, with original failed
  costs/journals retained. Never reset usage, infer new authority or erase held
  history when moving between daily and weekly roles.
- The first synthetic cadence run declared a capture through one more session
  than its fixture rows contained; the unchanged archive checker correctly held
  it. Bind fixture end-exclusive dates to their actual rows, retain the failure
  and cost, and never weaken the production coverage check to fix the test.
- Independent A6 found that a pinned roster/config still drifted through an
  unpinned ETF helper. Bind the actual helper file/module/functions and the exact
  derived ticker union through separate external cadence pins. The same count
  does not prove the same basket, and module caching/monkeypatches are not proof
  that the inspected source bytes are the code being executed. Keep legacy pins
  intact; retain observed Windows code hashes separately from reviewed Git-LF.

## 2026-11-10 - Scheduled observations are review requests, not portfolio authority

- Reuse the existing semantic reassessment bridge and original A0 intake roles,
  models, hashes and clocks. A report, queued REVIEW or consumable parameter
  export is neither an A0 consumption ACK nor completed A3/ER/A5 work. Keep
  unrelated Paper frontiers independent and unknown holdings explicitly unknown.
- A READY status alone does not detect changed risk. Hash the incumbent current
  state/risk axes and replay eligible original typed snapshots. Preserve their
  expiry; an expired child cannot be repackaged as a fresh24-hour observation.
- Re-derive ETF parameters from the checked decoder/publication provenance;
  arbitrary extra agent/parameter dictionaries must be refused. Producer private
  byte readback precedes safe metadata publication; a payload hash alone never
  reconstructs an event. A3 still rereads the private originals through its reader.
- Public monitor snapshots contain semantic digests, safe IDs, receipt hashes,
  clocks and counts rather than new SIP/price values, Actual holdings, private
  Drive IDs or signed URLs. Keep full intake exports outside published outputs.
- Daily tier readiness can coexist with an older valid weekly target. Neither
  a complete daily subset nor a Source cadence report certifies the whole
  current universe, Source/PIT admission, validated ER or portfolio weights.
- The first consumer fixture omitted canonical code/mission originals and the
  unchanged materializer correctly refused state identity. Restore only those
  original fixture observations; keep absent Source/G0/ER/books blocked and
  preserve the failed run instead of weakening verify_state.
- Clear decoded ETF intents when a later collection-clock check refuses them;
  successful decoding alone must not leave requests available after rejection.
  Preserve launcher parse failures separately from Python results and charge a
  conservative elapsed bound when the original shell timing is unavailable.
- An optional ETF member may decode to valid JSON without being an object.
  Keep its original missing/unverified receipt status and isolate it before
  capsule access so the normal tactical summary, hash verification and research
  queue survive. Register the existing monitor aggregate in the default PR
  runner; a passing standalone workflow does not mean Tier-1 consumed it.
- The real ZIP reader already refuses every nonobject JSON root before capsule
  access. A new null fixture incorrectly expected missing-receipt status; retain
  that failed run and the existing unverified status instead of weakening the
  parser or claiming an unreachable static example was reproduced.
- A current A1 job/checkpoint/meter replay is producer completion evidence,
  not a missing source or an economic regime change. Preserve its original
  proof in the handoff while leaving Source/PIT/ER authority false; stale,
  blocked or conflicting evidence still requests repair. A successful managed
  job can remain observable when a different parent-workflow job failed.
- When inserting regression methods, preserve the preceding method's final
  assertions in their original scope; retain fixture NameError failures and
  their elapsed cost rather than deleting the displaced assertion.
- Financial/macro hybrid storage receipts alone cannot account for failed work
  before publication. A separately OWNER-bound finite workflow run-number
  allocation can reserve every slot, including deleted/failed/skip gaps, with
  no refunds or rollover. It requires exact repository/workflow identity,
  attempt1, pinned no-matrix single caller and an exclusive per-attempt entry;
  a counter alone is insufficient. Keep reservation ceilings distinct from
  measured usage and preserve partial-latest Lake failure even with budget left.
- Preserve the fixed-request WIP checkpoint as behavior-untested evidence;
  syntax PASS is not Native, AUTO, rights, data readiness or operational success.
  Runtime-derived DAILY/WEEKLY requests keep the original external profile SHA,
  window, opening floor and rights, without inventing candidate/holdings meaning.
- The first hybrid Native run stopped at the unchanged1000-security cohort
  guard: its two-row synthetic fixture was invalid. Keep that failed8.4275987s
  attempt and repair the fixture with1000 unique synthetic securities mapped
  to two issuers; never lower the production cohort guard for a focus test.
- The next normal run passed all49 hybrid/AUTO/scoped-ALFRED/selected legacy
  tests, then the broad catalog lookup refused an unrelated existing Reader
  dependency pin. Preserve its35.249372s cost and blocked result. Validate the
  two permitted current Lake pins separately; do not refresh foreign Reader
  hashes or claim the whole reuse catalog passes from a local Lake check.
- Optimized49 also passed; its post-suite lookup then refused the other existing
  Reader guide pin in group591. That35.0324358s attempt remains charged and the
  two broad catalog refusals remain BLOCKED. Restrict the final canary to the
  actual permitted Lake pins and unchanged catalog fields, rather than repeatedly
  running passing suites or accepting unrelated catalog failures as success.
- AUTO provider permissions must be explicit and immutable: disabled FRED uses
  null rights evidence, preserves retained bytes/clocks, makes no FRED fetch and
  cannot feed a new archived macro study or current regime. Verify eligible
  SEC/WB normalized originals under a distinct source-only cycle readback;
  macro-study, Reader, training and economic readiness remain false/blocked.
  Review the consolidated official FRED API terms(k/l), without inferring
  blanket illegality or deleting prior research. Fixed-v1/legacy stay strict.
- A normal official companyfacts404 with verified submissions is a data gap,
  not necessarily a failed producer transaction. AUTO must keep data completeness
  false while a new exact clean-consumer/terminal execution proves ready and
  strict raw-backed held outcomes separately. Recheck member/source hashes,
  exact CIK/form-role/reason and original clocks; bind unmapped HOLD hashes.
  Never use a gap flag, arbitrary proof dictionary, old partial or a budget/
  cancellation/missing-execution failure to authorize the next refresh.
- The broad terminal-fix normal run reached and passed the new gap/tamper/
  failed-publication cases, but its47-second watchdog interrupted the remaining
  suite. Preserve47.1997829s as NOT_COMPLETE, with optimized not run. Use a
  proportional focused normal/-O suite within the remaining52.4248644s; never
  relabel the prior53-case head or the interrupted run as this head's full PASS.
- A scheduled hybrid's previous NYSE session is an observation boundary, not
  the knowledge time of a current FRED/WB snapshot fetched on the next UTC day.
  Keep the legacy date-only guard and add an explicit actual SQL-consumption
  clock, full retrieval/availability comparisons and observation filtering.
  Preflight metadata clocks before publication, then independently recheck the
  actual post-restore clock. Bind that clock in SQL/report/execution provenance.
  Study bundles keep their real later creation/as-of times; never backdate them
  to match SQL. Exercise actual LocalTransport/SQLite, not a mocked success.
- The first clock regression run passed its SQL assertions but a new test left
  a query connection open: SQLite's transaction context does not close its
  handle, so Windows temporary-directory cleanup failed. Preserve2.0624963s
  and use explicit closing in the fixture, without changing runtime guards.
- The second clock run exposed an old mock fixture publishing an October22
  catalog while requesting October23 SQL. Preserve8.5627141s, align the fixture
  and reject mismatched observation bounds before SQL or execution publication;
  do not weaken the new catalog-bound clock verification to accept it.
- An explicit consumption clock must not certify its own future time. Validate
  prepublication <= SQL <= study (when present) <= receipt <= verification now;
  a new prepublication marker requires the matching SQL clock and report even
  if both are omitted. Keep legacy receipts and date-only callers unchanged.
- Anchor fixture edits to their unique consumer setup: a broad matching report
  line placed the prepublication marker in a different fixture. The new omission
  test caught this before publication; correct its location and retain1.5146252s.
- Future managed checkpoints carry a locator hint copied only from an already
  readback-verified capture receipt (symbols/window/collected/no-bars, bound to
  its exact SHA). Keep object references as exactly file_id/sha256/bytes and all
  qualification flags false. Consumers reverify originals; old checkpoints
  remain readable and immutable. Do not infer membership from journal order.
- Generation and intake replay must share the same identity-aware review
  suppression rule. Repeated same-session source failures retain their event
  IDs across code/config changes; no new event ID alone cannot suppress the
  changed contract's original proposals. Unchanged identities stay deduplicated,
  and every exported proposal still requires exact original-plan replay.
- B9 Hosted CI ran403 Lake cases with3 failures; its runner retained only the
  final15 lines, hiding two case names. Focused getTestCaseNames discovery and
  actual execution reproduced three distinct HistoryTest failures, not inherited
  repeats: code-push guard, finalization LEGACY-only cohort restore and writer
  queue guard. Update the exact stronger workflow expectations, preserve
  read-only issues permission for OWNER evidence, and exercise push exclusion,
  AUTO attempt1/2 plus mode precedence. Do not change runtime/workflow or rerun
  the other400 cases merely to repair stale test strings; charge the0.7740971s
  reproduction and distinguish focused normal/-O from the prior Hosted result.

- A dedicated monitor CI path does not authorize changing the protected236
  program inventory. Preserve its237-vs236 and protected-delta failures, restore
  the exact accepted runner blob, and rebind only actual current dependency
  hashes; historical references and review gates remain unchanged.
- An original mapping hash does not validate a derived identity table. Preserve
  source buffers and record types, reuse the canonical SEC parser plus its
  ticker normalization, and reject zero/first-character CIK outputs and false
  unmapped dotted aliases. Retract dependent T2 templates until corrected;
  no source/PIT, holdings or collection authority follows from a metadata join.
- Correcting one current dependency can expose older stale pins in the same
  reuse entry. Before another CI cycle, compare every operand with canonical
  Git bytes and the accepted baseline; distinguish sparse missing files and
  CRLF from true stale pins. Bind only the explicitly reviewed current hashes,
  preserve historical references, and keep failed runs and costs visible.
- Correction to the preceding current-pin reconciliation: group577's fixed
  SEC/feature hashes are intentional historical exact-byte boundaries. The
  author misclassified them and Root incorrectly approved their update; the
  existing current-source-refusal regression caught it in235/236 CI. Restore
  those3 pins. Accepted-current Git equality alone cannot recertify historical
  Source; validate frozen positives and exact current/changed-source refusals.
  The separately reviewed ETF pin covers producer review-handoff code only,
  with Source/PIT/financial/ER admission still false. Keep all failed proofs.
- Keep a known original financial producer separate from a new reuse execution.
  A matched Gen30 origin needs its own explicit trusted mode, original receipt
  pin and commit/catalog/config/issuer/extraction/QA linkage; do not erase that
  evidence to satisfy the old unmatched G29/R9 contract. Preserve PARTIAL global
  quality and the actual study flag. A completed receipt is neither whole-cohort
  completeness nor PIT/market-join/valuation/ER/A5 or economic authority. Reject
  invalid matched evidence without legacy fallback and carry resource charges
  through preparation, binding and the existing Reader replay.
- Do not turn a fixed successful Gen30/three-issuer archive-QA receipt into a
  permanent generation or cohort-size gate. Preserve that exact proof variant,
  and use a separately versioned bounded selected-issuer reconstruction proof
  for later generations of the same producer. Bind the positive generation and
  changed object/clock identity through commit/catalog/execution/QA; reject old
  QA replay and retain all forward-only, partial-global and no-admission flags.
- A raw financial producer receipt may carry the canonical hybrid scope, clock
  and source-outcome fields. Reuse the same metadata validator as the full Lake,
  with bounded original report bytes; do not replace an exact-key refusal with
  blanket trust or a fake Lake/derived Drive marker. Keep actual source/gap/body
  readback in the full Lake and selected-issuer reconstruction in the Reader.
  Reported held/unmapped outcomes and partial study status are not admission.
  Preserve earlier actual generations under their real producer HEAD; a later
  code correction and unexecuted fixtures cannot relabel those receipts.
- Independent static review caught a shared wrong-shape fixture: terminal-v2
  cohort_sha256 hashes decompressed cohort JSON, while catalog raw_objects
  hashes gzip bytes. Comparing them would reject the real canonical producer.
  Preserve source-role metadata and the full Lake decompression checks, and
  use a receipt generated through actual local Lake/finish/complete-consumer
  APIs so a fixture cannot repeat the implementation's byte-domain mistake.
- A shared producer validator also governs registered Lake regressions. Keep
  their synthetic bare receipts and hybrid scopes canonical, not only the new
  Reader fixtures. Isolate missing receipt clocks from missing report proofs,
  and assert each exact earliest refusal without weakening runtime gates or
  relabeling an older fixture run as current-head validation.
- A shared Lake validator change reaches older Reader and macro integration
  fixtures too. Their raw receipts need the actual synthetic publication
  commit clock; a historical observation cutoff is not a receipt clock.
  Preserve intentional missing/corrupt-receipt refusals and all causality
  oracles, and validate the full related suite and shared-fixture callers
  before another hosted CI cycle. Retain failed diagnostic costs.

- Stock research preserves the complete UNKNOWN roster and separates its
  Top40/held/event work queue from an externally reviewed A5 decision cohort.
  Inactive optional assets cannot certify or veto that cohort by their absence.
  Retain normal winners unless same-security current evidence and the existing
  typed exit policy justify a change; a hard-limit conflict requires review.
  Compare the same 12-calendar-month ER, covariance, cash and cost inputs. Restore
  only the original transaction-cost component; keep expense/roll in net ER and
  charge all-in 25/50/100bps once per proposed side. A hash or quoted yield is
  not source replay: verify the bounded original and reuse the native cash and
  lifecycle parsers. A queue or synthetic optimizer grants no PIT/CA, actual
  MODEL acceptance or economic performance evidence.
- The first stock-allocation regression passed cost decomposition, then exposed
  an origin mismatch: hashing the evaluator's augmented result differs from
  hashing its already reviewed original. Keep the original evaluation digest
  beside derived scores; never fix this by weakening the cohort hash check.
- The next focused run exposed a missing import of an existing uniqueness
  helper; keep that NameError and its measured cost. New native dependencies
  also belong in the existing code-byte attestation and workflow filters.
  Replacement requires complete incumbent evidence, and every optimizer result,
  including a counterfactual solver's claimed success, needs the same finite,
  shape, bound and exposure checks before it can prove an opportunity.
- A preexisting multi-asset fixture made its benchmark the strongest series.
  A nonempty entry test must use an explicitly positive synthetic price path
  and recompute real relative strength; never bypass an entry gate or infer
  a new-entry pass from an incumbent-floor-only test. Preserve both failures.
- Native lifecycle parsing used value-or-empty after CSV numeric conversion,
  losing valid 0.0 proceeds despite its explicit >=0 terminal contract. Keep
  None/NaN and negative/unreviewed events blocked; retain the original zero
  failure and verify exact source bytes through the same parser and exit path.
  The initial fixed risk-aversion coefficient is 1.0 (return minus half the
  variance), chosen before results; no economic validation or tuning is claimed.
- MODEL continuity separates expired last-parent lineage from current Source,
  ER, risk and QA. Authenticate the original acceptance at its original clock
  under a current external whole pin; never disable expiry on the current
  receiver or renew old proof clocks. A genuinely new A5/QA/OWNER assessment
  can reaffirm unchanged weights as a new HOLD child; repeating an immutable
  attempt preserves its exact bytes and expiry. Comparison allocations and
  planned target-change costs are not executed holdings, fills or NAV.
- Preserve the full UNKNOWN base roster while reviewing an explicitly pinned
  A5 cohort, including positive verified MODEL allocations outside that base.
  Scoped publication must replay the same receipt/result readiness contract;
  global completeness remains false. Known GENESIS/all-cash with complete
  inputs may decide NO_ENTRY; missing ER or unknown positions cannot mean cash.
  New ControlPlane cases run transitively through agent_board_smoke in the
  existing 236 entry list; StockCash/publisher use the dedicated normal/-O
  workflow. Do not alter a protected runner based on filename-only registration
  searches. An archival Reader byte ACK is not Source/PIT/ER/A5 admission.
- The first parent-lineage run reached the correct unreviewed-position refusal
  but its test expected the board exception instead of the domain contract's
  distinct type. Preserve the failed run and assert the exact domain type and
  reason; never weaken a correctly refusing verifier to match the fixture.
- The bounded continuity batch timed out after its parent/all-cash methods
  passed; preserve that NOT_COMPLETE result. The unchanged publisher integration
  then passed alone in 273.661 seconds, with coarse real-call timing and no
  validator bypass. Budget the dedicated normal/-O job for the actual graph
  checks (30 minutes), rather than deleting assertions to fit its old ten-minute
  limit. The focused four-method bridge is not a whole-suite or optimized pass.
- After merging accepted A4 changes, even a V1 request reads the V2 contract
  through implementation identity. A tracked sparse-absent contract caused a
  genuine DATA_BLOCKED fixture failure. Hydrate only its exact accepted bytes,
  preserve the skip flag, and attest/filter all three incoming A4 operands.
  Recheck the changed native API rather than claiming old-head integration.
- That genuine current-MODEL case contains separate original and all-cash
  post-QA plus current A3/A4 replay. Its first post-hydration 80-second child
  limit was insufficient; retain NOT_COMPLETE. The identical case passed alone
  in 106.728 seconds with real fixture-stage timing. Preserve both costs, and
  distinguish prior-base publisher coverage from this new-base representative.

### 2026-11-11 — Bind A4 CSV normalization to original Lake bytes

- A4's CSV consumer cannot read an authenticated current JSON response directly.
  Replay the original parser, retain latest nulls, and bind separate original,
  normalized, Lake object, commit/catalog and execution identities. A stored
  generation without a completed native study remains blocked; normalization
  grants no source, historical PIT or learning permission.
- Eight disposable synthetic local-Lake integration cases pass normal and -O.
  The first corruption fixture correctly hit the transport's immutable-write
  guard before exercising the consumer; inject corruption only in the temporary
  test storage. The actual Drive read remains refused by quota, and the local
  Python launcher referenced a missing installation; direct verified Python3.14
  works. Neither environment finding is a completed real-data replay.
- Full CI42944844092 passed235/237: direct runner registration broke the frozen
  236-program contract and the A6 temporary fixture lacked the new program.
  Preserve that failure, restore the exact protected runner, register the new
  cases through its existing macro-evidence aggregate, and extend the fixed A6
  dependency closure. No protected lineage/count guard is changed.
- CI42949428010 then passed235/236: the collector's isolated checkout could not
  import the new full PR aggregate. Keep default PR execution complete and make
  the collector explicitly select its original25 Source cases with --portable.
  Regress that default execution still refuses missing new A4 modules, plus the
  existing isolated/no-network and missing-contract checks. Workflow/test bytes
  remain AUTO_PINS inputs; an older standing profile gains no execution rights.
- Integrating current master8fb890639 exposed the A4 fixture's missing raw
  execution created_at under the shared producer validator. Use its actual
  synthetic publication commit clock, not the historical observation cutoff;
  preserve the validator and negative oracles. Old synthetic success is not
  proof that the new master or actual Drive generation has been replayed.
  Publish a genuine new STALE_RETAINED generation for its refusal control;
  mutating a restored catalog beneath its old content hash correctly fails the
  shared metadata gate before the downstream dataset-status check.
  Restore a fresh writer for that next publication; reusing the already
  published writer correctly triggers its stale-writer guard.

### 2026-11-11 — Keep funding, reserve and bank balance semantics separate

- V2 funding spreads are percentage-point differences multiplied by100 to bp;
  shared inputs are one evidence family, never four independent risk votes.
  Latest nulls or mismatched observation dates cannot reuse an older spread.
  H8 large+small reconciles to domestic, not all-bank deposits including foreign
  institutions. Weekly deltas require every intervening weekly observation.
- Reserve week averages, Wednesday balances and repo operation amounts retain
  separate identities; no fixed3trillion cutoff or net-liquidity shortcut is
  introduced. The12 synthetic arithmetic/parser/integration cases pass normal
  and -O; real source rights, native ten-axis readiness and ER remain separate.
- Exact-head independent review caught a v1-only downstream monitor and a valid
  non-object NYFed JSON escaping as AttributeError. Accept both report versions
  behind the existing artifact/session/clock gates, and require an object before
  reading refRates. Regress actual loader DATA_BLOCKED output and the unchanged
  v1/v2 forward handoff; never treat a parser crash as a completed diagnosis.
- V2 historical-evidence arrays can exceed the old128KiB A4 ZIP-member bound.
  Give that source a bounded16MiB member/32MiB archive envelope within the
  unchanged global caps, retaining exact member/hash/session checks. Regress a
  real compressed multi-model member and one-byte-over-budget refusal; accepting
  the new schema alone is insufficient if the transport still rejects its data.
- Keep FRED format detection identical to the original normalizer: UTF8 BOM
  JSON accepted by Source must not be reclassified as CSV by the A4 consumer.
  Use the existing shared detector and regress both byte variants, exact raw
  hashes, retained nulls and forged normalization refusal.

### 2026-11-11 — Cloud research state and mature labels are separate gates

- Keep daily diagnosis, weekly fixed-prediction scores and monthly challenger
  fits on the existing hosted workflow, with immutable Drive state/readback and
  one writer. Quota/auth failure cannot imply an empty namespace; explicit first
  genesis also requires successful parent inventory proving absence. Defaults
  stay off until current inputs, source rights and external policy pins exist.
- The first nonempty learning controls exposed string-date price reindexing
  that silently produced all-null targets. Preserve the failure, use actual
  DatetimeIndex keys, and require a real expanding fit positive control beside
  missing/late-label refusals. The source fixture also needed primitive floats
  and a datetime index; native strict-number/index guards were preserved.
- Label maturity uses actual price availability at each fold, not only session
  offsets. Weekly release samples, one-session unknown volatility, all declared
  negative tests and current-source collection clocks remain explicit. Monthly
  models are externally reviewed releases only; current FRED rights-disabled
  Source configuration is not permission to train on retained bytes.
- Independent review found that original-byte validation alone omitted the
  target-price source scope; require price:<ETF> for every label original.
  Cache weekly outcome paths per target/horizon, preserve missingness and order,
  and enforce the same32MiB trial budget before write and during restore. A
  successful oversized write would otherwise poison the next cloud restart.
- Apply the same pre-write bound to weekly scores and forward predictions as to
  their restore path (8MiB). A valid100,000-row score population can exceed it;
  retain that attempt as blocked before publication instead of poisoning every
  later restore. The boundary regression proves no file/directory on refusal.
- Normalized learning rows must preserve the original parser's date boundary:
  observation_date cannot exceed availability or collection's UTC date. Reject
  negative-age future values on input admission and feature replay. Fixed
  forecasts must satisfy decision-close <= creation < next-session close before
  report or checkpoint mutation; the15-minute grace cannot revive a passed
  entry. Persisted retrospective predictions would poison later scoring.
- Hosted run42964325786/job130337903140 passed235/236 suites; the manual
  historical reuse positive correctly rejected the changed regression operand
  with catalog_dependency_changed:tools/macro_technical_study.py. Retain the
  original18,875-byte catalog-hashed operand in a bounded offline test archive,
  restore it only in disposable historical positives, and continue testing that
  current/mutated bytes fail the unchanged production catalog. Do not recertify
  the catalog or relax its lookup merely to make historical tests pass.

### 2026-11-11 — A5 must consume the exact original reviewed A4 report

- Bind the displayed A4 v2 report to the native A3/A6 graph and reviewed risk
  packet, not merely a self-consistent content hash. A fixed learning release
  belongs inside the original A4 request replay; auxiliary cloud context cannot
  replace it. Keep original A3 net ER, costs and the incumbent sizing algorithm.
- A disposable complete original graph reaches a native research proposal;
  missing evidence returns null security/cash weights and owner routes, never a
  fabricated all-cash completion. Prior proposals require external reviewed pins
  and remain separate from actual account positions. Neither synthetic success
  nor a hosted checkpoint establishes a qualified real-data portfolio.
- Independent review exposed that the initial positive fixture retained legacy
  evaluations outside its original A3 subset, and hosted wall-clock replay would
  not match a fixed reviewed decision. Refuse legacy evaluations, require full
  allocator-cohort original coverage, and replay at the pinned decision while
  separately checking execution freshness/expiry. The first narrowed fixture
  correctly failed the incumbent all-row comparison; rebuild the entire reviewed
  cohort before rerunning, never waive the native ranking gate.
- The cloud integration control now replays a fixed report at a later actual
  execution with an active reviewed model. Its valid first forecast persists;
  execution after the next-close entry is blocked without another prediction.
  Keep this test with the A5 fixed-clock consumer, not its A4-only parent branch.
- When the data center selects a fresh market attempt, that directory contains
  A4 originals. Resolve the independent A5 packet from its restored directory,
  and compare the reviewed graph to the report built from the selected attempt.
- A completed mutable Codex summary alone is not accepted review_complete
  evidence. The PR744 summary-pin attempt was correctly refused; preserve it and
  use the existing authenticated review, fresh-reaction or immutable-receipt
  path. The later bare command passed on the service's fresh clean reaction.
  Never fabricate evidence, widen receipt grammar or merge around the gate.
- The local expanded control-plane run initially lacked tracked data_static
  fixtures because sparse checkout excluded that directory. Materialize the
  canonical27 files (475,340 bytes), preserve hashes/policies, and rerun the70
  affected managed-input/execution cases; they pass. This is an environment
  repair, not source admission, changed data or a clean full-run claim.
- A later Drive probe listed the commit folder, then bounded metadata reads again
  hit403 shared-client project requests-per-minute quota. Do not turn one list
  success into verified catalog, execution or pack evidence, or infer the hosted
  secret uses the desktop's profile. Record the actual auth/readback boundary;
  use the official owner-client setup guidance without exposing credentials.
- A raw-file connector response contained a nested expiring signed download URL
  that was inadvertently included in diagnostic output. Do not serialize whole
  file-reference responses: log only opaque IDs, hashes and byte counts, and
  retain no signed URL values in source, PRs or operational evidence. A file
  listing or empty text preview is not original-byte/hash verification.
- Adjacent immutable price captures are not overlapping parents. Oct13-ending
  history and Oct14-starting tails cannot satisfy the existing composition
  anchor predicate. First reuse exact retained payload/window evidence; an
  explicitly allocated two-session bridge must enter through the public finite
  Source controller, with old producer/hash/account/cost chains preserved.
  Keep actual past-session calendar truth separate from current daily readiness,
  reject extra pages/replays, and preserve unknown-outcome reservations. Neither
  cash/noncash discovery nor bridge capture certifies lifecycle, PIT or rights.
- The first bridge Native run passed16/17 and stopped on a fixture KeyError:
  a synthetic EXTERNAL_FAMILY_BOUND append omitted its existing proof/expiry
  clocks before reaching the unknown-POST path. Supply both aware fixture
  clocks, preserve the failure/cost, and recheck that path plus optimized cases;
  do not relax WorkJournal's binding-clock guard or rerun the passed normal16.
- PowerShell receipt finalization needs `$true`, not bare `true`. Save elapsed
  time/results through a finally-safe path before optional formatting; preserve
  original logs and conservatively reserve unknown costs without rerunning tests.
- A fake object store hid a real Drive reservation failure in the16MiB bridge:
  default16,000,000-byte readbacks exhausted the meter after partial writes.
  Bound known writes by len(raw) and verified references by declared bytes;
  retain real OwnerDrive/RuntimeMeter in the full fake-HTTP regression rather
  than raising budgets or replacing the storage path with an unmetered store.
- A direct fast-runner entry repeated the known protected236 inventory error.
  Preserve the failed registration commit, restore the accepted runner bytes,
  and register the finite bridge through the existing managed-refresh aggregate.
- An exact-size readback also changes the shared upload test-double call shape.
  Keep its visibility checks and assert the actual file ID and byte limit rather
  than weakening production bounds to preserve a one-argument mock.
- An inline byte-transfer attempt failed before private persistence; preserve
  that failed read/cost and use bounded chunks with exact size/SHA checks.
  Reconstructed archival prices remain separate from current/PIT admission.
- Latest-session extraction must compute its maximum once before filtering.
  Recomputing it for every historical row makes bounded pre-fit inspection
  quadratic; retain the existing denominator/latest-row/future-tail checks.
- Label masking and actual-clock injection also need horizon-batched key lookups.
  Preserve immature outcomes, unknown/latest rows, unmatched clocks and duplicate
  DataFrame indices; use counted comparisons instead of flaky timing assertions.

- The first public stock/MODEL positive fixture used the generic US:BIO model
  while its new reviewed A3 cohort contained US:FTI. The held-scope guard rightly
  blocked it. Build the original accepted model through that same FTI A3 fixture;
  preserve the failed run, current scope checks and original allocation identity.
- An agent usage-limit stop can leave a valid frozen writer lease behind.
  Confirm its inactive owner and Native release, preserve SHA/diff/cost evidence,
  and record a single-writer takeover instead of spawning repeated replacements.

### 2026-11-11 — Preserve process-exit CI failures

- PR750 exact fd442f64 full CI43012938185/job130496790241 ended235/236 in3643.61s. The unchanged sec_13f_cusip_mapping_smoke reported PASS and all15 cases OK, then its process aborted during shutdown. Preserve the failed gate and log; the cause is unconfirmed. Test/mapper/parser/signals/submissions/requirements/protected236 runner blobs match accepted base. Do not weaken mapping, Source or CI guards, hide the exit, or patch unrelated code on that evidence. Prefer one fresh exact-head validation after the next accepted-master alignment over duplicate full checks on a soon-stale base.

### 2026-11-11 — Actual current A4 diagnosis is separate from full readiness

- A user-requested one-off current-vintage run captured32 public originals
  (48,102 bytes), reached all four enhanced-domain readiness gates, verified
  every input hash and reproduced the exact report without network requests.
  The native ten-axis metrics/calendar were absent: overall DATA_BLOCKED,
  null risk score and unconnected historical forecasts remain the correct result.
  This did not verify Lake/Drive consumption, perform training or activate a job.
- RRPTSYD measures Treasury temporary-open-market RRP operations. Its current
  logical label total_rrp must not be interpreted as the H.4.1 balance-sheet
  total including foreign official accounts. Preserve this semantic caveat in
  the diagnosis; compare native measurement bases and avoid double-counting it
  with overnight RRP when their observed operations coincide.
- Latest pre-integration daily run42943132761/job130269440134 remained
  DATA_BLOCKED/STALE_SUCCESS_NOT_CURRENT_REPORT. A successful restore or status
  upload step does not establish a current diagnosis. No transactional rerun
  or accepted-state publication was performed for this one-off investigation.

### 2026-11-11 — Primary macro capture is not historical PIT or Lake recovery

- Owner-client Drive reads verified generation31 commit83ff1624e5af7f800e90e309b7902ca6ff26335bcaaac7cb3dc21f6c14f25c89
  and cataloga8f3d201b6ceffdfa83484789c586fe7c37914fedb0ab08164858d299dfc80e2,
  but none of12 execution receipts matched the current head. Do not fabricate a
  replacement receipt, select an older success or treat metadata-only reads as
  original pack verification. Shared-client403 quota and owner-client success
  are different transport evidence; preserve both without changing global auth.
- Direct Board H.4.1/H.8 ZIPs contained about17.55MB compressed originals and
  over206MB XML. Stream selected observations, bound actual decompression and
  retained row memory, reject XML declarations/UTF16 and ZIP path tricks, and
  verify native series/currency/UNIT_MULT before converting H.8 millions to
  billions. Native weekly averages remain distinct from Wednesday levels.
- Current Board history is revised, even when it spans decades. Store it with
  actual collection availability and null publication clocks in the existing
  shared research namespace; primary capture is not Source admission or a
  replacement long-history execution. Refuse historical archive use of frb:
  learning bindings; qualified ETF labels/rights and original dated vintages
  are still required. Never bypass FRED's disabled AUTO rights setting by
  relabeling retained bytes; direct originals retain their actual provider.
- Collection/readback, native ten-axis readiness, a reviewed learning policy,
  actual model fitting and A5 proposal acceptance are separate milestones.
  A failed live capture must select its attempted input root, not fall back to
  a restored current-looking request. Failure receipts may be archived as
  closed-authority audit records but never accepted as completed input.
- First actual six-feed attempt kept three NYFed originals but Board ZIP
  requests failed; no aggregate request or generation was published. Official
  downloads advertise application/x-zip-compressed. The narrower zip/json
  Accept header produced406; explicitly accepting the original MIME restored
  H.8/policy-rate capture and normalization. Preserve the failed execution,
  include safe HTTP status diagnostics and test negotiation without retries.
- Exact-head review found that dedicated collection credentials alone did not
  install rclone: the older setup exits when legacy credentials are absent.
  Install the binary in the dedicated setup path too; shared secrets are not a
  prerequisite for this independently scoped primary-source configuration.
- A second review exposed shell status masking: a failed middle command in an
  && chain is exempt from set-e, and a later if can overwrite that failure.
  Require explicit nonzero exit for each research and capture prerequisite;
  execute the actual YAML gate in bash across enabled/failed/skipped cases.
  Also keep source bytes fixed during identity-bound A4/A5 tests: a mid-test
  source edit correctly invalidated the public stock-model graph. Stable
  replay passed15 focused cases and the full94-case aggregate without waivers.
- Corrected actual capture36663e9 stored and reread all six originals
  (17,627,102 bytes),42,929 observations and their normalized pairs. A separate
  process reused only Drive originals, reproduced the same report with zero
  provider requests and stored cold-replay receipt
  3c8454b0ca944da845f211678927a694ddb165211878a05b1e56f9c3b06260d0.
  The real learning-cycle attempt was BLOCKED for missing verified policy/input
  evidence; no fit, accepted model or portfolio resulted. This evidence pins
  its original producer/normalizer code, not later reader versions.
- A later review found primary market selection hid a valid restored learning
  bundle. Keep a separate learning input root, validate original pins/clocks
  there and refuse overlap with writable state/output. Do not copy, regenerate
  or self-approve a policy as a side effect of fresh market collection.
- Cross-host review found gzip.compress(mtime=0) uses an OS header supplied by
  zlib in Python3.12 but forces255 in3.13+. Preserve exact compressed hash/size
  and compare bounded decompressed canonical rows to original replay instead
  of requiring recompression equality. Test a different compression level/OS
  header as valid, but reject changed normalized values with updated hashes.
  Current normalization changes require a newly pinned capture or explicit
  reviewed migration; retain original old receipts and code for their replay.
- Required CI run43017058968/job130510648847 passed234/236 suites. The new
  locator paragraph correctly invalidated current-source reuse of the frozen
  data-access guide. Restore its reviewed12833-byte original (403680df3e2856e2
  48a552687f776c10697d0951ce233ee78a3df7a7365beb3a) only inside disposable
  historical positives. Keep the production reuse catalog unchanged and retain
  bounded archive/hash checks plus changed-current-source refusal.
- The same CI observed one existing malformed-Parquet CLI subprocess exit-6
  with "terminate called without an active exception" on hosted Python3.12.
  Its unchanged assertion passed three local repetitions and all69 broker
  cases (250.2s); this does not establish the Linux cause. Do not suppress the
  assertion or change the primary codec speculatively; require fresh hosted CI.
  Focused unittest imports need the incumbent tests directory on sys.path;
  a ModuleNotFoundError from a different invocation is not a decoder regression.

- Source143 attempt1 CI43027463530/job130545673754 also failed235/236,
  this time in an unchanged disclosure-labeler program. One selective ordinary
  PR validate retry passed236/236 at the SAME143 head (attempt2/job130579858280,
  4978.89s). Preserve both failures; successful assertions plus a terminate
  diagnostic and nonzero process result do not establish a shutdown root cause.
  The runner combines stdout then stderr and omits the child numeric code in its
  tail, so their precise temporal order/signal cannot be reconstructed. Do not
  patch unrelated readers or relax gates without a minimal Linux reproduction.
- PR.base.sha can remain an older snapshot while refs/heads/master advances.
  Source143 contained accepteda2ff and all current checks passed, but actual
  master moved to6955a4b2 through A4 PR751 during the validation; the real merge
  was dirty. Check the actual branch ref before admission, preserve the accepted
  counterpart, and coordinate a short integration window before another exact-
  head check. Old-head green is not validation of the new aligned head.

- Cause found 2026-12-24 for these "terminate called without an active exception" aborts, also
  seen on PRs 948, 950, 951 and 952. `pandas.read_parquet` hands Arrow a Python file object (or
  Python bytes). An Arrow thread can drop the last reference while the interpreter shuts down;
  asking for the GIL then ends that thread inside a C++ destructor and the process aborts after
  its work succeeded. Three small reads and exit, four processes at a time, pyarrow 23.0.1 on
  Python 3.12: 17 aborts in 120 from a path, 15 in 100 from memory. With Arrow opening the
  file itself: 0 in 200 and 0 in 200.
- `tools/python_startup/sitecustomize.py`, put on PYTHONPATH by `tools/run_pr_validation.py`,
  makes every process a test starts read that way. It is not a retry and it hides no exit code.
  Wrapping Python bytes in an Arrow buffer is not enough (6 in 110); copy them.
- The first version replaced `PyArrowImpl.read` and broke `tests/nav_metrics_v2_smoke.py`: the
  strict input loader recognises pandas' own reader by its code object. Change how pandas opens
  the source, not the reader, and run every test that reads Parquet before pushing such a change.
- Scheduled jobs do not load it, so a job that reads Parquet shortly before it exits can still turn
  red after finishing its work. Python 3.14 is no cure: there the same script hangs at exit.

## 2026-11-12 — Review publisher evolution must be tested at the actual consumer

- Protected750 passed236/236 and merged, but its first actual public Source
  host stopped at NAMED_READ_GATE_PROVENANCE before reservation/POST/provider
  or Drive writes. The reused legacy consumer accepted old display summaries
  and frozen old gate bytes; the current publisher adds verified comment
  receipt bindings. Collector tests alone missed this cross-edge mismatch.
- Add an explicit bridge-only current-publisher profile with independently
  pinned protected code, structured evaluation/full published-check parity,
  canonical workflow/job/step/log proof and exact repository/PR/head/ID/time.
  Preserve legacy default and settlement pins. Never forge an old summary,
  remove protection or replay a failed transaction to obtain a green result.
- Keep the refused host's zero-side-effect receipt and unused grant. A repaired
  protected deployment requires fresh control/OWNER evidence; changing the
  grant cannot change the fixed capture nonce or erase earlier family costs.

- The first64-test focused normal run failed five cases at the unchanged
  262144-byte physical source-read bound: Windows CRLF expansion made the
  revision module264859 bytes. Pin that module to LF (261163 bytes), retain
  the failed23.4806789-second receipt and keep the bound unchanged.
- After LF checkout repair,65/65 focused tests passed in both normal and -O
  modes (45.8007481 seconds). The actual protected750 review gate also passed
  through the new consumer (five GitHub metadata reads and one46733-byte log,
  6.147729 native seconds). No reservation, dispatch, provider/Drive call or
  Source admission resulted; real protected-gate compatibility is now tested.
- The Source job uses an explicit sparse checkout without gate publisher files
  or.gitattributes. Keep synthetic current-publisher proof fixtures self-contained
  and test physical source bytes without requiring absent checkout files. Verify
  actual trusted pins separately through the real protected-gate consumer.
- Hosted Source43075092235/job130712722935 then found one failure in546
  tests: the older regression deliberately checks even hypothetical CRLF size.
  Retain that test and262144 limit; relocate the shared proof body to the
  existing capture module, leaving the revision wrapper and scoped pins.
  LF255808/CRLF259434 bytes both fit. Cancel only obsolete side-effect-free
  PR validation43075092396; never rerun capture or weaken the old guard.
- After relocation,66/66 focused tests passed in normal and -O, including
  the unchanged legacy LF+CRLF test. A broader local registered run reached
  its238.0277331-second finite deadline and was stopped; no broad PASS is
  claimed or rerun. Hosted exact-head validation remains required. Retain
  all costs (Source cumulative1622.7422994s) and the partial log.

### 2026-11-11 — Government economic histories remain current vintages

- Actual BLS four-series responses cover1996–2026 in four public API calls.
  Preserve exact request windows, original bytes, SA identity and preliminary
  footnotes. A reference-month label is not release availability; all downloaded
  revised histories keep actual collection clocks and no historical PIT grant.
- H.10/H.15 business-day SDMX uses FREQ9, unlike policy-rate calendar-day FREQ8.
  Current H.10 BRD is separate from V0 goods-only series; keep native base labels
  and definition caveats rather than silently rebasing or joining the histories.
  The H.15 full archive contains third-party corporate-bond series. Its private
  bootstrap was not admitted or uploaded as a government-only training source;
  select Treasury's own official curve feed for the automated public source.
- Treasury Atom updated describes current feed regeneration, not original
  historical availability. Require explicit year and native nominal/real fields,
  preserve negative real rates/nulls and reject pagination or mixed-year data.
  Actual latest Treasury observations reachedNov10 while H.15 still showedNov9;
  source/date selection can materially change a current-rate diagnosis.
- Keep the economic adapter/manifest separate from the accepted bank/funding
  codec so adding source definitions does not invalidate those old captures.
  Optional provider failures retain verified core history and an explicit
  partial diagnostic; they never count as full collection/model completion.
  Original native credit/readiness and independent policy gates stay closed.
- Feature replay must reject unreviewed alternate-source splices for one
  logical series, not merely hash each original. Apply the same guard during
  input validation and at the time a row becomes visible in replay; future
  alternate sources cannot change an earlier prefix.
- Actual exact b460d9b capture persisted and reread13 government originals
  (20,417,011 bytes),50,497 observations and the A4 request/report. Execution
  ffc4d9e8a47ff3a85368643a5108c44142b56b770120f2119a7237da30db1478
  is durable research evidence, not deployed-default or historical PIT proof.
  Native report remains DATA_BLOCKED; no model fit or portfolio was produced.
- A fresh-process Drive replay verified all six core feeds, then correctly
  refused H.10: Windows checkout had converted the economic normalizer to CRLF.
  Its Git-LF bytes still matched the original a5790295 source pin. Preserve
  exact code hashing and old manifests; pin both paired normalizers to LF with
  Git attributes and test a real autocrlf checkout. Do not rehash accepted
  source manifests or treat this closed failed replay as successful recovery.
- Fixed-reader28a2cc53 independently reread all13 Drive pairs and reproduced
  the original A4 report exactly, with50,497 observations and zero publisher
  requests. Cold receipt cd14e06f0029768a92f6f93e400285ae22032dbd5fcf195f54cb7a2cad16b812
  was published and reread. This closes that replay attempt only; native
  DATA_BLOCKED, historical PIT, qualified target labels and policy gates remain.
- A fresh14:13UTC legacy metadata preflight still found generation31 at
  commit83ff1624e5af7f800e90e309b7902ca6ff26335bcaaac7cb3dc21f6c14f25c89,
  source2eecbebd and run42841756603 (cancelled). Its46 current/ALFRED datasets
  have legacy config without a FRED-disabled source-only scope. Existing
  finalization would recompute the retained FRED study; do not dispatch it
  without reviewed rights or relabel this old catalog as a source-only cycle.
  Metadata hashes do not certify original pack bodies or a current execution.
- A long local ManualTests diagnostic spanned branch/source integration and
  was stopped without a result; it is not exact-head PASS evidence. Freeze
  source/HEAD for suites that reconstruct CLI fixtures as well as A4/A5 graph
  tests. Hosted exact955f6824 run43031475824/job130559337676 independently
  passed236/236 (3708.54s), including the frozen positives and unchanged broker
  assertions. Final child28a2cc53 aggregate passed107/107 (276.99s).

### 2026-11-11 — Financing context needs native denominators and source rights

- TreasuryDirect's current auctioned snapshots contain250 rows per security
  type, not a full historical auction universe. Preserve original maturity,
  CUSIP and reopening flags. Compare six prior same-term auctions separately
  from same-issuance-type peers. Dealer/direct/indirect shares reconcile exactly
  to competitive par awarded inside the offering, not grand totals with SOMA.
  Use integer-dollar parsing before reconciliation; float rounding can hide a
  fractional dollar at the numeric bound. A prior-auction yield change is not
  an auction tail without an auction-time when-issued quote.
- The October SLOOS domestic table produces17 distinct tightening/demand
  measures with question-specific respondent counts. Match question text and
  semantic table headers, not bare question numbers. Preserve missing special
  NDFI items, changes in survey populations and differences from H.8 groups.
- The NYFed chart CSV has785 monthly ACM observations. The separate daily XLS
  is10,170,880 bytes and exceeded the first8MiB bounded bootstrap; discard the
  partial read. Its narrow12MiB allowance stays below existing transport and
  request limits. Pin xlrd2.0.2, read the exact Daily sheet and matching model
  components, and keep monthly data out of daily independent samples. Actual
  daily normalization verified16,316 observations since1961, throughNov9.
  Full-sample revised estimates keep collection availability, not historical PIT.
- ICI permits personal-computer storage but limits redistribution/server
  mirroring; its underlying data require member/subscriber evidence. Public
  ETF/MMF reports and user-pasted numbers do not authorize automated Drive
  ingestion or training. ICE/FRED rights and FINRA evidence remain separate.
  ETF creations/redemptions, MMF asset changes and secondary-market purchases
  are different measurements; concurrent growth does not trace the same cash.
- Initial new regressions caught a one-dollar reconciliation tolerance and an
  incorrect fake-fetch arity. Preserve the incumbent fetch(url,limit[,payload])
  boundary. Future raw additions legitimately change the original hash; require
  earlier numeric decisions to stay unchanged without weakening provenance.
  Conditional financing scenarios do not set a native CAUTION state or exit
  incumbent winners; new features still need independent recipe/input review.

### 2026-11-11 — Financing cold replay and cross-host report identity

- Exact6a5cc4a9 capture durably verified19 original/normalized pairs,
  34,893,050 original bytes /68,116 observations plus request/report and
  execution readback. Execution SHA2564577a3ef486568c6a36240004a2618e8c5e174b4fc153cff3f410f1ccec8e79c.
  A new Drive-only replay reconstructed every pair and the exact report with
  zero publisher requests; published/reread receipt SHA256
  6fea7bd5b5a37aca71e9d8b868d5e1f5be3961b574183c79ec720224e514ebb7.
  Native report remains0/10 DATA_BLOCKED without metrics/calendar; capture
  success is not native completion, historical PIT, fit or A5 qualification.
- Paired normalizers were already LF, but14 other A4 identity-bound source/
  contract files differed between Windows working bytes and Git/Linux blobs.
  Pin all18 identity paths to LF and test their real bytes through autocrlf.
  Preserve the completed prior-code replay; do not ignore raw identity hashes
  or claim a changed implementation reproduces the old report byte-for-byte.
- Actual Nov10 10-year BTC2.46 is below the mixed-term prior-six mean2.595
  but above the prior-six new-issue mean2.45. Display both cohorts and their
  disagreement rather than treating the mixed comparison as conclusive stress.
- The merged core collector was enabled for first hosted validation in fresh
  daily-monitor run43054348879 at master6955a4b2; outcome is still pending.
  Financing/research-learning flags remain off. Source#750 merge sequencing
  is held; no additional scheduler, fullrun, fit or accepted-state write.

### 2026-11-11 — Hosted capture is separate from a valid daily decision

- Fresh master6955a4b2 monitor run43054348879/job130639697024 succeeded in
  primary capture/configuration/readback:6 originals /17,627,102 bytes /
  42,929 observations. Artifact13871343675 ZIP SHA256
  bf440c6a47be1ba5f90d7ec8e5f58ad4c4ebe62338e3f14544d59d9efa640aea;
  execution e8e6d261634337b60342e5eb74b882195fcf56330d38b39b21d63a026bd63f70.
  Independent Drive execution/request/report parity and15 canonical Git
  implementation hashes passed; durable witness
  97b7fa7a4253021ef2d876c47f27a5f0830df2799fc239413cf0e8d971a919da.
  Overall job remains FAILURE: LATE_SESSION_NOT_RETROACTIVE. Native A4 lacks
  metrics/calendar0/10. Do not backdate a manual intraday run, relabel a red
  daily decision as complete, or call a dispatch an observed scheduled run.
- Currentfc0b7b6e reassessment of the same19 originals changed only financing
  context, implementation and content hash. Native/funding/bank operands were
  unchanged; durable receipt7de27ecaceafd92c6bdbc41f9b1aaf12a0b1d5b1752bb70e21e06405c28f3bd2.
  Full125-case author regression passed213.965s; exact-head hosted review clean.
- Author actual-input Decimal auditR1 correctly stopped on an auditor error:
  it assumed every reported H.4.1 balance had been converted to billions,
  while the report explicitly retained millions. R2 uses source AND report
  units, preserving all original/report numbers.157 amount/rate/bp/week-grid/
  bank-scope/auction-denominator/survey/ACM checks passed; durable receipt
  15a228b14d4f863f62391eaa11425c6c80e24bd252a2db7ba69a612174cea3d0.
  This is author arithmetic verification, not independent A6 or PIT/fit/A5
  admission. Preserve R1 failure and do not change product values to fit an
  audit's unit assumption. Primary collection is enabled; financing/learning
  remain off pending their independent deployment/input prerequisites.

### 2026-11-12 KST — Unified data views must preserve purpose and version evidence

- A single index can join primary/economic/financing originals, legacy storage
  metadata and learning readiness without granting Source/PIT/rights or A5
  authority. A legacy catalog/execution metadata match is not pack/Reader
  verification; keep the original common Reader as the consumption gate.
- Select source versions by capture cutoff before replaying original pairs.
  Replaying every captured vintage duplicates observations and exhausts the
  shared150,000-row/64MiB budget without new independent information. Late
  publication of an older capture cannot replace a fresher capture. Preserve
  all attempt references and block the latest failed feed rather than falling
  back to a prior success. Exclude future attempts into a separate audit.
- Native operands require the original request hash bound by the externally
  pinned capture execution; recomputing the hash of a changed local request
  is not authorization. The first index draft was tightened before publication
  with a rebind refusal. Current native derived operands are retained once by
  exact object hash for remote replay; capture-only receipts do not themselves
  prove optional native originals were archived. Sparse remote receipt restore
  must keep missing/expired native operands blocked, never silently partial.
- Readiness for historical backtests and calibrated future forecasts is
  separate from current context. The index validates the existing reviewed
  learning bundle but does not manufacture a policy, run an unqualified fit,
  promote a trial or treat current revised history as historical PIT.
- Initial full142-case local regression passed238.139s. A subsequent portability
  check found the access-route JSON was CRLF on Windows while its Git blob was
  LF; the catalog also hashes this locator. Pin it to LF alongside the separate
  index implementation and extend the actual autocrlf checkout regression.
  Do not ignore raw hashes or publish a cross-host identity claim before the
  configuration bytes are canonical. Existing18-file risk identity stays intact.
- Actual existing core receipts844dcf29/47dd7d6a/e8e6d261 predate the optional
  requested_feeds field. Preserve their original bytes and recognize only the
  original six-feed v1 profile; do not infer an expanded economic/financing
  scope or demand unpublished generation bodies from a blocked attempt.
  Publication records its own exact code SHA; catalog fingerprints remain
  reusable for the same source/logic/as-of view across merge-only heads.
- The three declared weekly-change descriptions use current revised Board
  balances, exact seven-day pairs and no price inputs or model fitting. Keep
  missing weeks, constant-series insufficiency, all negative results and the
  noncausal/nonpredictive label. This does not turn revised histories into
  historical decisions, backtests or admitted learning features.
- Final147-case local aggregate at6e603d2a passed273.305s. Core collection plus
  index paired replay and31-commit legacy metadata probing can exceed the old
  primary-only30-minute budget. Reuse the existing60-minute workflow ceiling
  for primary/index-enabled runs; leave30 when disabled and all source/object
  quotas unchanged. This is execution capacity, not evidence that any model,
  native risk state or future forecast is qualified.
- Actual version51 integration and an independent cache-free Drive replay
  verified six execution references, nineteen selected paired inputs and
  68,116 native rows. Catalog928163d8 and report7560342f were byte-identical;
  cold witness e9215bf9b5fba9921b839900d7207a1d8ea7b757d8063a54e0b05a4e6f7e9197
  was stored/read back with provider calls and original-source writes0. Native
  metrics/calendar were still absent; this is neither a qualified backtest nor
  model fitting. Latest legacy metadata was generation32 with1,157 dataset
  entries and a matching execution reference, not the old generation31 gap.
- A subsequent audit found the legacy metadata probe used the latest commit
  and unfiltered matching receipts even for an earlier cutoff. Later valid
  additions could therefore change the old catalog's metadata view. Select the
  visible commit prefix and receipts by declared creation clocks, and count
  only contributing objects in catalog identity. Continue charging all actual
  discovery reads to the unchanged budget. A future catalog is not needed to
  reconstruct an earlier view. Keep malformed/missing clocks and broken chains
  blocked; declared metadata clocks still do not certify PIT. Add regression
  cases for future commits/receipts, unreadable future catalogs and missing
  matching-receipt clocks. The native report never used this probe as a signal.
- The review-complete workflow requires an exact single-line command. Extra
  prose after the command correctly failed its publisher binding. Preserve the
  failure, submit the exact command after current clean review/zero threads,
  and verify the new check; do not weaken the parser or borrow an old head.
- The as-of follow-up passed24 focused cases35.866s and149 aggregate cases
  244.093s before publication. Record the tested source tree separately from a
  frozen older HEAD when an independent read-only verification is in progress.
  An ancestry-only alignment can preserve the exact validated tree, but fresh
  current-head review and protected CI are still mandatory.
- Fresh generation32 common-Reader verification completed in1034.171s:
  81 historical packs/6033 object dependencies, linked execution c7d25fd1 and
  quality report4dbe2f01 passed their original checks. Witness
  ba3b74901fb84d33bc7ea65b4d953ccc715aa76b5f4f528e81dfe241eccabcb4
  was stored/read back. Of1157 dataset entries,1155 were COLLECTED and2 remained
  COVERAGE_GAP. Existing receipt consumer_rows652263/study_recomputed true is
  prior-producer evidence, not a new fit or row reconstruction by this audit.
  Selected records/provider recollection/original-source writes were0.
  The unchanged Lake Reader closure matched accepted533bd448 source with
  checkout CRLF/LF differences explicitly fingerprinted; this does not waive
  exact paired-normalizer hashes. Source/PIT/rights/training admission remain
  separate from archive integrity and existing analytical report verification.
- Current7e same-input reassessment and independent Drive-only replay passed
  with19 paired feeds/68,116 rows. Cold witness
  6ac1f7ed9a7c93684b695cb9062f9b653092438bd922b18666209015719939e9
  was stored/read back for catalog9376c686 and execution698f08a8. Market report
  bytes stayed exactly equal to version51/7560342f. Only the index module's
  fingerprints and visible metadata byte count changed; native market math
  files were unchanged. Provider calls/fit/accepted-state changes were0.
- The fresh generation32 evidence came from scheduled legacy workflow
  43040722327/job130591475822 at accepted a2ff88ac, not from the newer Source
  family's unspent allocation. It durably published c7d25fd1 and three reports
  before the job correctly exited2 for PARTIAL_COVERAGE. Artifact13873237269's
  API digest is090907ecbd2734ff7eb8c9dcc0af38729f3205005239761bff78f07b17372ff5;
  artifact metadata is not downloaded-byte verification. Never relabel this
  scheduled failure as a green full-scope cycle or inherit Source authority.
- The existing macro-evaluation report8641c4982b970c3747fc12bb52f1a06e69f0511ee74423bc98126227c137b44e
  contains336 fixed single-feature purged walk-forward tests:253
  NO_INCREMENTAL_EVIDENCE and83 INSUFFICIENT_INDEPENDENT_EVIDENCE. Preserve all
  negative/insufficient outcomes. The assets are SP500 and NASDAQCOM price
  indexes excluding dividends/costs, not the requested fourteen ETFs. The
  report explicitly lacks historical-PIT/full-portfolio certification and
  limits multiple testing to its current run; canonical experiment-census
  integration remains required. Reading this prior report is not a new fit,
  a learning-policy approval, a promoted model or a source-rights grant.
- While required current-head CI was still in progress, the connected Actions
  job-list endpoint repeatedly timed out and the exact gh read returned502.
  The public status page reported operational; do not infer a global incident
  or terminal success from either fact. Preserve current executions/evidence
  and wait for explicit required-check results rather than substitute an old
  head's green check or replay a transactional workflow.
- The c4 run then exceeded its90-minute limit while GET remained in_progress:
  normal cancel and official force-cancel both returned409/not-in-progress,
  whereas re-run returned403/already-running. None succeeded. One unchanged-
  tree PR synchronization at145e48ce was used as a bounded recovery; all four
  new workflows remained queued and no current-head checks were created.
  The7e job metadata meanwhile showed every step including Complete job as
  successful, yet its top job/check status remained in_progress. Neither state
  is substituted for an explicit green required check. Stop retry loops.
  GitHub's official troubleshooting guide documents this abnormal state and
  advises Support when self-service/force cancellation cannot clear it:
  https://docs.github.com/en/actions/how-tos/troubleshoot-workflows#canceling-workflows
  Prepare a sanitized support packet; external submission requires explicit
  user authorization. Keep financial/Drive credentials and raw data out of it.

### 2026-11-12 KST — Preserve finance code while recovering a stuck PR record

- Finance PR753/c4 validation remained in_progress beyond90 minutes; job reads
  timed out/returned502, and logs returnedBlobNotFound. Normal and force cancel
  returned409/not-in-progress while re-run returned403/already-running. No
  control request succeeded. One unchanged-tree synchronization at145e48ce
  remained queued. GitHub documents such abnormal workflow/check states at
  https://docs.github.com/en/actions/how-tos/troubleshoot-workflows#canceling-workflows
- A new unified-head workflow did start normally. Preserve the original PR,
  run history and finance source tree, and try one replacement branch/PR as a
  separate recovery path. Its only additional change is this operational
  lesson; all18 market implementation hashes remain identical to the actual
  replayed version. Fresh review/required checks and strict default alignment
  remain mandatory. Do not infer a global incident, passing check, Source
  admission, training approval or model/account change from the recovery.

### 2026-11-12 KST — Reuse price originals rather than rotation summaries

- The existing ETF rotation producer was inspected before declaring new price collection necessary. It compares retained/Yahoo-adjusted windows and publishes summary rows plus normalized_price_input_sha256; publish_private does not retain the full sessions/closes input array. Its42/42 window count and derived payload are not a qualified fourteen-ETF training bundle, original-price replay, historical adjustment/PIT evidence or source-rights grant. Reuse the existing original price/financial Readers and externally reviewed policy instead of manufacturing learning inputs from summary counts or an input hash.

### 2026-11-12 — Preserve an unexplained child-process failure

- Unified head8401d0e7 validate43099012117/job130784400613 completed235/236
  in3579.19s. The only failure was run287_chameleon_macro_inputs_smoke.py,
  which returned nonzero after13.36s with no captured output. The existing
  runner did not log the child return code. Do not label this an assertion,
  timeout, dependency regression or infrastructure failure without evidence.
- The test, builder and contract bytes exactly match accepted533bd448 and
  prior successful236/236 head51c19ee2. An isolated local faulthandler run
  passed; the hosted A4 aggregate passed173.22s. Neither success erases the
  failed required check. Preserve the run/log and require fresh exact-head
  green validation after the already-planned accepted-parent alignment.
  Do not weaken the protected runner, skip the test or infer the exit cause.
- The exact financing parent c2412516 later passed236/236 in3696.39s,
  including that unchanged test in16.74s. This additional success still does
  not identify the silent exit cause or erase the failed index check.

### 2026-11-12 KST — Hosted capture success is separate from current diagnosis

- Replacement finance PR756/c2412516 passed fresh exact review, both Python
  contracts, review_complete and protected236/236. Expected-head merge produced
  accepted master d13876a9f47f33a8d925b0dfe0eb3612306757b5. Primary and
  financing collection flags were enabled/read back; research remains off.
  The older abnormal run records and unsubmitted Support draft remain audit
  history, not passing checks. No branch protection or runner was changed.
- Fresh hosted Daily Crisis Monitor43105918576/attempt1/job130809082218 at
  accepted533bd448 verified13 originals/50,497 observations/20,417,011 bytes.
  Execution8a5a5a458e73250fef3423cbabf570e0dc7464ecf8edf223743ac2c4fb29f179
  binds cutoff2026-11-11T21:52:30.769145+00:00 and session2026-11-11.
  Capture/readback and its durable gate passed; research/fit were skipped.
- The job still correctly failed: native A4 lacks risk metrics/calendar and
  the legacy daily wrapper refuses STALE_SUCCESS_NOT_CURRENT_REPORT. Do not
  relabel fresh official macro context as a current native risk score or a
  durably completed paper session. Legacy history update remained false.
- Artifact13894743624 ZIP91f95b3bde451535244b0e70910bada249ede92146fad8d3849c7d2b42397856
  and daily artifact13894633885 ZIP2af6035eb6d9679e9aae9bb3782a99e398d14f17b0de9c48cb89c67fdd4fbae6
  were downloaded-byte verified. Author proof5b1d58d83b897d681d1e1a967abd94f021a34db38227bc6aa583fba007ebb580
  was stored/read back after remote execution/request/report byte parity and
  all16 canonical Git implementation fingerprints passed. This author check
  did not independently replay original pairs; the producer's paired-object
  publication/readbacks are retained separately. Provider/fit/accepted writes0.
- The first author-witness utility used the wrong helper namespace and failed
  before writing its witness. Correct the import, retain that failed attempt
  in the successful proof, and do not infer durability from a local draft.

### 2026-11-12 — Reuse actual financial Reader facts before adding another collector

- Retained three-issuer Companyfacts/Reader receipts already exist. Reuse the
  actual component bytes, externally pinned filing index and captured original
  submissions response. The missing acceptance metadata was filled by the existing
  SEC collector in three bounded GETs (102 statement rows/458154 entity bytes);
  no Companyfacts or price was recollected. Raw HTTP entity bytes remain distinct
  from the collector reserialized JSON and both hashes are retained.
- Filter the reported-acceptance accession prefix before amendment choice and
  native quarter/TTM arithmetic. Filed date is never a fallback. Verify issuer,
  form, report period and explicit UTC offset against the original response.
  Missing native parents remain UNKNOWN; a current archive and an exact clock
  lexeme do not certify historical PIT, market joins, valuation, ER or A5.
- Keep financial training admission blocked. This adapter creates reviewable
  current/forward A3 research evidence, not an accepted Registry or portfolio.
- The first local full B002 aggregate stopped at its118.0243411-second bound
  during existing native-context cases, before new adapter cases; it is not a
  PASS. Preserve the partial log/cost and isolate the changed adapter tests for
  local feedback; the complete registered hosted gate remains mandatory.
- Independent draft QA found a real label-binding P2: caller ticker could be
  changed while all genuine issuer facts/pins stayed unchanged. Bind it to the
  captured SEC submissions current tickers list; this proves a current issuer
  label only, never historical class/MIC or market-price admission. Add an
  explicit relabel counterexample and preserve the pre-fix finding.
- The reused native derivator carries flows2/balances4 quarters. Preserve its
  original per-field context/provenance and expose that policy; a finite value
  or fund_panel_ttm_ready is not proof of current filing completeness or ER
  eligibility. Actual execution must replay Reader at the new consumer clock,
  not attach newer SEC metadata to an older receipt or backdate capture.
- After the issuer-label fix,11 focused cases passed in normal and -O
  (46.2478224s total). Those use synthetic typed ReadResult fixtures; actual
  Reader-to-analysis success requires a separately recorded genuine replay.
- The first independent financial draft review exceeded its declared logical
  read budget through Git diff input reads. Preserve its READ_BUDGET_EXCEEDED
  report and concrete P2; it is not a final approval. Distinguish returned
  payload, logical code/blob reads and unknown Git/OS physical I/O explicitly.

### 2026-11-12 — Align accepted concurrent changes before protected closure

- Source754 head21d66f completed its required CI and review, but accepted A4
  master531a872 created attribute/lesson append conflicts. Preserve both sides
  through normal merge, keep A4 runtime files identical to accepted master,
  and obtain new exact-head evidence; old-head green does not qualify alignment.
- Even --no-commit merge checks committer identity. Reuse the existing Codex
  identity through command-scoped options; the first pre-merge identity failure
  made no worktree changes. Do not alter global identity or trust settings.

### 2026-11-12 — Genuine three-issuer financial replay completed

- A current-clock Main Reader replay matched all original LITE19275/MRVL8353/
  PWR19699 rows, then generated native financial research for36/22/43 periods.
  Captured SEC current-ticker/CIK and accession metadata bound each output; LITE
  repeated identical input/cutoff with an identical complete analysis artifact.
- Private caller first stopped on four canonical Drive proof paths outside its
  original OUT boundary. Exact path/size/hash allowlisting repaired the caller
  without changing product admission. Preserve17.7503273s/81177B failure, then
  the0.8341585s UTF8 packet failure before Reader and83.0112291s successful run.
  Total101.5957149s remains within the original240s scope. One inherited
  wrapper cap label retained222.2496727s; R3 wait219s was below its actual
  remaining221.4155142s. Do not rerun success just to repair that label.
- Shared Drive connector metadata lookup found no exact objects; the existing
  filesystem reader consumed only four immutable canonical proofs. Child Drive
  connector API calls were0; Drive filesystem/OS network wire remains UNKNOWN.
  Archived Reader currentness stays NOT_CURRENT. Financial research is not
  current-market, historical PIT, A3 completeness, ER or A5 approval.

### 2026-11-12 — Certify A5 solver objectives on the existing frozen inputs

- Optimizer success and feasible weights do not prove an improved objective. Recompute the finite objective from returned weights and require non-inferiority to the same feasible Control (or the no-alternative feasible starting point), within a fixed numerical tolerance. Never trust reported fun, silently select a failed result, or claim global optimality or realized return improvement.
- Existing cost-aware allocation, covariance shrinkage, Winner floors and conditional exception caps are reused. The current 21/63/126-session training output is not a 12-calendar-month ER; preserve that bridge refusal and the original A3/A4/A6 admission gates.
- The dominance negative test exposed a real Control bug: integer zero incumbent/lower arrays truncated fractional score allocations in-place, leaving Control at cash. Use explicit float arrays before allocation and assert fractional positive Control weights. Preserve the failed exploratory fixtures and their costs; their zero-versus-zero result was not optimizer dominance evidence.

### 2026-11-12 — Audit the actual A5 calendar exposure before adding ER labels

- A decision-to-anniversary clock has N future closes, while a new target filled at the first future close and marked at the last has N-1 held intervals. Target cash also excludes its pre-entry gap and needs an explicit holiday mark endpoint. Audit the actual native A5 clock against this proposed exposure without changing the existing clock or claiming the historical strategy was wrong.
- Calendar consistency is metadata, not source/PIT evidence or a realized/expected label. The additive ER audit mode keeps ER/A5/training false even if period counts agree, precedes normal feature/U0 I/O, rejects mixed training inputs and preserves create-only diagnostics. Original21/63/126 and252 audit contracts remain unchanged.
- This sparse checkout refused staging the new contract outside its patterns after staging the existing files. Inspect the partial index and add only that explicit contract with --sparse; preserve the original sparse definition and unrelated paths. Code/test bytes and their prior scoped result remain unchanged.
- The first real direct-script audit failed before output creation: imported smoke tests had inserted repository root, masking research-module import failure from tools/. Preserve the failed receipt and3.6017712s, bootstrap the resolved repository root, and exercise a real subprocess from outside the repository with no PYTHONPATH before reusing a fresh create-only output namespace.


### 2026-11-25 — Conserve the original entry fee across FIFO exits

- Deduct each partial exit’s share of a lot’s remaining entry fee. The final matched exit takes the residual fee when the journal treats the lot as closed. Reconcile closed plus open entry fees against original buy fills before using the derived round trips for learning. The replay NAV and immutable fills retain their original values.

### 2026-11-13 — Compare frozen original A5 targets through E2 net NAV

- The existing allocation objective comparison was not realized performance. Serialize only externally pinned original A5 comparisons with their identity/decision/source hashes. Preserve all-cash dates explicitly; skip HOLD intents so price drift does not turn a hold into a rebalance. These paired fixed targets share original incumbent states and cannot certify two closed-loop learned policies.
- Join the existing broker E2 measurements at the same grid, initial capital, cash and execution policy. Per-arm NAV/context hashes legitimately differ. Keep cumulative return and CAGR separate, preserve the prefill loss/MDD and never charge expected transaction costs again against supplied net NAV. One refused arm withholds the whole paired comparison.
- Independent draft QA found a P2: the requested cost_bps_per_side can remain25 while an enabled spread/impact model changes actual fees. Require the existing fixed_bps mode and no enabled variable-cost audit for these fixed25/50/100 cases. Preserve the finding and the externally repinned negative regression; do not change ledger fee math.
- Seven focused functions passed normally and under-O, including actual broker/E2 BUY then CASH liquidation and monotone25/50/100 cost loss. The initial113.6356817s cumulative local scope includes27.0518726s failed attempt,49.0923727s repaired subset,11.6272903s baseline diagnosis and25.8641461s P2 checks. An unchanged heavy stock fixture refused in A4 before any A5 consumer call; the original3413 A5 reproduced it. Preserve that local dependency failure and require complete exact-head hosted CI; no A4 code or gate was changed.
- Exact-head Codex then found a separate P1: fill_mode next_close alone could admit the legacy lag-tolerant path when evidence_end_date was absent. Require target_fill_coverage explicit_cutoff_exact_next_close_v1, complete coverage and chronology safety. Preserve the18fb finding/cancelled ordinary CI; two focused methods passed normal/-O in12.4913151s, including actual broker/E2 proof and externally repinned missing/legacy/gap refusals. The original113.6356817s scope remains unchanged; this new review repair has its separate60s bound and is not a reset of prior cost.
- Hosted contract43350305413 failed both new broker/E2 cases because its Python3.11/3.13 matrix lacked a Parquet engine; the prior multi-asset140 cases passed normal/-O. Keep the real file/replay regressions and add the repository's existing pyarrow23.0.1 dependency only to the contract install. Do not skip tests, change the broker cache format, or treat this failed head as merge-ready.

### 2026-11-13 — Keep stock ER session units explicit from A3 through A5

- The existing learner uses future[0] to future[63],63held price intervals. Do not rename63sessions as3calendar months or the0.65*63+0.35*126 selection score as a calibrated net ER. An opt-in v2 stock profile selects original63s fields through Registry replay, runtime admission/rank, allocation, cash/covariance/cost and presentation. Default disabled v1/12calendar policy and legacy A3 result keys remain unchanged.
- New63 forecasts need original calibrated model/validation references, same benchmark/cost/downside horizon and exact forecast entry/mark. Scale covariance by63held intervals and forecast DGS3MO cash over entry-to-mark calendar dates, preserving the pre-entry gap. Restore only embedded reference transaction cost before charging the actual incremental side once; ongoing expense/roll must already be63-horizon totals. Preserve Winner/exit/risk/exception20percent and A3/A4/A6/Source gates.
- Independent draft QA caught a legacy calendar audit caller that supplies only cadence. Retain its12calendar default in the pure clock API, while a v2 profile still requires an explicit63horizon; preserve the finding and test both paths. Sealed A3 Registry values can be MappingProxyType, so the typed horizon header accepts immutable mappings.
- Existing Alpaca private research/retention evidence does not explicitly establish model-training purpose, and an existing A4 user instruction holds new unconfirmed-price learning. No new fit, Fullrun, actual validated ER, portfolio weights or provider-purpose grant is inferred from this mechanical bridge. Actual financial raw reuse/peer analysis can continue independently.
- The wider calendar regression initially refused because the tracked audit contract was absent under the existing sparse checkout; preserve12.8935088s failed cost and materialize only the exact HEAD path with git restore --ignore-skip-worktree-bits, without changing sparse patterns. The repaired clock/direct-CLI cases passed normal/-O in28.0671923s. Include the new shared helper in the existing producer code-identity manifest and dependency tamper regression.
- Dependency attestation first found two more absent tracked A4 contract inputs in this sparse checkout (3.0031133s retained); materialize exact HEAD bytes only. The new full63 public-A5 regression then hit the already observed unchanged local A4 DATA_BLOCKED fixture before A5 (9.8968088s retained); require exact-head Linux matrix for that complete path, without bypassing the A4 verifier or claiming a positive local full-graph result.
- Commit publication refused because this process lost the task-local Git author environment after compaction. Preserve the staged explicit paths and reuse the already established Root author from the prior reviewed commit through per-command configuration; do not change global identity or invent another user.
- Independent exact-head static QA found a second P2 in the new full63 wrapper: the reused base regression calls public A5 directly and again through the hosted cycle. Expect two real observed outputs, validate63fields and safety on both, and cancel superseded ordinary CI instead of spending the whole full suite on a known assertion error. The earlier A4 local refusal had hidden this assertion; do not mark that path locally passed.
- A clean exact65354 Codex receipt6844889400 used the multi-word decoration Keep them coming!, outside the existing pinned-receipt grammar; gate43371846249/check131709233968 correctly refused it despite immutable authentic bot/head evidence. Preserve that refusal and request one fresh standard same-head receipt. Do not edit bot evidence or broaden a protection parser to close this feature. This lesson is a pending Root-owned observation, not part of the current tested65354 tree.
- The fresh second clean receipt also had an unrecognized decoration. The existing evaluator explicitly supports the bare maintainer command plus a current authenticated Codex +1 reaction; use that existing route only after independently confirming clean exact-head summary, fresh reaction651436906 (after observed head), zero threads and QA. No gate code, author identity or bot evidence was changed. Full CI remains required before merge.
- Actual current LITE A3 preparation referenced the annual filing even though the already retained1971192-byte53a5e64f quarterly original covers2026-09-26. A bounded current submissions/index join located the exact existing10Q and two material November filings; reuse the retained10Q for CFO/capital notes, do not recollect it or call missing A3 linkage missing rawdata. Fresh direct SEC acceptance UTC matched originalindex EST(+5); this does not rewrite older malformed clocks or grant historical PIT. Only private original/readback and existing review-intent code ran; no accepted Registry, ER or A5 weights.
- Deferred tool metadata descriptions include their full exec declaration and argument schema. Read that declaration before selecting connector parameters, especially repository_full_name versus repo_full_name and expected_head_sha for protected merges; do not discover mutation schemas by guessing arguments.
- The private current-financial adapter initially nested materialization/source-clock metadata in ACTUAL values; generic semantic comparison would interpret a transport refresh as an economic change. Preserve R8 and move provenance into a separate row-key binding, keeping values stable. Replay the same original facts with a later actual materialization clock and require zero new events/intents; do not weaken or modify the existing reassessment engine.
- H1 exact65354 passed236/236 in5320.91s, but companion A4 PR765 merged7b62f909 before closure and strict protection marked the PR behind. Preserve those results as old-head evidence; align currentmaster and obtain fresh review/CI rather than reusing green checks. Coordinate the next master publication with the existing owner to avoid another unnecessary integration cycle; do not relax up-to-date protection.
- Companion master now imports a4_rtdsm_sources from the already-attested A4 learning module. Preserve A4 product bytes and add that transitive module only to the existing Main producer code-identity manifest plus its native-dependency tamper regression; otherwise an altered vintage helper would escape this frozen-source proof.
- Merging currentmaster reapplied existing sparse patterns and removed the previously materialized unchanged v1 A4 contract. The six period/A3 tests passed but dependency attestation correctly refused the missing local file (29.4739251s retained). Restore only its exact tracked HEAD bytes again, preserve sparse definitions, then run the affected suite; no A4 source or gate fix is required.
- The same sparse refresh also removed v2; preserve the26.0344992s second failed local attempt and six passing normal cases. Preflight every path in the existing fixed dependency manifest together, then materialize the complete exact tracked set before further validation. Run the missing dependency case normally and the affected7 under-O, avoiding a third normal repetition of the unchanged six.


### 2026-11-14 — Keep unknown publication separate from current source observation

- Actual customer primary HTML can expose a calendar publication date without a first-public timestamp. Do not copy collection time into published_at or invent midnight. An explicit research-only observation path binds the real capture receipt, URL and original hash, keeps publication null, and refuses any as-of before capture. Preserve strict legacy clocks and all Moat/A3 identity, independence, raw and ER gates.
- Sealed A3 artifacts contain immutable Mapping references; a shared evidence-clock verifier must accept that existing type rather than dict-only refs. Normalize aware instants to UTC before adding a civil-day bound; otherwise equal capture times with different offsets allow different publisher dates. Keep duplicate/nonfinite JSON, future-date and changed-clock regressions.
- Independent exact-head review found malformed URL parser errors escaping the typed Moat/A3 refusal path. Convert URL and explicit-port parser ValueError into the contract error; test both consumers. Retain candidate execution refusals as failures rather than rewriting them as successful Source/A3 runs.
### 2026-11-14 — Distinguish Treasury non-release holidays from missing business-day observations

- A provider empty CSV field or literalFRED dot on a federal holiday for DGS2/DGS10/DGS3MO/DFII10 is an unscheduled H.15 observation, not a scheduled failed release. Keep original bytes and classify only these exact holiday markers; preserve ordinary-business-day gaps and all other series. The existing as-of join keeps the last real observation date and original next-business-day-end availability; no holiday value or earlier clock is created.
- Official schedule: https://www.federalreserve.gov/newsevents/2026-november.htm. Preserve the actual7-axis Nov13 refusal, the8-axis gate and FREE_PROXY-only scope. A producerREADY prefix alone does not mean native readiness.
- The earlier local builder had CRLF despite its tracked LF attribute and the downstream byte-identity check correctly refused it. Normalize the actual working builder to the existing LF contract before producing a new manifest; retain the prior original result and failure as evidence.
- The first exact candidate retained7 axes because actualFRED graph originals used empty CSV fields, rather than dots. Preserve that negative replay and the lexical raw token; recognize only empty/dot on the scoped holidays, while malformed text, literalNA and business-day empty/dot remain blocked.
- Full CI correctly refused changed current normalizer bytes under the sealed historical reuse catalog. Restore the exact old Git-LF source only in disposable historical test positives with existing bounded fixtures; keep production pins/guards intact and explicitly reject current/tampered bytes. Preserve235/236 failed-head evidence and cancel only the superseded side-effect-free PR check.
- A frozen66695-byte normalizer exceeds the unrelated Reader fixture64KiB bound. Keep that bound and use the existing bounded historical-feature loader with exact Git blob/raw/gzip hashes. Windows checkout reversal is allowed only when existing historical_catalog_fixture_bytes reproduces the original sealed SHA; semantic changes remain refused. Preserve the failed fixture attempts and their full reservations.

### 2026-11-15 — Preserve aggregated board failures before tier cancellation

- A failed board child can contain an early planning traceback followed by successful state/manual output. A short tail printed only after the whole tier completes loses that evidence on cancellation. Emit its exact return code and full stderr immediately with flush; retain the existing program selection, execution order, result, final summary and time limits. This repairs observability, not the unknown original failing case.
- A script-mode regression must load the existing runner from its explicit ROOT path; importing tools assumes a repository-root sys.path that the direct runner does not supply. Preserve the initial import failure separately, then require the corrected regression to fail for missing diagnostics and pass normally and under optimized Python.

### 2026-11-15 — Keep frozen inventory positives historical after CI diagnostics change

- The archived inventory correctly rejects a changed validation runner under its protected-publication lineage. Reuse the exact historical Git blob only in bounded disposable test repositories with actual ancestry and canonical source identity. Keep current/rechanged-runner refusal and production verifier, pins, protected paths and published bundle unchanged.
- Git alternates control files require exact LF bytes on Windows. Generated canonical source and requirements must be compared with authenticated Git LF bytes, rather than CRLF worktree representations. Use write-tree/commit-tree for the fixture to preserve its entire index and real parent without refreshing unrelated absent files.
- Preserve all failed local probes and the complete240-second reservation. The two focused normal boundaries and optimized refusal passed; full local inventory and later LF probe timed out, so neither is a full-suite pass. Fresh exact-head cloud CI remains required.

- 2026-11-15 CI775 exact09 produced235/236PASS but its historical-positive test could not read the frozen generator blob in the blob-filtered runner. Authenticate the one105704-byte historical generator with full SHA256+Git OID after the exact reviewed-pin reversal, then insert/read it only in the disposable unit-test object DB; count its bytes in the existing cap. Preserve the production verifier, current/rechanged-runner refusals, canonical pins and eight-output parity; do not fetch entire historical artifacts or replay unchanged failed CI.

- 2026-11-15 CI775 exact239 again ended235/236FAIL (5219.52s): the isolated historical child also needed the frozen validation workflow. Audit the complete child code closure before another full CI: four code blobs463653B and full-test ten code/source blobs927000B, all exact size/SHA256/Git OID. Insert four into an empty temporary DB before alternates, verify both standalone object and real ref/path reads, then disable lazy fetching.
- 2026-11-15 Historical inventory aliases: ls-tree -l and body reads can hydrate hundreds of MB merely to recheck a frozen census. Preserve the published Source/Parquet manifest digest and exact native tree/mode/type/content-OID commitments; report this as metadata authentication, never a new runtime-byte/SHA256 recomputation. Refuse runtime body/size requests in this test path; production verifier, Source/PIT and portfolio authority stay unchanged.
- 2026-11-15 CI failure latency: stop GitHub Actions validation with exit1 at the first failed child and explicitly label remaining tests NOT_RUN. Count only executed passes; a green run still requires all236 registered programs. Keep local default keep-going and the original registry/order. Verify both mocked failure/success sequences and a real exit3 child that prevents the next test from executing.

### 2026-11-14 — Preserve observed volume versions without inventing correction authority

- A fresh provider daily bar can retain identical OHLC while changing volume. Capture success is not anchor compatibility. Preserve both originals, require the external exact sidecar pin plus original archive/checkpoint/ancestor replay, and retain the newer anchor observation clock; a profile name or REVIEWED flag creates no authority. Keep legacy MU rules and default strict refusal unchanged.
- Reuse the existing single-subject composition for bounded four-symbol captures. Current private research v2 permits only its checkpoint to use the existing managed1MiB state bound; original archives/decoded data retain64KiB and aggregate limits remain. Missing or conflicting evidence stays blocked, with no training/PIT/ER/portfolio admission.
- Full ordinary Source/Reader suites consumed about196seconds inside a240-second allocation, leaving insufficient time for another full optimized suite. Preserve that timeout and full reservation; run the affected safety cases and legacy compatibility under both normal and optimized Python instead of repeating already-passed ordinary suites.

### 2026-11-16 KST — Keep composition changes separate from sealed reuse positives

- PR774 exactd5 CI43712355976/job132806481221 failed after64/236 PASS;171 programs were NOT_RUN. Nested manual173 had27 errors because the sealed reuse catalog still binds pre-composition Reader code and guide. Preserve this failure; do not repin production catalog or rerun unchanged code.
- Restore only the exact authenticated90704-byte Reader code and31792-byte guide in disposable historical test roots. A separate128KiB decoded/64KiB compressed fixture bound leaves the older64KiB Reader helper intact; validate exact length, SHA256 and Git blob OID without shallow-checkout network hydration. Keep real current/tampered-source refusals and live catalog bytes unchanged. Code integration is separate from actual Source/Reader/ER/A5 admission.
- Focused nine failure-family methods passed normally404.632s; the two new invariant methods passed under optimized Python23.857s. Independent static review found no issues. The complete175-method manual suite and236-program gate remain fresh hosted checks, not inferred local successes.

### 2026-11-16 — Daily multifactor inputs and exploratory fitting are separate evidence

- A bounded read-only replay of the existing A4 index/execution and ten source generations verified23 distinct registered macro inputs, without a provider request or archive write. Their forward-capture histories cannot populate historical daily states. Source registration, normalized derived columns and genuinely independent inputs must be counted separately.
- The first daily-state specimen attempt refused before fitting because quarterly RTDSM RUC retains150-day freshness while current BLS unemployment uses90 days. Preserve that failed attempt; choose the exact existing source-specific register rather than increasing a generic age or editing observation clocks.
- The private daily multivariate experiment used26 technical features plus six dated macro level/change columns; the other macro cohorts remained unavailable historically. All576 declared cases include unavailable/negative arms. Its1716 fits are exploratory, not validated PIT/blind learning or current forecast authority. Fewer than20 nonoverlap windows can fit separately from evidence qualification; a small two-sided loss-difference q-value can indicate deterioration, so require positive improvement and retain all negative results. No accepted model or A3/A5 state changed.
- Independent static review found that allowing a single target could shrink a fixed576-case family to288 under the same specification. Require both SPY and QQQ before any fit and retain a regression proving the rejected call never reaches evaluation. The already recorded two-target experiment remains an earlier-head result; this input-boundary fix is not a reason to refit or rewrite it. Loss improvement/p/q compare with the training-mean baseline, not a paired test of two fitted arms.

### 2026-11-14 — Attest shared current-observation validation and retain typed date refusal

- A new cross-module A3 validator is a runtime dependency of multi-asset publication. Pin the Moat helper in the existing source identity manifest and exercise changed helper bytes; before/after checks cannot protect an omitted module. Civil-date bounds also require typed handling of UTC conversion/14-hour overflow, including valid aware ISO values near datetime limits, in both Moat and A3 consumers.

### 2026-11-16 — Keep independent stock research explicit when A4 is unavailable

- Preserve STRICT_A4_V1 by default. Only an externally pinned STOCK_CASH_BASELINE_V1 with the explicit63-NYSE-interval stock profile may omit A4; it still requires the exact reviewed risk original and all Source/PIT/A3/net-ER/A6, liquidity, cost and model-book checks. No risk-on state or A4 receipt is invented, and special-risk gold/treasury admissions remain unavailable in this baseline.
- Bind the same risk digest across planner context, Native request and core argument; two individually reviewed risk packets are not interchangeable. The planner exception is the exact canonical missing-regime failure, never a general exemption from missing or stale inputs. Synthetic full-graph tests are code evidence only; current qualitative scores and archived feature rows do not certify genuine63-session forecasts or actual portfolio weights.
- Switching the existing sparse worktree removed three tracked A4 contract documents from disk. Preserve the actual full-module result26/29 PASS with three missing-contract failures and its102.0342027-second controller cost; restore only exact current-base Git bytes, then rerun the three affected cases. This is local materialization, not a product, A4-policy or expected-hash change.

### 2026-11-16 — Register A4 after accepted Main integration

- Register the standalone multifactor smoke exactly once after the accepted Source/Main base. Keep the earlier private experiment's exact implementation identity and its negative/insufficient results; source publication and CI do not turn those results into historical-PIT, learning or portfolio admission.
- The first unpublished local ledger merge retained CRLF conflict-marker lines after an LF-only replacement. Preserve that failed local commit reference and repair only the resolution before publication. Verify zero markers and preserve both complete lesson blocks; explicitly stop PowerShell on a native diff-check failure before any commit. The repaired merge does not alter either owner's original lesson text.
- The expanded Windows quick smoke initially failed nested A2 hash checks because three clean schema worktree representations used CRLF. Preserve their raw bytes/hashes; restore only when LF normalization exactly reproduces both the authenticated Git blob and the existing schema pin. The repaired quick smoke passed38/38. No schema content, expected pin or validation guard was changed, and these representation-only files are outside the PR diff.
- Codex exact-head review found caller-reordered panels could evade the transform's chronological check and turn ordinal maturity into calendar look-ahead. Require unique, nonmissing, increasing DatetimeIndexes at every evaluation boundary and preflight all targets before any label construction or fit. Preserve descending/duplicate/NaT/string-index regressions and the superseded CI attempt; the recorded actual experiment used complete increasing NYSE grids and is not refitted for this boundary fix.
- Registering a proof also requires the independent A6 fixed-program inventory to include that proof and its new local implementation. Hosted run43784128555 failed after65/237 passed because the temporary manual fixture omitted the newly registered proof and its registry-count oracle still expected236. Preserve that failed run; add the two actual A4 paths and update the explicit oracle without changing historical catalog pins or weakening byte-change/missing-dependency refusal. Registration and A6 dependency closure must be reviewed together before fresh-head CI.

### 2026-11-16 — Keep archived macro regimes and prediction evidence explicit

- An original-bound H.4.1 reader must compare weekly, Wednesday and every consolidated-header date and verify current amount units. Refuse duplicate RRP-other assignment and unfinished/restarted parent blocks. Preserve the initial parser and its read-only review findings; replay the same originals rather than collecting new bytes or relabelling old results as qualified inputs.
- Enlarging a fixed text tail from180 to1600 characters did not prove H.8 seasonal-basis identity: an1800-character counterexample hid the NSA declaration and passed. Preserve that negative result and the superseded static review. Retain the complete bounded current-table context and refuse mixed adjustment declarations; byte, node, table and cell limits stay in force. Charge visible text too, and do not accept a release date supplied only inside script content.
- Sahm arithmetic needs15 monthly levels for the current three-month mean and the previous12 means;0.50 percentage points is not0.5 percent relative growth. Quarterly RTDSM RUC remains a delayed proxy. Use one complete visible vintage, not a mixture repaired from older columns. MA50/MA200 participation requires its own eligible-history denominator; energy remains separate from the defensive basket.
- The separately recorded dated-cycle probe used three existing macro originals and eight derived transforms:144 declared cases,756 fits, and no positive loss-improvement case at q<=0.05 in the combined720-case discovery family. Keep all negative/unavailable cases, earlier implementation/input hashes and the identical-input reuse with zero new fits. Publication of these transforms is not a new fit, qualified PIT, blind holdout, after-cost portfolio backtest or accepted model.
- The canonical do-not-repeat registry and multiple-testing gate contract do not expose a central automatic append API for these predictive-loss probes. Keep their private research-history receipts as PENDING_OWNER_INDEX_NOT_ACCEPTED_TRIAL; never append them to the sealed historical U0 snapshot or turn loss/BY evidence into portfolio DSR/PBO approval.
- A bounded BLS original-clock pilot failed its first HTTP request and stopped without retries or captured originals. Preserve that failure; an official browser preview of an embargo-end clock does not supply raw-byte capture or observed first-publication evidence. The earlier Fed prototype recorded request-start timestamps, not response-completion clocks; neither a parser repair nor Drive readback upgrades that precision.
- Check horizon, history budget and evidence thresholds together. The standalone504-session research scope has an optimistic18-window OOS upper bound at10,000 input sessions and a756-session initial split, before feature warmup or training maturity. It therefore cannot reach the unchanged20-window gate under that budget; repeated daily labels are not a workaround or qualification evidence.
- Independent exact-head review found missing breadth observations becoming apparent divergence/participation evidence, delayed old announcements rolling policy targets backward, LEI gaps becoming false hypotheses and sparse monthly endpoints bypassing allocation limits. Validate present operands separately, require complete divergence references, interpret only visible events in their own chronology, preserve unknown hypotheses and bound expanded spans before allocation. The first focused correction run passed56/57; a future-event test also exposed pandas dtype inference changing earlier unknowns, so pin output column types before the final normal/optimized validation.
- A same-context H.8 declaration in a different amount unit evaded a combined seasonal/unit regex. Check both independently. A valid-budget malformed H.4.1 line also induced excessive regex backtracking; use linear bounded column tokenization, retain critical-row refusal and verify a padded malformed original in a timeout-bounded child. Preserve superseded reviews and CI; do not refit recorded private experiments for these parsing/boundary fixes.
- Follow-up exact-head review found the same amount-unit ambiguity in H.4.1, an adjacent duplicate RRP child after a completed block, and valid distinct policy announcements sharing one capture availability. Reuse one case-insensitive scale checker, retain completed-block state until the next row and deduplicate by announcement identity. The first added duplicate-child test used the wrong synthetic fixture bytes (59/60 passed); correct that fixture guard before fresh normal/optimized and original replay evidence, without changing archived originals.
- Root's final delta review found that an extra numeric text column could move a critical RRP label into an unrecognized label plus number, evading duplicate-child checks. Match the normalized critical label exactly as well as its numeric columns; retain extra-column negatives for every critical row kind. A clean GitHub review of the earlier head is preserved but does not replace this corrected-head review and CI.
- A further static counterexample used double spaces inside a critical label to make raw-prefix detection disagree with normalized-label validation. Share whitespace-folded critical-prefix detection across text and HTML, then require exact canonical labels; retain tab/NBSP/case and amount-unit whitespace negatives. The first expanded proof passed61/62: the legacy HTML numeric-footnote normalization correctly reached duplicate-child refusal rather than the expected format refusal; correct only that exception oracle. The app rejects direct input to v2 subagents, so route review receipts through their existing parent rather than trying another channel or creating a replacement reviewer.
- The new regime/daily code consumes the existing vintage codec, but an actual A6 dependency query showed that codec absent from the proof inventory. Bind the unchanged legacy source explicitly and add a literal changed-byte/rebound-omission refusal before merge. Preserve earlier62-method/8-original math results and the superseded238-program run; this closure fix does not require a new fit or original collection. The review-complete workflow also requires the entire comment to match its one-line command grammar; explanatory paragraphs produce a failed signal. Preserve that failure and verify the corrected actual PASS instead of changing product code or weakening the gate.
- The manual smoke script's custom main ignores unittest name arguments and starts its entire suite. Preserve the two interrupted normal/optimized attempts and their full reservations; terminate only the uniquely matched owned Python processes and confirm no children remain. Use a literal TestSuite loader for the affected inventory/legacy-codec cases without changing the existing runner, source contracts or tests already passed.

### 2026-11-16 — Separate current archival comparison from historical-PIT relative features

- Retained LITE276 and SPY680 Reader generations already cover the current research window; their old review expiry and the default VERIFIED-only benchmark gate are separate blockers. An explicit current private-research comparison requires both independent provider-close qualifications and external trust at the same current cutoff. Keep original parent decisions/clocks, strict defaults and all Source/PIT/training/ER/A5 authority false; a fresh outer review is not a new capture.
- Qualified archival metadata contains known halt exclusions while complete physical continuity remains UNKNOWN. Use the known exclusions for current price-relative arithmetic; never turn an absent full halt list into verified continuity or silently coerce missing relative features to zero.
- This Main clone had no configured Git author and the first commit attempt stopped before publication. Reuse the existing verified Codex author identity through per-command Git options; keep user/global Git configuration and all passed code checks unchanged.

### 2026-11-16 — Bind the closed RTDSM extension and its recovery evidence

- Keep the old EMPLOY/PCPI/RUC decoder and shared primary codec byte-for-byte unchanged. The separate PCPIX/IPT/CUT schema uses one complete monthly vintage, native observation periods and vintage-specific index bases; IPT/CUT share G17 dependence. Research availability bounds and a stored rights notice do not grant historical-PIT or learning authority.
- Frozen private T2r1 accepted a repeated generation list, mismatched capture feeds and an unavailable recipe original. Retain those synthetic counterexamples; bind three unique ordered generations to the exact feed/capture/reuse map, retained recipe bytes and actual local/durable publication flags. Independent T2r2 review also found that legitimate offline replay with capture_ref=None could claim verified collection. Require the replayed body-completion reference only at that typed boundary, preserving ordinary offline replay.
- A whole-sys.modules fixture restoration invalidated numpy imports in the first private collector proof; restore only the owned module keys. A separate byte-budget proof expected the inner reason, while the existing Reader correctly returned ARCHIVE_UNAVAILABLE. Correct the fixture/oracle and inspect its consumed budget rather than weakening refusal. Preserve the superseded QA-duration draft; optimized3.923s was observed, unlike its earlier placeholder.
- Verify cross-platform source bytes with a disposable autocrlf checkout and explicit LF rules for the hash-bound extension/collector. Register the four affected extension/legacy-vintage/primary/data-center programs once, align the242-program oracle and A6 dependencies, and retain literal changed-byte/rebound-omission witnesses. The existing .gitattributes pin is already in A6_FIXED_PROOF_PROGRAMS; do not duplicate it as a new input.
- The private supervisor proof used harmless owned Windows children, not the Source CLI. Kill-on-job-close may yield exit0, so verify completed owned handles and absence of delayed descendant writes. A real capture still needs an externally scoped owner packet, exact published code/operator/helper pins, bounded cleanup and a final execution-body/readback witness. No process-name or unrelated PID termination is permitted.
- The prior2639-session16-column SPY/QQQ controls replayed to their exact earlier feature hashes with zero fits. Keep unqualified price rights/revisions/clocks, negative findings and the unchanged long-horizon evidence gates explicit; new Source code and synthetic proofs are not a financial backtest or current forecast. The prepared serializer must account for encoded() already terminating each JSON record with a newline.
- Large node-tool payloads can be rejected before execution at64KiB. Hash decoded CI text in bounded chunks and record only the digest rather than embedding a full log. A single-check URL was outside the connector allowlist; the supported commit check-runs collection supplied the actual verified review-complete output. These tool-boundary refusals do not justify changing reviewed product code.
- The first registered Source run43823292701 passed3/242, then the data-center proof could not import tools when launched directly on Linux;238 programs were not run. The local aggregate loader had inserted the repository root and masked the script bootstrap gap. Add its own resolved-root path and verify isolated direct execution. Exact-head review separately found a caller-rebound syntactically valid collector pin could contradict the producer. Bind it to trusted loaded producer bytes, refuse changed producer files before archive reads and preserve the zero-pin rebound counterexample; earlier passing synthetic evidence does not cover these fixes.

### 2026-11-16 — Close the scoped A4 Source attempt without extending its authority

- Independent operator review found a runnable-child-before-job race and reusable, root-unbound grants. Start the owned child suspended, assign its job before resuming, bind exact roots/code/recipe/epoch and consume a scoped grant before launch. The consumed marker survives every failure; only the byte-reverified owned active lock is released.
- Harmless Windows fixtures initially left parent log streams open beyond temporary-directory cleanup, producing five cleanup errors. Close those parent streams immediately after child-handle duplication. A separate fixture helper named run overrode unittest dispatch and ran zero tests; preserve that failure and rename the helper. Match environment allowlists case-insensitively while retaining SYSTEMROOT. These fixture repairs did not run a Source collector.
- The first actual PCPIX/IPT/CUT attempt completed once after PR #780: 3 provider requests, 0 retries, three durable body readbacks, exit 0 and no timeout. 142 vintages times 24 retained months per feed are 3,408 stored vintage rows, not independent months. Root metadata review is distinct from independently downloading Drive originals again. Preserve the consumed grant and require a separately scoped recovery after failure, never a blind rerun.
- Capture-completion clocks and conservative vintage-month bounds do not authenticate first publication instants, price rights, historical PIT or learning policy. A successful Source grant does not authorize a new fit, accepted trial, Native model, current forecast or A3/A5 result. Keep any separately authorized private comparison and its negative/unavailable family history explicit.
- 2026-11-17 Root peer-price tracking: FN/AAOI were absent from both the scoped price-locator lookup and managed821 tracking list. Add only their two events with exact parent history and preserve all existing members, watch history, the actual preparation flagtrue and null execution authorization. The boolean is not capture authority; an initial false-flag assumption was refused before write and corrected. Never use the frozen campaign ending2026-10-14 as current-price proof or infer global absence from a bounded lookup. The proof script custom main ignores class CLI arguments: preserve the initial30s incomplete attempt and use explicit unittest class loading with the existing owned-job helper instead.

- 2026-11-17 Root price63 H1 preparation: legacy stock r_3m uses adjusted opens, so project supplied next-NYSE-close labels separately without changing V1 or treating Source references as training admission. Require all64 stock/SPY closes, matching basis/currency, actual-close availability and strict maturity; retain missing/unselected rows and distinguish price return from dividend-reinvested total return. Future appended bars may change generation provenance, never a completed label outcome.
- H1 label validation must catch oversized integer conversion overflow as a controlled invalid-close refusal and check late interior-bar availability, not only the exit bar. A full local smoke first failed on an absent sparse-worktree calendar contract; materialize its exact accepted Git blob rather than changing the runtime contract or treating the focused tests as full-suite evidence. The separate review gate rejected a bot receipt decoration outside its pinned grammar; the unchanged supported fresh clean-reaction attestation passed, without editing or bypassing the gate.

- 2026-11-17 Root first-capture identity preparation: a normalized SDK asset_class response is not an original REST class response. An explicit one-run short-lived expectation may bind the SDK bytes, but only same-account REST originals and private readback can bootstrap current identity before the unchanged second precheck and RAW/SPLIT path. Preserve planned, returned-unverified and verified identity refs in BLOCKED journals; prefix gaps, expiry, mismatches and failed writes never grant bars or reset prior costs.

### 2026-11-17 — Preserve exploratory losses and distinguish interrupted proof from completion

- Source capture permission is input lineage, not permission for financial fitting. Keep prepare-only by default and require a separately issued exact private-study scope; bind the caller and every consumed local dependency before imports and fitting. A Source-only grant and a descriptive previously-authorized string must not start a new fit.
- A full dependency read can cross a soft deadline or grant expiry. Recheck both after the byte verification and immediately before delegating each fit. Preserve zero-predict boundary negatives. Static import inventories may include dormant sparse-checkout branches; refuse unexpected actual local imports without materializing unrelated code. Distinguish a third-party qualified module suffix from an unqualified local module name.
- The fixed240-case private comparison made1008 actual Ridge calls, including504 exact control-fold replays. Five adjusted paired risk improvements still lost to the simple training-mean baseline; positive adjusted improvements versus that baseline and for returns were both zero. Preserve all44 adjusted deterioration cases, unavailable cases and long-horizon insufficiency. A relative improvement against a weak control is not useful predictive performance, current direction, an accepted trial or net-cost portfolio evidence.
- An interrupted evidence publisher left a local witness without the final completion file. Do not rerun publication or the study. Read the four exact existing Drive bodies and verify unambiguous names and expected sizes; the recovered4,756,340 bytes matched, with zero new writes or fits. Retain the original incomplete local record and separate read-only recovery receipts.
- PR781 exhausted its90-minute CI budget after233 PASS, one interrupted program and eight not started; do not call that a full pass. Same runner image and package versions plus slower broad timings do not establish a BLAS or regional CPU cause. Preserve the cancellation, compare exact-head logs and inspect side-effect-free recovery without weakening counts, timeouts or gates. Separate Windows-only checks: eight passed and one existing output-path separator assertion failed; the observed backslash/POSIX difference is not a Linux result or a reason to edit unrelated producer code.
- A post-hoc read of the unchanged192 prediction arrays found98 with outputs outside natural outcome ranges (return below-100%, drawdown outside[-100%,0], or negative realized volatility). These are counts within overlapping arrays, not independent events or new hypothesis tests. Preserve the raw predictions; do not retrospectively clamp them and claim better performance. The unconstrained exploratory regression is not a production forecast.
- Exact22-panel replay without new fits linked most21-session error to extreme input shifts: payroll reached about178 training standard deviations in2020, and rows beyond5 standard deviations accounted for about94%/96% of SPY/QQQ squared error. This descriptive association motivates a new fixed challenger; it does not prove causality or justify deleting crisis rows. Use training-only shrinkage/support and retain fallback counts, all negative comparisons and the original predictions.
- Public official history is not automatically historical-PIT or ML authority. Cboe's one-copy personal-use terms need a use-specific review; NFCI weights/history and OFR observations can revise. Nasdaq's free annual volume/index file is not historical A-D breadth. Keep exact source definitions, dated populations and revision evidence separate; do not use a current population or a credit contribution as an unlabelled replacement for the requested series.
- Independent exact-head review found that converting indexed target/cohort Series directly to arrays discarded their dates. Require exact index equality before conversion, retain reversed-label/reversed-cohort negatives and aligned-Series/positional-array equivalence. A correct ordinal purge cannot repair a mislabeled row. The manual proof script ignores method arguments; use unittest's module selection for focused checks, and retain the interrupted whole-suite attempt separately.

- A post-fit report constructor supplied an identical safety keyword twice and failed after the fixed financial solves completed. Retain the failed attempt and original prediction bytes. A separately scoped zero-fit recovery may recompute only loss arithmetic; unavailable parameter hashes and projection counts remain unknown. Exercise the exact final payload composition before authorizing another study.
- A fixed shrinkage/support challenger removed natural outcome-range violations and improved on a weak retained comparator but still did not establish predictive superiority over the past-training mean. Retain the full negative/unavailable family and original implementation identity; numerical stability is not evidence of market-direction skill, blind validation or current forecasting authority.
- An evidence-only writer constrained relative paths but did not bind the exact remote, resolved folder ID or inherited binary. A peer finding arrived after launch; terminate only the verified owned supervisor/job, preserve consumed markers and partial journal, and never rerun publication. Separately scoped read-only discovery, live permission review and exact-body reconciliation verified current private custody without retroactively completing the original attempt. Do not infer disclosure from a missing binding, or infer privacy from a namespace alone.
- Preserve PR784's exact-head cancelled hosted run as partial evidence: the registered proof passed while the full gate did not complete. Wait for the accepted Source base, align once, then obtain fresh review and full CI; never relabel interrupted/not-run programs as passing.
- A bounded metadata-only custody close stopped before any object write. Preserve its consumed scope and unknown outcome rather than retrying. Keep fixed diagnostic categories plus nonsecret return status and bounded byte counts so a later review can distinguish command failure from an output cap without exposing provider or authentication stderr. A known body readback and an incomplete custody witness remain separate evidence.

### 2026-11-17 — Separate price63 prototype lineage from admitted expected return

- Keep the opt-in price-only63 arm separate from the immutable financial V1 contract and default CLI. Supplied features, source references and causal labels remain unauthenticated research inputs; gross predictions never issue Source/PIT/U0 admission, calibrated net ER, an A3 completion or A5 authority.
- Retain each successful kernel's model/scaler/coefficients and train/recent/prediction bindings before the owner completion hook. Log a failure against its pre-kernel reservation and retain any returned model when persistence refuses; an upper fit bound is not an actual estimator attempt/completion count.
- A feature reconstructed now is not an artifact that existed at a past decision. Preserve actual creation, availability and observation clocks against the training cutoff, and bind historical input availability separately. Explicit ORIGINAL_ASOF and RECONSTRUCTED_ASOF modes do not authenticate historical Source clocks or permit backdating.
- Accepted sparse-checkout contracts may need rematerialization after base alignment. Restore the exact Git blob, preserve the initial missing-contract failure and the owned whole-suite timeout, and size checks using observed legacy timings. Separately passing new and legacy named cases are not a single uninterrupted full-program PASS or a substitute for exact-head hosted CI.

### 2026-11-17 — Separate automatic collection and current-vintage flow research

- Daily44018754370 collected/readback-verified19 originals and completed its index/checkpoint while Native/current-input and reviewed-learning prerequisites kept the overall run failed. Distinguish collection, descriptive analysis, historical-PIT/model admission and trading readiness; do not blindly rerun its other steps or claim a failed aggregate means no data were saved.
- The actual shared legacy v2 cache manifest did not include SPY or QQQ. An80-ticker refresh success is not benchmark coverage; verify the exact target manifest and original bytes before adding a bounded two-symbol opt-in through the existing collector. Its normalized DataFrame snapshot is not a raw HTTP original, independently verified currency or supplier training permission.
- An initial descriptive prototype mapped every pre-price-history observation onto the first retained price anchor. Preserve that preliminary output and correct only measurement-date bounds, then replay the same declared family with zero fits. Keep the literal prehistory counterexample, exact weekly gaps, unchanged future-prefix checks and independent arithmetic replay. Current revised histories aligned by observation date are descriptive associations, not historically available investment signals.

- Keep A6 documentation pins in the fixed-input set and executable pins in the fixed-program set. A focused inventory check caught an oracle that incorrectly demanded a document appear as a program; the independent changed-byte/rebound-omission checks remained valid. Record the failure before correcting the oracle, with no financial fits or remote effects.

- A bounded reuse wrapper must reject implicit namespace genesis before delegating to an existing transport constructor. Bind the independently reviewed resolved folder, allow only scheduled private research object operations, and preserve supplier private-use/storage rights as unknown instead of deriving them from a user test request or a training prohibition. Wrong-folder/missing-folder negatives must make no delegated write.

- Exact-head review caught four price-test admission defects before any actual provider call: a failed final receipt could leave success-shaped local files; cached views self-bound an old policy; old producer identities could block fresh sessions; local CLI attempts bypassed the shared claim. Require no failure witness plus a separately verified durable marker/remote receipt, bind current-policy reuse, ignore unused old-session producers, and require durable claiming for real execution. Preserve literal counterexamples and all earlier failed review/CI attempts.
- A private one-shot caller's shared deadline must include preflight and terminal checks. Reserve bounded Git stdout, unchanged transport allowance and decompression expansion before work; retain reservations on uncertain failures. Verify Git overflow and timeout cleanup with the existing owned-job helper, without killing unrelated processes or treating logical payload limits as backend wire measurements.

### 2026-11-17 — Preserve the full validation inventory across isolated jobs

- Serial PR validation can exhaust its90-minute deadline without a test assertion failure: retain the232 completed programs, interrupted program and11 not started as partial evidence. Partition the unchanged ordered inventory across isolated CI checkouts, reject filtered/empty/duplicate shards, retain per-shard deadlines and require every matrix result in the existing validate gate. Neither a cancelled run nor passing individual shards grants Source execution or portfolio authority.

- Changing a protected CI workflow exposed a historical-positive fixture that restored only its old runner. Preserve the failed hosted attempt, authenticate and restore the exact historical workflow too only in the disposable test repository, and retain independent workflow/runner mutation negatives. Never change the production lineage verifier or treat a reconstructed historical positive as approval of the current workflow.

### 2026-11-18 — Keep current price failover bounded and auditable

- The finite Yahoo price test returned no usable SPY/QQQ pair while the retained legacy history ended July 2. The exact returned structure was not captured, so preserve it as unknown rather than infer delisting or a particular DataFrame shape. Keep the failed consumed claim and distinguish a new session/provider policy from a retry. Never label old prices current merely because macro collection continued.
- Reuse existing providers in an explicit bounded order, reserve each request before calling, and accept a complete same-provider pair only after freshness/history checks. Preserve safe shape diagnostics and private originals; policy/integrity failures stop the chain. Initial synthetic tests caught an unknown HTTP counter being incremented as an integer and a fixture that claimed an authenticated provider without raw evidence; correct both and replay raw normalization before storing success.
- Exact-head review found that checking an original frame's first date accepted missing early closes or an out-of-range sentinel, and a session could roll during normalization/replay. Check the normalized first nonmissing close; recheck current session after normalization/replay and before/after durable receipt publication. Retain both literal history counterexamples and remote-publication rollover negatives; earlier-head CI/review never approves the corrected head.

### 2026-11-18 — Keep index observations aligned and permission explicit

- The FRED public CSVs accepted keyless requests yet showed different final sessions. Compare price-index returns on the latest common XNYS session, retain both individual end dates, and leave any lookback with a missing trading session incomplete. The two series are copyrighted and existing Source rights evidence did not cover recurrent keyless capture and private Drive retention. Public access and old retained bytes do not open that path.
- The long-history recovery returned exit 2 for PARTIAL quality after its exact receipt was written and verified. Daily A4 also stored 19 sources while the old Native input was refused for a stale session. Record provider, catalog, receipt and diagnosis outcomes separately and read original logs when a continued step looks successful.
- Initial hosted validation hit a legacy combined-vintage test whose minimal identity fixture does not include the new opt-in index module. Apply the index-module runtime check when its component is selected, retain the existing common identity check, and independently reject a changed index pin before any configured output is created.
- Synthetic immutable transfers reproduced permission expiry and a session rollover inside a write. Recheck before each FRED object, catalog and receipt transfer and after its readback. An already copied candidate can remain in storage, so the FRED direction view requires a receipt-bound verification issued only after the guarded round trip.

### 2026-11-18 — Verify keyless delivery and archive rights independently

- On master `0d70810295d264a4048252982a67953527942f58`, the FRED index policy variable was absent, and review of the existing rights receipt, both Drive rights folders, and related mail found no permission for scheduled capture and private retention. The latest scheduled run, `44232631677`, predates the merge. Read-only source checks and sample parses did not publish Drive objects or produce a scheduled A4 result.
- FirstRate Data's public SPX and NDX sample archives provided 12 common daily closes through November 17. Its paid product documents private customer update links and storage through service providers, with releases usually around 11:30 p.m. Eastern. Verify the actual entitlement, publication time and close definition before switching. MarketParquet's free Parquet sample contained both SPY and QQQ for November 17, while the explicit private-cloud license is tied to an archive purchase. Treat samples as format checks and record ETF price history separately from index levels.
- A one-time in-memory A4 calculation from FirstRate sample closes and displayed FRED values matched both series exactly over 11 common sessions through November 16. FirstRate had both November 17 closes, while only FRED NASDAQ100 covered that date. Restrict a provider comparison to the intersection of all four histories, preserve each provider's separate last date, and leave horizons beyond sample coverage incomplete. One observed sample update does not establish recurring delivery.
- The public-sample check uses an independent read-only schedule after the U.S. close. Skip closed days and superseded sessions, use at most one request per symbol and report only dates, lag and categories. Keep the provider's daily customer-delivery schedule separate from observed public-sample freshness. A manual dispatch or local scheduled-mode test cannot certify a scheduled GitHub event.
- The original sample-check head passed the complete CI set, but a concurrent merge moved the protected base. Verify the current ruleset and mergeability, then update the topic branch and obtain new exact-head evidence. A passing check for the earlier head cannot satisfy strict up-to-date protection.
- Hosted sample-check dispatch `44280814392` evaluated both ZIPs in about two seconds but took 7 minutes and 1 second to check out the repository. Its tracked tree contains more than 6 GB of unrelated cloud results. Limit checkout to A4 tooling, documentation and top-level files to give the daily run room within its deadline. Keep dispatch evidence separate from a scheduled receipt.

### 2026-11-19 KST — Keep daily direction issuance and holding-path maturity separate

- Re-read and matched the November 18 history generation 37 commit and catalog
  SHA256 from Drive. Run 44341301835/job 134931695324 stopped during collection
  and clean consumption. The latest listed execution receipt matched generation
  36 with `PARTIAL` quality. Index CSV catalog entries are `current_only` and
  no reviewed SPY/QQQ long-history price publication and training-purpose grant
  was found. Retain this blockage independently of executable paper tests.
- Freeze one live journal record per session at the actual write clock, and keep
  historical replay separate. Train on price paths known strictly before each
  refit anchor, score against baselines on the same mature observations and
  report nonoverlapping windows alongside daily counts. A fixture initially
  expected 22 features after reuse of price risk definitions. The distinct
  registry has 21 after removing the two repeated core risk features.

### 2026-11-19 — Use exchange period ends for daily stock review comparisons

- A daily caller comparing the week or month with its previous decision can fire on the first session. A reviewed period-end comparison checks the next NYSE session, including holiday-shortened weeks. A mid-month event leaves the scheduled month-end review due. Consume only material confirmations known by the decision cutoff and retain next-close execution.
- In PR 801 the Python 3.13 synthetic checks exhausted their 30-minute budget after three successful suites. Reuse the immutable NYSE session grid at the exact UTC cutoff and requested length. Return a fresh mapping to each consumer and verify both sides of an early close.

### 2026-11-20 — Distinguish ETF archive rights from historical training evidence

- The supplier confirmed private SPY and QQQ collection, retention and statistical research for the covered free account. Its original publication and correction history starts on 2026-09-22. Preserve that dated grant privately and pin its hash. Earlier daily bars and today's corrected levels cannot supply earlier point-in-time versions.
- Preserve both the provider publication clock and the actual capture clock. A trailing session window can collect later corrections, while the NYSE calendar blocks holiday and pre-close requests. Record each symbol's lag and leave raw as-traded bars outside learning until the return basis and sample maturity are validated.
- Independent review caught a mismatch between bare request symbols in the fixtures and the provider's documented MIC-qualified response symbols. Normalize the qualifier only when it matches the response MIC and the ticker's allowed listing. Cover both forms and reject a conflicting MIC.
- Kibot's guest history returned 2,736 closes per ETF through 2026-11-18, with both symbols a session behind the current cutoff. Its private research grant is separate from its lack of original release and correction records. Marilux confirmed the same historical clock limitation for its final snapshots. Use these histories for descriptive checks and keep them outside the strict point-in-time lane.
- The scheduled Native monitor rejected its older session packet and separate credit input. A source archive, even after checksum readback, has a separate role from the accepted Native session and from training admission.

- A bounded update for 606 equities cannot reuse the paired 608-symbol A1
  checkpoint contract. Bind the breadth calculation to its own complete
  cohort, calendar and price basis. Preserve separate OHLC benchmark dates
  and revisions. A current breadth receipt is evidence for one risk axis;
  the Native packet and historical learning retain their independent gates.

### 2026-11-25 — Bind SEC fact comparisons to the declared taxonomy

- The 2026 FASB US GAAP namespace uses the release year. Rejecting it as an invalid date discarded authentic quarterly facts before the issuer, unit and value checks could run. Recognize the published URI, retain those checks, and apply the separate caller-reviewed accession and decision-time scope to every Reader request.

### 2026-11-25 — Preserve consumed maturity acknowledgements

- A private review must replay its last consumed cohort response and the frozen denominator before sending new maturity events. A changed batch hash can accompany unchanged rows when another horizon matures. Compare each row’s actual values and availability, retain missing observations, and reuse the create-only output on an identical retry.

### 2026-11-20 — Keep reported SEC version dates separate from learning admission

- An SEC header's DATE AS OF CHANGE, authenticated first-document bytes and a
  daily dissemination index can support a bounded later-date research witness.
  Use the later official filing/dissemination day for after-hours submissions;
  do not invent an intraday first-public clock or relabel forward-only inputs.
- Caller-authenticated metadata/review hashes and exact issuer/accession/UTC
  requests remain separate from the new read receipt. Revalidate original
  consolidated facts, units and scale so resealing a derived packet cannot
  replace the actual document. Research readback grants no training/ER/portfolio
  authority. Preserve incumbent worktree changes and prepare a private patch
  while a different finite Source lease excludes these Reader paths.

- Independent review reproduced three refusals that incorrectly passed: a
  valid context plus a missing context, a duplicated context, and a rounded
  29-digit amount. Require the observed context set to equal unique requested
  contexts. Decimal.scaleb and unary minus use ambient precision; construct
  sign/digits/exponent directly to preserve exact scaled amounts. Keep the
  original failing regressions and rerun normal/optimized original readback.

### 2026-11-21 — Current A4 failure must veto legacy review before state changes

- Scheduled run44668953238/job136065019699 refused a stale Native handoff,
  while fresh primary capture and private research diagnostics were still
  produced. A continued step's API conclusion does not replace its actual
  outcome. Keep the session refusal; never renew old source dates or loosen
  the ten-axis gate to recover a green run.
- A synthetic cross-domain reproduction found that healthy legacy inputs
  could emit GREEN/no-op and advance hysteresis before a configured current
  A4 DATA_BLOCKED report was attached. A nonzero CLI exit was too late. Load
  current A4 once and apply its failure before transitions, actions or history
  writes. This reproduced boundary defect is not evidence that a live trade
  or historical loss occurred.
- Failed required preparation must publish a current blocked diagnostic,
  with partial current research preserved and all investment authority closed.
  Use the attempted input root, remove only the two local generated reports
  before computation, and never sync retained history on a blocked attempt.
  Copy and readback failure must remain visible. This repair does not refresh
  the Source handoff, create a current portfolio, or validate predictive skill.
- Independent review reproduced a killed-writer case where two nonempty but
  incomplete files could pass the sync precheck. Parse the expected JSON schema
  and compare its exact rendered Markdown before any transport; checksums alone
  certify copied bytes, not a complete report. Exercise corrupt and mismatched
  pairs in the actual workflow shell without remote transport.

### 2026-11-26 — Separate the research objective, benchmark and recovery clock

- Maximize repeatable net compounding within existing risk constraints; fixed
  CAGR targets are not research acceptance thresholds. Retire the concentrated
  40% stretch diagnostic and label the old configured mission scorecard as a
  legacy comparison. A matched-SPY PASS cannot relax the portfolio's own MDD
  limit or provide promotion authority. Keep official mission bindings intact
  until their consumers undergo a separate explicit migration.
- Trough-to-recovery days omit the decline before the trough. Report complete
  peak-to-recovery duration, the longest completed episode, and the ongoing
  right-censored episode separately. Reset equal highs; disclose the first
  deepest-episode tie policy and retain an open tie in the ongoing field.
- Reusing recorded result dates can correct a duration comparison without a
  new replay. It does not reconstruct the longest episode or establish raw NAV,
  source/PIT admission, or forward alpha. Cost scenarios share the same market
  history and are sensitivity checks rather than independent observations.
- Independent focused review requested an equal-depth/open-episode fixture and
  an end-to-end SPY PASS with a breached MDD limit; both are covered in the
  existing registered research-goal smoke suite. See
  `A5_RESEARCH_COMPOUNDING_OBJECTIVE_V3.md` for the output contract.

- Anchor timestamps can express the same instant with different date prefixes.
  Normalize them to New York before counting calendar days. The anchor is
  outside the validated NAV grid, so measure its leading interval using
  actual NYSE closes after the anchor timestamp and test both cases end to end.

## 2026-11-26 - Bind retrospective SIP gaps to the approved session grid

- A managed refresh resolves its end to the latest completed session and the
  legacy historical job uses its original start date. A fixed prior gap must
  bind both request dates and the two adjustment bases, before provider I/O.
- Derive the scope digest from the retained bytes and replay the exact grid
  before dispatch. A mismatch leaves the one-time slot and prior data intact.
- The fixed slot nonce, amended Source history and metered archival checkpoints
  preserve unknown spend and partial groups. These captures remain private
  research with separate dated security identity, source rights and PIT review.
- The archived Price174 regression checks both workflow sparse checkout
  boundaries. Put the dated profile in the existing pinned backfill file and
  preserve the checkout lists byte for byte.

### 2026-11-26 — Replay identical primary ZIP fixture bytes

- PR validation 45788144094/job139800066102 failed while comparing two
  ZIPs whose member contents matched. Creating each ZIP independently
  adds its current member timestamps and can change the original hash.
  Reuse the captured bytes for the idempotency and tampering checks.

### 2026-11-26 — Render daily crisis diagnostics from the stored JSON order

- Sorted JSON can reorder nested evidence tables even when the report values
  are identical. Render the Markdown from the same serialized summary used by
  the Drive preflight and write both as UTF-8 bytes. Preserve the byte-match
  guard and the blocked report's no-history and no-action boundaries.
- Run 45753892037 failed before Drive transport in the report-pair guard. The
  retained research report reproduces this failure mode with reordered evidence.
  Without the run's original daily pair, the exact cause of its failure remains
  unconfirmed.
- The full locally optimized smoke surfaced a Windows harness difference.
  Restoring a patched environment removed injected empty Git config values.
  On Python 3.14 the existing deep JSON fixture was still blocked by the
  source schema but did not produce the expected decoder reason. Use the
  repository's Python 3.12 CI for the full PR result.

### 2026-11-26 — Retain benchmark collection failure receipts

- `Daily Crisis Monitor` 45753892037 stored the primary A4 research report
  while the OHLC job exited with `PERMISSION`. The old success-only artifact
  step discarded the failure evidence. A bounded failure receipt now
  records the session, stage and sanitized reason while the job still fails.
- The supplier's latest Free plan lists QQQ and omits SPY. Confirm the
  account entitlement and keep a denied pair outside the learning archive.

### A8 maturity input for an already frozen model kernel

- The forward freeze can bind the Python model kernel while the older
  maturity request expects an implementation descriptor. Preserve the
  frozen cohort and its baseline response. For a kernel-bound cohort,
  verify the kernel and original decision manifest against their separate
  frozen hashes and resolve the routing commit from the bound manifest.
  A valid local replay with unresolved rows provides no learning admission.

### 2026-12-02 — Preserve real RRP clocks across a reviewed non-operation marker

- The retained RRPTSYD CSV contains an empty 2026-11-26 Thanksgiving row.
  Under the existing conservative availability rule it competed with the real
  November 25 observation at the same availability timestamp, selecting a null
  for the November 30 decision. The New York Fed's business-day FAQ and 2026
  holiday schedule confirm this specific non-operation date.
- Classify only the reviewed date's empty/dot marker as a non-observation.
  Do not generalize all federal holidays to Desk operating dates, manufacture
  zero values, change availability clocks, or suppress ordinary-day gaps,
  malformed tokens, finite values, or another series' missing observations.
- The exact retained CSV SHA-256 is
  `adc4f5c398f37986f4170cdb36548076ed9e3da019a843727c09d5d616fbabd7`.
  A bounded comparison changes one of 1,507 research decision sessions, using
  the original November 25 value and November 27 23:59:59 UTC availability.
  This normalizer correction does not authenticate historical PIT, grant data
  rights, complete Native risk coverage, or authorize backtests or trading.

### 2026-12-02 — Reuse source bodies without shrinking evaluation history

- HTTP source validators and extraction recipe/window validity are separate.
  A new parser or wider start date can re-extract a hash-verified retained SEC
  body after a 304. Preserve original retrieval time and record source-check
  time separately. Offline views must not advance the retained cutoff or
  accept contradictory/invalid source clocks. A broken retained reference
  blocks that issuer; it does not silently authorize a fresh full download.
- A successful Reader slice is not the whole archive's coverage. Preserve the
  requested evaluation window, required/optional components, preparation dates
  and future outcome endpoints. Unknown dates require expanded Reader checks,
  not automatic collection. A late optional indicator must not shorten every
  model's baseline; financial periods and macro vintages retain typed adapters.
- The local catalog previously treated malformed JSON/ZIP and empty directories
  as healthy, and filesystem mtime could look fresh after copying old data.
  Isolate parse/I/O errors, name the mtime-only freshness basis, expose observed
  identity/date ranges and leave calendar completeness unknown. Compare future
  clocks before rounding age and include clock anomalies in degraded health.
- Data Readiness Preflight ran at 00:15 UTC, before the 00:30 UTC Source. Reuse
  Source completion with exact repository/branch/run/head/attempt/artifact
  validation. Preserve upstream BLOCKED/SKIP/failure; a checkpoint receipt does
  not bind restored legacy cache bytes to the private producer generation.
  Source admission, PIT, ER, A5 and fullrun authority remain separate.

### 2026-12-02 — Revalidate current reuse dependencies and preserve historical pins

- PR validation 46763202917/job143056907832 stopped when the current Lake
  bytes no longer matched the reuse catalog. Keep that failure as evidence;
  rerunning unchanged code or relaxing the hash check cannot resolve it.
- Distinguish current-equivalent pins from deliberately frozen historical
  documentation and Reader fixtures. Revalidate only the two affected current
  Lake dependencies and the current readiness capability. Preserve original
  source heads, classifications, expiry rules and historical fixture hashes.
- A new import changes the capability's consumed closure, even when its CLI
  path is optional. Bind the existing Source monitor, its local import closure
  and default contract together with readiness; reject omitted or changed
  dependencies. A matching top-level file alone is insufficient evidence.
- This reviewed metadata repair grants no Source, PIT, economic, dispatch or
  portfolio authority. The revised head needs its own full PR checks and
  independent review; successful checks from the earlier head do not carry over.

### 2026-12-02 — Read the actual SEC historical submissions shape

- The current CIK response nests filing arrays under `filings.recent`, but
  historical files named by `filings.files` have top-level arrays. A fixture
  that wraps both shapes identically can pass while real historical files
  produce zero indexed filings. Three retained supplemental MMM/MCK archive
  bodies reproduced this loss; their raw bytes must remain unchanged.
- Use the existing collector to read both shapes. Check the flat archive's
  identity, acceptance and report-period array lengths together. Reuse cached
  originals without provider calls, preserve exact acceptance separately from
  filing/report dates and retain the archive source name through filtering.
- An exact filing clock does not make current-vintage companyfacts, negative
  denominator growth rates, split-inconsistent EPS or historical decisions
  eligible for model learning. Verify the downstream financial parents and
  preserve their remaining blockers independently of the parser repair.

### 2026-12-02 — Read the price ACK and Native risk report independently

- Current A4 price-only run 46786936596 has an authenticated price artifact and
  a skipped Native job. Keep the exact A1 checkpoint, session and private-readback
  hashes with the CIO receipt. Do not treat price consumption as a regime
  observation, Source admission, or authority to schedule an economic action.

### 2026-12-02 — No-carry cash needs official exchange valuation dates

- A flat cash balance can be marked without market price data. After liquidation,
  use the NYSE session grid for no-carry cash within the existing evidence
  window. Leave held-security marks and cash carry under their own price and
  accrual contracts. Preserve actual fill/fee/cash journals, including the first
  fill fee. The pinned #214 cash interval had 20 sessions and 19 omitted NAV rows.
- A later signal can still leave the book entirely in cash until its actual
  legacy fill. Preserve the intervening NYSE marks without adding cash journal
  entries or allowing a delayed price through exact-next-close validation.

### 2026-12-02 — Preserve the pre-fit evidence denominator

- The 53,061-row projection has 837 complete feature rows, numeric stock
  research values, and zero SPY labels. Reuse the bounded V1 reader and count
  overlapping proof gaps separately from observed values. Verify that every
  optional binding targets the same feature hash and cutoff. Diagnostics
  never authenticate universe completeness, fit a model, or admit a release.
- Independent exact-head review caught a dotted share-class symbol missing its
  already verified binding. Match the original dot-to-hyphen normalization in
  diagnostics and keep the maturity/identity join regression.
- Parquet can carry time zones on session labels and temporal types in columns
  intended for economic values. Compare the recorded session date at cutoff,
  keep malformed rows in the denominator and exclude dates and durations
  from numeric coverage before interpreting feature or return counts.
  Exercise duration inputs through the Parquet reader as well as in memory.
  Count them as missing economic data only in diagnostics after budget checks.

### 2026-12-03 — Keep alternate Native selection bounded to the same decision

- A4 run 46934153809 read back its blocked report after rejecting the old
  producer identity. A1 run 46978270855 completed without collecting prices
  because only 56 of the required 120 minutes had elapsed since the close.
  Check the actual Source checkpoint and the independent A4 readiness receipt.
- An independently pinned alternate Native handoff may cover missing or
  stale inputs. Preserve configured credit, the original row clocks and the
  complete-packet gate. Missing data never hides a bad pin or future clock.
  Publication of a later-retrieved VIX or OAS value does not certify its
  availability for an earlier decision.
- A signed stale manifest must still pass producer identity and safety
  validation before it triggers alternate selection. A missing registered
  HY or IG file is availability failure; a changed file is integrity failure.
  Validate an expired credit request's source clocks and shape before classifying
  the expiry as recoverable.
- Verify all present members of an incomplete or stale packet before using an
  alternate. Continue past missing files to detect a changed sibling, and
  refuse future session labels even when a valid alternate is configured.
  A missing credit sidecar must not skip the available Native risk input's
  clock validation. Apply the same rule to missing Native audit files and
  refuse partially restored operands whose clock and lineage cannot be verified.
- Fast CI 47019729091 shard 3 printed a passing unrelated post-disclosure
  smoke result and then aborted during process shutdown. Preserve the failed
  attempt and require a successful validation on the corrected head.

### 2026-12-03 — Test the VIX delivery window before accepting an alternate

- The first EODHD access check reserves at most one quoted data request
  after inspecting the account quota and shares the existing quota lock.
  Keep its original response and credential in memory. An eventual close
  match cannot certify the earlier cutoff, and an early reply for the right
  date may be provisional. Only a separate reviewed source archive can
  satisfy Native's market-risk input.
- Fast CI 47063781015 exposed an older dispatch matrix that enumerated
  request keys by hand. Load typed workflow defaults in the fixture and
  verify that even partial or conflicting probe inputs suppress the three
  other jobs. This restores test coverage while preserving runtime guards.

### 2026-12-03 — Apply supplier decisions to exact A4 packets

- A configured review binds the Native manifest and any supplemental credit
  request to separate Cboe, ICE and FRED decisions. Pending, denied,
  conditional, future and expired grants remain ineligible. Check the evidence
  digests, permitted use window, actual observation and release clock. A late
  release can use only a separately reviewed, independently eligible
  alternate. Contradictory use of the same evidence or a fabricated clock
  fails closed before a request marker is written.
- Do not translate a referral, case intake or a question about budget into
  approval. A source route requires its own lineage and original evidence;
  a current handoff does not admit a historical learning sample.
- Treat malformed provenance as an integrity failure before considering any
  recoverable permission or timing refusal. Retain the earliest grant expiry
  across handoff, recollection and publication so a fresh derived request
  cannot extend the supplier window.
- Use the same expiry calculation for all three A4 request builders,
  including the data center. Its local execution marker follows successful
  durable verification for a reviewed packet. Test the normal transport
  path with an execution-pinned request; a local-only capture supplies
  no trusted request pin to the data center.

## 2026-12-03 KST — Record the macro outage before downstream restore

- G45 materialized 109,329 SQL rows before three retained ALFRED archives blocked the study. The official revision list did not show a change during the gap. This helps explain the incident. The service terms restrict system or model development and training, including additional API archive restrictions. Leave the failed receipt absent and preserve the original archive clocks.
- The read-only legacy finalizer reports the 48-hour expiration before downloading packs. Retries retain the first failure, and the diagnostic grants no data admission. Use independently qualified BLS originals with their own release clocks for alternate coverage.

### 2026-12-03 — Finish a reviewed A1 session without inventing a suspended close

- The original December 2 run 47034239407 retained 606 two-basis closes and
  stopped for AES and TECH. A same-session review may account for an official
  pre-open suspension separately from observed prices. Preserve the blocked
  run, exact final meter, original reservation and historical lifecycle
  boundary. Replay every retained group against the provider bytes before
  emitting the separate research completion and its private readback receipt.
- Exact-head review caught an input guard that used the request's 64-character
  digest pattern for a Git commit. Exercise both lengths at the hosted entry
  point before claiming that an offline replay can be dispatched.
- Fast CI 47042387836 exposed the fixed A6 program count and a missing program
  in its isolated fixture after registering another top-level smoke. Load the
  A1 closure cases through the existing managed A1 test program. Preserve the
  fixed A6 program inventory and retain the new regression cases.
- A4 requires its independent credit and volatility source rights and clocks.
  The Cboe daily EOD file is distributed after the next trading day's open,
  so it cannot certify the same-day decision cutoff. The Fed's monthly excess
  bond premium has a different meaning and frequency from daily HY and IG OAS.

## 2026-12-03 KST — G45 official vintage replay before price access

- Reuse the original-bound Philadelphia Fed Reader and existing release feature
  preparation on the G45 close calendar. A separately pinned archive cutoff
  controls workbook replay. The decision cutoff governs visible vintages.
  Exclude the first visible snapshot from release counts and preserve missing
  reference months. A quarterly unemployment archive does not become a
  monthly release series. Report replay independently of price access,
  model input rights and the protected finalization receipt. Keep the
  offline entry point outside the standing Source profile's pinned files.

### 2026-12-04 KST — Read the completed suspension review alongside the blocked close

The December 2 A1 journal records a failed collection and two officially suspended
equities. A4 can consume the pinned private price projection after binding the
successful reconciliation artifact, private receipt, lifecycle audit and original
checkpoint. Preserve null closes and the complete roster. Observe the completion
clock before granting research readback, even when both ETF closes already match.

### 2026-12-04 KST — Identify an A4 diagnostic by its actual jobs

Manual run 47073060048 tested VIX access while both price and Native jobs were
skipped. Its workflow name and successful conclusion shadowed the real monitor
run 46934153809. Check the completed attempt's jobs before excluding a probe.
Keep the actual producer's price receipt, failed Native status and original
price session together. A verified older price receipt can still be stale.

### 2026-12-04 KST — Bind A4 price acknowledgement to the published A1 completion

- Source journals use the canonical control hash without the approval comment
  locator. The receiver also verifies the independent hash of the full control
  file. Bind the exact managed meter and result to the checkpoint before
  acknowledging a current 608-symbol close.
- The evening crisis run precedes the next managed A1 slot. Treat the later
  price acknowledgement as its own timed research receipt. A successful
  parent workflow or an older valid bundle cannot replace that day's managed
  job, full close grid, or original decision cutoff.

### 2026-12-05 KST — Preserve the A5 missing-input reason at the CLI

- Replay the pinned capture through the command-line entry point as well as
  the proposal builder. The strict CLI reads the A3 graph before it can load
  the A4 report. Report a missing review or absent regime reference there.
  Keep integrity failures generic and preserve the blocked proposal with null weights.

### 2026-12-05 KST — Reuse a managed COMPLETE as the prior session

Bind the archived control and immutable OWNER grant to the original
successful managed job, reservation, terminal checkpoint, final meter and
receipt groups. Carry prior reservations across controls. Preserve the
complete roster and require separate official suspension evidence for each
adjacent exchange session. An all-observed checkpoint substantiates its own
price grid and cannot establish future suspensions.

### 2026-12-05 KST — Keep managed parent archive and legacy review limits separate

- A managed COMPLETE parent archive can contain two bounded JSON members.
  Its aggregate limit is 150,000 bytes. Open that bound only after the
  Source continuation validates the managed-parent specification, and bind
  the download to that specification's artifact ID and digest.
- The reconciliation archive and control files stay at 65,536 bytes.
  Exercise the archive boundary and fail-before-write behavior with the
  existing price-reader transport.
- An adjacent close can follow a weekend or market holiday. Replay the
  provider window from the day after the verified parent close and still
  require exactly the target session's raw and split rows.

### 2026-12-06 KST — Separate a spent Source grant from a reviewed renewal

- The retained December 3 COMPLETE and final meter passed the current parent
  verifier. Its last slot left no existing allowance. Keeping the old ceiling
  failed cumulative reservation validation; increasing it failed continuation
  accounting. A new control alone cannot resolve both conditions.
- A separate one-slot renewal requires a new immutable OWNER grant naming the
  exact renewal digest, verified parent and history, full carried reservations
  and exactly one unchanged allowance. Preserve the old no-increase branch
  for controls without this explicit binding. Preparation and code review do
  not issue the grant or change runtime secrets.
- GitHub-hosted collection can run without the user's PC. A cloud session or
  available dispatch button still does not establish a fresh market window.
  The December 6 weekend check remained stale under the existing 18-hour gate;
  preserve it and distinguish an older recovered session from current A4 ACK.

## 2026-12-07 — Require an observed raw close before daily price certification

- A6 reproduced daily certification with a missing raw close or a boolean
  adjusted close at #867 head `0bac5512`. Apply the same exact-session check
  to the provider frame, retained cache and manifest verification. Re-fetch
  a retained session when its raw close is missing.
- Validate market value types before coercion. Preserve an adjusted-only bar
  in its adjusted field, and keep the existing raw-to-adjusted fallback for
  a provider that supplies raw closes alone. The daily regression cases cover
  refusal of missing and boolean closes, and retained-cache repair in both modes.

## 2026-12-07 — Preserve the requested prefix during incremental price refreshes

- At #867 head `426da4f1`, an overlap-only refresh left older provider bars
  outside the cache and reported a completed download. When the earliest cached
  bar follows the requested start, fetch from the requested start. The
  regression verifies the provider request and the resulting coverage window.
- The independent check at `a843debf` showed that freshness alone can exclude
  a file whose earliest bar follows the requested start. Select it for explicit
  historical windows when the provider has yet to receive that request.
- At `94d8cd2c`, a holiday or a later listing made full downloads recur. Record
  the earliest successful request and keep actual coverage dates, even when the
  provider returns a shorter history. Reuse the request record only with its
  bound cache digest across book, broad and subsequent overlap runs. Exact-day
  preparation refreshes existing files by overlap and checks the actual close.

## 2026-12-07 — Refuse malformed submitted SEC receipts before preparation

- An explicitly supplied receipt containing JSON null bypassed validation as
  an omitted receipt. Require a JSON object before staging companyfacts or
  FSDS. Omitted receipts remain eligible for the existing unverified freshness
  state. Readback must inventory the receipt when the manifest records an
  external receipt or a download performed by the preparation.

## 2026-12-07 — Check SEC accession conflicts across forms before publication

- Filtering the retained submissions to 8-K and 8-K/A hid conflicting form
  values for the same CIK and accession. Compare every selected-source entry
  that shares a candidate accession, then deduplicate and publish the eligible
  forms. Unrelated accessions stay outside the event inventory.

## 2026-12-07 — Verify weekly artifact publication with the hosted workflow checks

- The Windows workflow smoke stopped at the existing operating capture check:
  Bash reported a forward slash where the assertion expected a backslash.
  The prospective integration base reproduced the same failure. The weekly
  publisher and the separate freshness restore check passed locally; the full
  workflow smoke still needs its hosted Linux validation.
- A packaging exit code could leave unverified files in an unconditional upload
  directory. Verify in a sibling staging directory and move only a trusted
  bundle into the artifact path. Emit the current step's upload signal after
  publication, including trusted BLOCKED diagnostics with a nonzero exit.

## 2026-12-08 — Recheck partial Source archives before resuming a close

- Run 47997963594/1 stopped at a Drive create HTTP 500. The terminal journal
  held no prices, while 131 verified original groups already covered 524 names.
  Replay and bind the verified groups before the next collection, and reserve
  the failed allowance in full. The failed final meter has an explicit null
  `checkpoint_sha256`; verify the new COMPLETE through the successful managed
  meter's `managed_checkpoint_sha256` and private readback.
- Preserve the original asset observation clocks and Drive raw archive time
  when the failed terminal lacks exact collection intervals. Recheck the mixed
  receipt against both producers before using it as a subsequent session's
  parent. Validate that session's own official nontrading evidence.

### 2026-12-08 — Bind a scheduled refusal before carrying a Source reservation

- The scheduled managed job can refuse a manual recovery control before
  credentials, metering and reservation. Verify the historical producer,
  hosted job and artifact, and the unchanged private journal before binding
  that refusal. Preserve both runs in the history and the successful slot's
  full reservation. A generic BLOCKED result alone leaves accounting unresolved.

### 2026-12-08 — Count repeated private archive reads in Source preflight

- A managed continuation replayed 152 parent groups and then tried to read
  the same 456 objects while bootstrapping. The repeat costs 912 Drive requests.
  Bind the coverage and distinct provider IDs from the verified replay in the
  same execution. Verify the bootstrap and lifecycle before using the result,
  and preserve current-session asset checks, writes and readback.

### 2026-12-09 — Previous-close listing evidence

- SEC Form 25 filing dates include after-close acceptances. Check the acceptance clock for the cutoff session and revisit that date on the next overlapping pass.
- A private source watermark advances only after reading back the uploaded payload. IPO pricing, trading suspension and corporate-action process dates remain separate from executable prices and settlements.

### 2026-12-10 — Verify the mission change through each verdict consumer

- The board report and local broker verdict copied the previous MDD limit. Read
  the configured mission directly and check the boundary at the actual
  consumer. Recompute the semantic hash and verify that a prior policy's PASS
  stays unbound. Keep search diagnostics separate from the current policy.
- Rebuilding an account summary can stamp today's policy on earlier broker
  measurements. Keep the producer's policy identity and the input byte hash
  in the consumer chain. Re-evaluated numbers remain visible for diagnosis.
- The U0 audit freezes the CHANGELOG and inventory blobs. Record new work in
  the owning contract and shared ledger while preserving both audit inputs.
- Equal policy identities can cover different replay bytes. Compare the broker
  digest with the account row in each consumer. Carry producer identity
  through candidate normalization so a valid current replay can be reviewed.
- Historical catalog tests use the exact pre-R2 broker and configuration
  bytes in their disposable roots. The sealed live catalog still rejects
  changed inputs until they have reviewed provenance.
- Broker gate smoke positives bind the configured mission. An unbound replay
  remains ineligible even when the reported returns clear the thresholds.

### 2026-12-10 — Keep non-collecting workflow runs in Source renewal history

- The exhausted December 4 parent had three later records in the same workflow.
  Preserve every record in the renewal digest. Prove the pre-reservation
  refusals through their producer, hosted steps and ZIP bytes, and prove that
  both price jobs were skipped in the lifecycle-only run. Its ZIP held only
  the stale market gate because the lifecycle capture step was skipped.
- Carry the complete parent reservation. A successful workflow with a skipped
  Source job needs explicit evidence before it can be classified as having no
  Source reservation. An unknown, missing or duplicated record still blocks.

### 2026-12-11 — Require all three retained objects after a Source read interruption

- Run 48731058985/1 recorded a Drive media GET interrupted before the HTTP
  status, with a completed reservation and an empty BLOCKED checkpoint. The
  archive still held 48 verified RAW/SPLIT groups (192 prices) and two objects
  without a group receipt. Bind the failed origin, metered slot and exact
  retained manifest, and quarantine the two objects before recovery.
- Keep SPY and QQQ in the 414 fresh symbols for this session. Recheck the
  original provider IDs and observation times on reused groups. A new grant,
  complete coverage and durable readback are required before A4 can consume it.
  [Source readback](https://github.com/wscha231/r1000-quant-engine/issues/670#issuecomment-7612956958)

- 2026-12-12 — Long-history G51 replay. Group immutable commit and catalog
  reads within one restore only. Validate exact stage membership and every
  content hash. Keep publication rechecks independent and the metered hybrid
  reader on its per-file path. A matching archive with no execution receipt
  still cannot supply the selector. Measure remote elapsed time separately
  from local copy counts. A committed catalog can be briefly absent from
  listings. Bound retries of known names and explicit transient copy errors.
  Never retry corrupted stages or reuse a prior stage during recovery.

- 2026-12-12 — Manual catalog CI. A changed history reader invalidates
  historical reuse positives even when the focused history suite passes.
  Reconstruct the exact catalog operands in the disposable fixture, check
  both old and modified bytes and leave live reuse pins unchanged.

- 2026-12-12 — G51 finalization cannot repair a failed required study input.
  Before dispatch, replay the existing ALFRED hold reader on the pinned catalog.
  Across 51 archive generations all 60 checks with an end date ahead of the
  Chicago calendar returned HTTP 400. Keep the unpinned legacy collection on
  one common Central date. This association needs live verification in a new
  generation. Do not relabel stale observations or retry the old finalizer.

- G53 stored a Central observation day while 38 current series arrived the
  next UTC day. Bind restored SQL and study consumption clocks to that
  unchanged window and the selected keys. Keep delayed reads research-only
  and require a verified execution receipt before claiming durable completion.
  A partial study still needs the clock report alongside its quality report.
  Authenticate the later commit timestamp before SQL and publication as
  well as during readback. A future commit must leave zero report objects.
  The A4 bridge also consumes the shared receipt validator. Its fixture
  must carry the dated source window so head-change tests reach that gate.

- SEC FSDS quarterly archives can include prior-quarter acceptance times
  and missing periods outside domestic 10-K/Q forms. Preserve both clocks,
  partition by acceptance for offline reader audits and report exclusions.
  A successful audit grants no PIT, cache, training or deployment authority.
  For diluted EPS, distinguish the FSDS USD tag convention from Companyfacts
  USD/shares. A mismatched unit filter can erase all per-share evidence.
- A6 found two SEC audit defects. Read the ZIP from the exact bytes
  verified by SHA-256. Validate logical quoted TSV row widths before
  parsing numeric values so a missing delimiter cannot become a blank.
- Register a new PR smoke in the A6 proof inventory with its reader and
  direct parser. Update the independent count and byte-mutation fixtures
  together. A passing standalone smoke cannot verify packet invalidation.

### 2026-12-13 KST — Preserve each unmetered December 10 Source refusal

- Bind the successful 12/09 parent and both after-window refusals in the
  history digest. Verify each result-only archive against its own hosted
  job and producer. Identical result text does not prove identical origin.
- Carry the parent's full reservation and charge one separate full debit
  per refusal. Require an exact new OWNER grant for the unchanged child
  allowance. Missing, mixed, repeated or additional runs block renewal.


## 2026-12-13 — Preserve the original earnings state when the recovery ZIP is unavailable

The daily archive failed before provider access. Its markerless baseline has 63 snapshots
and a 993-row queue. The original Actions artifact returned HTTP 404. The 70 individual
Source files still matched the aggregate inventory pinned before this failure. Compare the
entire independently pinned inventory before parsing or preparing any candidate. Check the
same inventory again before collector entry and re-read the parent before publication.
Matching legacy bytes do not refresh clocks, repair the missing transaction, authorize
a provider call or permit any Paper action. Only a genuine approved forward transaction
can replace the old state.


## 2026-12-13 — Check companion file identities throughout earnings recovery

A6 reproduced an ambiguous Drive summary with one matching file and a duplicate.
Enumerate the parents before and after reading, require one unique object per
companion and compare the object-set digest again before publication and before
head advancement. A single-file stat plus a matching digest can hide ambiguity.


## 2026-12-13 — Verify ancestor folders before reading the earnings archive

A6 demonstrated that a duplicate daily parent can hide an entire second file set.
Resolve every Source ancestor by parent census, bind IDs across reads, and keep the
filtered daily copy inside the existing budget. Test the actual refusal reason so
a failed mock transport cannot be mistaken for a successful identity check.


## 2026-12-13 — Reserve the earnings head readback before publication

The pinned parent fit three identity checks but the previous transfer ceilings could
exhaust the byte budget after advancing the head. With HARD limits even a 100% progress
report can accompany a failed parallel copy. Serialize payload transfers, meter their
headroom and bound the pinned archive at 4 MiB. Debit both head operations before
advancement, even when an approved cap is smaller. A local replay with a synthetic
provider only tests mechanics and cannot admit any estimates for research.


## 2026-12-13 — Recheck group_556 with the actual earnings helper

PR validation 49060615079 exposed catalog_dependency_changed in two manual
positives. A passing collector suite alone does not exercise the reuse lookup.
Verify the two shared-config and import tests with the complete static proof inputs.
Bind only the reviewed helper and its updated contract in group_556. Keep the
historical configuration pin, unrelated catalog entries and refusal logic intact.
Local identity checks do not prove the connection used by Actions.


## 2026-12-13 — Bind corporate events to dated security identity

A retired symbol removed an unrelated new security after both cash merger and
zero-proceeds delisting. A second rename left the first symbol pointing to the
intermediate quote. Carry verified IDs from dated targets and holdings through
pending orders and marks. Check the intermediate NYSE sessions before scoring
or marking. A mismatch, missing leg or ambiguous binding must block the affected
path. A symbol-only legacy input cannot establish safe ticker reuse. A fixture
pass provides no approval for a real event or for ledger publication.


### Follow the execution date across pending ticker changes

A next-close order opened before a rename used the new close but attempted to
attest it with the old symbol. Resolve the symbol on the fill date and bind
new purchases to the target ID under the execution alias. Test both the first
and second change and restore both portfolios. Separately, verified zero
delisting proceeds could be recorded but failed semantic replay. Keep that
case blocked until the verified settlement can be distinguished from a trade.


### Verify cache boundaries independently of current identity

A matching current security ID cannot certify the prefix of a reused symbol's
price cache. Block before download or scoring when that history is unbound.
Use the same intermediate cache set upstream and at scoring, and compare to
NYSE sessions instead of calendar endpoints. A materialized reserve follows
the existing reserve policy and must not inherit a stock ID. Regression tests
exercise both reserve instruments through next-close fill and restore.


### Separate a successor from a same-security name change

An approved successor mapping alone cannot transfer a predecessor ID onto a
new buy. Require economic continuity at scoring, preview and ledger entry.
Block cross-ID predecessor actions before enqueue or pending execution and
retain the preceding verified account unchanged. A directly identified
successor can still be evaluated independently.


### Keep a successor's own renames independent

When a predecessor changes security ID, do not include its obsolete link in
the chain of a directly identified successor. If the ticker did not change
at the cross-ID event, block symbol-only price history even when the current
ID is verified. A current binding says nothing about the historical prefix.


### Preserve the decision behind terminal proceeds

For reviewed delistings, zero recovery is a real loss. Ordinary fills must
still have positive prices. Persist the hashed settlement evidence at the
decision that extinguished the holding and verify it on later restores.
Test both portfolios through the following session and reject changed proof.


### Restore legacy decisions before advancing a settlement

A prior positive settlement could pass its first read but lose its hash
when the next manifest replaced it. Reconstruct the exact reviewed snapshot
from the prior session, clock and matching source hash, then replay the
staged result before publication. A changed or unavailable source blocks
advancement without modifying the accepted parent.


### Retain exact predecessor target bindings in legacy settlement replay

The unbound reconstruction cannot reproduce a prior decision that included
security IDs. Recover those bindings only from the unchanged original target
bytes recorded for each portfolio. Re-resolve at the original cutoff and
require the full snapshot digest to match, otherwise leave the parent intact.


### Resolve prior decision IDs before traversing successors

A legacy positive settlement and an independent successor rename can share
one decision. Resolve the original target hashes before evaluating the
issuer links. Require exact evidence and an unchanged prior decision digest.

- Run287 settlement restore (#914). A verified per-share amount may exceed the 12 decimals sealed in the event CSV. Match the exact CSV-normalized price and replay cash and P&L from the unrounded, digest-bound receipt. Exercise both books across another session and reject even a one-unit change at the last stored decimal.

- Run287 A6 follow-up. Never infer a zero recovery from a stored zero unit price. Derive the total from the verified proceeds and whole shares before applying CSV rounding. Verify gross and cash independently when unit precision is exhausted.

- A6 also reproduced a one-ULP drift in large settlements. Parse the reviewed proceeds once at float precision and read event-chain CSVs with round-trip precision. Do not change target parsing or relax event hash comparisons.

- Pre-receipt settlements (#914). A parser change can alter an archived decision digest even on unchanged CSV bytes. Only reconstruct prior amounts against the pinned source, unchanged identity and timing evidence, and exact archived digest. Never apply historical rounding to a new settlement.

- A sole settlement can leave a one-row event file. Preserve the all-zero genesis hash as a string so a later write cannot shorten it to 0. Validate the entire parent CSV prefix with require_state_descends_from in addition to validating each snapshot.


### Bind catch-up share units across capture, fill and restore

An adjusted historical close paired with original shares can produce a false
loss. Reconstruct as-traded closes only in the isolated capture path. Match
the split ratio against the per-session price bytes and replay it before fills
on restoration. Fractional entitlements and simultaneous identity changes
require independent settlement evidence. Do not synthesize trades or cash.


### Validate reverse ratios before testing whole shares

An exact 1-for-3 event can arrive as the nearest float. Accept simplified
terms only if they round-trip to that same float. Never round the investor's
entitlement to make a partial share disappear. Read CSV observations with
round-trip precision for the as-traded path.

- A6 #915. Reading the cache again by path after validating split history can mix two file versions. Parse the captured plan and manifest bytes directly. Check every session price read against that same manifest and pass those exact bytes to the snapshot parser. Reject replacement before publishing any session.

- A6 #915 follow-up. Starting a fresh source hash after resolving the capture can accept a replaced session CSV. Bind the first verified identities through parsing and cache publication, including the selected split ratio and close.

- A1 archive supplement. A valid UTC string does not prove event order. Bind reservation, completed asset responses, price responses, completion and the final meter to the same worker window in both production and readback. Test reversed and rehashed clocks, not just bad syntax.

- A1 schedule rollback. Verify the UTC execution window against the original worker start and deadline, bind the final schedule check into both reservation and meter, and enforce the same ordering on readback. A later in-window observation must never authorize an earlier launch.

- A4 date-archive research. Schedule expected ALFRED periods independently of delivered rows, and freeze both operands at their own cutoffs. Reserve the 63-session lookback before enforcing contiguous Native reader coverage. Use the exchange calendar for holiday fixtures and a Git checkout for provenance tests. A verified partial lake receipt and component counts do not establish publication time, rights or a usable risk score.

- A6 proof inventory. Register new PR smoke programs in the fixed proof set along with their imported implementation. Test the exact count and membership against the candidate Git tree, including both normal and optimized smoke runs.

- Monthly legacy TTM fallback. Replaying isolated refused rows misses resurrection by a previous complete panel. Test donor and recipient source continuity, refusal, same-time ties, intervening gaps, verified direct recovery and cache round trips. Do not infer historical model use from this diagnostic.
- Preserve native filings by issuer, period and acceptance through quarterization and pivot. Test a cold build with a later amendment against a cache that received the original first. Both must preserve the earlier decision. A filing clock alone cannot establish a fiscal end.
- Check raw operands, units, intervals, scope and provenance before rebuilding each derived bundle. Separate different parent vintages from competing values under identical proof. Test both merge orders, partial refreshes and stale retries through Parquet and the monthly reader.
- A refused parent can invalidate a cumulative total without invalidating a reported quarter. Check the reverse for a reported YTD. Exclude unrelated instant dates, recompute derived gross profit and retain clock-only rejections outside fiscal replay.
- Same-clock collisions must be resolved before both monthly selection and fallback source segmentation. Test reversed cached rows, impossible period clocks, contradictory audited amounts and source sentinels.
- A fallback allowlist is insufficient for filing identity. Test cost-only, assets-only and newly added field conflicts after persistence. Quarantine the complete release before it reaches factors or subsequent gap filling. Treat a date-only filing clock as unverified until delivery and cutoff are bound.
- Parquet native filing metadata may contain a nested struct or list. Compare structured content after readback, including identical and contradictory duplicates, before any deduplication can hide them. Include mixed millisecond and nanosecond join clocks.

- A1 renewal after a delayed scheduled refusal. Keep the original
  reservation and append one full debit for the newly verified run. Pin the
  complete history digest so a replacement approval cannot authorize
  changed hosted timestamps. Refuse overlapping, missing or repeated
  runs. [Hosted refusal](https://github.com/wscha231/r1000-quant-engine/actions/runs/49630566741)

- A1 December 10 renewal. The daily worker receives one secret from both
  scheduled and manual runs. Require a manual event and strictly more than
  5,400 seconds before expiry. Assert the cutoff after the storage lookup,
  folder check and OAuth work at the reservation POST boundary. After new or
  reused reservation readback, stop before provider I/O if the cutoff passed.
  Preserve the exact history and one-slot
  accounting. [Scope and window](https://github.com/wscha231/r1000-quant-engine/issues/670#issuecomment-7758738884)

- A delayed daily schedule can consume an unsigned or uninstalled control's
  one-run window. Check the full workflow inventory from the proposed start
  alongside the journal before approval and dispatch. Keep a full debit for
  each verified unmetered failure. [December 16 run](https://github.com/wscha231/r1000-quant-engine/actions/runs/49789720407)

### 2026-12-17 KST — Reconcile recurring delayed December 10 refusals

- NYSE December 10 recovery. Scheduled attempt 49990549378/1 registered at
  15:16 KST in the proposed one-slot window. Its pinned result-only ZIP
  (SHA-256 `3f1d0531f33b86a1b756b0b1caec40757af4c52b0762fb7084391066d4b45c2b`)
  records `MANAGED_WINDOW` without a meter. Recheck the full hosted census,
  preserve the reviewed parent and five-run prefix, and require each newly
  signed refusal to prove its protected producer, job and original archive.
  Carry one full reservation per refusal. Keep the one-child limit, manual
  event and clock checks. [Hosted refusal](https://github.com/wscha231/r1000-quant-engine/actions/runs/49990549378)

## 2026-12-17 - Scheduled A1 settlement and evidence expiry

A valid suspension at the start of a job can expire during metering or while
resolving the checkpoint destination. Recheck the dated witness immediately
before every provider request and the final Drive create. Preserve reserved
usage and avoid a second POST after an uncertain response. The five-session
simulation verifies chaining only. Real capture still requires a bound control,
an effective OWNER grant, a verified predecessor and original daily evidence.

### 2026-12-18 - Independently verify issuer keys in standing witnesses

An identical typo in the standing policy and its fixture passed offline tests.
Check exchange suspensions against the issuer's EDGAR entity record separately
from the exchange filing agent. Reject a wrong issuer even with a matching asset.

## 2026-12-18 - Separate target selection from valuation

A later quote or feature timestamp can make a held target appear current.
Verify each portfolio's original signal against the requested NYSE close
before publishing either book. Stop the daily path before bootstrap when the
builder refuses or times out, even if earlier CSVs still exist. Keep historical
marking and the explicit catch-up route separate from new selections.
Check the serialized output with the bootstrap reader. A second weight
column or mixed selection counts can silently transfer a holding to cash.

## 2026-12-19 - Append paper ledgers as text, not by rewriting parsed CSVs

A catch-up run and one run per session produced ledgers that differed in the
last float digit, because each run parsed and rewrote earlier rows. Append new
rows as text, cut uncommitted rows as text, and read with round-trip precision.
Sort every dictionary iteration that emits events so JSON state order cannot
reorder a day's stops. In workflows, prefix tool settings with the job's own
name: rclone reads any `RCLONE_*` variable as a flag, so `RCLONE_VERSION`
became an invalid `--version` value.
Do not register a lane's own smoke test in `tools/run_pr_validation.py`:
that runner is pinned by the A6 proof inventory and the long-history
auto profile, so a one-line registration fails CI and would invalidate the
standing macro profile. Run the test as a step of the lane's own workflow.

## 2026-12-23 - Portfolio B rule F failed its pre-registered 2016-2018 test

F returned 10.46% a year against 21.04% for QQQ (2016-02-29 to 2018-11-30,
25bp per side). It ranked at the 20th percentile of 5,000 random portfolios
drawn from the same candidates. The verdict under the committed rules is FAIL:
stop tuning F and keep QQQ as the default. See
`research/portfolio_b/results/F_OOS_2016_2018_V1_RESULT.md`.

- The candidate list moved the result as much as the rule did. Two cash-flow and
  revenue tag spellings that the original loader rejects cover about 40% of 2016
  candidates. Without them the percentile is 54, but coverage is only 73%.
  Check tag coverage by year before reusing a loader on an older period.
- The original development panel lacks about half of the since-delisted small
  caps, so its backtest may carry survivorship bias. SEC fails-to-deliver files
  give usable, sparse prices for those names.
- Averages can hide offsetting errors. The bridge test's mean CAGR gap was
  -0.04pp while single schedules differed by -4.2pp and +4.4pp.
- The Drive connector refuses downloads over 10 MB. Split private archives into
  parts of 9 MB or less and verify the joined SHA-256.

## 2026-12-23 - QQQ core draft: design traps found before any return was seen

The document is `research/qqq_core/prereg/QQQ_CORE_V1.md`. No strategy return had
been computed when these were found.

- A percentile against randomly re-drawn portfolios is not a 5% test when the
  rule keeps similar names from quarter to quarter. In a synthetic world with no
  edge, 18-24% of runs reached the 95th percentile. A t-value of 1.65 on
  beta-adjusted excess return let 4-5% through. Rule F failed at the 20th
  percentile, so its verdict does not change.
- Average exposure near 1 does not mean index-like risk. A volatility target set
  to the expanding median carried only 61-90% of the index volatility. Compare
  realised volatility, not average exposure, when choosing a target.
- SEC fails-to-deliver files price Nasdaq-100 members on about 30% of days before
  September 2008 and 70-80% after. They carry no volume, so a dollar-volume
  filter cannot be applied to names delisted before other sources begin.

## 2026-12-23 - Volatility-scaled QQQ (0 to 1.5x) failed its registered test

Registered in `research/qqq_core/prereg/QQQ_CORE_V1.md`, result in
`research/qqq_core/results/PART1_V1_RESULT.md`. Verdict FAIL: keep QQQ and do not
retry with other numbers.

- Over 1999-2026 the rule beat QQQ (11.97% against 10.43% a year, 25bp per side)
  with a shallower drawdown. The gain came from the 2000-2002 crash. From 2012 it
  trailed by 1.48 percentage points a year.
- Ten foreign indexes gave a pooled t-value of 0.32. A US-only test would have
  shown 2.05 and looked convincing, because the crash was already known.
- It loses most after a fast crash and rebound (2020 and 2025).

## 2026-12-23 - Nasdaq-100 momentum tilt failed its registered test

Registered in `research/qqq_core/prereg/QQQ_CORE_V1.md`, result in
`research/qqq_core/results/PART2_V1_RESULT.md`. Verdict FAIL: keep QQQ and do not
retry with other numbers.

- Top 10 names at index weight, 20 momentum names in place of the other 90:
  16.08% a year against 15.50% for QQQ (2007-12-31 to 2026-12-18, 25bp per side),
  same drawdown. Beta-adjusted t-value 0.62; 1.65 was required.
- The strategy beat 95.4% of 5,000 random picks, so a percentile gate would have
  passed it. Prefer a t-value of returns against the rebuilt benchmark.
- Reusable data result: QQQ can be rebuilt with public data including delisted
  members (daily correlation 0.996, 0.23 percentage points a year apart).
  Use QQQ filings for weights and SEC fails-to-deliver prices for names Yahoo has
  dropped. A fails row carries the close of the trading day before its date.
  Those prices need splits and spin-offs applied by hand and carry no dividends.

## 2026-12-23 - Classic large-cap stock signals failed after 2006

Registered in `research/qqq_core/prereg/SIGNALS_V1.md`, result in
`research/qqq_core/results/SIGNALS_V1_RESULT.md`. Verdict FAIL: no money on picked
stocks from these signals.

- Kenneth French portfolios, largest size fifth. Momentum, low issuance, low asset
  growth and low accruals passed t >= 2.0 on 1963-2006. Their average fell from
  5.7% a year (t 4.89) to 1.2% (t 0.63) on 2007-2026, before costs.
- The market-adjusted reference value was t 2.17. The registered gate was the raw
  spread, so this does not change the verdict. Test it only on data not seen yet.

## 2026-12-23 - Trend and unemployment ladder with a 2x ETF failed its foreign test

Registered in `research/qqq_core/prereg/EXPOSURE_V2.md`, result in
`research/qqq_core/results/EXPOSURE_V2_RESULT.md`. Verdict FAIL: hold QQQ at 100%.

- On QQQ it returned 12.52% a year against 10.43% (1999-2026, 25bp per side) with a
  shallower drawdown and passed every US gate. Seventeen foreign markets gave a
  pooled t-value of 1.37; 2.0 was required after three earlier failures.
- Since 2006 most of the gain equals a constant 1.12x exposure. Always compare an
  exposure rule with a fixed mix of the same average exposure.
- FRED/OECD share prices are monthly averages. Skip one month between decision and
  return, or averaging creates a false trend profit.

## 2026-12-23 - Analyst changes and concentrated managers' holdings did not pass as stock signals

Registered in `research/qqq_core/prereg/ANALYST_V1.md` and `INSTITUTIONS_V1.md`, result in
`research/qqq_core/results/STOCK_SIGNALS_2_RESULT.md`. Target stays QQQ 100%.

- Point-in-time Russell 1000, 2016-02..2026-10, top minus bottom fifth after removing past
  returns and sector: analyst rating/target changes t -0.33 (FAIL), 13F holdings of managers
  with 10-100 positions t 1.70 (WATCH, 2.24 required because two families were tested).
- The 13F spread came from the bottom fifth. The top fifth beat the average by 0.4% a year,
  below the cost of replacing about 29% of it each month. Report the long side separately
  before planning a long-only book around a long-short result.
- Yahoo rating history has no delisted tickers. These are rating and target changes, not
  estimate revisions.
- Review after the run found code that departed from the registered text (splits undone twice,
  holders counted per quarter, 13F filings filtered before the first was chosen). First values
  were t -0.38 and 1.68. The recomputation repeated the same reading of the rules, so it could not
  catch this: check code against the text line by line before the run. Record in an erratum,
  before the corrected run, that both results stay and the lower verdict applies.

## 2026-12-23 - Buffett and Druckenmiller rules did not pass

Registered in `research/qqq_core/prereg/MASTERS_V1.md`, result in
`research/qqq_core/results/MASTERS_V1_RESULT.md`. Target stays QQQ 100%.

- Improving, cash-rich companies held twelve months: t 0.29 (FAIL). Overheated run-ups crashed
  twice as often as the average stock, yet avoiding them cost 10.9% a year (t -1.63, FAIL).
  A higher crash rate does not imply a lower average return; test the return.
- More exposure after falling short rates, less after rising: t 3.68 in 17 foreign markets, but
  1.3 points a year below QQQ since 1999 with a deeper drawdown (WATCH, no money).
- Copying Duquesne's 13F returned 20.5% against 17.7% for QQQ, t 0.75, mostly from 2024.
  It is a reference only: the name was chosen with hindsight and 13-57% of value was not priced.
- SEC company facts: companies change revenue and cash-flow tags. Join tags and keep the value
  that was public first, or a third of the 2018-2019 universe silently drops out.
- Review after the run found groups reset to equal weights every month although the text says
  bought once and held, and early sales compared with a later candidate list. First values were
  t 0.08 and -1.50; verdicts did not change. A mean of monthly returns is a rebalanced
  portfolio. Test holding rules with two stocks that move differently, and recompute from the
  purchase price, not from the same monthly returns.
- Run the whole program on random prices before registering. That found a crash in the last
  month of the reference section without showing any result.

## 2026-12-24 - Ten-year accounts of the Buffett and Druckenmiller parts

Registered in `research/qqq_core/prereg/MASTERS_ACCOUNT_V1.md`, result in
`research/qqq_core/results/MASTERS_ACCOUNT_V1_RESULT.md`. A description, not a pass test. Target
stays QQQ 100%.

- 2016-03-01..2026-12-18 after 25bp per side: QQQ 19.6% a year, the combined rule 16.5%, twenty
  quality stocks 16.7%, rate-based exposure 19.1%, copying Duquesne's 13F 24.2% (t 1.11; 1.3
  points a year and t 0.31 without 2024).
- Five random stocks per slot returned 11.7% a year and only 0.2% of 1,000 draws beat QQQ. Show
  this next to any concentrated stock account: beating random picks is not beating QQQ.
- A price store built from index members can keep only the small holdings that grew later. Repeat
  a holdings copy with members of that date only (here 24.6%, so it did not matter).
- The same store also leaves out holdings that never entered the index. With 93% of the reported
  value priced (SEC fails files for tickers, Yahoo for prices) the Duquesne copy fell to 22.1% a
  year, t 0.70, and nothing above QQQ without 2024. Do not quote a copy that prices 70% of a filing.
- FRED/OECD US three-month rates have no 2020-04 value. Treat an unknown signal as the neutral
  weight, and look for NaN in a random-price run before the real one.

## 2026-12-24 - Early-leader model failed its sealed 2021-2026 period

Registered in `research/qqq_core/prereg/LEADERS_V1.md`, result in
`research/qqq_core/results/LEADERS_V1_RESULT.md`. Target stays QQQ 100%.

- Method built on data cut at 2020-12-31, weights re-learnt yearly from finished one-year outcomes.
  Development 2016-2020: 37.9% a year against 26.3% for QQQ. Sealed 2021-2026: 5.5% against 14.7%,
  t -0.62, drawdown -55%, better than only 8% of random twenty-stock accounts.
- Learning "ends in the top tenth" selects volatility. The best hundred names became leaders 1.5
  times as often as others, and bottom-tenth stocks 2.3 times as often. Learn an average return or
  count losers too, and look at both tails before registering.
- A fixed quality, growth, margin and off-the-low score that beat QQQ in 2016-2020 had no edge on
  about 800 large stocks of 2011-2015 (t -0.2). Test on an earlier period before spending a sealed one.
- One year (2020) made most of the development gain. Report excess return by year when choosing.
- Do not re-test a changed target or feature list on 2021-2026; that period has been read.
- Review after the run found capital spending used before it was public in 0.6% of quarters and random
  accounts holding cash where the tested one holds QQQ. The corrected run keeps the verdict. A missing
  value filled with zero still needs the date of the value when it does exist.

## 2026-12-24 - Proven concentrated managers' largest positions failed the sealed 2021-2026 period

Registered in `research/qqq_core/prereg/CONCENTRATION_V1.md`, result in
`research/qqq_core/results/CONCENTRATION_V1_RESULT.md`. Target stays QQQ 100%.

- Every quarter, the ten 13F filers of 5-30 stocks with the best 36-month copy record against QQQ;
  equal money in each one's largest position. Development 2016-2020: 33.6% a year against 26.8%.
  Sealed 2021-01 to 2026-11: -2.3% against 14.0%, t -1.60, drawdown -55%, better than 1.8% of
  accounts that copy ten random managers. (First run, before the erratum: -3.1%, also a fail.)
- The record-to-next-month rank correlation was +0.09 (t 3.6) before 2021 and -0.04 (t -1.4) after.
  Persistence measured inside one growth-stock era is not skill. The chosen names had already
  risen about sixfold in three years.
- Fewer names alone only widen outcomes. Ten random large stocks beat QQQ in 2% of draws over
  2016-2026, and need a real edge of 6-10 points a year per pick for better than even odds.
- SEC fails files carry raw prices. A split shows up as a price move that offsets the median change
  in holders' share counts; use the same set of holders when recomputing, or a few splits differ.
- Do not re-test other manager counts, record lengths or position counts on 2021-2026.
- Review after the run found three departures from the registered rules: a filing that does not count
  must still end the older portfolio, a share "of the reported value" must use reported values, and a
  random account must draw from everyone who could be chosen. The separate recomputation had matched
  to 5e-16 because it shared the first two misreadings. Recompute from the registration, not the code.

## 2026-12-24 - 40% QLD beside low-risk stocks beat QQQ in every test but only by taking more risk

Registered in `research/qqq_core/prereg/QLD_STOCKS_V1.md`, result in
`research/qqq_core/results/QLD_STOCKS_V1_RESULT.md`. Verdict: fail. Target stays QQQ 100%.

- A 2x fund frees money, so what sits beside it must beat cash and the fund's cost, not QQQ. This lowers
  the hurdle, but the extra return is mostly the premium on about 140% stock exposure.
- Development 1971-2006: +2.5 points a year at the index's volatility. Sealed 2006-07 to 2026-10: +0.45
  points with higher volatility and a drawdown of -61% against -50%. 1926-1971 stand-in: +1.21. Pooled z 0.99.
- Always compare a levered mix with QQQ plus QLD at the same volatility: that simple mix did better (17.0%
  against 16.6%) in the sealed period.
- Gold and Treasuries beside QLD were dropped in development (-0.4 points a year, 1975-2006).
- Do not re-test other QLD shares or other stock groups in this structure on these periods.
- Review after the run found one departure: averaging the monthly returns of three funds resets them every
  month, while the rule resets at quarter-ends. The recomputation had averaged them too. The erratum was
  committed first; the corrected run (z 0.98 to 0.99) is still a fail.

## 2026-12-24 - Building the monthly reading files for AI stock picks

Registered in `research/qqq_core/prereg/AI_PICKS_V1.md`. Forward only, no result yet. Target stays QQQ 100%.

- A language model has already read about past prices and news, so a backtest of its picks partly measures
  memory. Seal the scores first and grade only the returns that come later.
- SEC companyfacts hide common lines. 77 of the 200 largest companies use neither `LongTermDebt` tag, some
  tag no operating or pre-tax profit, and ten had no tagged numbers yet for a quarter already reported.
  Take the largest tag that is up to date, derive the missing line, and say on the page where numbers stop.
- Quarterly EPS mixes share counts from before and after a split. Leave it out or restate it.
- Weighted-average share counts are averages, not flows: a fourth quarter is not the year minus nine months.
  Subtracting them left 171 of 193 companies without a usable change in share count after an annual report.
  Weight by days, and drop the quarter when a split lies between the two filings (review of PR #955).
- A file's modification time comes from whoever uploaded it. Use the time Drive created the file
  (`rclone --drive-use-created-date`) to decide when scores became available.
- Yahoo showed no last close for about a third of names around 04:00 UTC and had them again by 07:30.
  Count the blanks before using a table.
- To grade scores apart from industry and market bets, take industry and beta out of both the score and
  the return. Taking them out of the return alone dilutes the result.

## 2026-12-24 - Yahoo leaves last closes blank at night; Alpaca's closes are the same

- About a third of the stocks had no close for the last session at 04:00 UTC on 2026-12-24. The stock Paper accounts
  need 95% of the closes, so the session of 2026-12-22 was recorded a day late (runs 51232486411 and 51314449478
  recorded nothing), and the first run of the Duquesne account could not open it (run 51498290570).
- Alpaca's free plan serves the consolidated tape 15 minutes late. Its archived daily closes of 24 stocks equal Yahoo's
  to half a cent on 99.98% of 16,752 days from 2024-01 to 2026-10; the largest difference is 0.09%.
- `data_system/collectors/alpaca_closes.py` fills only such blanks, after the last five closes agree. Its dividend
  comes from `adjustment=dividend` and has not been seen live yet: compare the count `ex_dividend` in the first logs
  with the dividends Yahoo shows for that day.
- A stock split of eleven for ten looks like a dividend of 9% when raw prices are compared with fully adjusted ones.
  Compare dividend-only with full adjustment: any difference is a split or a spin-off (review of PR #956).
- A daily ledger that credits dividends from the change of adjusted against plain closes needs both from the same source
  on ordinary days, or rounding creates small false dividends.

## 2026-12-24 - Rehearsals of the AI reading files found silent gaps

Fixed in `research/qqq_core/ai_picks.py` before the first scores are sealed. Target stays QQQ 100%.

- Two rehearsals ran to the end and every gap count of the build was zero, yet their readers reported pages
  with holes. Count what a page should hold (quarters, figures of the outlook), not only whether it exists.
- Rules that drop boilerplate also dropped content: releases laid out in tables lost their prose, guidance tables
  lost their figures because only the heading names the outlook, and a defined term such as (the "Company")
  made a paragraph look like a quotation. Compare what a filter drops with what it keeps on all companies,
  then try it on a quarter that was not used to write it.
- A company with a new SEC number has no history there. The SEC's frames list finds the old number: the
  registrant with the same net income in the same quarters. One equal quarter is often chance (61 values above
  $100 million were shared by several registrants in one quarter), so require two or more and no difference.
- A new number without tagged data answers 404. That must blank one page, not stop the month.
- Threaded yfinance downloads can lose a ticker to a locked cache. Ask once more without threads for what is
  missing; filling the gap with the next company had hidden the loss.

## 2026-12-24 - A refused Yahoo token dropped the largest companies first

- Yahoo refuses its access token now and then for some minutes (HTTP 429), and `yfinance` then fails every request that
  needs it. The AI reading asked for estimates in order of index weight, so a full build lost the two largest
  companies while the count of gaps (2 of 200) stayed far below its limit of 10%.
- `fetch_all` in `data_system/collectors/yahoo_estimates.py` asks again at the end for what failed. Replayed with the
  real library, refusals of up to 14 minutes leave no gap, and a lasting one ends after 17 minutes instead of two hours.
- When rows are missing, look at which ones, not only at how many.

## 2026-12-25 - Theme rotation alerts failed out of sample, real ETF flows included

Research only. Rules and code were hashed before the earlier period was computed, then run once. Target stays QQQ 100%.

- Data that made the test possible: daily shares outstanding and NAV of 82 sector and theme ETFs, dated fund
  constituents since 2006, and the Russell 1000 fund's own month-end prices, which keep delisted members. The rebuilt
  index matched the fund at a monthly correlation of 0.9995 and 0.3 points a year.
- Alerts, 2007-07 to 2018-11 (63 sessions later: top fifth of 29 themes and above QQQ). Price alone 17.2%, with
  net creations 18.5%, with breadth too 19.8%; a theme picked on any day 17.3%. Average result against QQQ -1.6 points.
- Accounts of eight stocks after 25bp each way, 2008 to 2018-11: full rule 5.8% a year, QQQ 12.8%. The best rule of
  2018-12 to 2026-11 (plain momentum, 30.6% against 19.0%) earned 4.2% with a 68% drawdown. A strong recent
  eight years says little about a concentrated momentum rule. Do not retry these with other numbers.
- iShares files are already adjusted for splits in both NAV and shares; SSGA files are not, and a spin-off (XLF, 2016-09)
  is not a split. Net creations are wrong by the split factor on that day if this is missed.
- A check that passed empty theme lists let the limit per theme cut the account to two names and looked like a large
  effect of the delisting assumption. Repeat a diagnostic with the registered inputs before believing it.

## 2026-12-25 - The goal of 1.5x SPY with a drawdown near SPY's: what comes close and what does not

Owner's first goal: a yearly return of at least 1.5x SPY's over several years and a drawdown near SPY's (read as within
5 points). Scores in `research/qqq_core/results/goal15_scan.json`, the registered test in `STACK_V1`. Target stays QQQ 100%.

- No holding or rule met the goal across eras: 0 of 17,858 fixed mixes from 1999, 2007 and 2016 together, 0 of 200 monthly
  rules in four eras, both with hindsight. Leading industries made 1.29x the market in 1963-1998 and 0.90x after 2007.
- Closest: QLD 50, gold 25, trend funds 25. 1.53x SPY with a 50% drawdown since 2007-12 (SPY 52%), 1.46x and 34% since
  2016-02 (SPY 34%). Treasuries in place of the trend funds gave 42% because they fell with stocks in 2022.
- It passed its registered gates on 1973-2007 (16.0% a year, Nasdaq 11.5%, S&P 11.0%), but on trend returns of 10.5 points
  a year over T-bills. Real funds have made 1.2 since 2007; with that little it would have failed one gate. State what a pass
  rests on before proposing anything.
- 1.5x needs the full Nasdaq exposure, and that exposure lost 78% in 2000-2002 (S&P 48%). The two halves of the goal conflict
  in such a crash.
- A maximum drawdown over a long span hides ordinary falls. With DBMF as the trend part, six of the seven falls deeper than
  15% since 2019-06 were 5.0 to 12.5 points deeper than SPY's; the last one (2026-06 to 2026-11) was 24% against 12%. Compare
  fall by fall before calling a drawdown "near SPY's".
- The owner approved a watched Paper account of QLD 50, GLD 25 and DBMF 25 (`research/qqq_core/PAPER_MIX_V1.md`). DBMF had
  the best past figures of the 13 funds, so they are not an expectation.
- Yahoo's adjusted closes of VFINX lack dividends before 1987: 9.3% for 1986 against a published 18.7%. That made the Nasdaq
  look ahead of the S&P in the 1980s when it was behind. Check a benchmark against published yearly returns before using it.

## 2026-12-25 - Buying and selling leaders by price trend lost to simply holding them

Research only, on the already used 2018-11 to 2026-11 period; the earlier period was not opened. Target stays QQQ 100%.

- Eight large leaders bought near one-year highs and sold on a broken trend, idle money in QQQ: ten versions earned
  3.7% to 17.2% a year, QQQ 19.2%. The same leaders rotated by rank alone earned 25.4%, and a 200-day exit cut that to
  19.6%. That 25.4% is no candidate either: nearly the same rule earned 4.2% against 12.8% in 2008 to 2018.
- Exits and re-entries on the names of the private stock rule (8 versions, three formation months each) were worse than
  none in every version. Compare a timing rule with the same names without it, not only with the index.
- Moving 25% each into gold and Treasuries by their 12-month trend (`ACTIVE_OVERLAY_V1`) missed its registered marks:
  t 1.77 against QQQ, nothing gained over fixed weights since 2000, and less after yearly tax.
- Prices downloaded in one table with an asset that trades on weekends lost every Monday return of the others under
  `pct_change(fill_method=None)`. Compute returns on each asset's own days and check growth against first and last price.

## 2026-12-25 - What the free plans of Finnhub, EODHD and Twelve Data answer

One read-only run of `data_source_probe.yml` on master, actions run 51762745043. Eleven small requests to three vendors.

- Answered: Finnhub opinion counts by month (last 4 months), earnings surprises (last 4 quarters) and coming report
  dates; EODHD and Twelve Data daily ETF prices to 2026-12-24.
- Not in the plan: fund size, NAV and holdings of ETFs (Finnhub, EODHD, Twelve Data), analyst estimates and their
  changes (all three), and the history of opinion changes (Finnhub).
- FMP was not asked. It needs a person to read the shared quota on the vendor's site first.
- The log masks the keys and holds only result codes, row counts and dates, so no key appeared in it.
- Next: keep fund flows on the iShares and SSGA files and estimates on Yahoo. EODHD and Twelve Data can serve as a
  second source for a missing ETF close.

## 2026-12-25 - Many published stock signals together still work after 2006, but the edge is small

Registered in `research/qqq_core/prereg/LIBRARY_V1.md`, result in `research/qqq_core/results/LIBRARY_V1_RESULT.md`.
Target stays QQQ 100%.

- 29 of 153 signals (JKP Global Factor Data) had t 3.0 or more on US data to 2006. Averaged by theme they returned 2.5% a
  year in the US over 2007-2024 (t 3.64) and 3.3% in 22 other developed markets (t 6.38), long minus short, before cost.
- Six signals chosen the same way had failed (`SIGNALS_V1`, t 0.63). Breadth over many weak signals, not a better single
  one, made the difference. Only 6 of the 29 pass t 2.0 alone in the US.
- This is a spread between good and bad thirds, not a gain over QQQ. Do not choose signals by their US results after 2006.

## 2026-12-25 - Tilting the Nasdaq-100 by the signals that passed lost to QQQ

Registered in `research/qqq_core/prereg/LIBRARY_STOCKS_V1.md`, result in
`research/qqq_core/results/LIBRARY_STOCKS_V1_RESULT.md`. Target stays QQQ 100%.

- 24 of the 29 signals rebuilt from first SEC filings match the library's monthly returns with correlation 0.82. In the
  Russell 1000 they still spread 2.2% a year over 2016-2026 (t 2.22). As a tilt inside the Nasdaq-100 over 2012-2026 they
  returned 18.7% against 19.2% for QQQ after cost, t -0.19.
- A long-short spread among 900 stocks does not carry over to a long-only tilt among 100. Work out before a run how much
  the account can gain if the signal works fully (here 0.5 to 1.0 points a year) and the chance of passing.
- An accounting row that waits for its last item can be delayed by a year when that item is first shown in a later report.
  Leaving such items empty raised the scored index weight from 62-92% to 95-99%. Check coverage before any return.
- Past Nasdaq-100 tickers have been given to other companies (LIFE, SNDK). Compare the SEC entity name of every number.

## 2026-12-25 - No kind of data we lack earned a purchase

Registered in `research/qqq_core/prereg/DATA_VALUE_V1.md`, result in
`research/qqq_core/results/DATA_VALUE_V1_RESULT.md`. Target stays QQQ 100%.

- Open Source Asset Pricing (October 2026, CC BY 4.0) gives free value-weighted portfolio returns for signals from paid
  data. Over 2007-2025 estimates (t 1.33), short interest and institutions (2.45), options (1.48) and customer links (2.45)
  all missed the registered 2.5. The good side alone beat the market by -1.6 to 3.2 points a year, none with t 1.0.
- QQQ beat the US market by about 5 points a year in that time. Compare the buy side with QQQ before paying for data.
- Look at the number of stocks per side. One signal with three stocks a side made most of a 13.6% family return.
- Check that every registered input exists in the file before registering. One family had a single usable signal.

## 2026-12-25 - Leaders among large growth stocks lost to QQQ over 31 years

Registered in `research/qqq_core/prereg/LEADERS_LONG_V1.md`, result in
`research/qqq_core/results/LEADERS_LONG_V1_RESULT.md`. Rule dropped. Target stays QQQ 100%.

- 25 stocks chosen on momentum and gross profitability from the growth half of the 500 largest, delisted names included,
  made 13.6% a year after cost over 1995-01 to 2025-11. QQQ made 14.9%. All four QQQ gates and the skill t (1.37) failed.
- The choice period (1970-1994) had shown 15.7% against 9.6%, t 3.23. About 40 variants were compared there.
- The free Open Source Asset Pricing stock file withholds returns, but `MomSeasonShort` eleven months later is the monthly
  return and `Mom6m` fills most gaps. Rebuilt returns match the French market at 0.998 or better. The last month of a
  delisted stock is missing, so register its treatment.
- 1995-2025 is now spent for leader rules on this file. Do not retry with other numbers.

## 2026-12-25 - Buying right after strong earnings releases lost to QQQ

Registered in `research/qqq_core/prereg/EARNINGS_SPEED_V1.md`, result in
`research/qqq_core/results/EARNINGS_SPEED_V1_RESULT.md`. Target stays QQQ 100%.

- Real release times (SEC 8-K item 2.02), first-filed figures, Russell 1000 members of the day, 2021-01 to 2026-12: the growth
  account made 12.1% a year after cost, the acceleration account 9.2%, QQQ 14.7%. Without cost both still trailed.
- Growth beat 98% of accounts that bought random releases, so there is some selection effect, but not enough for QQQ.
  Acceleration was weaker than growth in both periods, as in 1972-1994.
- SEC bulk `submissions.zip` holds true UTC acceptance times and 8-K items; about 95% of quarters get a release time.
- This window is spent for release-timed growth rules. Do not retry with other numbers.

## 2026-12-25 - Leaving QQQ for bills and gold in a warning lowered return since 2007

Rules and replay in `research/qqq_core/PAPER_GUARD_V1.md`, numbers in `research/qqq_core/results/guard_history.json`.
Watched Paper account only. Target stays QQQ 100%.

- Half of QQQ into bills and gold while the EXPOSURE_V2 warning is on: 11.7% a year against 10.4% since 1999, but 15.1%
  against 15.7% since 2007 and 17.1% against 18.2% since 2010. The whole lead comes from the 2001-2002 crash.
- Drawdown shrank to -71% from -83% (1999-) and to -46% from -53% (2007-), and not at all since 2010. The 2022 fall gave
  no warning. The three warnings since 2010 all bought back at higher prices.
- Gold or bills as the refuge changed the yearly return by less than 0.3 points. The timing decides, not the refuge.
- This is a description of years already read, computed before the rule document was written. Not independent evidence.

## 2026-12-25 - A yearly-taught model picked QQQ-like stocks and still did not beat QQQ

Registered in `research/qqq_core/prereg/ELITE_V1.md`, result in `research/qqq_core/results/ELITE_V1_RESULT.md`.
Target stays QQQ 100%. No Paper account.

- Ridge and boosted trees on 63 signals, taught every December on finished outcomes only, choosing among the 150 of the 500
  largest companies that move most like the Nasdaq. 20 equal positions made 14.5% a year after cost over 1995-01 to 2025-11,
  60 positions by size 14.0%, QQQ 14.9%, the S&P 500 11.2%. The skill t was 1.25 (gate 2.5); it had been 3.48 in 1974-1994.
- Why stock picks lose to QQQ: since 2007 the 150 similar stocks made 11.8% with equal money, 15.4% by size, and QQQ 16.0%.
  Spreading money evenly starts about 4 points a year behind the largest companies, and selection returned less than 1 point.
- Two look-ahead leaks were found before registration by cutting the data at an earlier date and teaching again: a stock that
  vanishes and later returns was treated differently from one that never returns, and a score was scaled with later months.
  Demand an exact zero difference in this check; "almost equal" hid both.
- A 40,000-column Parquet file takes about 7 GB to read whole. Read the needed columns in blocks.
- 1995-2025 is spent for learned stock picks on this file. Do not retry with other learners, signal lists or account shapes.

## 2026-12-26 - Signals rebuilt from filings were wrong until a second source was compared

Affects only the reference section of `research/qqq_core/results/ELITE_V1_RESULT.md`; the registered test used the library file.

- SEC companyfacts mixes proxy-statement rows (pay-versus-performance net income) with annual reports. Companies whose only
  `NetIncomeLoss` rows came from a 2026 proxy had no past accounts. Drop forms ending in 14A or 14C.
- A fixed tag order dated 40-52% of fiscal 2016-2017 accounts more than 200 days late. Take the tag that was filed first and
  give every number its own public date.
- Some share counts are filed in thousands or millions; net income over earnings per share shows the unit. A company with a
  finance arm can report interest and no debt tag; treat its debt as unknown, not zero.
- Fourth-quarter share counts are not reported, and the nearest count came from the next quarter, after the date. Only the
  cut-data check on the live builder showed it. Run that check on the builder used for current names, not only on the test.
- Yearly rank correlation with the library's own score rose from 0.80-0.91 to 0.92-0.96. Repairs were chosen by closeness to
  the library's values, not by returns, although returns of the first version had been seen. Both versions are reported.
- Before a current list is shown, compare market value, sales and enterprise multiple with a second source.

## 2026-12-26 - A stricter hurdle, fewer names and cash did not rescue learned stock picks (FOCUS_V1)

Registered in `research/qqq_core/prereg/FOCUS_V1.md`, result in `research/qqq_core/results/FOCUS_V1_RESULT.md`.
Target stays QQQ 100%. No Paper account was added. The spent 1995-2025 window was used once more at the user's request.

- At most eight stocks at 12.5%, bought only when all eight learned opinions put them in the top 20%, sold when one opinion puts
  them in the lower half, bills in empty places: 12.5% a year after cost over 1995-01 to 2025-11 against 14.9% for QQQ. It beat
  70% of random accounts with the same rules (gate 95%). In the design years 1974-1994 it had made 19.9%, above 95% of them.
- The strictest group earned 7.1 points a year more than its 150 candidates in 1974-1994 and 2.2 points less since 2007. What
  survived is fewer deep losers, not more big winners. Raising the bar on the same information does not add information.
- Adding 146 library signals (analysts, short interest, institutions, customers) moved the design years by 0.3 points a year.
  Purchases by two or more officers or directors, from SEC insider data sets, were followed by returns 2.5 points below the
  average large company over 12 months (2016-03 to 2020-11, t -0.6).
- Leaving the market only after a 20% fall and a broken 10-month mean cut the deepest fall from -45% to -28% without lowering the
  return, but it did not help in 1974-1994 and it was not the judged account. Treat it as a lead for forward records.
- LightGBM scores move by up to 0.25 of a percentile rank when inputs are rounded to two decimals. Use exact inputs in a
  registered run, and do not read meaning into one name crossing a threshold.
- A current list was once built with a month-to-date index return two days old. Two names at the edge of the candidate group
  changed. The builder now recomputes it and stops when any index's last close is not the list's date.
- FOCUS_V1 closes 1995-2025 for this family: no other hurdles, counts, cash rules or learners on it.

## 2026-12-26 - The failed eight-stock rule gets a forward record, not another backtest (PAPER_FOCUS_V1)

Rules in `research/qqq_core/PAPER_FOCUS_V1.md`. The owner approved a watched Paper account after FOCUS_V1 failed. Target stays QQQ 100%.

- The private monthly file holds only the weakest opinion of each of the 150 candidates. The reviewed code decides the trades, so
  a list builder or a person cannot add or drop a name. A test runs sixteen months of random opinions through both the Paper
  account and the registered `focus.account` and requires the same money to nine decimals.
- One verdict, fixed before the first list: after the last session of December 2029, against QQQ plus one point a year and 95% of
  200 random accounts on the same lists. Three years cannot prove skill in an account that strays 14 points a year from QQQ.
- The models were taught in December 2025 because the library's returns end there. That differs from the registered yearly lesson
  and is written in the account's rules.

## 2026-12-26 - SYSTEM_V1: no core allocation passes one common yardstick

- Seven ways to hold the core were compared with QQQ on the same data, costs, tax and dates since 1973. None passed. The registered
  exposure ladder is the only one on watch: 14.8% against 13.1% a year, but behind QQQ after yearly tax and 84% likely to lead after 20 years
  (90% needed). Gold's help disappears if gold earns only what bills earn. Do not rerun with other weights.
- A stock account becomes eligible for real money only after 36 months, one point a year over QQQ and a t value of 1.0; checked each December.
  With one year and no t value, 83% of made-up accounts without skill would have received money at least once in 20 years; now 42%.
- `scoreboard.py` first read `month_end`, which `paper_copy.py` lines do not carry. Synthetic ledgers hid it; ledgers built by the real
  engines showed it. Try a reader of several ledgers on one real ledger of each kind.
- Review before the merge found four errors: a past proposal counted as money received, an account without its own verdict used room under
  the 30% cap, the foreign test restored every plan's weights monthly, and six input hashes were missing. Corrected foreign figures are in
  `results/system_v1_correction.json`; no verdict changed. When one plan runs through two simulators, test each one's trading dates.

## 2026-12-27 - The exposure ladder's lead was lost to yearly tax, not to the rule (PAPER_LADDER_V1)

- Seen years, not new evidence. After 22% tax on each year's gains the ladder trails QQQ since 1973 (12.3% against 12.5% a year). With
  one 9.9% tax at the end, as in a Korean ISA, it leads by 0.6 to 2.0 points from each of four starting dates. Judge a rule that
  trades often in the account it would really use.
- `paper_guard.py` now runs any plan of funds by state. The two accounts share the engine; a test pins the warning account's rules,
  because its ledger is refused if they change.
- A replay that opens in cash misses the first session's move. It was 0.2 points a year above the backtest over eleven years for that
  reason alone. Compare month by month before trusting or doubting a difference.

## 2026-12-27 - Smaller companies did not bring back the edge of learned stock picks (SMALLER_V1)

Registered in `research/qqq_core/prereg/SMALLER_V1.md`, result in `research/qqq_core/results/SMALLER_V1_RESULT.md`.
Target stays QQQ 100%.

- The ELITE_V1 model, moved to companies placed 501-2,000 by size, made 10.7% a year after cost over 1995-01 to 2025-11.
  All candidates together made 10.4%, random picks 10.4% and QQQ 14.9%. Skill t -0.07 against the registered 3.0.
- The choice period (1974-1994) had shown 30.0% against 17.8%, t 5.72. A large edge before 1995 says nothing about later
  years. The monthly rank correlation fell from 0.087 to 0.03-0.04, step by step, in small and large companies alike.
- What is left is avoiding bad stocks. The best fifth beats the average by 0.04-0.15 points a month since 2005, less than
  the cost of trading. Fewer names did worse: 40, 20 and 10 stocks made 10.7%, 10.0% and 7.3%.
- Before testing another signal on smaller companies, compare the candidates themselves with QQQ. Since 2010-07 they
  trail it by 8.5 points a year, more than any known signal adds. Insider buying was dropped for this reason, unrun.
- Do not register further stock rules built from published numeric signals on past data, whatever the size of company.

## 2026-12-27 - Combining strength, earnings, chart, insider trades and quality did not pass (COMBINED_V1)

Registered in `research/qqq_core/prereg/COMBINED_V1.md`, result in `research/qqq_core/results/COMBINED_V1_RESULT.md`. The user asked
for this combination, so it was run once after SMALLER_V1's rule against more tests of published signals. Target stays QQQ 100%.

- Russell 1000, five groups with equal weight, best 8 names, 2020-12-31 to 2026-12-18: the mean of the groups made 17.3% a year and
  the count of strong groups 11.6%, QQQ 14.7%, random picks 7.3%. In 2016-2020 they made 11.4% and 10.8% against 25.6%. The mean
  failed on its first half (-2.8 points); with 20 names it made 12.8%.
- The first run had said 10.8% for the mean. It used 10-Q figures from the day of the earnings release, before they were public, which
  the registration did not say. Correcting 7% of the earnings values moved the account by 6.5 points a year and the rank correlation
  by 0.001. An eight-name account cannot settle a question alone: read it with 20 names, the rank correlation and random blanks.
- State in the registration any value that is used before its filing day, and store the public day next to every measure. A ratio is
  public when its last input is: the first correction dated net income growth by net income and forgot the revenue it is divided by.
- Relative strength against QQQ and chart measures are the same thing (rank correlation 0.89). Subtracting one QQQ return from
  every stock never changes their order. Insider trades run against both (-0.2 to -0.3), so the parts cancel out.
- Insider trades and quality changed sign between the two periods. Do not pick the good groups from the table and test again.
- Averages of ranks need rounding before they are ranked again. Noise in the last digit split ties and moved the first run from
  11.1% to 10.8% a year. A second calculation written from the text found it.
- SEC insider data sets from 2026q2 on are under `/files/datastandardsinnovation/data/`, no longer `/files/structureddata/data/`.

## 2026-12-27 - A page of numbers hid the worst news about its best stock (PAPER_CHOSEN_V1)

- Judgement, not a tested rule: 65 companies were read, eight chosen, and a watched Paper account follows them. Target stays QQQ 100%.
- The stock with the highest score after reading prices, estimates, quarters and the earnings release lost ten points once its other
  filings were opened. What they held about how the company is run was not in the numbers. Open every 8-K, notice of late filing
  and the legal and controls sections since the last quarter before a score decides a weight.
- News search answers were often old or contradicted each other. Take facts for a score from the filing and use news only to find it.
- Write the rule for ties before reading. Six stocks tied for the last two places and the rule had to be added afterwards.
- `paper_focus.py` now runs any list of stocks and bills: a new account brings its own list check and trade. The registered account's
  tests did not change.

## 2026-12-27 - The stored 13F totals were wrong, and the first repair counted some managers twice

- `sec_fund_reports.py` added up original 13F reports only and took the value column as dollars. About 300 managers a quarter still
  report thousands, and in the June 2026 set one very large report had value and shares swapped, corrected by a restatement
  the same day. Shares were off by more than 5% for 792 of 938 large companies in June and for 11 in September.
- Test: value divided by shares against the quarter-end price from IWB's N-PORT. Within 5% for 70 of 938 names in June and 706 in
  September before, 938 of 938 in both after. A total without such a check against another source is not evidence.
- That check did not catch a double count: price is value over shares, so counting a manager twice leaves it unchanged. Two managers
  had ticked "new holdings" on an original report and were added as report and addition. Writing the code a second time and
  comparing the totals manager by manager found it. Compare quantities as well as ratios.
- A report in thousands and one with swapped columns look the same for stocks around $32. Check for thousands first.
- Corrected files end in `_v2`. The first files stay in the vault and must not be used.

## 2026-12-28 - A second slash in a Drive path sent daily results into whichever folder came first

- `Free Data Daily Update` and `Free Historical Data Backfill` set `BASE="gdrive:<folder>/"` and wrote to `"$BASE/research_runs/..."`.
  The upload step stayed green while its results went into unrelated folders (`paper_clean_v2` on 12-22, `paper_core` from 12-23).
- Cause, read in rclone's Drive backend: an empty path part is looked up without a name filter, and a folder's empty export name
  equals it, so the first folder in the listing matches. `gdrive:/x` is safe because outer slashes are trimmed; `folder//x` is not.
- Write `"${BASE}path"` when the root ends with a slash. `tests/workflow_artifact_smoke.py` checks every workflow.
- A folder found by name may be a stray. Research files were later uploaded into the stray `research_runs` in `paper_core`:
  check the parent before writing, and look inside a stray before removing it.
- `free_data_daily_update.yml` is pinned by hash for the managed A1 job (`code_pins` in its control, and `repeatable_producer_blobs`
  in `reconcile_a1_managed_close.py`). Any edit to it, even in another job, needs new pins at the next A1 renewal.

## 2026-12-28 - A judge for selection rules must reuse the ledger and must refuse to guess (SELECTION_GATE_V1)

- `research/qqq_core/selection_gate.py` checks a selection rule in five separate grades. Every account, the random ones too, runs
  through `tools/run_broker_ledger_replay.py`. The first draft had its own account calculation and was thrown away: two engines give
  two answers, and nobody can say which one failed.
- The first draft also carried the last price over missing days. That turns a missing price into a return of 0, makes an account look
  calmer and hides delisted names. A missing price now blocks the verdict, and long runs of unchanged closes are treated as filled data.
- The ledger marks a held name without a price at its last known price. Whoever reads its equity curve has to look for such days.
- A price that stops without a documented final payment is not a delisting return of 0 or -100%. It is unknown and blocks.
- Removing the best names is a stress test. Most concentrated accounts lose their lead that way, so the number only means something
  beside random accounts that lose their own best names too.
- `leader_capture_stats` in `tools/run_leader_lifecycle_audit.py` counts the labels WIN and GOOD_EXIT but not BIG_WIN, so the largest
  gains are left out. Not used here and not changed here.
- New information (estimate changes, industry shift, filings read by AI) has its own test for what it adds to the present score. It
  answers WAITING until the registered date and does not read the file before it.

## 2026-12-28 - The selection gate was merged before its automated review had finished

- The automated review of PR #974 started when the draft was marked ready and ended seven minutes after the merge, with eight
  correct findings. Required checks being green is not the end of a review: wait for the review of the exact head, then merge.
- Five findings were places where the code was looser than its own registered document: ended names averaged over all years instead of
  every year, only first purchases checked against the list, selling time looked at only after trades, record length counted from the
  calendar instead of the accounts, and cut dates that removed nothing counted as tests. Read a gate against its document line by line.
- A membership file can be clean and still say nothing about the names and dates being judged. Check coverage, not only quality.
- Dividing a benchmark curve by its first value removes the cost of buying it, so the candidate pays a cost the benchmark does not.
- A trial equal to the benchmark leaves differences of about 1e-17 instead of 0. The shared statistics then return a number that is
  only rounding. Treat such a series as undefined before testing it.
- No threshold changed. No rule had passed the gate before the correction.

## 2027-01-01 - Yahoo writes 0 for a past estimate it does not have (FORWARD_V1)

- In `epsTrend`, Yahoo sends 0, not null, for a day on which it has no estimate. `research/qqq_core/forward_v1.py` read that as a
  real 0, so the 90-day change became 2.0, the largest value the formula can give, and the name went to the top of that rank.
- In the weekly snapshots of 2026-12-23 and 2026-12-26 this hit 1 of 938 scored names each time. Seven or eight names carried such a
  zero; the rule of at least three analysts had already removed the others. The remaining 937 values are identical after the fix.
- A past value of 0 is now missing. Today's estimate of 0 is kept: no current estimate was 0 in either snapshot.
- Found after the first signal date, before any return was computed. Every signal is computed from stored snapshots in January 2030,
  so all months use the corrected code. The dated note is in `research/qqq_core/prereg/FORWARD_V1.md`.
- The old test used 0 against 0 as its "no change" case, so it protected the mistake. Look at the extreme values of a new vendor field
  before giving it a meaning; a value at the exact limit of a formula is a reason to read the raw record.
