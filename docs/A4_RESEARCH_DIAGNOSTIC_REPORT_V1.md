# Retrospective A4 context in the private daily report

The existing Daily Crisis Monitor accepts an optional, peer-checked
`a4-private-realized-risk-research-v1` diagnostic. The pinned object is a
completed private diagnostic with its own evidence. The monitor renders a
restricted set of numeric observations in both its private JSON and
Markdown. It keeps the original decision cutoff, the reconstructed price
availability, the OFR receipt and observation dates, the NYSE-session lag,
the volatility denominators and source digests.

Set `A4_PRIVATE_RESEARCH_DIAGNOSTIC_SHA256` only after independently checking
the private file at
`outputs/market_analysis_inputs/research_diagnostic/diagnostic.json` in the
existing restore tree. Code deployment alone leaves this optional input
disabled. Local use passes the path and independent digest through
`--private-research-diagnostic` and
`--expected-private-research-diagnostic-sha256`. The market session must match
the report and both reconstructed observations must be available before the
report executes. Invalid hashes, mismatched dates, future receipts or asserted
economic authority leave a finite context-only blocker in the report.

The retrospective price and OFR records stay separate from the original
decision and from Native risk, model fitting, history and A5 policy. OFR
contributions are index points on the published global composite. The two
contributions come from one index. Public run artifacts retain their existing
file counts and digests. The private publication step checks that the
Markdown reproduces the stored JSON exactly before copying and verifying it.

The December 2 research replay has 604 eligible equities and common SPY/QQQ
prices. Both price reconstruction and independently recorded OFR acquisition
followed the original Native cutoff. Those clocks prevent the replay from
standing in for an original-cutoff decision. A public HTTP Last-Modified
header does not identify first release. A late-arriving external observation
and a missing 63-return sample each keep their own explicit status.
