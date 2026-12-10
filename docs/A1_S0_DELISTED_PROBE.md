# A1 S0 historical SIP probe

The existing manual private SIP workflow uses the fixed nonce
`r1000-a1-s0-delisted-20261211` for this eight-security diagnostic. It keeps
the shared Source writer lock. The current managed collector configuration
does not participate in S0 authorization. S0 reads the existing private root
reference and independently verifies the Drive owner and folder permissions.

## Freeze and review

1. Confirm the new version is on protected master. Take the exact master SHA
   and SHA-256 of each Git blob listed in
   `tools.alpaca_sip_delisted_probe.PINS`.
2. Prepare the private control expected by `validate_control`. Supply the two
   frozen handoff documents, the reviewed account-rights record and its
   evidence, and a dated identity record with contemporaneous source bytes
   for every subject. References include file ID, byte size, and SHA-256.
   Place evidence in the existing owner-only `00-control` folder.
3. Bind at least six subjects to authoritative Alpaca evidence linking the
   asset UUID, historical symbol, exchange, CUSIP, and the full requested
   date interval. The reviewer must establish why date-scoped ticker fallback
   cannot mix in a different security. A current asset response alone is
   insufficient. The checkpoint records `S0_IDENTITY_UNBOUND` for subjects
   without this proof before any provider request for that subject. At
   capture, each returned asset must also match the pinned historical identity.
4. Set the UTC start and expiry at most 24 hours apart. The unedited #448 OWNER
   record must be created within this window and before the dispatch. Use
   whole-second UTC timestamps with the `Z` suffix.
5. Save the exact control bytes as `<sha256>.json` under `00-control` and
   independently read back the size, bytes, hash, owner, and ACL. Keep all
   private fields out of GitHub. Generate the line for #448 from the file hash,
   master and window using `GRANT_TAG + encoded(grant_body(...)).decode().rstrip()`.

The grant binds $0 additional cost, one registration, at most 16 price GETs
and 50 total provider GETs, 6,000 Drive requests, 512 MiB metered Drive
transfers, and 8 MiB new storage. Drive transfer metering uses the existing
HTTP body and request overhead definition. The historical archive remains
under `alpaca_sip_historical_research_v1`.

## Registration and receipts

The existing workflow accepts the fixed `campaign_nonce` and a public
`campaign_control` envelope with exactly `schema`, `control_sha256` and
`approval_reference`. The schema is `a1-sip-delisted-probe-v1`. Confirm the
private research and noncommercial terms inputs. Omit legacy folder and
resume inputs.

Check for an existing registration before sending once. The worker checks
complete Actions history for the fixed nonce and its own first attempt,
rechecks the protected master, then reads back a fixed owner-only Drive
reservation before any Alpaca GET. An ambiguous response goes to readback.
A failed, expired, or partial result does not release either reservation.

The worker stores receipts for each evaluated symbol and returns success only
at six verified full RAW/SPLIT grids with terminal trades. It retains the
price request clocks and original and normalized hashes under the existing
private archive. The public meter contains counts and hashes only. S0 is a
research diagnostic and confers no Source or PIT admission.

Run the offline regression with
`python -B -m unittest discover -s tests -p alpaca_sip_delisted_probe_smoke.py -v`.
