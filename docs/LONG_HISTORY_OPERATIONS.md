# Long financial and macro history — operations

Tracking: #419. Scope: US-listed securities including ADRs; international macro
series describe their economic exposures, not an authorization to buy non-US stocks.
Current implementation is RESEARCH_ONLY. No targets, accounts, orders or model
promotion are changed. Full portfolio backtest has not run.

The declared collector sparse checkout explicitly runs
`tests/macro_technical_evidence_smoke.py --portable`: the original Source-only
cases. The registered PR command without that flag runs all A4 extensions and
refuses missing dependencies. Neither mode authenticates current source rights,
historical PIT, A3 expected returns or an A5 proposal. Workflow/test changes
still invalidate older AUTO code pins and require the existing owner review.

## Verified prior work

PR #413 source b6897123b9dfcde5d102cbc1b31800f50b3cc39c was rerun after the
user replaced Google OAuth credentials. Run 34644613851 attempt 2, job
103515382907 succeeded on 2026-09-12 at 07:04 UTC. It verified real Drive
publication, clean restore, reproduction of 336 comparisons, and a subsequent
complete collect/evaluate/store cycle. The final macro checkpoint was
81c81a347929d362f2426a26726d3f53680b9194acce85f7e4676386c6961a39;
manifest a29c5ae1c10202f4817a0faa0bffa058614450f5092d391635ffb767ea9b3368.
Artifact 10294141317, ZIP SHA256
6b089b2e81ef55504219f95964189d0783b35f66e149361eb47ddc1011c7b7a7.
This proves that small existing macro lifecycle, not the new expanded archive.

## Data contracts

| Data | Request | Preservation / interpretation |
|---|---|---|
| SEC companyfacts | Every mapped issuer in the existing 1,118-security cohort, period ends from 2016-01-01 | Original JSON, all available concepts in us-gaap/ifrs-full/dei, units, start/end, fiscal labels, filing dates, accessions and amendments. No latest-filing deduplication across versions. |
| FRED | All 30 registered series, from 1996-01-01 | Current/revised history; actual first and last nonmissing observation retained. Not historical release evidence. |
| ALFRED | 12 registered macro series, from 1996-01-01 | Every returned vintage interval, including withdrawals. Date-level availability after that New York date ends; not an intraday timestamp. |
| World Bank | US, China, Japan, Korea, euro area; annual GDP growth, inflation, population and age-65+ share | 20 country/indicator combinations, from 1996. Current vintage and annual frequency remain explicit. |
| Existing index study | Same 12 current inputs + 3 ALFRED series used by #413 | Recomputed from verified Drive bytes; original 336-comparison family, 1/5/10/21/63/126/252 sessions. Report-only, zero selector weight. |

SEC structured facts are not a complete copy of all financial statement notes,
segments, custom dimensions, historical estimates or filings. Presence in ten
calendar years does not prove forty complete quarters or three complete statements.
Quarterly flows and year-to-date flows must not be summed blindly. Currency and
ADR share units are preserved, not silently converted. Missing statements and
unmapped securities remain reported.

The initial cohort is the existing whole-universe result from run 34541821739,
artifact `us-research-results-34541821739-1`, source file SHA256
4e1eb090f8137395603228dbc55c35907307ad6d049ec778f2722d1cbb87f4b4.
It is a current 1,118-security research cohort, not every US listing and not a
historical Russell membership archive. Its original bytes are archived on the
first successful run; subsequent runs restore it from Drive, avoiding dependency
on expired Actions artifacts. Updating universe membership requires a new pinned
cohort version; the workflow does not silently replace it with a watchlist.

Provider references:
- https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- https://fred.stlouisfed.org/docs/api/fred/series_observations.html
- https://datahelpdesk.worldbank.org/knowledgebase/articles/898581-api-basic-call-structures

## Durable structure and recovery

Existing configured Drive base:
`r1000_top30_institutional/research/macro_technical_evidence/v1/scheduled/long-history-v1/`.
A configured root-folder ID omits the base folder name, following the existing
validated transport. This subtree is independent of PR413's small macro checkpoint,
paper_archive and accepted ledgers. Sharing permissions are preserved.

- `packs/<sha256>`: bounded immutable ZIP packs of gzip-compressed raw and
  normalized JSONL objects. Batch packing reduces Drive requests.
- `catalogs/<sha256>`: dataset coverage, retrieval metadata, source object/pack
  mapping, config hash, source commit, source status and missing reasons.
- `commits/<sha256>`: append-only parent/catalog chain. Forks, stale writers,
  corrupt catalogs or missing dependencies fail closed.
- `reports/<sha256>`: immutable quality, period-effect and engine-context JSON.
- `executions/<sha256>`: binds reports and actual consumer result to a catalog.

The current catalog references prior versions plus changes. Old catalog/pack
objects are never deleted or overwritten. Only new object bytes are uploaded;
SEC conditional GET is used where the provider supplies validators. Macro history
is re-polled to catch revisions, with content deduplication on storage. This is
incremental storage, not a claim that every provider offers incremental APIs.
SEC source validators are independent of the extraction-code fingerprint and date
window when a retained Companyfacts original is available. A parser/form/coverage
or start-window change still forces re-extraction, but a provider304 replays the
hash-verified retained body rather than requiring the whole body again. Its
original `retrieved_at` is preserved; `source_checked_at` and
`source_validation=HTTP_304_REEXTRACTED` record the new freshness check separately.
The existing mapping request and Companyfacts conditional request still occur.
`provider_body_downloaded=false` does not mean zero provider requests. A corrupt,
missing or mismatched referenced body blocks the issuer without a full-GET fallback.
Current issuer metrics
use only the current CIK mapping. A prior official mapping may retain
historical collection identity with `lifecycle_review_required=true`, but it never
proves current eligibility. New catalogs name and hash the cohort and SEC mapping
source objects by role. The verified mapping source list persists across cycles;
the first migration checks prior catalogs in the hash-verified chain. Missing or
invalid persisted mapping objects stop collection before a replacement catalog
can be published. A current
CIK that differs from a prior CIK collects both issuer archives, records the
older one as history-retained, and requires lifecycle review. Multiple distinct
prior CIKs are retained for evidence even if the ticker later disappears from
the current mapping or the current mapping has multiple CIKs. Those cases
record an explicit ambiguous identity blocker;
none certify the ticker's historical identity. A legacy
positional mapping is admitted only for exact reviewed producer SHAs after both
source roles pass content validation. Workflow cohort restore uses the same reader.
FRED missing observations retain both counts and dates, including omitted `.` rows.

Every new pack is downloaded and hashed before catalog publication. The consumer
then starts with an empty local cache and reads the published catalog. It builds a
reproducible SQLite macro cache and reruns the existing study. Local cache loss is
recoverable. Access to a prior catalog is possible by its immutable hash. Pack
hashes are checked whenever consumed. Provider authenticity and permanent Drive
retention are not guaranteed by hashes.

A failed source is `BLOCKED` or `STALE_RETAINED`; the latter retains its prior bytes
but the standard consumer refuses it. A partial catalog may persist valid collected
sources to avoid losing them, but the workflow exits nonzero and diagnostics remain
PARTIAL. A committed catalog without an execution receipt proves storage only,
not completed analysis. Never label it a successful full data/analysis cycle.
If Companyfacts returns 404 for a verified CIK, the collector checks the same
official SEC submissions identity. Verified submissions bytes are archived as
`COVERAGE_GAP` with issuer-filing or entity-role classification, never as zero
facts. `PARTIAL_COVERAGE` also exits nonzero; neither gap nor history-retained
identity can make selector or historical-PIT evidence green.
Internal rolling-price recovery may read hash-verified normalized bytes from
`STALE_RETAINED`, but ordinary consumers still reject that state. A successful
provider response is required before the reconstructed dataset is `COLLECTED`.

## Execution

`long_history_research.yml` applies `durable-long-history-single-writer` only to
the producer job, with `cancel-in-progress: false`. There is no workflow-level
concurrency group: a skipped code push never joins the producer's pending queue.
The initial pilot used a temporary feature-branch trigger. The final workflow
runs with secrets only on master through schedule or workflow_dispatch. A
code push does not start provider collection or access Drive. Scheduled runs
are configured for 06:37 UTC Tuesday–Saturday (after US Monday–Friday closes).
A workflow_dispatch follows the same restore/compare/append path. It never reruns
paper-account processing. A schedule in an unmerged PR is not active operation.

The public history card queries the latest 30 schedule runs and latest 30 manual
runs separately, excludes explicit skipped conclusions, then uses the existing
trusted repository/master/workflow selector. Code pushes, including successful
workflows with a skipped producer, are not collection evidence and cannot crowd
out the first page of real producers. The latest actual failure, cancellation or
queued/running producer remains visible rather than falling back to old success.
A Pages refresh after a skipped workflow can still occur; it does not supply new
history evidence or authorize collection. A workflow success remains
`WORKFLOW_SUCCESS_DATA_UNVERIFIED`, never verified Drive/data completion.

Exact runtime dependencies and rclone binary checksum are pinned in the workflow.
Credentials exist only in temporary configuration, never source/pack/reports; the
config is removed even on failure. FRED uses its existing GitHub Secret. No new
paid provider is introduced. Resource cost and actual bytes are reported by runs.

Local API: `Lake(transport, workspace)`, `get_records(dataset_key)`,
`materialize(lake, sqlite_path, dataset_keys, cutoff)`. The SQL cache stores vintage
rows, not a magically PIT-safe feature panel. A historical cutoff against current
revised macro inputs is rejected. SEC filed-date filters remain uncertified PIT.
Engine consumers must pin catalog + execution hashes, read quality/freshness and
honor `eligible_for_selector=false` / zero weights.

### Offline SEC re-extraction from retained originals

`reextract_retained_sec(lake, cik, start, through)` prepares a research view from
the existing Lake's one Companyfacts original. It performs no provider requests,
catalog mutation, object publication or freshness check. Source status must be
`COLLECTED` or `UNCHANGED`; the exact original hash and issuer are rechecked even
for an uncommitted local object. The output preserves `original_retrieved_at`,
`original_checked_at` and `original_through`.

```python
from tools.long_history_lake import reextract_retained_sec

# lake is an existing verified Lake, e.g. the Reader's pinned_lake result.
view = reextract_retained_sec(lake, "0000000001", "2014-01-01", "2026-09-12")
# Inspect view["coverage"], view["records"] and the original-source hashes.
# view["provider_requests"] == 0; view["source_freshness_checked"] is False.
```

A wider historical start may reveal older facts already present in the original
whole-company response. No facts in a requested range remain a coverage gap, not
zero-valued observations. The requested end must not exceed the retained source's
checked `through`; extending that end requires the normal source-refresh path.
Stale/blocked source state, broken original references or invalid clocks stop this
offline operation. Clocks require valid explicit UTC offsets and the original
retrieval must not follow its check; a 304 re-extraction additionally requires both
original clocks to be at or before the new source check. It does not create a new
catalog generation, renew an expired request, certify historical PIT or permit
current investment use. Current refresh
and immutable publication continue through the existing collector and writer.

## Remaining research scope

This data foundation does not complete conditional/nonlinear macro causality,
sector/company exposure models, total-return 30-year equity history, tax/Treasury
flow decomposition, exact release-time archives, surprise-vs-consensus histories,
forecast calibration at 6/12 months, or historical universe/lifecycle recovery.
These require distinct evidence and experiments. A frozen initial universe must
be refreshed under a versioned cohort contract to admit future listings.

[PROJECT_HANDOFF]
- Basis: 2026-09-12; master e89e87e722c67b32e56c2dd86969502c8e952676.
- Fact: original PR413 real remote lifecycle recovered; 56 offline regressions
  (14 source, 16 checkpoint/cycle, 26 new history) pass locally.
- Local environment caveat: pandas_market_calendars is unavailable, so the
  registered integration suite must run in the pinned GitHub runtime.
- Change: scoped source reuse, partitioned long-history ingestion and consumer.
- New expanded real collection, remote result and scheduled liveness: inspect the
  linked current PR/run; code presence is not evidence of completion.
- Stop: source/hash/identity/chain failure; stale datasets cannot feed active signals.
- Decision: no alpha activation, live/paper order, ledger migration or fullrun.

Initial expanded catalog: `5e9d7db95c9fcf01e508d5d0f8179e498dd306c9f09de87842553fd9285a6722`,
commit `fc6d4b070b4f813a4b1fd03c55cdb556da06d15b7fd11249284eb8b0885e6415`.
Directly downloaded catalog SHA256 matches. Run34680321989 archived27 packs,
503,129,850bytes,15,173,078financial fact rows from1,104successful issuers;
962have observations in at least10calendar years. HOLX lacks a current CIK match;
CIKs1103838and1569650returned404; ALFRED/NFCI was blocked with a generic error.
This is PARTIAL coverage, not a complete10-year three-statement panel.30current
FRED series,11ALFRED archives and20World Bank combinations were collected.
SP500 begins2016-09-12; BAMLH0A0HYM2 begins2023-09-12 despite the1996request.
Storage commit is established; inspect execution receipts for consumer completion.
Transient FRED transport/429/5xx failures now retry at most3times; contract failures
do not retry. Fixed HTTP/transport codes never include credential-bearing URLs.

### Fixed transport error visibility (2026-10-30)

History error sanitization preserves the existing
`research_transport_failed:<verb>:exit_<status>:<category>` formatter output only
after strict validation against the formatter's shared verb/category definitions,
canonical signed/unsigned32-bit process status and the existing90-character bound.
Arbitrary colon-bearing messages, prefix/suffix lookalikes, paths, headers and
unbounded text still become `SOURCE_OR_CONTRACT_ERROR`. Existing HTTPError,
TimeoutError/OSError handling and the legacy alphanumeric contract-code fallback
are unchanged; that legacy fallback is not a general secret detector.

This corrects diagnostic category loss, not transport execution or recovery.
Classification precedence, calls, retry/backoff, timeouts and hash/readback checks
are unchanged. Run40883804681's earlier successful dependency restore and its
later separate-process restore failure are distinct observations. A later
generic failure does not prove permanent deletion/corruption, quota exhaustion
or the actual transport category. No new remote read or retry is authorized here.

## Proposed restore integrity hardening — 2026-09-12

Prepared as an offline review patch against PR420 cdc7be2ea5d4120d7c2c231d1b938560ebe1622c.
This note does not establish repository publication or a new successful Drive run.

Restore validates remote pack bytes and referenced member hashes for the union
of locations in every catalog in the chain. A valid tip cannot conceal loss of
superseded data. Each unique pack is read once per restore call; local disk and
memory caches do not substitute for a remote check. Publication repeats restore
checks, so a 304 response cannot authorize reuse after remote data disappears.

Push path filters cover all source, registry and test files in this workflow's
sparse checkout. The default-branch and global single-writer restrictions remain.

Cost: this conservative patch verifies the whole retained pack inventory on each
restore. The existing workflow has six restore calls per unchanged-data cycle
(cohort restore, collector construction, three publication checks and clean
consumer construction). At the measured 503,129,850-byte inventory that is about
3.02 GB of pack reads, before consumer reads and any new pack readbacks. This is
a calculation, not an observed network benchmark. Real runtime/bytes must be
measured before treating the scheduled design as sustainable. Do not optimize
this by allowing a warm local cache to conceal deleted or corrupt remote packs.

### Commit and catalog reads — 2026-12-12

Each legacy Drive restore lists commits and checks unique catalog availability.
Immutable metadata is copied in fresh groups of up to four using the bounded
pack staging primitive, with separate commit and catalog directories. A restore
checks every SHA and the complete parent chain, generation, research flags and
pack dependencies. An invalid stage fails the restore without a cache fallback.
Hybrid transport keeps single-object reads and existing budget reservations.
Transport implementations without this capability still use single reads.
Catalog visibility, NOT_FOUND and RATE_LIMIT share one seven-attempt listing
budget per restore. Each immutable metadata copy group has a separate limit
of seven attempts for explicit NOT_FOUND or RATE_LIMIT failures.
Each copy attempt uses a new empty stage. Never retry a malformed or partial
stage, a hash mismatch, ambiguity, or cancellation. Pack retries are unchanged.
At 51 generations this means 26 metadata copy groups plus the additional
catalog inventory instead of 102 separate object reads. This count excludes
the commit inventory and pack transfers. It does not measure API requests or
guarantee a runtime. No scheduler, runtime limit or recovery authorization changes.

### Fresh verified pack batches — 2026-11-01

Pack dependency restores use fresh, disposable staging for at most four named
SHA256 packs per copy, with an 80 MiB transfer ceiling. The existing rclone
copy/files-from-raw/immutable/checksum path uses transfers=4, checkers=4 and the
unchanged TPS=2, timeout, retry and fixed error grammar. A fresh remote inventory
must contain every referenced pack before copying. The stage must contain exactly
the requested regular, nonempty files, each at most 20 MiB; pack SHA256, ZIP member
inventory, referenced-member CRC and member hashes still pass before acceptance.
Missing, extra, partial, symlink, oversized or corrupt results fail closed. A
failed copy never falls back to a cache or a second transfer path.

All six restore boundaries remain independent, including publication rechecks
and the clean consumer. Staging is removed on success, failure and cancellation;
cleanup errors cannot replace the original cancellation. No dependency batch
seeds the disk cache. Only the regular legacy clean consumer retains up to
64 MiB of verified macro object bytes in memory for that instance after a
successful restore, including historical source dependencies used by the study.
Each hit rechecks the object digest. Misses use the usual
pack reader. Ordinary legacy completion tracks the packs read by SQL and
the study, including historical lineage. Before writing any durable report
or execution receipt, CONSUMER_PACK_RECHECK verifies each distinct consumed
pack once using fresh remote bytes and checks consumed member hashes. Any
failure stops publication, including for a partial study. Recovery and hybrid
completion keep their existing boundaries.
Execution receipt validation, retained
generation chains, SEC extraction identity, the scheduler and 120-minute workflow
limit are unchanged. Custom transports without the batch capability retain the
existing sequential verification path.

PACK_BATCH_READ phase observations distinguish the full reserved ceiling, actual
Python subprocess attempts and local staged bytes, including partial failure.
Staged bytes are a bounded lower bound if inspection is incomplete; they are
neither socket transfer nor billable Drive requests. Backend request and wire-byte
costs remain unknown, rclone internal retries are not new Python attempts, and
failure never makes an attempted transfer free or refunds a campaign budget.
This changes process grouping, not the bytes that integrity verification requires.
Offline regressions are not evidence of measured speedup, reduced network bytes,
a completed history execution, or a guarantee that a real run fits 120 minutes.

The four named downloads may finish in any order inside the same fresh stage.
The 80M/HARD rclone setting and the validated 80 MiB staged-file limit remain.
Concurrent buffers and internal retries make actual wire bytes a separate,
unmeasured quantity. `wire_bytes` stays unknown, including on partial failure.


## Prepared phase diagnostics — 2026-10-29 (not deployed)

This separate H1 proposal adds LONG_HISTORY_PHASE progress around the existing
restore, per-object hash read, publication checkpoints and post-publication
consumer/study/report/execution steps. BEGIN/END share a process-local phase ID;
ERROR records an interrupted operation without copying exception text. A final
BEGIN with no terminal record means outcome unknown, never completed. Monotonic
elapsed milliseconds and allowlisted nonnegative integer counts are observations;
application_bytes counts returned/written application bodies, not measured socket
transfer, Drive billable requests, or a numeric execution budget.

Only fixed stage names, counts and syntactically verified commit/catalog hashes
are emitted. Paths, object IDs, provider URLs, credentials and exception bodies
are excluded. Existing PACK_VERIFIED and final LONG_HISTORY_SUMMARY remain.
Progress never substitutes for hash verification, a durable execution receipt,
matching generation, consumer readback, quality or Source/PIT admission.

The three observed history jobs reached the unchanged 120-minute limit. g29's
commit creation clock was 183.599 seconds before its origin job cancellation;
that is not measured remote-write/ACK completion. The precise slow inner call
is unproven. This patch does not reduce the six restores, skip any remote check,
increase timeout, retry a job, collect data, or recover/publish a receipt.
Retain BEGIN/END/error evidence in existing Actions logs and the existing always
diagnostic upload route; no new accepted ledger or scheduler is introduced.
Actual exact-g29 recovery remains a separate bounded, independently reviewed
execution contract with distinct recovery provenance and original failure kept.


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

For the fixed g29 chain, Root's 2026-10-29 metadata-only inventory declares
57 packs /4,246 members and864,629,649 logical pack bytes. Six identical full
restores project5,187,777,894 pack bytes. This replaces neither the dated
503MB observation above nor a measured current network cost. Pack content/CRC
was not read by that inventory; exact consumer/runtime and failed-retry cost
remain separate evidence. Inventory SHA256:
`b7410ead0691c3bbc99686e5811298e051780a6ecc4f311e152094259ca8a635`.
The product regression includes real POSIX timer delivery from inside a fake
log sink; current-head Linux CI must execute it. Native Windows retains an
explicit platform skip and never certifies that POSIX execution itself.

The main study boundary separately rethrows the existing Refused cancellation
class and TimeoutError/InterruptedError before its ordinary partial-study error
handler. Helper-only cancellation proof does not cover a surrounding handler
that catches those base classes. main-level probes verify that cancellation at
STUDY or LOCAL_STUDY_REPORTS stops before report/execution publication, while
ordinary study failures retain their prior partial-receipt behavior. Actual
POSIX timers in both phase sinks are a distinct Linux regression requirement.
This is an explicit cancellation behavior correction; ordinary collection,
hash/restore, successful publication and non-cancellation partial-study I/O
remain unchanged. The already-declared sparse checkout contains the existing
Refused module and its dependencies; no new collector or dependency is added.

## Required ALFRED outage

A held legacy study stops after verifying the pinned commit and catalog,
before downloading historical packs. The diagnostic is pending for 48 hours
from the first failure, then expires. A failed retry preserves the original
clock. Independently qualified consumers keep using their own contracts. The
diagnostic remains in Actions and issues no durable execution or study input.

Revision-date metadata can corroborate the history of an outage. Review the
[FRED and ALFRED service terms](https://fred.stlouisfed.org/legal/terms/) before
using either service with a research model. A BLS release archive or other
independent source keeps its own provenance, vintage clock, definitions,
rights and review. It cannot be relabelled as the existing ALFRED input.

## Offline dated macro preflight

Run `python -m tools.g45_dated_macro_preflight --help` to
prepare the decision-calendar view of existing Philadelphia Fed RTDSM originals.
Pass a local immutable archive and exactly one existing generation pin for each
of EMPLOY, PCPI and RUC. The separate archive cutoff binds when originals were
available for replay. The decision cutoff limits visible vintages and completed
NYSE closes. Monthly observations retain their actual monthly or quarterly
vintage cadence. The first visible vintage seeds the comparison. A missing
reference month remains missing.

The output binds archive, method, rights-notice and normalization digests to
sparse feature history and sample counts on the legacy study's calendar.
A rights notice is documentary evidence. The report grants no research model
input rights. This command reads zero prices and writes only its requested
local report. It is outside the scheduled and finalize-only workflows.
The actual G45 receipt still requires valid inputs, protected review and a
verified execution.

## Scoped missing-only ALFRED preparation — 2026-11-09

The existing Lake CLI and existing history workflow accept an optional exact
request; empty inputs retain normal/finalize behavior. This is code preparation,
not a provider grant, activated collection, Source/PIT admission or economic test.
The three newly registered IDs CPILFESL, PPIFDG and SAHMREALTIME are
`scoped_alfred_only`: the existing normal current-series denominator remains34
and the original12 ALFRED archives remain unchanged. Official series metadata:
[CPILFESL](https://fred.stlouisfed.org/series/CPILFESL),
[PPIFDG](https://fred.stlouisfed.org/series/PPIFDG),
[SAHMREALTIME](https://fred.stlouisfed.org/series/SAHMREALTIME).
Their public-domain/citation labels establish no historical vintage coverage,
original release clock, accepted generation or permission to substitute another
series. PPIFDG is not seasonally adjusted. Sahm's historical observation label
does not establish publication before the indicator's actual archived vintage.

Provide `--scoped-alfred-request PATH --scoped-alfred-request-sha256 SHA256`,
or existing workflow inputs `scoped_alfred_request_json` and its SHA256. Hash the
exact UTF-8 JSON bytes, including any final newline. Neither option can be mixed
with finalization. All fields are required; no latest/auto-pin/default budget:

```json
{
  "schema": "long-history-scoped-alfred-v1",
  "request_id": "BLOCKED_PREPARED_REPLACE_WITH_REVIEWED_REQUEST",
  "mode": "alfred_missing_only",
  "series": ["DGS10"],
  "observation_start": "REQUIRES_FROZEN_NATIVE_WARMUP_DATE",
  "through": "2026-11-06",
  "expected_parent": "REQUIRES_ACTUAL_PARENT_SHA256",
  "expected_catalog": "REQUIRES_ACTUAL_CATALOG_SHA256",
  "registry_sha256": "REQUIRES_DEPLOYED_REGISTRY_BYTE_SHA256",
  "budget": {"provider_gets": 20, "provider_bytes": 335544340, "pages_per_series": 20}
}
```

This template deliberately refuses. Only a nonempty unique subset of
VIXCLS/DGS10/BAMLH0A0HYM2/DTWEXBGS/RRPTSYD/WDTGAL/CPILFESL/PPIFDG/SAHMREALTIME
is allowed, and every selected ALFRED key must be absent from the exact restored
catalog. Existing CPIAUCSL/M2SL/UNRATE/WALCL, SEC, price/current-FRED and WorldBank
are not collected by this path. Observation start needs the actual native
lookback, not merely the evaluation start. Normal source-specific status/rights
remain separate. No current fallback or alias supplies unsupported ALFRED.

The unchanged fetch primitive has a20-page,16MiB-per-page bound and no injected
per-page meter. Therefore reserve its entire ceiling before each single fetch:
20 provider GETs and335544340B per series, including the existing one-byte
oversized-response probe per page, no retry/refund. A smaller request
fails before I/O. Nine series reserve180 GETs/3019899060B; these are conservative
reservations, not measured requests, expected storage or an approved budget.
Returned page/body counts exclude failed/partial socket bytes; actual wire usage
is unknown. If smaller exact-page accounting is required, it needs a separately
reviewed extension of the existing primitive, never a hidden uncapped fetch.
Existing Drive/full-history verification costs require separate actual budgeting.

Parent/catalog and registry are checked before provider work; publication retains
independent stale-writer/history/hash checks. Scoped errors retain full fetch
reservations, redact exception text and stop without publishing partial results.
Untouched dataset entries remain identical. The usual clean-consumer restore,
analysis and exact execution receipt still govern shared consumption. Missing
receipts, Source permissions or expired authority never become data readiness.

`project_alfred_versions(rows, decision_at, archive_through)` is a pure offline
projection. It uses strict prior New York vintage day and exact UTC cutoff;
available_at is the conservative next-NY-midnight boundary, not an original
intraday release time. It retains null/withdrawal versions. A raw realtime_end
shortened by a future revision cannot erase the preceding value before that
successor becomes conservatively available. Raw intervals stay in Source; they
are not rewritten. Original completeness must be proved by the archived receipt,
not by a caller's date string. `project_alfred_asof(lake,series,decision_at)` adds
the existing exact Lake execution/byte gate and binds commit/receipt lineage;
neither API certifies historical PIT or economic eligibility.

**Call the projection separately for each historical FEATURE row's own decision
cutoff**, reusing the same immutable raw generation offline. Projecting at2026
and distributing that vintage over2016–2021 leaks revisions and publication.
Observation-date resampling is not historical availability. Regression tests
cover per-row cutoffs, future revision/end-date invariance, withdrawals, DST,
late-created indicator history, unsupported IDs and pre-I/O budget/parent refusal.
The native Main feature-row adapter is not connected by this Source patch; a
separate Main consumer packet must bind each row's cutoff and original recipe.
No full Native engine, collection or backtest completion is claimed.

## Opt-in financial/macro hybrid scope and standing AUTO

The existing `long_history_research.yml` job and Lake retain their legacy,
fixed-v1 request, finalization and missing-only ALFRED modes. Opt-in
HYBRID_DAILY checks only externally bound, uniquely verified ticker/CIK focus
pairs plus the existing34 current series. HYBRID_WEEKLY checks the original
whole issuer cohort, current34, ALFRED12 and World Bank4 indicators. Neither
updates the frozen cohort/mapping from a new provider snapshot. Unchecked
dataset entries and their original availability/collection clocks stay intact;
NOT_CHECKED_THIS_CYCLE and NOT_DUE are distinct from a successful check.
Byte-identical normalized results retain original retrieval/availability clocks.

HYBRID_AUTO is an additional **disabled until separately activated** input to
that same job, not a new scheduler, collector, Registry or durable budget ledger.
The existing private `LONG_HISTORY_HYBRID_REQUEST_JSON` supplies exact external
`long-history-hybrid-auto-v1` bytes; the existing optional mode, request SHA and
approval reference inputs/variables select them. No secret or variable is
created by this code. Empty/default selection remains LEGACY. The profile must
be independently prepared and OWNER-approved; code never issues a profile,
budget, rights attestation, rollover or refreshed31-day window.

The strict profile fields are `profile_id`, `mode=HYBRID_AUTO`, private research
`purpose`, original `code_sha` ancestor and exact `code_pins` for AUTO_PINS,
`repository_id`, `workflow_id`, exact `workflow_path`, `first_run_number`,
`last_run_number`, `per_run_allowance`, `total_reservation`, `opening_floor`,
original `not_before`, `available_at`, `expires_at` (at most31days),
`registry_sha256`, `roster_sha256`, frozen `cohort_sha256`, mapping object/source
hashes, verified `focus_pairs`, exact baseline commit/catalog/execution,
`macro_start`, `financial_start`, explicit `provider_scope` booleans for
`sec`/`fred`/`worldbank`, and separate rights evidence. Each enabled provider
requires its evidence hash; a disabled provider requires explicit null, never
a dummy hash or implied permission. At least one provider must be selected.
An immutable OWNER/User comment on #448 must bind its **original raw SHA**,
code-pins digest, purpose, rights hashes and original expiry under
`LONG_HISTORY_AUTO_OWNER_V1` / `long-history-auto-owner-v1`. Hashes are evidence
references; they do not themselves certify supplier rights or historical PIT.
Do not invent a focus investment meaning: an externally bound collection watch
seed is separate from candidate admission, Actual holdings and A3/ER/A5 scope.

`per_run_allowance` has provider GETs/body reservations, transport CLI calls/body
reservations, write bytes, active seconds, chain and issuer bounds. The first6
resource fields define `total_reservation=(LAST-FIRST+1)*PER_RUN`, exactly.
AUTO reserves the existing whole120-minute job as7200 active seconds per slot,
including checkout/setup/offline work; this is a reservation, not measured CPU
or provider time. AUTO attempt2 is skipped by the job condition before checkout
or dependency installation. The existing fixed-v1/LEGACY/finalizer active-time
and rerun contracts are unchanged.
At run number N, **every** slot FIRST..N is charged in full, including deleted,
failed, skipped, cancelled or unrelated workflow runs and gaps. Opening usage is
added separately. DAILY and WEEKLY share this one original allocation. There is
no history-list subtraction, refund or automatic renewal. These are conservative
reservations, not certified actual API/wire/Drive quota or stored usage.
GitHub documents RUN_NUMBER as increasing per new workflow run and unchanged on
[rerun](https://docs.github.com/en/actions/reference/workflows-and-actions/variables).
A recreated/moved workflow or foreign ID requires a new independently reviewed
binding; it cannot reuse this allocation.

Before Source/Drive I/O, authenticated REST current-run identity is matched to
GITHUB_* (repository/head repository, workflow/path, id, number, attempt1,
master branch/head, event, fixed history job and workflow ref/SHA). Original
ancestor and all relevant local/deployed code hashes must still match; an
unrelated merge alone does not invalidate the profile. The pinned workflow must
have exactly one no-matrix job and one collector command. The actual collector
claims an exclusive job-local RUNNER_TEMP entry before constructing transport;
even an identical second invocation is refused. That entry survives failures
for the remainder of the job; it is not another canonical ledger. Attempt2 and
LAST+1 fail before data I/O. Retries remain inside the same per-run meter and
active deadline, bounded also by the original effective expiry.

Runtime New York weekdays select DAILY via the existing completed-NYSE gate;
New York weekends select WEEKLY only after the actual terminal session of that
week has closed+120minutes. The weekly view uses at most the original expiry
or Monday00:00NY, whichever is earlier. Original profile/hash/window remain
unchanged while each derived request records actual decision/observation time,
selected session, REST run id/number, reservation and resolved parent. No
historical source publication clock is invented or renewed.

Full original Lake pack/member/commit verification, exact baseline ancestry,
latest execution/report hashes and original mapping checks remain mandatory.
A latest PARTIAL quality, incomplete requested hybrid cycle, missing/ambiguous
execution or failed study blocks continuation even with remaining allocation.
PARTIAL_COVERAGE can describe a completed daily subset; it never certifies a
current whole universe. SQL uses only successfully checked macro keys; the
existing wider study is explicitly labelled archival with retained inputs.
Storage publication, clean consumer study and exact execution receipt are still
separate gates. A partial publication is not bypassed by selecting an older
successful parent. Actual activation, permissions/settings, collection and
Source/PIT/Reader/economic acceptance remain Root's subsequent work.

### Provider rights isolation in AUTO only

The2026-11-10 review of the official consolidated
[FRED terms](https://fred.stlouisfed.org/legal/terms/) identified API prohibitions
(k) concerning software/AI development or training and (l) concerning storage,
cache, archive and database uses. Applicability and purpose-specific permission
need separate review; a prior API success or a rights-file hash cannot grant
them. This is not a conclusion about all past data or an instruction to delete
or rewrite existing files. Current Root preparation keeps `fred=false`, its
rights reference null, actual FRED capture0 and A8/training authority0.

AUTO plans and fetches only enabled providers. SEC-only daily scope reserves
only selected SEC requests; enabled WorldBank is due only in WEEKLY. Disabled
entries retain their exact values, objects and clocks and appear separately as
NOT_CHECKED_THIS_CYCLE / RIGHTS_BLOCKED_OR_DISABLED_BY_OWNER_PROFILE, rather
than NOT_DUE or successfully refreshed. Provider selection is part of the
original immutable profile SHA; changing it cannot reuse that allocation.
No budget is enlarged or reset. Fixed-v1/legacy all-provider contracts retain
their original strict non-null rights fields and default behavior.

When FRED is excluded, clean consumption verifies only the selected SEC/WB
normalized originals and binds an exact `source_cycle_readback` to the current
commit/catalog/profile/scope. Empty macro SQL is skipped and `analyze_restored`
is not called: retained FRED cannot produce a new macro evaluation, study,
learning input or current regime. `study_recomputed_from_drive=false`,
`macro_regime_ready=false`, `whole_macro_complete=false` and `data_ready=false`
remain explicit even if the selected financial cycle completes. This new
source-only readback can continue the same authorized Source family after
full history/receipt verification; it does not satisfy the existing shared
research reader's requirement for a completed macro study. Partial selected
cycles and missing/corrupt readbacks still block. Baseline and legacy research
study gates remain intact, with no Source/PIT/A3/ER/A5 admission.

### AUTO terminal outcomes are separate from complete data

For AUTO only, a checked issuer may finish as ready or as a strictly verified
official `COVERAGE_GAP`. The latter keeps normalized=null, no invented fact rows,
its actual reason and original stored clocks. Re-read the exact compressed member,
verify its content hash and original `submissions_source_sha256`, and rerun
`sec_submissions_profile` against the key's exact CIK and all stored form/role
metadata. A reason string or old gap flag alone cannot finish an outcome.
Unchecked entries remain byte-for-byte dictionaries with their original clocks.

`requested_cycle_complete` and `focus_current` retain their ready-data meaning:
a gap is never counted ready. `terminal_outcomes_complete` is a local plan only
when attempted==checked==completed and every outcome is ready or a strict gap.
The catalog/quality scope keeps `producer_cycle_complete=false` until clean
publication is proved. The v2 source readback separates ready objects/clocks
from held raw identities/reasons/clocks, and binds unmapped securities as HOLD
using the original cohort/mapping and recomputed missing-list hashes/counts.
It never fabricates a CIK or silently removes an unmapped security.

Only the new exact execution receipt can declare producer_cycle_complete=true,
after catalog/commit/clean-consumer/readback verification; its returned verified
terminal marker is recomputed, never accepted as a caller's flag. The publisher
rereads that execution and checks the latest head again. A future AUTO can
continue that same immutable profile from this canonical terminal proof even
when data completeness remains false and CLI exit2 reports partial coverage.
This is not blanket permission for PARTIAL quality or an old partial receipt.
BLOCKED, STALE_RETAINED, missed attempts, fatal budget/deadline/cancellation,
raw/CIK/role/hash mismatches, missing/ambiguous execution, branching or partial
publication still block. Fixed-v1, legacy and original baseline gates do not
gain this terminal exception. Source/PIT, macro readiness, external A3 ACK and
economic authority remain false or independently gated.
