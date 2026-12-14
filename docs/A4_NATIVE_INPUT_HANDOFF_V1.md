# Existing native Source outputs into A4

`tools/prepare_a4_native_inputs.py` supplies the missing offline format handoff
from `build_run287_chameleon_macro_inputs.py` to the existing A4 request reader.
It creates no collector, provider call, scheduler, accepted state or data-use
permission. The Source owner must independently qualify the original sources,
identity, research-use rights and actual coverage before publishing this packet.
A successful local preparation is not evidence of that upstream qualification.

Supply one exact original normalizer manifest SHA256 and its five output files:
`xnys_calendar.csv`, `input_metrics.csv`, `input_context.csv`, `source_audit.csv`
and `source_lineage.json`. Stored Linux paths are locators only: the preparer
reads these fixed names under the explicit local root, with bounded sizes,
symlink rejection and a cumulative64MiB byte limit. It verifies every original
output hash, producer implementation and frozen contract, calendar/row lineage,
original FREE_PROXY truth classification, and all report-only safety flags.

The original `market_analysis_engine.native_risk` then validates the calendar,
session grid, availability clocks and unchanged ten-axis readiness. At least
eight axes, including breadth, volatility and credit, must be ready. Missing
required axes, stale sessions, future rows, changed Source/code or conflicting
destination bytes refuse the handoff before writing a request. The original
native breadth producer still requires500 covered symbols; fourteen ETF prices
are not a substitute for the market-breadth denominator.

```powershell
python tools/prepare_a4_native_inputs.py --source-root <qualified-normalizer-root> `
  --manifest-sha256 <independently-pinned-original-manifest-hash> `
  --output-dir <new-private-handoff-root>
```

The CLI uses the actual execution time and latest completed NYSE session.
Its `request.json`/`request.sha256` and three immutable `native/<sha256>` objects
are consumed by the existing collector's `--existing-input-root` option.

If the Source owner supplies current HY/IG originals separately, pass both
`--current-credit-input-root <current-credit-root>` and
`--current-credit-request-sha256 <independent-request-hash>`. The pinned request
must be current and unexpired. Only its registered FRED HY/IG `macro`/`macro_v2`
roles are retained; native operands in that separate request cannot replace the
five-file Source manifest. Original byte hashes, normalization and clocks stay
unchanged. Invalid, missing, changed, stale or future configured credit refuses
preparation before the request commit marker. These originals do not make a
missing native axis ready or grant data rights or historical training approval.

The same hosted workflow has an additive, default-off preparation stage. After
Source qualification, its owner publishes/rechecks the normalizer's original
manifest and five files under the existing private
`outputs/market_analysis_inputs/native_source` restore tree, and independently
pins that original manifest in `A4_NATIVE_SOURCE_MANIFEST_SHA256`. This pin
identifies a reviewed input; setting it is not supplier or Source/PIT approval.
An optional `A4_CREDIT_REQUEST_SHA256` independently pins
`outputs/market_analysis_inputs/current_credit/request.json` and its originals
in that same private restore tree. It also requires the native Source manifest
and primary collection. A configured but invalid credit handoff follows the
same failed-preparation and legacy-writer guards; it cannot silently fall back.
Primary collection must also be enabled. Preparation records its attempted
root before replay; a failure cannot fall back to the restored old request and
fails the final durable gate. Only its metadata receipt is uploaded as an
artifact. A failed configured preparation now produces a fresh blocked daily
diagnostic, using the attempted input root and an explicit upstream-failure
veto. A blocked current A4 report takes precedence over healthy legacy inputs
before hysteresis or action construction. It cannot advance legacy history or
emit paper action candidates. Partial current research context remains intact
inside its original report; it is not promoted into a risk or investment decision.

The existing private daily sync copies and checks only the generated current
summary and Markdown report when blocked. It first decodes the expected summary
schema and verifies that the Markdown exactly matches its current renderer;
a process interrupted mid-write cannot publish an incomplete pair. It never republishes the retained
history on that path, and a failed copy/readback remains a failed step. Public
artifacts still contain metadata only. With no pin, the workflow retains its existing input path and visibly
blocked native behavior. No enable flag, secret, Source publication or accepted
state is changed by deploying this code. Existing learning enablement and
checkpoint contracts are unchanged.

`native-preparation.json` binds the original manifest/output hashes and the
preparer/runtime identity. Request operands also retain the original manifest
and lineage pins. Their collection clock is explicitly the derived-packet
preparation time, while every source observation/availability clock is unchanged.
It cannot refresh an old source session or manufacture historical PIT. The
request hash commit marker is written last; same inputs/time reuse identical
bytes, and a conflicting old destination is never overwritten.

Original Source objects are not independently replayed by this format handoff.
Supplier rights remain uncertified by it. Current-vintage histories remain
FREE_PROXY and are not admitted into historical training/backtests. Learning
still requires its separate fourteen-target, original-bound price/vintage and
externally reviewed policy gates. A3/A5, orders, ledgers, model promotion and
the legacy daily report's late-session guard are unchanged.

## Independently approved alternate Source

The existing scheduled preparer can select one complete alternate handoff.
The Source owner qualifies the original provider data, permitted use, market
close identity and availability as of the decision, then archives and publishes
the same five normalized files and manifest in the private
`outputs/market_analysis_inputs/native_fallback` restore directory. Bind it
with `A4_NATIVE_FALLBACK_MANIFEST_SHA256`. When primary credit is configured,
bind the alternate registered HY and IG request and originals under
`outputs/market_analysis_inputs/fallback_credit` with
`A4_FALLBACK_CREDIT_REQUEST_SHA256` as well. Keep the primary pins configured.

The primary is tried first. A missing or stale manifest, an absent output
archive, insufficient market coverage, or unavailable, expired or stale credit
can select the alternate. If only the audit file is absent, verify the available
Native operands before trying the alternate. A partially restored set whose
calendar, metrics, context or lineage cannot be verified stops preparation.
Hash mismatch, invalid source identity and malformed or future clocks stop
preparation. The candidate is consumed as a whole with the existing current
session and mandatory-axis checks. The preparation receipt records the
primary refusal and the actually consumed manifest, lineage and credit pins.
Verify the lineage hash of any preserved VIX original before applying a
recoverable refusal, including when the timed-capture field is absent or null.
Changed or unbound bytes stop preparation before alternate selection.
The request marker is still written last.

Free public web pages can help locate the same Cboe close or the same ICE OAS
series. A qualified handoff must bind original bytes, availability and use
scope. A late public observation can inform a later dated research report.
It must retain its actual acquisition or release evidence and cannot populate
an earlier market decision. The scheduled selection has no scraper, provider
call, additional scheduler or new portfolio authority.

## Reviewed supplier decisions and release clocks

Set `A4_NATIVE_SUPPLIER_REVIEW_SHA256` to the independently reviewed SHA-256
of `outputs/market_analysis_inputs/supplier_review/review.json` to apply
the supplier review in the existing preparer. The equivalent local arguments
are `--supplier-review-root` and `--supplier-review-sha256`. The review
uses the existing private restore tree. Configuring a review requires a
pinned Native manifest and primary collection. Deploying this feature leaves
the flag and existing scheduling unchanged.

The `a4-native-supplier-review-v1` document has purpose
`PRIVATE_RESEARCH_ONLY`, an exact UTC `reviewed_at`, and one or two
`candidates`. Each candidate names the exact `manifest_sha256` and
`credit_request_sha256` (null without a supplemental credit request).
An owner-reviewed candidate contains:

| Field | Meaning |
| --- | --- |
| `decisions` | One record each for Cboe, ICE and FRED, keyed as `CBOE`, `ICE`, `FRED`. ICE covers its OAS data and FRED covers the platform used by the current delivery path. |
| `decision` | `PENDING`, `DENIED`, `CONDITIONAL`, or `APPROVED`. Record a conditional response as such until the owner verifies all applicable restrictions. |
| `scopes` | Approval must cover `CURRENT_PRIVATE_RESEARCH`, `AUTOMATED_COLLECTION`, and `PRIVATE_CLOUD_RETENTION` for this exact packet. Pending, denied and conditional records have an empty list. |
| `effective_at`, `expires_at` | Exact times the reviewed use starts and ends, set only on approved records. The owner may bound the review period more narrowly than the supplier terms. |
| `evidence_sha256` | Digest of the privately retained correspondence or applicable authorization. Pending records can carry a digest for an acknowledgement or null. |
| `publication` | Records keyed by `vix`, `hy_oas` and `ig_oas`. Each contains `original_sha256`, `observation_date`, `available_at`, `method` and `evidence_sha256`. Use `PROVIDER_TIMESTAMP` for verified supplier release evidence or `TIMED_CAPTURE` for the actual successful read time. |

The private `supplier_review/objects/<sha256>` directory holds the cited
evidence. The preparer rechecks the referenced bytes and sources. It binds
each publication record to the native lineage's original source hash and
the actual observation date used by the current Native metric. An approved
supplemental credit request also requires publication records
`fred:BAMLH0A0HYM2` and `fred:BAMLC0A0CM` for its separate original
bytes to substantiate the supplemental report clocks. A timed capture
establishes availability by its receipt time. When the verified evidence
postdates the Native decision, select an independently eligible alternate
or wait for a separately timestamped decision. An earlier clock in a
normalization claim than the proven availability time is an integrity
failure.

An approved alternate must pass the same full-packet, scope, publication
and readiness checks. Pending, denied, conditional, inactive, expired or
late input can select an independently approved alternate. Conflicting
decisions using the same evidence, changed evidence, wrong original hash,
and fabricated clocks fail closed. A missing audit or supplemental member
does not skip publication checks on the present Native operands or the
original hashes declared by a present supplemental request. The selected
review pin is bound to the derived request and preparation receipt. Native
preparation, primary recollection and data-center replay cap the request at
the earliest grant expiry. Collection and
publication reject an expired reviewed packet. Evidence contents stay in the
private restore directory. The current normalizer recognizes Cboe VIX and
FRED-delivered ICE HY/IG. EODHD or direct ICE approval would require a
separately reviewed original-source adapter and cannot be recorded as the
Cboe or FRED delivery route.

### Fresh Cboe VIX capture evidence

When the existing normalizer downloads a new official VIX history response
with HTTP 200, it can record the actual UTC body completion time, original
SHA-256 and exact final NYSE observation date in `vix_timed_capture.json`.
A cached fixture, empty or refused response, or a missing current close
cannot supply that evidence. The reviewer rejects a capture before the
actual NYSE close, including early closes. A capture after the decision
cutoff remains late at its actual receipt time.

For review, keep `raw/cboe/VIX.csv` alongside the existing Native source
files. Place the unchanged receipt in `supplier_review/objects/<sha256>`
and cite its lineage-bound digest in the existing `publication.vix` entry
with method `TIMED_CAPTURE`. The preparer verifies the exact receipt and
requires a nonempty original whose latest observation matches the decision
session and whose close equals the current `vix_level` before sealing the
request. Both receipt generation and preparation check the original close
cells as text before coercion and require finite positive numbers. The
existing supplier approvals, cutoff and `FREE_PROXY` classification apply.

## EODHD VIX source check

The Daily Crisis Monitor accepts an exclusive manual `vix_probe_session`
with the reviewed default-branch SHA in `expected_vix_probe_head`. An
optional `vix_probe_reference_close` compares against an independently
checked session close. Leave price and OHLC dispatch inputs empty. A rerun
of the same dispatch is refused before accessing the key.
The probe checks the registered EODHD key's available quota once and uses
at most one additional request, for the exact session and `VIX.INDX`.
The short-lived artifact contains metadata only. Provider bytes and values
remain in memory. Nothing is written to Drive or to the risk inputs.

The observation receipt records the NYSE close plus 15-minute decision
cutoff, including on early-close sessions, and the actual response receipt
time. A match after the cutoff checks eventual delivery. A request initiated
before that boundary cannot confirm a final close even if it returns the
session date. For operational use, repeatable availability and the reviewed
Source archive are separate from this check. A later qualified observation
requires a later decision with its own timestamp.

### Reconciled A1 closes in the pinned scheduled price reader

The existing owner-reviewed price scope can optionally include `reconciled_close`
with `evidence_folder`, content-addressed Drive references `completion` and
`lifecycle`, and the numeric GitHub `artifact_id` from the successful A1
reconciliation. Keep the original blocked checkpoint reference in its original
Source journal. Pin the private reconciled-price projection in the existing
analysis folder with its own bundle SHA. In that projection the final values
for officially suspended equities are null in all three price/volume columns.

The reader checks the successful master reconciliation, the exact hosted
receipt against the owner-only completion, the original checkpoint, and the
suspension evidence before publishing the research price report. Use a cutoff
at or after the observed completion of the hosted run. Expired artifacts or
missing bindings block this opt-in path. The receipt reports the actual price
session and benchmark lags. Native risk, historical PIT and economic authority
remain false. The manual current-price control retains its original contract.
