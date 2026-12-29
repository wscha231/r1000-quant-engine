# Retained OHLCV reuse and managed refresh

## Find and reuse the existing prices

The owner reconciliation prepared2026-10-21T22:36:00.857306Z records
**820 distinct ticker keys: Alpaca776, Twelve312, overlap268**. Original inventory
SHA256: `ad60fb7c4f2b8c34b2aa23ab7505e83eefc681c3bc2c6d78f6f9187a4ae79924`.
Reuse the [original completion receipts](https://github.com/wscha231/r1000-quant-engine/issues/590#issuecomment-6287362816)
and [machine index](../data_static/a1_ohlcv_inventory_v1.json). This change does
not repeat a full-cohort audit or certify current coverage, names, rights or PIT.

| Existing location | Retained evidence |
| --- | --- |
| Configured owner-only private root / `alpaca_sip_historical_research_v1` | `<sha>.zip` originals, `<sha>.jsonl.gz` normalized raw/split rows, `<sha>.json` receipts/checkpoints. Resolve private IDs through the existing Source control and original receipt map. |
| Existing Twelve private root (`R1000_PRIVATE_RESEARCH_FOLDER_ID`) | Its original contract resolves `01-provider-raw`, `02-normalized`, `05-checkpoints`, `06-receipts`. Preserve separate provider/adjustment/account lineage. An asset list is not price coverage. |
| `research/macro_technical_evidence/v1/scheduled/long-history-v1` | Separate Macro/SEC Lake commit/catalog/execution chain; not the private Alpaca price namespace. |
| Existing default Drive base / `cache_prices` | Separate consumer cache; do not substitute it for original private Source receipts. |

Do not publish private IDs, vendor raw bytes, keys or tokens to GitHub. The public
index strips original Drive URLs, names and FIGIs; it is a locator rather than
verified company identity. Drive search returning zero is not absence: inspect
the grounded folder or original receipt when needed.

For a requested security/window:

1. Find its existing provider/receipt keys in the index, then resolve only the
   relevant original private checkpoint/receipts.
2. Read back the exact raw pack, normalized bytes and receipt; verify full hashes.
   Reuse `tools.alpaca_sip_private_backfill_v1.verify_archived_group(raw, normalized, receipt)`
   for Alpaca original-to-normalized membership. Do not download prices again.
3. Keep actual window/basis, source code and original collection/availability
   clocks. Missing Open stays missing. Identity, lifecycle, CA and supplier
   retention/purpose proof remain separate from byte integrity.
4. Consume an exact frozen generation only through the existing Reader gate.
   Use A0 and the existing Source controller for any proven missing interval.
   A static index or green CI does not grant Source/PIT/economic admission.

## Focus, watch and re-entry

The human chose **existing820 + A0-confirmed managed-list changes**, rather than
automatic index reconstitution. The follow-up explicitly retains tracking after
removal: **FOCUS -> WATCH -> FOCUS**. WATCH keeps price tracking, original bytes,
research and exit/re-entry history. These820 data targets are not820 active
investment candidates. The original1009 seed/campaigns remain unchanged.

The [managed policy](../data_static/a1_ohlcv_managed_v1.json) contains disjoint
`active_tickers` and `watch_tickers`. For each A0-confirmed revision:

- Archive the exact previous policy at
  `data_static/a1_ohlcv_managed_history/<old-file-SHA256>.json` and bind that hash
  in `previous_policy_sha256`; increment revision once.
- A new focus member or re-entry has START_UPDATE; a removed focus member has
  MOVE_TO_WATCH. Each carries a stable event ID and actual A0 comment reference.
- The adapter refuses an incorrect parent, duplicate/unrecorded changes,
  focus/watch overlap or silently dropped watch history. Re-entry reuses old
  bytes and does not create duplicate price targets. A genuinely necessary stop
  such as delisting, rights failure or permanent source loss needs its own
  evidenced Source handling; do not silently delete or redirect the issuer.

The offline adapter checks config consistency, not GitHub authority. Existing
protected A0/Source acceptance and dispatch still apply. Stable plan/event IDs
support that existing route; this is not another canonical job ledger.

## Calendar and existing daily job

Revision3 adds **SPY as one shared Source benchmark tracking target** under
[A0 event A0-SOURCE-SPY-START-UPDATE-20261030](https://github.com/wscha231/r1000-quant-engine/issues/448#issuecomment-6511494400).
Source FOCUS/tracking therefore becomes821: the original820 retained ticker
keys plus SPY. The static inventory and investment candidate cohort stay820;
no original stock is removed and watch history is retained. Exact revision2
bytes are archived as
`data_static/a1_ohlcv_managed_history/4eedd6c91df42b9d54786f08d0b2a56000e528df577c749de302edfec16f41f6.json`.
The revision keeps the existing automatic flag and null execution authorization;
it supplies no Owner execution grant, budget, schedule change or activation.

Reuse the existing SPY665 raw/split generation through2026-10-23 and its
original receipt/asset evidence through the reviewed private Source contract.
Resolve the actual missing window from those bytes and a fresh calendar; do
not infer missing history from SPY being absent from the static820 index or
automatically backfill to2016. An older820-only control must fail against the
new policy before I/O. A small MU/SPY witness still needs an explicit subset,
a policy-wide821 authorization and its separate deployed, bounded contract.

Reuse the one existing `free_data_daily_update.yml` schedule at **00:30 UTC
Tuesday-Saturday**, which is **09:30 KST Tuesday-Saturday**: normally 3.5 hours
after the winter US close or 4.5 hours after the summer close. GitHub scheduling
can be delayed. Early-close days use the same later scheduled slot; no duplicate
scheduler is created.

The adapter reuses the existing NYSE calendar gate and independently requires
at least **120 minutes after the actual close**. Weekends, holidays and stale
sessions skip. Force cannot bypass this buffer. It records the session and due
time instead of inferring the US close from a fixed Korean time.

The managed collector separately gates its actual inclusive request end,
`session_dateT23:59:59Z`, plus15 minutes, before reading credentials or starting
Drive/meter/reservation work. The prior23:30 UTC slot could have a completed
NYSE session while that UTC-day endpoint was still in the future. An on-time
managed run at that slot must wait; a sufficiently delayed run or a separately
authorized later manual request still needs both clock gates. The revised
00:30 slot is after the unchanged00:14:59 UTC provider boundary; it moves both
jobs in this shared workflow. This clock fix does not certify recurring private
refresh or downstream completion. No real-time
entitlement is assumed.
[Alpaca's historical bars API](https://docs.alpaca.markets/us/reference/stockbars)
defines an inclusive end and a15-minute delay without real-time feed access.

An early endpoint returns `SKIP_PROVIDER_ENDPOINT_WINDOW` with a replayable
`a1-managed-no-capture-v1` marker, the exact market/provider clock proofs and
zero provider/Drive requests. It is a wait, not a completed refresh. A later
run still reserves its full slot; no failure or skipped interval is refunded.
Replay recomputes both gates at the original observed clock, while the prior
`SKIP_MARKET_WINDOW` marker remains verifiable under its original contract.
Execution rechecks the endpoint after its durable reservation; if the session
changes or the clock regresses, it records BLOCKED before any provider GET.

### Shared legacy UTC date effects

A0 accepted the later real UTC clock for the existing legacy `daily_update`
job as well as the optional private job. For completed NYSE session D, moving
from D23:30 to D+1 00:30 retains session D but changes the civil collection and
decision date. The legacy job still runs on scheduled events when the private
job is disabled; managed-only manual requests continue to skip the legacy job.

The existing bootstrap supplies price start 2016-01-01, max 80 target-book/scored
tickers and batch 40, without passing an end or refresh-through date. Its price
child's UTC-relative default requested end therefore moves from D+2 to D+3.
The unchanged stale rule is age greater than 2 calendar days: a cache ending
D-2 changes from age 2 to age 3 and can enter the download set. Actual request
counts and costs can increase even though the existing bounds stay unchanged.
Requested end is not actual coverage; manifest end and common end still come
from retained bars. No required same-session coverage is created by this clock
change.

Macro decision/asof and dated archive keys follow the real later clock, while
the report's exchange session remains D when its calendar gate permits it.
Keep actual collection/publication metadata and never backdate it to preserve
the prior date. Legacy research caches and proxy replay outputs remain separate
from private A1 originals and accepted Paper/account state.

The existing readiness 00:15 UTC slot now precedes Source 00:30. Selection 01:15
can also precede a Source job using its full 90 minutes, before any queue delay.
The full 5400-second Source reservation is unchanged and does not bound queue
delay. There is no Source-to-readiness receipt/event dependency in this change;
fixed cron order does not certify publication, consumer ACK or operational
three-normal-plus-one-recovery acceptance. Those remain separate work.

The existing daily job prepares `outputs/a1_managed_ohlcv/refresh_plan.json`,
shows focus/watch/add/re-entry counts in its GitHub run summary, and copies the
non-sensitive plan to its existing
`research_runs/<branch>/<run>/a1_managed_ohlcv/` output location. Invalid input
revokes prior success with BLOCKED_INPUT; an output alias to input is refused.

```powershell
python -m tools.prepare_a1_managed_ohlcv `
  --inventory data_static/a1_ohlcv_inventory_v1.json `
  --policy data_static/a1_ohlcv_managed_v1.json `
  --market-gate outputs/free_data_daily_update/market_gate.json `
  --output outputs/a1_managed_ohlcv/refresh_plan.json
```

## Exact activation boundary

**Actual private820 daily collection remains disabled.** A Draft PR is not
deployed automation. The separate daily yfinance action is capped80 target-book
tickers; its green job does not mean the private820 histories were updated.
The execution adapter reuses the collector, timeout and meter primitives without
changing their implementation or the original campaign guards.

The missing execution dependencies are actual account-bound private research
retention/purpose terms and a reviewed standing maintenance contract binding
deployed pins, one writer, private storage, bounded API/Drive/storage/runtime
costs, original receipts, gap/CA/identity checks and idempotent checkpoints.
Free-plan text or API success alone does not certify rights. Do not renew/reset
expired993/174 authorizations or invent a numeric budget. After those evidence
bindings, the existing Source owner can validate a small authorized incremental
witness before wider operation. No Source/PIT, ER, portfolio or trading change
is implied by reuse, tracking or successful collection.

## Bounded automatic execution, implemented but disabled

`tools/alpaca_sip_managed_refresh.py` is the execution adapter in the existing
daily workflow. It uses `capture_one_group`, original ZIP/raw/split verification,
content-addressed private writes, `OwnerDrive` and `RuntimeMeter`. It introduces
no separate cron, downloader or canonical ledger. The one existing schedule is
00:30 UTC Tuesday-Saturday; the shared NYSE calendar independently requires close+120
minutes and a fresh completed session. Holidays/weekends skip. Manual force in
the older daily job cannot bypass the private adapter's calendar or rights gate.

The optional job shares `a1-private-research-single-writer` with the historical
Source workflow. A cancellation, replaced pending job or unknown publication is
not a completed update. Every observed workflow run reserves a slot; only an
actual skipped managed-job record proves it produced no Source checkpoint.
Unknown/failed prior attempts stop continuation. Never blindly rerun a workflow
that also contains the older daily replay work.

Three independent enablement conditions are required: the protected policy's
`automatic_capture_enabled=true`, repository variable
`A1_MANAGED_OHLCV_ENABLED=true`, and private `A1_MANAGED_OHLCV_CONTROL`. Revision2
prepares the policy condition while retaining the exact820-member roster,
120-minute buffer and null `execution_authorization`. The original revision1
bytes are archived under their actual SHA256. This policy change creates no
secret, variable, OWNER attestation or numeric maintenance grant. The existing
calendar, deployment, rights, budget, identity and journal gates all remain.

Archived revision1 still returns `WAIT_OWNER_EVIDENCE` before credentials or
remote reads. A true policy without the private contract instead refuses
`MANAGED_CONTROL_REQUIRED` at the same no-remote boundary. Neither status proves
that all current account-rights evidence is absent. Existing scoped Source
acceptances must be matched to this distinct standing-maintenance binding;
a spent or expired one-session grant cannot activate this adapter. The existing
registered tests pin the original revision1 oracles separately from actual
revision2 transition and missing-contract tests.

The shared workflow itself is an exact managed Source code pin. After this
schedule change is protected and deployed, actual execution still needs the
existing control and OWNER grant bound to that deployed commit and workflow
SHA, with reviewed rights, original journal, cumulative limits and a valid
execution window. A cron-only change does not renew a grant, increase budgets,
enable private capture or extend a consumed/expired offline research purpose.

On2026-10-26 Root's separate finite T2 preparation reused the existing account
review, three original rights documents,108 original accounting records and
the retained MU group. It appended/read back six immutable private evidence
objects and a genuinely empty managed journal; selected MU coverage remains
2016-01-04..2026-10-13. Actual preparation used zero provider requests/dispatches,
63 Drive requests and142893 stored bytes. Both finite preparation reservations
remain charged, including an earlier local pre-import watchdog refusal; the
original40of40 Source dispatches are still spent. This is a selected evidence
binding, not a fresh820-name audit, Source/Reader admission or activation.
Use the actual private references and current receipt when preparing a separate
one-MU maintenance contract. No private object IDs or credentials belong here.

### Actual standing contract required before activation

The private control has schema `a1-managed-sip-maintenance-v1`. Its authoritative
values must come from actual owner receipts and separately reviewed permission:

| Binding | Required fields/evidence |
| --- | --- |
| Scope | `repository`, `task_key`, exact inventory/policy byte hashes, sorted `authorized_tickers`, explicit `backfill_tickers`; a policy revision needs a matching reviewed contract. |
| Finite window | `not_before`, `expires_at` (up to31 days), `max_runs` (up to40), `max_symbols_per_run`, `max_active_seconds_per_run` (up to4800); these bounds are implementation ceilings, not granted amounts. |
| Cumulative costs | Original `opening_usage`, actual `opening_evidence_ref`/SHA, explicit `per_run_allowance`, `cumulative_ceiling`. Reserve every slot in full. Preserve opening provider/Drive/bytes/storage/active-seconds/dispatch costs and unresolved reservations; never reset the993/174 campaigns. Each slot reserves the full5400-second job timeout including setup/publication, regardless of a shorter worker limit. |
| Account and private storage | Actual credential binding, owner hash and distinct existing root/data/journal/evidence folder IDs, same OAuth owner, private permissions and at least2GiB verified free space. Nothing sensitive belongs in GitHub. |
| Rights | `rights_ref`: `a1-reviewed-account-rights-v1`, exact binding, provider, personal noncommercial purpose, reviewed historical-SIP and private-retention permissions, actual source-document refs. Read back all bounded source documents. Supplier expiry is checked only if explicitly documented; execution expiry is not supplier expiry. |
| Opening accounting | `opening_evidence_ref`: `a1-managed-opening-accounting-v1`, exact opening usage/binding, original-campaign preservation, unresolved costs reserved, actual source-document refs and the same `source_history_sha256` as the control. Hash the original Source workflow's complete bounded run prefix (ID/attempt/head/status/conclusion/created/updated; sorted by ID). Missing pages, active runs, added runs or older rerun attempts block maintenance pending reconciliation. Owner review is explicit; this adapter does not infer old platform cost from missing receipts. |
| Original reuse | `bootstrap_ref`: `a1-managed-reuse-bootstrap-v1`, deployed inventory hash, opening-usage/evidence hash and existing provider groups/receipt refs. Reuse asset IDs from verified scoped archives or retained standalone `asset_identity_refs`, as described below. Reconcile only selected groups' actual bytes; compare stable asset IDs and hold missing/changed IDs. The separate2026-10-26 preparation supplied a selected MU binding with original clocks; it does not certify unrequested siblings or the whole roster. |
| Protected deployment | Exact reviewed PR HEAD/merge, protected current master ancestry and LF-normalized `code_pins` for every runtime dependency listed in `PIN_PATHS`. A Draft is ineligible. |
| Standing owner grant | An actual immutable OWNER comment on A0, created after deployment and within the execution window. Exactly one `A1_MANAGED_SIP_EXECUTION_V1 <JSON>` line binds `control_sha256`, `rights_sha256`, `opening_evidence_sha256`, expiry and explicit rights/budget review booleans. The control hash excludes only `approval_reference`, whose real comment ID is returned after posting; do not predict an ID or invent an auth hash. |

Rights documents and opening-accounting evidence are separate. API success,
free-plan text, privacy policy or a generic customer agreement cannot substitute
for missing account-specific retention/purpose review. Implementation ceilings
and synthetic test controls do not approve any new numeric resource grant.

### Incremental data and durable continuation

FOCUS and WATCH both receive tracking. The adapter reads back only relevant
original groups, verifies raw/split provenance and derives each last observed
date from actual normalized bytes. It requests only the missing interval;
already-current names reuse existing data. Retained bootstrap cutoffs require
complete raw/split NYSE grids across the
original receipt window. A last bar never certifies an earlier missing session;
required gaps stop for explicit lifecycle/coverage reconciliation before new
provider requests. Unrequested siblings do not gain a certified cutoff.
Twelve-only names remain held until
an explicit provider-transition/backfill scope is reviewed. No old Twelve bytes
are overwritten or silently represented as Alpaca coverage. Unsupported assets,
no-data and incomplete session grids remain held with separate reasons.

An original asset ID can be reused directly only after
`verify_archived_group` validates the selected raw archive, normalized bytes
and receipt, including a valid non-null `cohort_scope`, matching archived
`asset_precheck`, response SHA256, URL, clock format, symbol, HTTP status and
supported-asset state. No standalone copy of that same response is required.
Legacy archives without a verified scope retain the standalone fallback.
An explicitly supplied standalone reference is always checked; null still
holds the security, malformed references refuse, and conflicting IDs refuse
the run before provider requests. A later corrupt archive blocks the run even
when earlier archives supplied valid IDs.

Coverage needs and identity-proof needs are separate. Later sessions reverify
the relevant original identity even when their coverage comes from the linked
completed journal. Identity-only inspection does not certify a new historical
grid or replace a newer journal cutoff. Coverage-held targets contribute no
new identity. Every new missing window still requires the existing fresh,
metered provider asset check and stable-ID comparison. The archived ID is an
equality witness at its recorded collection, not current freshness, historical
issuer identity, timestamp causality, supplier rights or PIT admission. This
reuse changes no original full-grid, budget, lease, checkpoint or rights gate.

Each run must publish/read back an immutable RESERVED checkpoint before provider
I/O and a linked terminal checkpoint afterward. A later run requires both and
the exact finalized meter artifact including terminal-publication costs. Missing
meters, changed attempts, broken chains or any prior BLOCKED state fail closed;
partial raw packs stay intact for explicit reconciliation, not automatic replay.
The final safe artifact is `a1-managed-ohlcv-<run>`; actual originals stay private.
Checkpoints are the refresh namespace, not a replacement investment ledger.

A holiday/outside-window return writes an explicit `a1-managed-no-capture-v1`
artifact before credentials, with the actual clock/calendar and zero Source
I/O. Continuation authenticates that artifact and recomputes its calendar;
missing checkpoints alone are never zero-cost proof. Such slots retain their
full reservation. Already-current bootstrap cutoffs are saved in the terminal
coverage map so a bounded batch can progress past reused names to the tail.
The shared concurrency lock prevents simultaneous Source work; the full legacy
run/attempt fingerprint separately detects intervening Source activity. A
changed fingerprint requires reconciling actual extra costs and a new reviewed
standing contract, never silent subtraction or budget renewal.

An incremental update is complete only when raw and split grids both cover every
requested NYSE session. A last-day bar alone is insufficient. Newly listed or
halted names with gaps require lifecycle review; do not invent prelisting bars.
New split-adjusted segments are separate immutable research generations; this
does not retrospectively certify an adjustment/CA chain across old generations.
Collection clocks are recorded; original publication time remains unknown when
the provider supplied none. Historical issuer identity, CA/PIT and investment
admission remain false, even after a successful private price refresh.

Offline tests inject synthetic transport/owner storage and exercise the existing
collector and real meter; no test is an actual provider/Drive execution receipt.
Operational activation and the first small real witness remain blocked pending
the missing evidence and protected deployment. No activation is claimed here.

### Select a bounded witness without changing the managed roster

The private standing control may include `execution_tickers`: a nonempty,
sorted, unique list no longer than `max_symbols_per_run`. Every selected name
must belong to both `authorized_tickers` and the exact deployed FOCUS/WATCH
policy. The full policy still has to be covered by the authorized roster.
Only the explicit subset enters bootstrap, identity and incremental collection;
unselected names keep their history and receive no fabricated cutoff or hold.
Omitting this field preserves the existing full-policy scheduling behavior.

The subset is immutable within the reviewed control and its OWNER grant hash.
Scope and restored coverage/hold keys are checked before a new reservation.
Changing the subset changes the control hash: it cannot continue a populated
journal for the old control. A later expansion needs reviewed continuation
accounting, original reuse receipts and a distinct valid control/grant; never
clear old states or reset opening costs to switch scopes.

Require the new reviewed deployment and exact code pins before using this
field. Older code accepted extra control keys but did not enforce this subset.
This option creates no execution grant, numeric budget, enablement or Source/PIT
admission, and does not change the calendar, private rights or publication gates.

An explicit manual dispatch with `managed_refresh=true` runs only the guarded
managed job: the legacy `daily_update` job is skipped so a small witness cannot
also initiate its free-data engine validation/replays or cache synchronization.
Ordinary scheduled runs and manual requests with `managed_refresh=false` retain
their existing daily behavior. This uses the same workflow and schedule.

## Opt-in daily roles and weekly retained history — 2026-11-10

This extension is code preparation, without activation, provider rights,
Source/PIT admission or portfolio authority. Empty/absent `cadence` retains the
legacy contract only when absent: a present null/malformed object refuses.
Existing607 controls, expired grants, opening costs and private journals are not
rewritten. Execution still needs a protected deployment, exact ten code pins,
the immutable OWNER grant, account rights and all original budget/Drive gates.
The five changed paths add no collector, scheduler, Registry or ledger.

An optional control `cadence` has schema `a1-managed-tiered-cadence-v1`, an exact
`roster_ref`, `source_refs`, the existing monitor file's exact
`monitor_contract_sha256`, its separate `monitor_helper_sha256` and exact
`etf_universe_sha256`, an explicit `max_priority_candidates` no greater
than60, `holdings_binding`, and `weekly_catchup` (normally null). The existing
OWNER approval binds every field through the control SHA; flags in the roster
cannot approve themselves. Reference sizes/hashes are checked with the existing
private read primitive and charged to the same actual meter. Source proofs have
at most32 distinct references/16MiB total, each at most2MB. The monitor source is
`docs/run287_daily_research_monitor_contract.json`; reuse its exact42 ETF union
through the existing rotation policy/universe API, not another ticker list.
Expected pins refer to actual deployed bytes, including Git LF where deployed.

The separate helper pin is mandatory only in an opt-in cadence. It does not
extend or rewrite the legacy607 ten-path PIN_PATHS/control. Before importing the
ETF helper, the caller reads its fixed existing repository path and checks its
Git-LF code SHA against the externally approved control. It then binds the actual
imported module origin and both pure functions' executable code to that same
reviewed source (compiled with the current Python optimization mode). A replaced
function or a stale/different imported implementation refuses before provider
work. The sorted ETF ticker union's canonical `encode()` SHA must also equal the
control's `etf_universe_sha256`; merely retaining42 names is insufficient.
Monitor config drift, helper drift and same-count basket substitution are distinct
refusals. Neither expected pin is learned from the untrusted roster or its flags.

Only helper **code** may reverse CRLF to LF, and only when that exact canonical
byte hash equals the external expected code pin. The result retains both
`expected_GitLF_sha256` and `observed_file_sha256` plus the normalization method.
This is execution-code compatibility, not rewriting an original observation,
market-data hash, previous control, proof or historic receipt. Other code changes
refuse. No global Git setting, source file or original fingerprint is rewritten.

Independent A6 rejected e97's unpinned transitive helper with a counterexample:
unchanged roster/monitor/proofs/control could add AAPL as an ETF by changing only
the helper. That REQUEST_CHANGES evidence remains preserved. New helper-binding
evidence must apply to the corrected HEAD; the earlier47×2 author passes and
e97 counterexample do not certify the fix.

The immutable roster schema is `a1-managed-priority-roster-v1`. It declares
`usage=RESEARCH_ONLY`, aware `as_of`, `available_at`, `expires_at`, the existing
A0 comment `source_reference`, `holdings`, and explicit `roles`. Every role has
a reviewed original `source_sha256`/`source_reference`, independent source bytes
from the control-bound references, original aware clocks and expiry. PRIORITY
and OPPORTUNITY scopes are RESEARCH_ONLY. An opportunity additionally needs a
unique event ID and V1/V2; V0, duplicate and future evidence refuse. Sixty is a
proposal ceiling, not a chosen universe, holdings or Registry activation.

UNKNOWN holdings must carry `tickers=null`; they are not empty or complete.
Independent ETF/candidate roles remain available while the result explicitly
says `PARTIAL_HOLDINGS`. Any non-UNKNOWN holding state requires an independently
reviewed `holdings_binding` in the OWNER control, with the exact portfolio mode,
portfolio kind, status, original positions SHA, verified sorted ticker set,
as-of/availability/expiry and source reference. The ticker set must match the
roster exactly; hash existence alone cannot authenticate a changed holding.
ACTUAL requires ACTUAL_ACCEPTED origin. A CSV path, stale Paper state, model
positions, a body VERIFIED flag, missing/NaN quantities or zero-filled values
are not such an origin. The Source adapter neither parses those quantities nor
creates their trust: the existing accepted-state owner must verify and pin that
original positions-to-ticker binding before approving the control.
RESEARCH_ONLY can explicitly attest NO_POSITIONS/RESEARCH_NO_POSITIONS or
NOT_CONFIGURED/RESEARCH_NOT_CONFIGURED with the same source/clock proof;
NOT_CONFIGURED remains a partial completeness state, never an Actual empty.

Actual request order is HOLDING, then ETF, PRIORITY, OPPORTUNITY, then WATCH.
Multiple roles use the highest priority once. Within a role, oldest verified
coverage precedes ticker order. Both selection and actual provider grouping
preserve that order: batches split by `(role_rank,start,end)`, with candidate
order inside a batch. A holding sharing an old window with WATCH cannot pull
that WATCH ahead of an ETF in a different window. Existing completed same-session
names are skipped before the bounded selection. Outside policy/authorized
scope names are reported, never implicitly captured or appended to the seed.
Missing price/financial evidence, stale roles and held assets preserve history
and candidates; they do not delete them or certify downstream research readiness.

The existing00:30 UTC Tuesday-Saturday schedule is unchanged. Normal Saturday
uses the actual week-ending completed NYSE session. Calendar selection preserves
holidays, early close and DST, the120-minute close buffer and unchanged provider
UTC-day-end-plus15-minute gate. WATCH is not due every weekday; pending weekly
names and role-specific current/held/pending counts remain visible. Daily roles
may exhaust the existing cap, leaving WATCH pending without a budget increase.
No Sunday/Monday slot exists, so automatic2–3-day weekend processing is NOT
CONNECTED. A small witness is not completion of the retained universe.

For a holiday Friday, the unchanged daily18-hour age guard can reject Thursday
at Saturday's slot. Only an explicit `weekly_catchup` can select that older
session: mode WEEKLY_CATCHUP, exact Monday `week_start`, actual terminal `session`,
`not_before` and `expires_at`. Its window must fit the original control, start
after the actual close+120minutes and end by next Monday00:00 New York. The
selected session must still be the latest completed session. No Sunday label,
force bypass or global freshness increase is introduced; every other job keeps
its old gate. The replayed no-capture proof uses the same exact control contract.

The existing append-only reservation/terminal journal additionally pins the
cadence hash. Roster replacement or control mismatch stops before continuing a
foreign chain; it cannot reset usage, skip an unreconciled failed run or refund
attempts. A mid-group budget interruption preserves original published bytes
and failed costs, while the BLOCKED journal still needs explicit reconciliation.
An empty response is held/no-data, not successful coverage. A missing/held ETF
does not remove an otherwise independently eligible subject.

This v1 freezes an exact roster; it is not perpetual dynamic roster automation.
Holdings changes, new temporary opportunities and priority reselection require
an existing A0 OWNER rebind proposal with new exact roster/source pins and
continuation accounting. `EXACT_OWNER_REBIND_REQUIRED` and
`STOP_PRESERVE_JOURNAL_AND_USAGE` are output metadata, without settings writes or
approval. A hash mismatch may be corruption, not merely a roster update: retain
the failure and require review, never automatically accept its replacement.

Synthetic validation uses the already registered
`tests/alpaca_sip_managed_refresh_smoke.py` in normal and optimized Python.
It covers actual provider ordering across mixed roles/windows, partial budgets,
same-session reuse, pending weekly work, UNKNOWN vs research-empty holdings,
one-character ticker tampering, V0, outside scope, empty responses, role expiry,
calendar boundaries, journal/control changes and absence of budget resets.

## Revision4: two peer-price tracking gaps

[A0 accepted FN and AAOI tracking](https://github.com/wscha231/r1000-quant-engine/issues/448#issuecomment-6935720514)
adds only those two names: 821 to 823 Source tracking targets. The scoped existing
price lookup did not resolve their original/generation receipts; this does not
prove global Drive absence. Preserve all prior 821 members and watch history.
The 820 retained inventory remains immutable. Exact revision3 bytes are archived
under policy-history SHA
`242c8f001f7240c55c1730439d4a679e837fa5070b428cafd8780742f5a7b367`.

Source tracking is not investment-candidate or portfolio admission. Preserve the
existing preparation flag true and null execution authorization; a boolean is
not dispatch authority and this revision does not activate collection. Reuse
the managed preparation/refresh and Reader routes. Actual collection still
requires deployed-code, rights, single-owner and bounded execution evidence.
The old campaign ending 2026-10-14 is not a current-price fallback. Missing
values remain UNKNOWN until original/normalized receipts, identity, sessions and
RAW/SPLIT bases are verified; no Source/PIT/training/ER/A5 authority is created.

An existing control bound to revision3/821 must not be reused as an823-target
authorization. Resolve the current active control and synchronize the newly
deployed policy/receipt/budget pins before actual collection. Preserve any
active writer and fail closed on mismatched scope rather than expanding its
authority. This preparation does not certify a scheduled update.

## Optional one-run first-capture identity expectation

An absent `first_capture_identity` keeps the old stable-original requirement:
missing identity proof holds the component before any provider request. A newly
tracked security may instead use the explicit
`a1-managed-first-capture-identity-v1` control profile, with exactly these fields:
`schema`, `expires_at`, and an `assets` map keyed by the exact execution symbols.
Each asset contains `sdk_ref` (the existing private file-id/hash/byte reference),
`observed_at`, `symbol`, `id`, `exchange`, `asset_class`, and `status`.

This is one run, one to four symbols, with `max_symbols_per_run` equal to that
count and identical explicit execution/backfill sets. It is not a cadence mode.
For every SDK observation, require
`observed_at <= not_before <= now < control expiry <= profile expiry <= observed_at + 24h`.
The live meter deadline remains no later than the control expiry, and clocks are
checked again after private reads and before each provider call. The control's
existing OWNER digest binds this entire profile. Rights, credential binding,
opening costs, source-history fence, deployed-code pins, run history, durable
reservation and NYSE/provider-window gates remain unchanged; a new namespace
cannot reset costs or authorize a replay.

The private SDK object must actually retain its normalized `asset_class` shape.
It is not rewritten into a REST response with `class`. All SDK originals are
hash/readback checked before provider access. Only a component with no prior
coverage, held state, archive membership or original identity may bootstrap this
way. An incomplete or unverified prefix remains held.

The existing same-account `precheck_assets` first captures a real REST original,
checks its UUID/exchange against the bound expectation, and preserves that
original through existing content-addressed private storage and readback. The
existing second precheck and RAW/SPLIT capture are then reused; a changed UUID,
exchange, inactive asset or missing response prevents bars. Both identity stages
are metered. Reserve the extra initial asset requests explicitly, together with
all private persistence/readback costs and any allowed bar pagination.

`first_capture_identity_evidence` distinguishes `WRITE_PLANNED`, a returned
`original_ref` with `WRITE_REF_RETURNED_UNVERIFIED`, and
`ORIGINAL_READBACK_VERIFIED`. Its response hashes, request/completion clocks and
refs remain in a BLOCKED terminal checkpoint after a later failure. Unknown
write outcomes need reconciliation, never a blind rerun. A verified current
asset reference still grants no historical identity, corporate-action chain,
Source/PIT/learning, ER, A5 or portfolio authority.

For a one-run ETF monitor catch-up, the existing first-capture identity profile
can also bind a `benchmark_window` with an inclusive `start` and exclusive
`end`. Its sole new symbol is QQQ, with exactly 22 completed NYSE sessions
ending on the worker's selected session. The OWNER control still lists every
execution ticker. It can include existing managed names, whose previously
verified originals are reused and whose collection may cover at most the last
two sessions. QQQ uses the same Alpaca SIP RAW/SPLIT contracts and both identity
checks. The scoped exception expires with the one-run control.

## Finite refresh of retained QQQ prices

The standing control can opt in with `retained_qqq_from_session` set to an
ISO session date on or after 2026-11-25. The OWNER digest binds the exact
`execution_tickers` list of 606 stocks plus SPY and QQQ. QQQ is the only
allowed policy exception. The policy roster, existing one-run discovery
profile, provider and schedule stay unchanged.

The option requires an explicit 608-symbol scope with no permitted history
backfill or previous-close overlap. It cannot be combined with discovery
or cadence controls. The grant is limited to 14 days and 10 attempts with
per-slot caps of 1,000 provider GETs, 6,000 Drive requests, 512 MiB Drive
transfer and 8 MiB storage. Existing reviewed rights, account binding,
opening usage, unresolved reservations and lower applicable limits still
govern account spend. A failed or repeated attempt continues to count
against the bound run history and follows the usual reconciliation rules.

Use the verified private RAW/SPLIT archive and stable provider identity
for each symbol. Missing baseline, identity, or any missing exchange
session before the authorized floor blocks before provider I/O. Reuse
already-current archived rows. A checkpoint completes only when all 608
components are verified for the same session, through accepted archival
reuse or a freshly verified missing interval. A partial provider result
retains its private receipts and blocked checkpoint; the same session
cannot create another completion on the same control.

For approval preparation, reconcile the complete benchmark prefix before
signing. The earlier QQQ capture alone does not prove a contiguous baseline
through November 24. Keep the A4 price bundle, private readback, Native
qualification and current risk report as downstream evidence.

## Manual SPY and QQQ archive recovery

The existing workflow accepts the manual `managed_benchmark_gap` input for
the five missing NYSE sessions on November 18, 19, 20, 23, and 24, 2026.
It uses the dedicated private `A1_MANAGED_BENCHMARK_GAP_CONTROL` and bypasses
the regular enable variable. The other manual mode and the legacy job
are excluded. The workflow keeps the existing Source single-writer group.

Use task `R1000-A1-SPY-QQQ-GAP-20261126` with `benchmark_gap_recovery=true`,
exact execution and authorized lists `["QQQ","SPY"]`, two required symbols, one
attempt, and a window of up to 24 hours. Its own existing-format #448 OWNER
evidence binds the private control, rights and conservative opening
accounting after the protected deployment. Use a separate empty private
journal and the same owner-only data and evidence folders as the original
capture. Keep the full 5,400-second job reservation. The existing quota
and cost gates still apply. Per-run maximums are four provider GETs,
256 Drive attempts, 32 MiB of transfer and 2 MiB of newly stored bytes.
The named workflow history refuses a second attempt or an incomplete
census even if the private control or authorization window changes.

The worker checks the fixed calendar and delayed-feed endpoint. Before the
first provider request, both archived asset identities and complete raw/split
grids must end November 17. The exact missing interval is November 18
through November 24 inclusive. A complete run reads back all 20 raw/split
cells, emits the original and normalized objects and private checkpoint,
and binds the finalized meter to that checkpoint. A partial result stays
blocked and its incurred usage is retained.

For the subsequent 608-symbol control, use the original November 17 archived
groups and the verified recovery checkpoint, final meter and private group
readback as the handoff evidence. First verify each control's own journal and
that the recovered dates are the next five NYSE sessions. In the new reviewed
bootstrap, use the recovery receipt as the sole SPY/QQQ group. The older
groups remain in the archive with their original evidence for lookbacks.
Adding both versions as bootstrap groups fails duplicate-ticker validation.
The recovery checkpoint covers only the two benchmarks through November 24.
A4 still requires its separately verified November 25 608-symbol input.

### Manual SPY and QQQ archive supplement for the 2026-12-09 cutoff

The standalone A1 Benchmark Price Archive Supplement workflow is manual only.
The control fixes the SPY window to 2025-09-30 through 2025-11-14 with symbol
mapping as of 2026-10-13, and QQQ to 2025-12-09 through 2026-10-16 with
mapping as of 2026-12-09. Each end is the last included calendar day.
Two current asset GETs plus four single-page SIP 1Day RAW/SPLIT GETs give
249 symbol-sessions and 498 USD observations. This one attempt reserves
6 provider GETs, 256 Drive requests, 32 MiB of Drive transfer and 2 MiB
of storage. The exact grant specifies zero additional authorized cost.

A separate private control uses `A1_MANAGED_BENCHMARK_REPAIR_CONTROL`. Its
dispatch input is the full control SHA-256 and the immutable issue 448 OWNER
grant uses the existing managed grant format. The full digest includes both
additional code pins, the reviewed account rights and opening history, the two
expected current asset IDs, and a SHA-verified scope evidence reference. Stage
two empty owner-only child folders under the approved root with the exact names
`a1-benchmark-repair-20261209-data` and
`a1-benchmark-repair-20261209-journal`. The ordinary evidence folder may be reused.
Its bootstrap must have an empty group list and exact opening accounting.

Both jobs receive the existing `A1_MANAGED_OHLCV_ENABLED` repository variable
independently. The worker requires the literal value `true` at each preflight
and checks it again before capture credentials and transport. An absent, empty
or disabled value blocks the stage. This gate evaluates the value Actions
supplies to the job.

The authorization job has no provider or Drive credentials and stays outside
the shared Source concurrency group. The capture job rechecks approval and
run history after entering the existing single-writer queue. The approved
worker must fit between 03:00 and 22:30 UTC and refuse active recent scheduled
Source runs. The standard control admits the first master registration.
A rerun or a nonempty dedicated folder stops the scope for reconciliation.

The worker reads back the private reservation, both original RAW/SPLIT ZIPs,
their normalized objects and the terminal before finalizing the meter. The
published artifact contains safe counts and hashes. The private reader
`read_complete` takes the terminal reference and the final meter bytes and
digest from the accepted artifact. Its output is keyed by session and symbol.
These are retrospective research observations. Current asset IDs and request
mapping dates establish neither historical identity nor PIT availability.
Daily Source frontiers and all existing approval and settings paths are separate.

#### One recovery after the unmetered benchmark failure

The recovery control's **benchmark_repair_recovery** object identifies run
49123442867, attempt 1, its protected producer SHA and the immutable private
reference to the original unsigned control. The fresh post-deployment
issue 448 OWNER grant binds the entire new control, including this reference.
The preflight requires exactly the original failed dispatch and the active
recovery dispatch in the workflow history. It checks both hosted jobs and
both result-only ZIPs against the pinned hashes. Any additional registration
or rerun blocks recovery.

Before reservation, capture reads back the original control and verifies its
old grant, account, rights and exact scope. Opening accounting carries the
full 6 GET, 256 Drive request, 32 MiB transfer, 2 MiB storage, 5,400-second
and one-dispatch reservation. The original reported counters do not replace a
final meter. The new ceiling is the carried opening plus one unchanged slot.
Use common private opening and bootstrap evidence tied to the original
Source history digest after rechecking the current prefix. Read back the
same dedicated folders and require both to be empty.
Only the recovery control adds the reconciliation verifier to its code pins.

## Reconcile a retained session with official trading suspensions

Use the manual A1 session reconciliation workflow for a failed managed
608-member close whose retained RAW and SPLIT archives cover every member
except a bounded set of officially nontrading securities. It takes the
same private Source single-writer lock. The original run, journal entries,
price objects, final usage and cumulative reservations remain authoritative
and immutable. No calendar aging override, bar capture or synthetic close
is involved.

Prepare an `a1-managed-close-reconciliation-request-v1` in the original
owner-only evidence folder. Bind the original unsigned control and its actual
OWNER comment, the attempt-one failed run's exact safe artifact ID and zip
SHA-256, the original reservation and blocked terminal, and the private
post-session lifecycle audit. References use the existing file ID, byte count
and SHA-256 shape. The audit must account for every held security on the
explicit session, cite the matching issuer's official SEC filing and record
an official suspension before the regular open with a null closing bar.
Benchmarks must have genuine prices. Usable rights for private archival
replay and the supporting supplier documents are reread before reuse.

Dispatch only after an immutable OWNER comment on #448 pins the request, the
protected master head, session and expiry under
`A1_MANAGED_CLOSE_RECONCILIATION_V1`. The control expires within one day of the
comment. The existing archive verifier rebuilds all retained observations
from original response members, and each security must have exactly one RAW
and one SPLIT row for the requested exchange session. Completion is then
published as a content-addressed `a1-managed-close-completion-v1` record in
the original evidence folder and reread. Identical authorized inputs reuse the
same bytes. The hosted artifact is a metadata-only receipt after readback.
`COMPLETE_RESEARCH_ONLY` accounts for the whole roster with separate observed
close and official nontrading counts.

This dated completion has no fabricated bar for a suspended security and no
PIT, valuation, portfolio or A4 Native admission authority. A consumer of the
old managed price checkpoint still applies its own exact-close and original-run
tests. Connect a consumer only when its reviewed contract understands the
separate completion schema and verifies the actual hosted receipt.

### Continue from a reviewed close

A new exact OWNER control for the retained 608 route can bind
`reviewed_close_continuation` with `artifact_id`, `target_session`,
`request`, `completion` and `target_lifecycle`. The control allows one run
and binds the target to the next NYSE session after the archived completion.
The three object references use the existing byte length
and SHA-256 format. Include `tools/reconcile_a1_managed_close.py` among the
deployment pins for this option. The existing opening evidence, budget ceiling
and run history checks still apply. Carry forward every old reservation.

Use the published close completion and its original request as archived
evidence. The bootstrap must list the exact original raw/split receipts for
the 606 observed members. Supply a separately reviewed
`a1-managed-close-continuation-lifecycle-v1` with the next exchange session,
`observed_at`, `expires_at` and the two official suspension entries under
`lifecycle`. The entries retain the same issuer, venue and symbols and have
null closing prices. The witness must remain valid through control expiry.
If the scheduled run sees a newer completed session, it still requests only
the bound session. The scheduled market window and supplier availability delay
must pass. A future session or session without its own lifecycle proof blocks.

The collector revalidates the archived baseline and requires 1,212 raw/split
rows for the 606 observed members, including SPY and QQQ. Its checkpoint keeps
the full 608-member scope and records the two nontrading dispositions outside
price coverage. The rebind uses a fresh OWNER-reviewed journal and opening
accounting under the unchanged ceiling. The original BLOCKED journal, meter
and archived completion remain immutable.

A managed COMPLETE can be the parent of the next session without a new
BLOCKED reconciliation. The alternative continuation binds the hosted
`artifact_id` and `artifact_sha256`, exact `parent_control`,
`parent_reservation` and `parent_checkpoint` references, and the existing
`target_session` and `target_lifecycle` fields. Verify the original OWNER
grant, successful managed job, final meter and exact parent receipt groups.
Use a distinct journal and carry each prior reservation at full allowance.
The next run must still fit every original cumulative ceiling after that
carry-forward. If the parent used the last available reservation, the ordinary
continuation remains blocked. A separately reviewed one-slot renewal is the
only optional exception described below; an old grant never authorizes it.

This branch carries the same two officially nontrading members from the
previous COMPLETE. A change in membership or a gap between exchange sessions
blocks. Validate a separate official witness for the next date. The A4 proof
keeps its existing fields. In this branch `completion_sha256` is the hash of
the accepted prior COMPLETE checkpoint.

For a mixed same-session parent, the collector can use the closing-session
coverage and provider IDs from the parent replay in the same execution. This
requires an exact match with the child's bootstrap groups, distinct IDs and a
valid target lifecycle. Current-session asset checks, price capture, storage
readback and the final meter follow the existing collection path.

### Explicit one-slot budget renewal after an exhausted COMPLETE

This is a new OWNER decision for one adjacent session, not a refund or an
automatic renewal. It requires a new immutable post-deployment
`A1_MANAGED_SIP_EXECUTION_V1` comment. In addition to the existing exact
control, rights, opening, expiry and review fields, that comment must include
`budget_renewal_sha256`, the canonical JSON hash of the control's optional
`budget_renewal` object. A legacy grant without that extra exact digest is
rejected. Do not generate a grant, raise a configured budget or activate a
control as a side effect of preparing or merging code.

The object's exact fields are:

| Field | Required binding |
| --- | --- |
| `schema` | `a1-managed-single-slot-budget-renewal-v1` |
| `parent_control_sha256` | Canonical verified parent control hash, excluding only its approval locator |
| `parent_checkpoint_sha256` | Exact COMPLETE checkpoint reference in the existing continuation specification |
| `parent_reservations_sha256` | Canonical list of all prior workflow records since the parent's opening, sorted by ID; each retains `id`, `run_attempt`, `head_sha`, `status`, `conclusion`, `created_at`, `updated_at`, including the scheduled refusal when bound below |
| `carried_opening_usage` | The full original opening plus every prior slot reservation, exactly equal to the exhausted parent ceiling and the child's opening |
| `additional_allowance` | Exactly the unchanged parent per-run allowance plus one 5,400-second job reservation and one dispatch |

The standard renewal requires the parent to be the last completed run in its
full bounded history, with all its slots consumed. Active, rerun or incompletely
enumerated records block renewal. The child starts after every carried run has finished, has
one run in a window no longer than 24 hours, uses a distinct journal and grant,
and retains the 608-member scope, account, rights and adjacent-session contract.
Its ceiling is exactly its carried opening plus that one reservation. Neither
the per-run allowance nor the worker duration may increase. The old parent,
reservations and actual final meter remain unchanged. Missing provenance,
lifecycle evidence, deployment pins or source-history verification still block.

An OWNER may add `post_parent_refusal` to this renewal for the historical
scheduled rejection produced by the audited `31bd5caf38f78ac2421f89e39ebcb3b8e26acc7b`
worker. Its fields are `run_id`, `job_id`, `artifact_id` and `artifact_sha256`.
The entire renewal, including this object, is covered by `budget_renewal_sha256`.
Require exactly two completed attempt-1 records in order within the parent's
original window: the one-slot same-session recovery COMPLETE and the scheduled
failure at the same producer SHA. Verify the scheduled run, managed job,
checkout and refusal steps, and the hosted single-member `managed_result.json`
artifact. The specific `MANAGED_SAME_SESSION_NEW_SLOT` schedule refusal occurs
before credentials, metering, or reservation in this producer. The parent's
private journal must still contain exactly its original RESERVED and COMPLETE.
Both runs remain in the history digest. The complete reservation is carried
forward in full. The child starts after both runs finish and may reserve only
its one newly approved slot.

For the December 7 continuation, the OWNER may also bind both named entries
in `post_parent_followups`: `window_refusal` and `lifecycle_only`. Each uses the
same `run_id`, `job_id`, `artifact_id` and `artifact_sha256` fields. For
`lifecycle_only`, `job_id` is the successful lifecycle job that uploaded the
artifact. The original `post_parent_refusal` is still required. Require four
distinct completed attempt-1 runs in order. After the parent's original
expiry, verify the scheduled `MANAGED_WINDOW` denial from producer
`4c2de76f7790199be2844c93507e8f9167a399f4`, then the lifecycle-only manual run
from `6196d90bdd0576ad629a9cca78d6c350986b0edb`. In the latter, both price jobs
must have been skipped with empty step lists, and the lifecycle job must have
published only its reproducible stale-session gate. Verify each hosted job and
artifact digest. The managed window denial must contain only its refusal
result. Include all four runs in `parent_reservations_sha256` and all proofs
in `budget_renewal_sha256`. Carry the full parent reservation. Any other
follow-up, missing record, unverified artifact or duplicate proof blocks this
renewal.

For the December 8 continuation, the distinct
`post_parent_unmetered_debit` field binds the hosted `MANAGED_WINDOW` refusal
from 48570554401/1. It uses the same run, job, artifact and SHA-256 fields as
`post_parent_refusal`. It requires the exact 12/07 control, reservation and
COMPLETE, followed by that one completed attempt outside the parent window.
The existing hosted verification must confirm the failure step and the
single `managed_result.json` archive. The parent journal must still contain
exactly its original RESERVED and COMPLETE. The two attempts are both bound
in the history digest and this field cannot be combined with zero-cost
refusal or lifecycle proofs.

The parent keeps its one full approved reservation and its observed meter.
The later run has a separate conservative debit equal to one full parent
reservation. The child's opening is the parent ceiling plus that debit.
The child still needs its own immutable OWNER grant and can add only one
unchanged per-run allowance. Missing or repeated history, a second child
from the same parent, a changed artifact, a refund or an extra debit all
block this path. The failed run retains its original result alongside the
separate accounting debit.

The December 10 continuation requires the exact 12/09 parent 48783988268/1.
The ordered `post_parent_unmetered_debit` list begins with 48814093482/1,
48988412679/1, 49630566741/1 and 49789720407/1, each bound to its reviewed
producer, hosted job and result-only artifact. The five-run prefix retains
SHA-256 `c3749567cee7d8d89476d7208d3d4ac7c6e62090b82f4615d60579e43655b45c`.

For any additional refusal, the same list appends its unique run, job and
artifact IDs and ZIP SHA-256, in observed creation order. Each must be a
completed attempt-1 failure of the scheduled managed job after the prior run
finished. Its producer must be on the protected master history and its
workflow, worker and campaign Git blobs must match one complete reviewed
combination from #928 or #933. A mix of the two versions fails verification.
Verify each hosted checkout, failure and upload step and the original
single-member `MANAGED_WINDOW` result. The first example is run 49990549378/1,
job 154092883853, artifact 17086996754. Include every run in the newly signed
history digest and reserve the full parent allowance once per refusal.
Missing, changed, rerun or overlapping history still blocks. The child adds
one unchanged reservation under a fresh immutable OWNER grant. The December
8 continuation keeps its single-object encoding.

Check the live workflow inventory twice, before signing and immediately before
dispatch. Query the same workflow and creation-time boundary as `run_history`.
Any registration at or after the proposed start consumes the single slot,
including a delayed schedule that used the previously installed control. Stop
on a nonempty or incomplete result, even with an empty journal. Reconcile
the new evidence and issue a fresh control with a separate OWNER grant.

The existing 18-hour market freshness gate, close buffer, provider endpoint
delay and chronological session rules are unchanged. `force_run` affects only
the older daily job; it cannot open the private managed job's stale market
window. A weekend preparation is therefore not evidence that collection can
run immediately. A later eligible run may recover the explicitly bound older
adjacent session, while A4's current expected session remains a separate check.

### Recover the 82 missing prices from the 12/04 interrupted publication

Use the existing manual `managed_refresh=true` route and a fresh single-slot
control. The 608-member profile must retain the same approved account, rights,
scope, and exact adjacent 12/03 COMPLETE. The 12/04 witness must cover the
entire new control window and verify official AES and TECH nontrading for that
session. The existing deployment, market-clock, and provider-delay checks apply.

The optional `same_session_recovery` object uses
`a1-managed-same-session-recovery-v1`. Bind `failed_control`,
`failed_reservation`, `failed_checkpoint`, and `retained_manifest` as owner-only
references with byte lengths and SHA-256 digests. Bind `failed_artifact_id`,
`failed_artifact_sha256`, and the exact member-byte `failed_meter_sha256`.
The retained manifest uses `a1-managed-same-session-retained-groups-v1` with
`run_id`, `session`, and `groups`. In original symbol order it contains 131
triples of RAW ZIP, normalized gzip, and capture receipt references. Each
original must replay to both bases for its four named securities, with stable
asset IDs matching the accepted baseline.

In this mode the renewal's parent is the failed control. Use its BLOCKED
checkpoint digest for `budget_renewal.parent_checkpoint_sha256` and carry the
full failed reservation on top of the earlier opening usage. Read and validate
the failure's actual meter independently. The failed meter has an explicit
`checkpoint_sha256` of JSON null. The new successful run's final meter uses
`managed_checkpoint_sha256` for its verified COMPLETE. The new immutable
OWNER grant binds the exact control, `budget_renewal_sha256`, and
`same_session_recovery_sha256`. Each digest is for the corresponding canonical
JSON object. The existing allowance covers one manual attempt in a fresh journal.

The collector receives only the 82 missing symbols. The private COMPLETE
contains 606 prices, 1,212 paired RAW/SPLIT rows, SPY and QQQ for the common
session, and two official nontrading dispositions. Its `reused` list contains
the 524 replayed symbols. The first 131 entries in `receipts` preserve the
failed producer's original references, asset precheck times, and Drive
`raw_archived_by_utc` upper bound. Their exact collection start and finish
fields are null. The remaining receipts preserve the new producer's actual
collection intervals. The `same_session_recovery` result binds both producer
SHAs and run, attempt, and job identifiers, plus the failed reservation,
checkpoint, artifact and meter digests.

Consumers verify the owner-only COMPLETE bytes and the new run's final meter,
then call `verify_same_session_recovery_receipt(drive, gh, control, bootstrap,
terminal, read_artifact=...)` in `tools.reconcile_a1_managed_close` with the
verified control and bootstrap. It checks the succeeded job and independently
replays both partitions and the lifecycle chain. The next managed session uses
this same verifier before accepting the mixed COMPLETE as its parent and
requires its own target-date witness and accounting approval. Source evidence
remains private and research-only. A4 applies its own admission, point-in-time
and purpose-specific rights checks.

### QQQ-only 49-session warmup repair

The dedicated manual workflow `.github/workflows/a1_qqq_warmup_repair.yml`
uses task `R1000-A1-QQQ-WARMUP-20261209` and the temporary
`A1_MANAGED_QQQ_WARMUP_CONTROL` secret. There is no scheduled entry point.
The existing explicit `A1_MANAGED_OHLCV_ENABLED=true` switch, protected
master, original source-history fence and private Source writer still apply.
The workflow history must contain exactly the current first-attempt run,
including registrations on other branches in the count.

The fixed request is QQQ, SIP 1Day USD, `[2025-09-30, 2025-12-09)` and
symbol mapping `asof=2026-12-09`. Capture 49 NYSE sessions on each basis,
RAW and SPLIT. Allow one paper Assets GET and two price GETs with no
pagination or retries. Reserve at most 256 Drive requests, 32 MiB metered
transfer, 2 MiB new storage and zero additional authorized USD. Reserve the
whole slot in the existing accounting scheme. The opening evidence must
reconcile current Source activity and include a full debit for each of the
two prior benchmark attempts. A refused or incomplete run does not permit
another registration.

Use fresh empty owner-only data and journal folders named
`a1-qqq-warmup-20261209-data` and `a1-qqq-warmup-20261209-journal` under the
configured private root. Use the existing reviewed historical SIP/private
retention rights and opening accounting formats with an empty bootstrap.
Under `qqq_warmup` bind the schema `a1-qqq-warmup-repair-v1`, the fixed
`window`, `expected_id`, `additional_cost_usd=0`, and the archived
`prior_checkpoint_ref`, `prior_journal_folder_id`, and `prior_data_folder_id`.
The prior QQQ asset original under the COMPLETE from 49202647586/1 must
match the current paper Assets response before pricing starts. This
comparison establishes continuity with the prior archive and current
mapping. The historical validity claim for the provider ID remains unset.

Prepare the common pins and the three pins in `EXTRA_PINS` on the actual
protected deployment. Verify the control window under the existing benchmark
03:00–22:30 UTC worker fence and verify live account rights, remaining quota,
an empty slot, and no competing Source workflow before dispatch. Post a new
immutable issue #448 OWNER grant over this control's digest before binding
its locator. The earlier SPY/QQQ grant carries no authority for this task.

After the authorized run, obtain the accepted run/attempt and metered artifact
from GitHub and resolve the checkpoint by digest under the owner-only journal.
`tools.alpaca_sip_qqq_warmup.read_complete` rereads that checkpoint, its
reservation, prior QQQ identity and the private archive. It checks original
response digests and clocks, both fixed wire queries, the 49-session grid
and exact normalized bytes before returning the 98 observations. Preserve
actual availability times. Source admission, PIT, economic and commercial
authority remain false.
