# A1 Source to shared Reader: bounded research preparation

## Financial reuse alongside the unchanged price preparation

An explicit `TrustedFinancialSourceBinding.origin_mode=VERIFIED_ORIGINAL_PRODUCER_V1`
supports a separately reviewed original producer. The evidence must name
the same mode and `original_execution_receipt_sha256` independently pins the old
completed `long-history-execution-v1` receipt. `execution_receipt_sha256` continues
to mean the **new reuse execution**. Missing/bad matched evidence cannot fall
back to `LEGACY_UNMATCHED_G29_V1`, whose existing None/G29/R9 path is unchanged.

The new `a1-financial-verified-producer-origin-v1` proof contains exact byte/hash
references for the original commit, full catalog, execution and quality report,
plus the selected dataset key and a positive integer generation. Frozen proof,
commit, catalog and reconstruction source references must name that same generation.
Their run, catalog/config/code,
extraction, issuer CIK, original gzip hashes/count/window and clocks must agree.
The actual `source-sec-fixed3-gen30-archive-qa-v1` reconstruction receipt is
accepted as its own type, never renamed to an R9 consumer ACK. It must bind the
same full-pack/member proofs and exact normalized reconstruction for that issuer.
This existing fixed proof remains specifically generation30, three datasets and
six packs; it cannot be relabeled or replayed as evidence for a later generation.

Future original producers under the same SEC contract may instead supply
`a1-financial-original-archive-reconstruction-v1` with status
`VERIFIED_SELECTED_ORIGINAL_ARCHIVE_AND_RECONSTRUCTION`, provider
`SEC_COMPANYFACTS`, identity scope `ISSUER_FINANCIAL_FACTS`, validation scope
`SELECTED_ISSUERS_ONLY` and `whole_cohort_verified=false`. It declares1..32
distinct dataset keys/CIKs and exactly one original-response and one normalized
pack entry per dataset. Dataset entries bind their original gzip raw/normalized
hashes; pack entries bind dataset key, role, object hash/size and verified ancestor
pack evidence. The selected issuer still needs the exact reconstruction,
source/code/config/receipt hashes, rights and clock checks above. Neither a new
generation number nor this generic schema certifies other issuers or the cohort.
Unknown schemas/providers and stale proof reused for changed inputs refuse.
No Lake construction, original collection or raw re-extraction is performed.

A matching completed receipt is evidence of receipt publication, not a green
whole-universe result. Its original PARTIAL quality and study flag are preserved
in preparation, generation and both Reader receipts. Selected COLLECTED facts
remain `LOCAL_ONLY`, research/`ARCHIVAL_RESEARCH_FORWARD_ONLY`, NOT_CURRENT and
PIT_PROXY, with no certified statement/quarter completeness. Original public
availability stays unknown. Market joins, valuation, ER, A5, historical PIT,
economic and accepted-state authority remain false.

New reuse receipts must truthfully carry this origin mode,
`original_matching_execution=true` and the original matching receipt hash, while
their own run/hash/code/quality/time remain independently bound. An old execution
cannot substitute for the new reuse execution. The old producer is not erased
or falsely changed to an unmatched state. This implementation and synthetic
fixtures create no real preparation/generation, consumer ACK or publication.

`prepare_financial_reuse(raw_gzip, normalized_gzip, evidence_bytes,
trusted_source=..., proof_objects=..., decision_time=...)` is pure and opt-in.
It returns `VERIFIED_INPUTS_AWAITING_ACTUAL_REUSE_RECEIPT` with quality and
immutable original objects/rows; it creates no manifest, execution or publication
receipt. Missing independently accepted `TrustedFinancialSourceBinding` returns
`BLOCKED`. The trust has no factory/default authority and must not be constructed
from the evidence packet, a manifest, `reviewed=true` or API success.

The existing Source owner authenticates the external review and legal/identity
meaning before supplying the exact evidence/proof/review pins. They bind the
original issuer, raw/normalized hashes and row count, R9 reconstruction ACK/result,
frozen origin, original source/config/window, extraction fingerprint, and the new
reuse code/run/loaded adapter bytes. Origin includes the real old commit/catalog
and missing execution. SEC rights and the financial issuer/CIK/source-period link
need their own accepted source-document bytes. `identity_scope` is strictly
`ISSUER_FINANCIAL_FACTS`: market security/class/MIC/lifecycle remain unverified,
not filled with fake IDs. Market joins, valuation, selector/ER/A5 permissions
remain false. Original price identity and lifecycle guards do not change. No Alpaca account meter,
credential, invented auth hash or supplier expiry is substituted for those facts.

`bind_financial_reuse(prepared, actual_execution_receipt, trusted_source=...,
created_at=..., decision_time=...)` requires an independently supplied exact pin
for an actual new `a1-financial-reuse-execution-v1` completed reuse-only run. It
verifies input/quality/code/config/run/clock linkage and no provider capture.
Only then does it return `FINANCIAL_REUSE_PREPARED_UNADMITTED` with a generation.
The function never writes or authenticates that execution itself. The DAG is
existing evidence → deterministic quality Q → actual execution P → manifest M;
actual authorized storage/readback U and Reader C/consumer ACK follow later.
Q/P do not pre-record M/U/C success. Publication cannot be embedded cyclically
in its own generation hash. The old g29 execution remains absent/failed.

Supplier `null/NOT_STATED` and a finite research-purpose grant are distinct.
Original retrieved/checked/filed clocks remain original; a filed date is not
an accepted/public intraday timestamp. The manifest's effective availability is
the actual new reuse execution completion, explicitly named as such. Original
public availability remains null and history is `PIT_PROXY`, forward archival
research only, `NOT_CURRENT`. Local consumption without durable U is supported
under explicitly reviewed `LOCAL_ONLY` trust and is not durable publication.

R9's exact same-object/config/window/extraction proof replaces repeated raw
extraction; normalized schema/count/order/versions/finite values still validate.
R10/R11/R13 derived monetary/unit/partial-consumer artifacts remain separate
research references, never the source facts or a renamed new execution/Reader
ACK. Resource ceilings are reused cumulatively, including proof bytes, decoded
facts, retained records, version keys and requested views. Resource or provenance
failures return no partial financial preparation; cancellation propagates.
Positive fixtures inject explicitly synthetic review, execution and publication
records. No real Source/Drive/provider run, source/PIT admission or pilot is
authorized by implementation or green tests.

The producer checks its loaded adapter bytes at preparation. A later Reader
replay instead authenticates that producer-byte pin through the independently
accepted execution and separately records its current verifier-code hash.
It does not require different verifier versions or platform line endings to
have the producer's old file hash. Quality describes deterministic data meaning;
actual retained-memory charges belong to the individual verification/read.

The bind boundary distrusts the carrier: it hashes every exported byte object,
rejects duplicate/missing/extra objects, and verifies context/Q/canonical rows
against the pinned P and normalized object. It never re-extracts raw facts or
decodes normalized facts a second time. Reader-held metadata/object costs carry
into one remaining replay/bind/copy budget; failure retains observed charges.

The original adapter was offline preparation based on master
`37809837bd2d67114fae7d4a1c4e2b8ad0344b07`, including merged #627. It does not
publish a generation, accept rights, admit a Source, integrate Draft #671,
or enable an updater.
Actual source bytes, consumer ACK and economic validation remain `NOT_RUN`.

## Separate archival provider-close qualification

This opt-in is a distinct research meaning, not a redefinition of
`halted_sessions` or `COMPLETE_FOR_WINDOW`. The legacy Source branch and Main's
default `HALT_COVERAGE_UNKNOWN`, requested-date `TRADING_SUSPENDED`, historical
whole-date exclusion and consecutive suffix remain. This patch admits no data.

In a reviewed private view, a status record may reference an
`a1-provider-daily-close-qualification-v1` proof with meaning
`PROVIDER_SIP_DAILY_CLOSE_ARCHIVAL_RESEARCH`. Its status must retain
`halt_coverage=UNKNOWN` and null `halted_sessions`; an empty legacy list refuses.
This is a positive provider-price observation witness, not evidence of no
physical, intraday or close-time halt.

The proof binds original trio/run, instrument/identity proofs, selected session
hash, both RAW/SPLIT row hashes, policy documents, known positive physical-halt
facts/source refs and aware current clocks. Unknown original price clocks stay
null. Known positive facts cannot be omitted or changed in generation metadata;
they keep the same current-date refusal and historical exclusion in Main.
Their inventory does not certify complete physical coverage.

Source uses the existing external `TrustedSourceBinding` and exact proof resolver.
Main additionally needs `expected_qualification_sha256` from independently
reviewed task/config pins and `trusted_qualification_source`, that authenticated
Source binding. Never construct either from the manifest being accepted. A
correct hash, `reviewed=true` or matching `consumer_id` alone is insufficient.
This explicit caller trust boundary is not remote-caller authentication.

The public Reader API is unchanged. It checks the separate proof and bindings
before rows, restricts this path to the existing `research` purpose and Feature
consumer contract, and refuses restore/export. Proof reads retain bounded
counts/bytes and hashes. Qualification/source/clock errors are global even on
optional RAW/benchmark routes; ordinary absent optional data remains local.
Both receipts and Feature retain the qualification digest/meaning.

Main reuses existing arithmetic and source/grid/Decimal/identity/CA/lifecycle/
factor/rights/completed-session gates. Qualified coverage describes price
observations with physical status UNKNOWN, never certified physical continuity
or `missing_or_halted_sessions=[]`. Benchmark VERIFIED and PIT_PROXY
training/backtest restrictions and false ER/ranking/selector/portfolio/order
authority remain. Provider New York-day volume is not called regular-session
volume. Actual calendar close, early closes and DST do not imply an auction-only
or exact-close-time print. No new threshold, duration policy or full halt crawl.

Code acceptance is finite synthetic normal/optimized Native Source/Reader and
actual Feature cross-edge, independent exact-head review and CI. Registered
Source tests do not import Main into the Source sparse workflow. Actual qualified
generation/MU657/store readback needs separate finite GO. Actual Registry/A3
ancillary context remains a separate dependency; those products are unchanged.
Official ER/economic/A5/BUY, target/ledger/order, paper/broker and Fullrun remain
outside this scope.

## Reused boundary

`tools/prepare_a1_reader_generation.py` reuses the existing capture archive
verifier, canonical serializer and shared Reader's offline session schedule.
It does not construct OwnerDrive, collect prices, read credentials, scan storage,
alter the frozen seed/checkpoint/budget, or write a Registry.

`prepare` accepts only already-local original ZIP, normalized gzip, exact capture
receipt bytes and explicit binding evidence bytes. It verifies original-object
hashes and reconstructs normalized rows through `verify_archived_group` before
typing the nine columns required by `price-daily-v1`. Missing Open is refused;
there is no Close substitution, zero filling or synthetic price repair.

`CONTRACT_FIXTURE` requires explicit fixture rights/CA/lifecycle markers and
`CONTRACT_FIXTURE:` identities/run IDs. These remain synthetic expectations.
The separate `REAL_SOURCE` branch is implemented: it returns immutable prepared
research bytes only when independently reviewed input bindings and exact proof
bytes agree. Otherwise it returns `BLOCKED`, finite reasons and no partial bases.
Without a trusted binding the default remains blocked, even with `VERIFIED` claims.
All positive tests, including the real-code branch, use explicitly injected
synthetic trust/documents. They are not actual Source or rights acceptance.

## Bytes, clocks and adjustment basis

Prices are finite, positive Decimal strings converted only with exact decimal
round-trip through the typed float representation. Volume is nonnegative integral
and no greater than 2^53. Every raw/split session needs an explicit positive split
factor. Raw OHLC equals split OHLC times that factor; split volume equals raw
volume times it. Unsupported precision, missing factors and mismatched grids fail.
RAW and SPLIT_ADJUSTED have independent objects, manifests and generation hashes;
no TOTAL_RETURN or dividend-adjusted series is invented.

Row availability is the explicit `FIRST_OBSERVED_COMPLETE_READBACK` event binding
the ZIP, normalized gzip and capture receipt hashes. It is never copied from a bar
date or represented as original public availability. Unknown original publication
and provider collection clocks remain null/UNKNOWN in the derivation provenance.
Session close <= first observed <= generation creation <= decision <= reviewed
research freshness expiry. This expiry is not a supplier rights expiry; the latter
remains null. The output is PIT_PROXY and licensed only for fixture research and
discovery. Training/backtest and official economics remain blocked.

The hash DAG is original bytes/evidence -> typed view -> derivation receipt ->
manifest. The receipt binds the original code/seed/run separately from the
derivation run, actual adapter-file SHA256 and evidence SHA256.
Fixture code IDs are explicit synthetic contract identities, not Git commits.
The real branch binds actual original/derivation code and run pins supplied by
the trusted Source record, plus the loaded adapter-file byte hash. An immutable
storage/publication receipt would be a **later** object; it is not invented here
and cannot be embedded cyclically into its own manifest hash.

## Exact owner-reference reads

`OwnerReferenceReadTransport` accepts an already configured owner client and a
tuple of frozen `OwnerReference` values. Only exact content-addressed
`shared-research-v1/{generations,objects}/<sha256>` references are readable.
Constructor calls no authentication or API; `read` checks parent membership,
reads a bounded exact file ID and verifies size/hash. No list/search/latest,
directory creation, fallback or write exists. The private reference map must
stay private. Actual owner/OAuth/private-folder approval and transport accounting
remain duties of the existing Source lane before any real transport call.

Exact readback type/size failures raise the existing Reader `OBJECT_SIZE`
ContractError; a same-size hash mismatch raises `HASH_MISMATCH`. The Reader's
transport boundary preserves ContractError before its general availability
catch, so neither error can become an optional component refusal. Ordinary
OSError or plain ValueError from unavailable storage still becomes
`ARCHIVE_UNAVAILABLE`: optional archive components may be refused locally,
while required components fail. Standalone exact-reference reads retain these
integrity checks. Synthetic integrated tests compare normal RAW/SPLIT, optional
and required corruption, plain-transport hash parity and real unavailability.

Bounds: original archives retain the existing verifier's limits; normalized
decoded bytes <=32MB, rows <=100,000, each view <=18MiB, manifest <=1MiB,
references <=258 and total declared references <=128MiB. Preparation returns
frozen dataclasses, byte strings and tuples; no real storage publication occurs.

## Validation and next integration dependency

Registered fixture suite `tests/a1_reader_generation_binding_smoke.py` is loaded
through the existing `tests/long_history_lake_smoke.py` Tier-1 entry. It tests
original/hash/clock/identity/split/numeric failures, exact-reference readback,
duplicate keys, two separate Reader consumers and repeatable immutable bytes.
The synthetic consumers prove contract compatibility only, not actual Feature/ER work
or a real consumer ACK. SPY absence remains missing; QQQ or AAPL cannot replace it.

The current protected master includes #627 `read_components`. The prepared
fixture generations are validated through both the original `read` and this
integrated API, including two independent consumers, optional SPY absence and
required SPY refusal. No benchmark is substituted and no Reader/schema gate is
changed. This is synthetic compatibility evidence, not an actual consumer ACK.
Actual reuse must separately bind owner rights, original receipts, decision window,
security/CA/lifecycle evidence, first-observed clock and exact protected producer
deployment; then issue separate storage/readback receipts and real consumer ACK.
Do not activate a schedule or claim the retained820/managed-refresh checkpoint
is already a Reader generation. #671 updates and actual Reader consumption remain
distinct reviewed integration dependencies.

## Strict REAL_SOURCE trust boundary

`prepare(..., trusted_source=TrustedSourceBinding(...), proof_objects=...)` has
two distinct inputs. The evidence packet is untrusted. The frozen trust object
must come from the existing Source owner's independently authenticated canonical
review/receipt, never be constructed from that packet or an uploaded JSON claim.
It pins the review reference/receipt bytes, exact evidence bytes, complete proof
hash set, existing non-secret credential binding, original run/attempt/source
and derivation run/code/loaded adapter SHA256. The module has no CLI, default trust
store or factory that converts a `reviewed: true` input into this authority.
Supplying the trusted argument is an explicit caller trust boundary, not proof
that this pure function authenticated GitHub, a human reviewer or legal terms.
Authenticating that record and its semantic acceptance remains the existing
Source controller's responsibility before calling; it is not run by this patch.

The review receipt retains its existing format. No new legal document, signature,
auth hash, account identifier or supplier expiry is generated or demanded.
Only actual retained reference/hash values may fill the real trust input.
The evidence packet is a bounded derivation configuration, not a new canonical
Registry, account ledger, rights attestation or source-admission receipt.

The branch validates these mutually bound existing inputs:

- Original capture ZIP/normalized gzip/receipt through the existing verifier.
  Receipt scope stays private research with original identity/PIT/admission false.
- A finalized successful non-preflight `a1-sip-campaign-meter-v1`, its exact
  run/attempt/source/account binding and final checkpoint hash. The corresponding
  original `alpaca-private-sip-history-v1` checkpoint binds either this selected
  final raw/split group or a bounded exact-hash metadata path to its selected
  ancestor group. The final anchor belongs to the original run, never a later
  cumulative campaign checkpoint or a fabricated execution record.
- Existing `a1-reviewed-account-rights-v1`, matching the original meter's existing
  credential binding, Alpaca historical SIP/private noncommercial retention scope
  and exact source-document bytes. An explicit reviewed capture scope binds the
  selected receipt/run/start/end to those rights. API success or the plan name
  supplies none of this. Original capture consent is not supplier-rights proof.
- Exact reviewed identity, CA and lifecycle proof references for the selected
  historical window, with the reviewed mapping/factors in the pinned packet.
  Raw document meaning is accepted by the external Source review; this function
  authenticates byte/reference equality and consistency, not PDF/legal semantics.
  Current asset support alone does not authenticate historical mappings.
- Actual first-observed complete readback and its reviewed source reference,
  exact three-original hashes, clocks, real identity scope, split factors and
  numeric policy. Unknown original public/provider clocks remain null/UNKNOWN.

Proof objects are an immutable tuple of exact `(sha256, bytes)` pairs: at most32,
4MiB each and16MiB total. Every supplied proof must be reviewed, referenced and
hash/size exact. No listing, download, fallback, approval lookup or credentials
are performed. Missing proofs, foreign account/source/run, substitute evidence,
unknown window statuses, fixture markers and code/config mismatches refuse.

The output is `REAL_SOURCE_PREPARED_UNADMITTED`, never accepted publication.
RAW and SPLIT remain separate PIT_PROXY research/discovery generations under
the unchanged Reader gates. Actual historical-PIT/training/backtest use remains
blocked. A supplied supplier expiry is checked separately; absent expiry stays
unknown and is not replaced by the declared research freshness review window.
The Reader-facing expiry is the earlier applicable deadline, preserving both
original clocks separately in provenance so later reads cannot outlive rights.
Corrupt gzip/DEFLATE data is a finite refusal with no partial prepared bases.
Immutable publication/readback and real consumer ACK are later authorized
existing-Source operations. This patch performs none of them.

The owner has confirmed that applicable account-rights evidence is still absent.
That is an evidence dependency for real execution, not a reason to stop code
implementation or to repeat the820/174-symbol capture audit. Rights/clock/window
proof is reused from its exact source when available; green synthetic tests do
not manufacture it.

## Bounded original-run ancestor groups

Omitting `original_checkpoint_path` retains the existing final-group contract.
For an ancestor, supply that reviewed list of exact `{file_id, sha256, bytes}`
checkpoint references, in order from the original final checkpoint's previous
link through the selected group. Every byte object remains in the same reviewed
proof tuple; no I/O, discovery, fallback or new trust construction is performed.

The finalized original meter must bind the same account/run/attempt/source and
cohort, a strict integer `examined_before/after` range of at most32 additions,
the final checkpoint hash and its original parent hash. Intermediate checkpoints
must preserve source/seed/cohort/window and all private/unadmitted flags, exact
examined/completed/held prefixes and per-group suffixes. Wrong links, missing
nodes, duplicate hashes/IDs, cycles, shortcuts, cross-run boundaries and partition
changes refuse. Selected collected/no-data/held state and original trio must
match the supplied capture receipt; held/no-data cannot become priced rows.
The original parent ID cannot alias a final/path ID or an unread intermediate
previous reference with different bytes. An exact selected previous==parent at
the original run boundary remains valid.

When `examined_before > 0`, `original_parent_checkpoint` is an additional exact
reviewed proof, matching the original meter parent, count and final prefix. This
first bounded contract requires its original source pin to match the selected
run; a source-revision bridge is not inferred. For an initial external cohort,
there is no stored empty parent: reuse the existing pure `external_genesis`
helper and its frozen2016-01-04/2026-10-14 contract. Do not invent an empty Drive
checkpoint. Stop at the selected group; never restore the full campaign.

`MAX_PROOFS=32`, each proof at most4MiB and all proofs at most16MiB remain
unchanged. Path/parent metadata use those existing slots. Their decode is bounded
to1MiB each. Only the selected ZIP/normalized/capture receipt use the original
archive verifier. No sibling raw/normalized/held-marker payload is read or claimed
freshly verified. Sibling held/no-data handling here is metadata membership only.
Do not call `resume_state`, `settle_run` or dispatch to validate this path.

Derivation provenance retains final/selected/path hashes, original run bounds,
parent anchor and zero unselected price reads. This adds lineage support, not
rights, identity, CA, public clocks, publication, a real consumer ACK or admission.
All positive unit trust/terms/price bytes remain explicit synthetic fixtures.

Existing metadata inspection located MU and NVDA as5/7-link ancestors of their
own run39083896869 final checkpoint; it did not re-download price bytes. AAPL's
initial16 chain has no original finalized execution binding in that packet, and
SPY's declared cache differs from the located historical Parquet. This extension
does not manufacture those missing edges or admit that fixed cohort.

## Explicit private view and consumer metadata

This addition is prepared on protected master
`070e2579349c9af1dd6e9c346f1b00ca9a005911`, after #673. It reuses the current
`ds.us.prices.daily` / `price-daily-v1` entry without changing the Registry.
The original full-span behavior, receipt role and refusal remain the default.
Opt in through the independently reviewed evidence:

```json
{"private_view":{"start":"2024-03-01","end":"2026-10-13","selection_reason":"SOURCE_EXACT_COMPATIBILITY"}}
```

Both endpoints must be actual NYSE sessions inside the original capture window
and available by the supplied observed readback and decision. Every collected
member must contain the complete selected session grid in both bases. No
automatic shortening, ticker omission, missing-Open repair, price rewriting or
numeric tolerance exists. The unchanged literal Decimal factor predicate runs
on each selected row. Original archive/hash/reconstruction, complete inventory, duplicate detection,
row schema and date/calendar checks still run before selection. Invalid excluded
bytes or unknown original tickers cannot disappear into the view. Identity,
lifecycle, CA and exact factor eligibility apply only to the selected grid.
Excluded typed identity/factor facts need not be supplied, parsed or certified;
they remain nonconsumed original-byte observations. The full-span factor
relationship and historical eligibility are not claimed for excluded rows.

The requested original4 private scope is MU/WMT/JPM/XOM, each657 selected
sessions, with original2016-01-04..2026-10-13 envelopes retained. This is
preregistered Source compatibility, not an economic result or optimization.
Provenance records original/selected/excluded counts, ranges, normalized-subset
and session hashes by member/basis, original symbols/normalized count, typed
objects and explicit OBV anchor. A2024-03-01 anchor is not a2016 lifetime anchor.
The four-company positive fixture is synthetic, not actual original4 bytes.

Explicit views require REAL_SOURCE's independently supplied trust/proof tuple.
technical_metadata maps every collected ticker to identity_evidence and
status_evidence exact hash/byte references in that same reviewed tuple. Each
typed document is at most64KiB, with bounded nonempty original-source references
inside the unchanged32-proof/4MiB-each/16MiB-total limits.

The identity document uses the existing Main schema
ohlcv-security-identity-evidence-v1. It supplies actual instrument/provider IDs,
ticker, asset class, market, MIC, calendar, timezone, currency, effective interval
and aware availability/collection/expiry clocks. Its source_documents include
the reviewed original identity document. It must cover the selected effective
window and match provider/original capture receipt. Ticker is not a
provider ID. UNKNOWN, fixture markers, missing/unreviewed hashes, naive clocks
and conflicts refuse. This pure code verifies consistency with externally
reviewed bytes, not independent issuer/provider authenticity or legal meaning.

The separate a1-ohlcv-status-volume-evidence-v1 document binds the same IDs,
ticker/provider/capture receipt, effective interval and aware clocks. It requires
halt_coverage=COMPLETE_FOR_WINDOW, an explicit sorted unique halted_sessions
list, volume_basis={raw:RAW,split:SPLIT_ADJUSTED}, and nonempty
halt_source_documents and volume_source_documents. UNKNOWN halts never become
an empty list; equal prices/factor1 do not establish volume semantics. Only an
explicitly proved empty list is empty. Reader expiry is capped by the earliest
supplied technical-proof, research-freshness or actual supplier expiry. No
clock, account binding, permission or expiry is created from an absence.

In this opt-in contract source_receipt_role=ORIGINAL_VERIFIED_CAPTURE_RECEIPT,
source_receipt_sha256 addresses the actual original capture receipt bytes, and
manifest source_run_id is its reviewed original run. RAW/SPLIT share that real
origin and the same actual raw_source_sha256 set. Each distinct
basis_derivation_receipt_sha256 and derivation_run_id is preserved separately.
Both basis receipts, typed identity/status bytes, their original proof documents
and the capture receipt are returned as bounded content-addressed objects.
No basis digest is forced equal or renamed as another receipt. The default
full-span source_receipt_sha256 continues to address its own basis provenance.

Instrument metadata serializes validated asset_class/provider_security_id,
identity_evidence_sha256, explicit halted_sessions and the actual volume_basis.
Cross-edge QA must execute actual Reader.read_components and the unchanged
current Main Feature function's metadata, RAW pairing and anchor logic, pinning
consumer/helper bytes, AST and loaded provenance. Heavy Main imports stay out
of Source's sparse dependency closure. Fixture execution is not actual consumer
ACK, accepted publication, Source/PIT admission, economics or activation.
Actual missing rights/identity/clocks/status/trust still block real preparation.
Existing point asset responses are raw identity facts, not full historical
identity/lifecycle/halts/volume proof; their existence is not denied because a
typed consumer document has yet to be prepared.

## Original financial hybrid producer variants

The verified financial origin accepts the existing raw
`long-history-execution-v1` producer variants through the same pure
`validate_execution_metadata` function used by `Lake.verified_execution`.
Known optional fields are recovery, cycle scope, source-cycle readback,
materialization clock, study cutoff and the two terminal-completion flags.
Unknown receipt fields and derived Lake-view markers are refused. A parsed
`execution_receipt_sha256`, `source_readback_verified_from_drive` or
`producer_terminal_verified_from_drive` cannot authenticate its own raw origin.

The bounded adapter supplies only independently pinned commit/catalog/receipt,
quality and required report bytes under its existing proof and decoded-byte
limits. It checks original scope, provider exclusions, checked-key hash,
reported ready/held/unmapped metadata and SQL/study/receipt/readback clock order.
An SQL or study marker requires its corresponding original report. Partial
producer outcomes remain partial; no new study or terminal completion is inferred.

The helper performs no transport, original source read, Lake construction or
publication. Its catalog-only materialization-clock view cannot read objects.
The full Lake still performs its actual ready-source, gap, cohort/mapping and
body readbacks after metadata validation, and only that path can emit derived
Drive-readback flags. The financial adapter separately retains selected-issuer
raw reconstruction, extraction, archive QA, identity, rights and cutoff checks.
It does not borrow a whole-Lake readback or promote source-reported completion.

The existing Reader replays this adapter without a second validator. Original
producer and new reuse-execution pins remain distinct. Existing actual Gen30
three-issuer generations and receipts were produced by `df12524b`; this code
correction neither rewrites them nor relabels them as a later execution. Global
PARTIAL status, archival currentness and all Source/PIT/market-join/ER/A5 and
economic boundaries remain unchanged. Added fixtures are synthetic; until run
on a newly allocated Native slot they are prepared regressions, not PASS proof.

Terminal-v2 `unmapped_securities_HOLD.cohort_sha256` identifies decompressed
cohort JSON (`COHORT_SHA`), whereas `universe/cohort.raw_objects` contains gzip
object hashes. Metadata validation uses the canonical source-role contract to
bind the cohort/mapping objects and compares the content hash in its own byte
domain. Actual decompression/hash/schema/mapping checks stay in the full Lake.
The regression uses real LocalTransport, Lake publication, finish and
complete-consumer APIs to generate a terminal-v2 receipt from gzip objects;
it explicitly proves that the cohort content hash is absent from raw_objects.
Its cohort/mapping/facts and patched cohort pin are test data, not real Source
or rights evidence. This regression is prepared, not yet executed.

## Separately pinned SEC reported-version date research

`ResearchDataReader.read_sec_filing_version` is an opt-in, local research
boundary independent of existing price and CompanyFacts generations. It takes
an externally authenticated `SECDateVersionResearchScope`, exact V2 evidence,
the selected-facts and dissemination packets, a separately pinned prior review,
and exactly three selected original byte objects. No scope factory, collector,
transport fallback, manifest, approval receipt or admission is created.

The caller pins each metadata hash, consumer and exact issuer/accession/UTC
cutoff tuple. Requests are bounded to nine filings,27 fact rows and23 declared
cutoff links. The current implementation accepts the reviewed three GAAP
concepts (revenue, operating income and diluted EPS) with their original unit,
sign, scale, duration and consolidated context. It verifies the selected complete
first-document member, the narrowly defined empty terminal-script presentation
difference, SEC header/CIK/accession/period/change date and unique daily-index line.
Changed values cannot be accepted merely by resealing a derived facts packet.

Cutoffs require explicit UTC `Z`. They must fall on an Eastern civil date
strictly after the latest filed/dissemination day, reported change date and
retained conservative dissemination proxy date. A changed date can precede the
next-day official filing date; the latter is never omitted. Same-day requests,
substituted issuers/accessions, conflicting periods/units and missing proofs
refuse. Original intraday first-public availability remains null.

The immutable `ReadResult` reports `SEC_DATE_VERSION_RESEARCH_ONLY`, exact
source/row hashes and a read receipt. Its `data_generation_id` is null;
historical PIT, training, Source, ER/A5, selector/economic and market-join
permissions remain false. This permits only the explicitly scoped research
calculation/feature replay. It neither relabels the existing forward-only
generation nor opens `purpose=training` or `purpose=backtest`.
The external Source still authenticates review meaning and caller authority.

Selected numeric facts must have direct text only: nested markup, ix:exclude,
continuedAt and unknown transformation namespaces refuse. Concept and unit
QNames resolve in each element's own namespace scope, including local prefix
redefinitions; only actual US-GAAP, ISO4217 USD and XBRL shares are accepted.

Each requested fact context must be unique and observed in the original after
validation; extra missing references cannot accompany a valid context. Numeric
scale uses the exact Decimal sign/digits/exponent tuple without ambient-context
rounding, including signed values beyond28 significant digits.

## Historical financial replay for the Run287 V2 pre-fit binding

The Run287 pre-fit runner can replay an independently reviewed as-filed
release for the full V2 denominator. Its authority is an exact
`run287-reviewed-historical-training-v1` entry in
`reviewed_run287_training_releases` in the existing protected dataset
registry. The shared Reader's `admitted_frozen_generations` stays empty.
The entry pins the immutable review SHA-256 and the input binding
content hash excluding its execution commit. This avoids a cycle when the
registry is committed. The reviewed runner blob hash and existing exact
execution commit check separately bind the code.
The review joins the exact price generation, `YF:SPY`, every issuer generation,
explicit time-limited training rights, and the independent A6 replay. No entry
is shipped for any current research input.

A6 must authenticate the original version, units, contexts, derived feature
values, security and corporate-action lineage, and both label availability
clocks, then bind its original replay to the full input binding hash. The
runner rechecks the reviewed bytes, training scope, original SEC accession,
CIK, form, reporting period, acceptance timestamp and availability proof.
Every selected filing version must be available by its feature clock. The
per-issuer row hash joins the original feature values, security, sessions and
cutoffs to the complete V2 denominator, including the latest unlabelled rows.
A typed maturity replay joins each complete historical label to hashed
endpoints from the training Price Reader and independently reviewed Yahoo
SPY originals. The runner parses the original Yahoo adjusted closes, matches
the scoped benchmark availability receipt and compares the result and the
latest of both legs' clocks to the bound label. The A6-reviewed stock input
must carry the total-return basis. No portfolio execution calculation changes.
The SEC and Yahoo receipts also bind an independent observation to each
original response hash. A later receipt cannot certify an earlier label
clock. A chart body with a market session after its recorded observation
fails even when that session is outside the requested label window.
Both SPY endpoints of a return must come from the same original adjusted
snapshot. Adjusted prices captured on opposite sides of a distribution can
have different scales even when both captures are authentic. Labels select
the exact row hashes, so overlapping horizons can reuse a session with
different vintages and retain their own maturity clocks.

Rights, review and availability objects are read from the existing
`shared-research-v1/objects` archive and issuer packets from its
`generations` directory. Reads are local, byte-bounded and content-addressed.
The registry head used by replay must match the canonical U0 artifact before
fit. The original walk-forward, cohort controls and downstream release
requirements still apply. This path cannot admit the research-date SEC
packet or the forward archival CompanyFacts Reader.

### Partitioned Run287 V3 price replay

`run287-stock-leader-pre-fit-binding-v3` keeps the V2 issuer requests and
uses 2 to 16 existing Reader price requests. Each requested security belongs
to one price generation for the whole bound history. The price requests
must cover exactly the union of the full universe's security IDs. The
standalone `YF:SPY` benchmark proof stays separate from these requests.
Each partition groups securities on the shared session grid required by the
training Reader. The full denominator retains each candidate's selection
status and recorded action, including held, blocked and unknown. Missing required price
scope blocks replay for the cohort.

Every feature and label pins its own `price_generation_id` and both
original row-set hashes. The Runner records the SHA-256 of the canonical
list of full price requests ordered by generation as
`price_partitions_sha256`. The original request ref is still byte-verified.
The normalized training input hash replaces just that ref with the
canonical full request list hash ordered by role and generation.
`price_partitions_sha256` is a request binding and each Reader receipt
continues to carry its original row-set hash.

The existing protected review, rights document, independent A6 replay and
label proof all carry that partition digest and the training input hash.
The rights document's `original_rights_sha256.prices` maps every price
generation to its original rights evidence hash. The price, financial and
benchmark proof joins retain their existing purpose, expiry, original
availability, identity and adjustment requirements. The Runner matches
each security's decision-session price to its feature availability and cutoff and checks
each complete mature label's stock endpoints within that same generation.
Overlapping price windows for different securities sharing a ticker fail
closed. Different share classes of an issuer retain separate price IDs.

Price reads are sequential, retaining only receipts and ticker ranges
across partitions. Existing per-generation ceilings still apply. The
16-generation cap bounds the sum to 4,096 declared files, 16 million
decoded rows and 4 GiB decoded bytes. Physical price archive I/O is capped
at 2 GiB encoded bytes and 32,768 reads across those generations. The
existing 128 MiB protected proof budget and feature projection limits are
separate and unchanged. A failure in any partition prevents the complete
replay receipt. The earliest price-source, rights or review expiry is
checked again after the replay and before a fit could start.
V1 and V2 retain their single-generation format. No
production training release is introduced by this contract change.
