# Learning data requirements v1 · M0 inventory · 2026-12-10

This draft describes required inputs and gaps. No training table, model, trading rule, account, scheduler or promotion changes. Use the [catalog](../data_system/catalog.json) for the machine contract and [measured evidence](learning_coverage_20261210.json) for counts and source hashes. Baseline commit `f349a2f1d529993aea358b5fccb81956170e9686`. [Intake and registered hashes](https://github.com/wscha231/r1000-quant-engine/issues/670#issuecomment-7589517828). The existing mission, operating gates and experiment registry remain authoritative.

## Data dictionary and inventory

Percentages are shares of reported equity value within each filing unless a different denominator is named. Each evidence key below resolves to a full SHA-256 in `input_sha256`. A dash means no eligible measurement, never a numeric zero. Where membership, point-in-time joins or rights are missing, weighted coverage is **BLOCKED** even when counts are available. Access classes refer to local project storage. Private inputs require documented rights for use, retention and training separately. Frequency is a requirement, with no new schedule.

| ID and family | Layers and purpose | Fields, types and units | Key | First usable time | Needed history | Measured scope and hash key | Gap | Preferred source and access | Cadence and delay | Gate | Status | Owner |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D1 Membership | L0 universe | issuer, security string, shares decimal, USD value decimal, source, form, industry | security, as-of, accession | First NYSE session after acceptance and verified release | Dec 2015 onward | 14 schedules, 13,900 rows, 13,742 candidate links. 29 N-PORT quarters, 29,361 positive equity rows. `s2`, `nport`, `map` | Dated ticker, class, industry and release review outstanding | SEC IWB proxy, derived aggregates public, linked rows private | Quarterly, actual acceptance | Dated identity ≥98% every quarter | PARTIAL | Main |
| D2 Prices | L0 L1 L2 L5 marks and returns | raw and adjusted OHLC USD decimal, volume shares int, split ratio, dividend USD | security, session, basis, vintage | Final bar plus receipt and applicable action version | Equities 2015, SIP 2016-01-04, ETFs 2013 | 1,231 hash-matched files, 1,227 with positive bars. Dec 2018 90.66471%, Mar 2019 91.02204%. `prices_manifest`, `s2` | Missing delisted quotes, 12 earlier quarters outside base archive, historical rights unverified | Yahoo research snapshot, approved Alpaca SIP only, private | Daily after finalization | ≥98% by equity value with both dated identity and usable prices on the same rows. Exact tradable sessions required | BLOCKED | Source |
| D3 Lifecycle | L0 L1 outcomes | type, reason, final session, proceeds USD, successor, ratio | security, event, revision | Announcement and effective time separately, realized settlement for labels | 2015 onward | 191/242 exit leads, 2 operating event rows. `exit_overlap`, `lifecycle` | Event leads lack verified proceeds or daily prices | SEC Form 25 and 8-K, exchange, existing corporate action archive, private joins | Event-driven, actual release | All relevant exits reviewed and settled | BLOCKED | Source |
| D4 Financials | L2 quality and growth | concept, value decimal, currency or unit, fiscal period, accession | issuer, period, concept, version | SEC acceptance and actual availability, revisions forward only | 2014 onward | 19,922 ZIP members, latest member date 2026-06-15. FSDS 44 filenames 2015Q2–2026Q1, last opened. `companyfacts`, `latest_fsds` | Member date cannot establish filing freshness. June snapshot, Q2–Q3 and warm-up completeness unverified | SEC companyfacts and FSDS, private archive, public aggregates | Upon filing and quarterly publication | Accepted accession, consistent units and prior-year comparison | PARTIAL | Main |
| D5 Earnings | L2 event clock | Item 2.02 bool, accepted UTC, verified release UTC | issuer, accession | Filing time for disclosure. Separate issuer proof for actual announcement | 2015 onward | 0 8-K rows in inspected 611,812-row index. `filing_index` | Index is dominated by insider forms. No claim about all SEC sources | SEC submissions and 8-K exhibits, public filings | Filing day, late filings next eligible session | Verified time and event type, no inferred release | BLOCKED | Main |
| D6 Insider | L2 flow | SEC code, owner, shares decimal, USD decimal, derivative flag | issuer, accession, transaction ID | Form 4 acceptance and receipt, never transaction date | 2015 onward | 223,116 rows, 1,395 issuer codes, May 2015–Dec 2026. `form4` | Coverage before May and security links unverified | SEC Forms 4 and 4/A, private normalized archive | On filing, variable lag | Clock, owner, amendment and trade-type checks | PARTIAL | Main |
| D7 Institutions | L2 crowding | shares, market value USD, class, amendment | manager, accession, security, quarter | Accepted disclosure and receipt, nominal 45-day delay is no timestamp | 2015 onward | 2026Q3 92,126 rows, filings 30/34, substantive 5/34 (14.71%). `13f_holdings`, `13f_receipt`, `13f_index`, `managers` | Mapped rows 3.68%, value 47.61% across inspected period | SEC 13F-HR and amendments, private identifiers | Quarterly at actual dissemination | ≥80% managers. Per filing ≥20% mapped rows and ≥50% mapped value | BLOCKED | Main |
| D8 Short interest | L2 positioning | short shares int, float shares, days to cover float | security, settlement, release | FINRA publication and receipt | 2015 onward | — No verified dated series in inspected inputs | Short volume cannot substitute for outstanding interest | [FINRA](https://www.finra.org/filing-reporting/regulatory-filing-systems/short-interest), rights review before retention | Twice monthly, actual release lag | Dated identity, float and publication | BLOCKED | Source |
| D9 Estimates | L2 prospective only | EPS USD, revenue USD, analysts int, snapshot timestamp | issuer, forecast period, vendor, vintage | First observed snapshot and entitlement | Desired 2015, forward only | 698/4,677 revision rows flagged, Jul 9–Oct 3 2026. `consensus` | No historical vintage panel, row share differs from issuer coverage | Existing permitted snapshots private. Licensed history needs separate decision | On receipt, unverified delay | Exclude from historical training | BLOCKED | Main |
| D10 Market and macro | L5 monitoring | series, value float, unit, vintage, publication UTC | series, observation, release | Actual publication, revision vintage and receipt | 2013 onward | 24 public series files, generation 49, 1,157 catalog entries, 0 linked executions. `commit`, `catalog`, `fred_*` | Missing execution, pack and report verification | FRED, ALFRED and primary sources, public government series and private restricted series | Per release calendar | Exact generation plus verified execution and reports. No timing model | BLOCKED | Main |
| D11 Exposure | L2 L4 concentration | SIC string, SPY beta, residual correlation float, theme enum | security, signal, ETF | Only labels and trailing returns known at cutoff | ETFs 2013, profiles 2015 | 1,157/1,161 SIC profiles. 12/20 theme files with positive bars. SPY and BIL present. `profiles`, `prices_manifest` | Static SIC has no historical effective dates, eight ETF histories missing | SEC and permitted ETF observations, private prices | Monthly, 126 sessions | Preserve all 20 in specification, apply registered window eligibility | PARTIAL | Main |
| D12 Costs and liquidity | L4 L6 implementation | daily turnover USD, spread bp, fee bp per side | security, session, cost version | Trailing data before order, realized costs after fill | 2015 onward | 2,261,093 positive close, adjusted close and volume observations across all files. `prices_manifest` | Split units, spreads and trading eligibility unverified | Existing licensed OHLCV, private | Daily, previous usable bar | Like-for-like units, positive volume, frozen costs | PARTIAL | Main |
| D13 Paper | L6 execution audit | side enum, shares int, fees USD, fill, rejection, cash USD, weights fractions | book, session, order, event | After accepted manifest and durable head | Authorized inception only | Both inspected manifest dates 2026-07-27. `main`, `concentrated` | Dates do not verify latest accepted heads or authorize replay | Existing private Run287 ledger | Each accepted session in order | Reconcile whole shares, cash, minimum order, unfilled reasons and costs | BLOCKED | Main |
| D14 Experiments | L6 decision | family, trial int, protocol hash, input hash, commit, verdict | family, experiment, revision | Freeze before results, append verdict separately | From first registration | 21 inventory and 21 exclusion entries. `run287_u0_experiment_inventory`, `run287_do_not_repeat_registry` | Historical registry count cannot establish THEME family trials | Existing registries, public summaries, private signals | Each proposal, before and after evaluation | Unique ID, cumulative count and frozen evidence, human review | PARTIAL | Main |

## Measurement and exclusions

Run from a clean checkout with Python 3.11+, pandas, pyarrow, pandas-market-calendars and repository dependencies. Supply the local mounted research root, extracted 2026-12-09 snapshot price directory and its corresponding handoff file manifest. The snapshot tar SHA-256 is `2d4bc09525d0268f3729da5d949e7c8b8aa99491ffc0b7adbfdbfd088dbbb46d`. No keys or provider calls are needed.

```text
python tools/measure_learning_coverage.py --drive <private-root> --prices <prices_yahoo> --manifest <manifest_prices_yahoo.csv>
python tests/learning_data_catalog_smoke.py
```

The default command reopens the pinned companyfacts ZIP. The corrected revision reused only its member count and latest member date via `--prior-report <prior_m0.json>`. Export `docs/learning_coverage_20261210.json` from commit `9a6902772d6a1ef9a62fb7f273b3f8c55084f6c0` as UTF-8 without BOM. Its LF SHA-256 must be `41a2566a710de730a0c516ce20f79be66518cc22272a92323adb4a606db2ec9f`. A6 reproduced that inventory from the archive. The repeat used the previous inventory after a disk-space failure and a rate-limited copy. This option does not verify a new archive or demonstrate current freshness.

The script prints only counts, dates, percentages and hashes. Compare parsed JSON with the [frozen report](learning_coverage_20261210.json). If a required file is inaccessible, stop and record BLOCKED. Never overwrite the frozen evidence on failure. Git text and the script use LF-normalized SHA-256, private and compressed inputs use exact bytes. Keep the repository outside the private mount. A new generation requires a new report. The report is the catalog's evidence target. Family measurement keys select fields in it. A null measurement means unverified, including sources outside this intake. V1 status and clock strings remain as legacy metadata only. Consumers requiring the v1 schema must explicitly migrate.

- For early quarters the arrays give equity count, candidate weight percent and exact-day price-proxy percent. Null denotes no base history. For N-PORT they give count and legacy map weight, then a separate session, price-compatible count and weight. Compare reported USD value divided by shares with the as-traded price reconstructed from split factors, within ±2%. The denominator includes unmapped equity. Do not add candidate weight and price coverage. Price matches with retrospective symbols or reconstructed splits cannot authorize point-in-time use.
- The March 2019 schedule is usable from June 10. Retain its actual observation date until the September filing is usable, exclude synthetic June entries, and report staleness. September acceptance was November 25 at 15:32:52 ET, so the next-session rule starts November 26. Enforce lifecycle exits during the gap. The 2019-06 issuer download returned 2026 data and is excluded.
- The 243-candidate list overlaps later equity filings in 179 cases. The master map has 150 without prices, 27 mismatches and two partial among those. The union with master no-price and mismatch keys is 463 research leads. No collection authorization follows. The 242 lifecycle targets use a different denominator. No consumer cache replaces Source receipts.
- The latest inspected commit from [run 48411003610](https://github.com/wscha231/r1000-quant-engine/actions/runs/48411003610) survived cancellation. A later [skipped workflow](https://github.com/wscha231/r1000-quant-engine/actions/runs/48462744504) provided no successful execution. The script checks the pinned commit, catalog and execution matches only. Do not consume a dataset without the [full reader checks](RESEARCH_DATA_ACCESS.md).

## Proposed training tables and point-in-time tests

Both tables use a versioned security key, a UTC signal timestamp, a universe snapshot SHA-256 and a recipe version as the primary key. Record exchange calendar version, currency, source revision, source hash, public time, received time, available time and per-field missing reason. Use timezone-aware datetime types. No rows are built by this proposal.

**feature_panel.** For each key, select the latest effective version available by the month-end decision after the official close. Keep the version selected for each field. Store nullable floats for D2 momentum (12–1, 6–1, 3 months), 52-week high distance and volatility, D12 trailing dollar volume, D4 profitability, accruals, year-on-year growth and leverage, D5 days since verified disclosure and post-event return known by cutoff, D6 net open-market buying, D7 disclosed ownership concentration, D8 short interest ratio and D11 beta and residual correlation. Store D11 theme as a category. D9 and D10 are excluded. Mark unavailable inputs null with a reason. No future fills, zero substitution or current classification backfill. Fit any imputation and scaling on the training fold alone.

**label_panel.** Store entry and exit sessions, return including distributions and settlement, cohort mean, y_rel (decimal excess over the same entry cohort's equal-weight mean), within-month percentile rank, y_dd (nullable boolean), each horizon's maturity timestamp, lifecycle disposition and label evidence hash. Enter at the next NYSE close after the signal and exit at the corresponding close after the next month-end signal. Use the original cohort, including exits. For y_dd require the execution close and the next 63 completed NYSE closes. Test each close against 0.80 times the running peak, including entry. Only a strict breach counts. Missing paths stay null until all observations are available. A one-month label cannot mature the 63-day target. Settle reviewed cash and stock mergers per the lifecycle contract. Unresolved exits block the affected cohort. Last-quote liquidation and an additional 30% bankruptcy loss are separate hypothetical scenarios, never observed proceeds.

**Required rejection tests.** Each fixture must fail before panel publication if any check fails.

1. For every selected version require verified timezone and rights, effective identity, and `max(public_at, received_at, embargo_end, policy_release_at) <= available_at <= signal_at` for all applicable clocks. Absent required times fail. Vintage reconstructions need separately reviewed evidence, never a backdated receipt.
2. Reject acceptance after cutoff, amendments before their own release, missing session clocks, duplicate keys, reused tickers, ambiguous classes, stale bars, nonpositive volume and conflicting corporate actions. After-hours disclosures move to the next eligible session. Preserve any stricter filing-specific delay.
3. Calculate membership-weighted dated identity and usable quote coverage independently each quarter. Require the same-row intersection to reach at least 98% of all common-equity value, no missing required sessions and no survivor-only denominator. Hold all 2017–2019 performance if any required quarter fails.
4. Require signal before entry, freeze decisions before fills, and require label maturity and all outcomes available before fitting. Purge overlapping label windows, apply at least one calendar month of embargo, and prevent overlapping 63-day targets from leaking across folds. Reject any label column in features. Separate simulation outcomes from signal inputs.
5. Treat 2017–2019 as the historical extension for the frozen THEME protocol. Once used for initial challenger training, it cannot also serve as that model's independent test. A later challenger can train on 2017–2019 and evaluate walk-forward on 2020–2026. The latter interval has already been inspected by people. Freeze settings first and require forward confirmation. Record every trial and keep any new validation period separate.

## Recovery order and decisions

1. Source first checks the eight-name scope, historical IDs, the stop switch and a signed, deployed one-use control. A trial must stop after reporting. The acceptance threshold is six of eight. Do not infer success from unexecuted checks.
2. Reconcile dated identities, original bars, verified exits and the 20 fixed ETF histories. Resolve financial freshness and 13F security mapping before expanding model inputs. Then review event clocks, short interest and forward-only estimates.
3. THEME uses 126 sessions, at least 120 valid ETF returns and 100 common observations, residual correlation threshold 0.30, solo fallback and registration order for ties. The caps are 6 of 20 and 3 of 8. No ETF substitution. Primary s25 applies 25 bp stocks and 3 bp ETFs per side. Keep all25 and the historical 10 bp comparison separate. No evaluation here.
4. OWNER decisions remain separate for S0 control and window, any S3 scope expansion, new hosts, storage, entitlements, paid data and Paper inception. CIO sets Control ER v0 priority and resolves label definitions, the proposed BIL defense change versus frozen STOP, and any future promotion policy. This draft changes none of them. No live orders, training, backtest, Fullrun, automatic merge or promotion.

## 2026-12-10

### 23:48 KST - learning-input-inventory-v2

- scope: Measure archived research inputs and define M0 eligibility without running a model.
- files:
  - `data_system/catalog.json` ->preserve dataset IDs and add evidence metadata
  - `docs/LEARNING_DATA_REQUIREMENTS_V1.md` ->define D1 through D14 and temporal rejection cases
  - `docs/learning_coverage_20261210.json` ->freeze aggregate evidence
  - `tools/measure_learning_coverage.py` ->read existing archives without provider calls
  - `tools/run_pr_validation.py` ->register the smoke check
  - `tests/learning_data_catalog_smoke.py` ->verify hashes and quarter integrity
  - `docs/AGENT_SHARED_LESSONS_LEDGER.md` ->distinguish filings from usable holdings
- symbols_added:
  - `measure(drive, prices, manifest)`, `digest(data)`, `read(label, path)`, `table(label, path, **kwargs)`, `parquet(label, path, columns=None)`, `checked(label, path, expected)`, `pack(label, filename, expected, member)` ->measure the inventory
  - `normalized_sha(path)`, `LearningCatalogTest`, `test_evidence(self)`, `test_quarters(self)` ->validate the snapshot
- symbols_changed:
  - none
- config_fields_added:
  - `layer: list[str] = []`, `pit_rule: str = required`, `history_from: date | null = null` ->scope and clocks
  - `coverage_gate: str = required`, `coverage_measured: str | null = null`, `coverage_evidence_sha256: str = required`, `status: str = BLOCKED` ->inventory diagnostics
  - `purpose: str = INVENTORY_ONLY`, `eligible_for_training: bool = false`, `coverage_evidence: str = required`, `learning_requirements: list = []` ->scope the evidence
  - `requirement: str = required`, `legacy_status: str | null = null`, `legacy_pit_rule: str | null = null` ->retain source history
- breaking_changes:
  - Consumers pinned to catalog v1 must migrate. Prior descriptions are in legacy fields.
- outputs:
  - `docs/learning_coverage_20261210.json` ->aggregate measurements and evidence digests only
- validation:
  - python tests/learning_data_catalog_smoke.py passed
  - python tests/data_catalog_smoke.py passed
  - python tests/data_coverage_gate_smoke.py passed
- risks_or_notes:
  - The U0 audit pins the root CHANGELOG blob. This dated entry lives in the owning contract.
  - Retrospective identity diagnostics have no training or portfolio authority.

### 23:56 KST - preserve-audit-inputs-and-check-filing-versions

- scope: Reject multiple versions of a quarterly schedule before any row filtering.
- files:
  - `tools/measure_learning_coverage.py` ->require one original accession and clock per quarter
  - `tests/learning_data_catalog_smoke.py` ->exercise mixed filings and late clocks
  - `docs/learning_coverage_20261210.json`, `data_system/catalog.json` ->refresh evidence digests
  - `docs/AGENT_SHARED_LESSONS_LEDGER.md`, `docs/LEARNING_DATA_REQUIREMENTS_V1.md` ->record the audit constraint
- symbols_added:
  - `check_vintages(rows)` ->reject empty, late and mixed filings
  - `bulk_inventory(path, prior_report=None)`, `LearningCatalogTest.test_unrecognized_inventory(self)` ->bind the archive generation and reject changed evidence
  - `LearningCatalogTest.test_reject_mixed_or_unavailable_filings(self)` ->exercise rejection paths
- symbols_changed:
  - `measure(drive, prices, manifest, prior_report=None)` ->check filing versions and allow explicit reuse of the pinned bulk inventory
- config_fields_added:
  - none
- breaking_changes:
  - none
- outputs:
  - `docs/learning_coverage_20261210.json` ->same measurements with updated script digest
- validation:
  - python tests/learning_data_catalog_smoke.py
- risks_or_notes:
  - Resolve amendments in a separate reviewed release. This inventory refuses to splice them.

## 2026-12-11

### 00:13 KST - bind-catalog-regression-to-existing-proof

- scope: Run all inventory checks under the existing data catalog entrypoint.
- files:
  - `tests/data_catalog_smoke.py`, `tests/learning_data_catalog_smoke.py` ->run the child suite and support intentionally sparse CI
  - `tools/manual_foundation.py`, `tests/manual_foundation_smoke.py` ->bind programs and inputs
  - `docs/AGENT_SHARED_LESSONS_LEDGER.md`, `docs/LEARNING_DATA_REQUIREMENTS_V1.md` ->record the failure and recovery
- symbols_added:
  - `read_catalog()` ->read the committed catalog only for an omitted skip-worktree entry
- symbols_changed:
  - `main()`, `LearningCatalogTest.test_evidence(self)` ->propagate child failures and check the fixed evidence path
  - `A6_FIXED_PROOF_INPUTS`, `A6_FIXED_PROOF_PROGRAMS` ->bind the two JSON files, child suite and helper
  - `ManualTests.test_a6_requires_actual_registered_programs_and_combined_imports(self)`, `ManualTests.test_each_registered_a6_program_byte_change_refuses_old_packet(self)` ->verify pins and mutation rejection
- config_fields_added:
  - none
- breaking_changes:
  - Reissue A6 packets for the changed proof dependencies.
- outputs:
  - none
- validation:
  - python tests/data_catalog_smoke.py passed including the four M0 cases
  - python tests/data_coverage_gate_smoke.py passed
- risks_or_notes:
  - Keep the original 247 runner entries. Missing local files in ordinary checkouts must fail.

### 00:22 KST - verify-effective-sparse-rules

- scope: Reject stale skip-worktree flags outside genuine sparse omissions.
- files:
  - `tests/learning_data_catalog_smoke.py`, `docs/AGENT_SHARED_LESSONS_LEDGER.md`, `docs/LEARNING_DATA_REQUIREMENTS_V1.md` ->guard the catalog fallback
- symbols_added:
  - `LearningCatalogTest.test_skip_flag_alone_does_not_authorize_fallback(self)` ->cover inactive rules, included paths, changed index and genuine omission
- symbols_changed:
  - `read_catalog(root=ROOT)` ->require active sparse exclusion and an index matching HEAD
- config_fields_added:
  - none
- breaking_changes:
  - Omitted catalogs need Git with sparse-checkout check-rules support.
- outputs:
  - none
- validation:
  - python tests/data_catalog_smoke.py
- risks_or_notes:
  - Unsupported Git versions must fail closed or use a complete checkout.
