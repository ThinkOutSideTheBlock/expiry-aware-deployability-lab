# Stage 1 — Centrifuge Permission-Surface Audit Pack

Audit date: 2026-11-21
Status: Research audit draft; no novelty claim; no implementation approval.

This pack adds the next source-level audit documents under `docs/prior_art/`.

## Files

- `02_CENTRIFUGE_PERMISSION_SURFACE_AUDIT.md` — function-level map of Spoke Manager, Request Manager, Escrow and claim authority.
- `03_EXACT_CALL_AUTHORIZATION_AUDIT.md` — exact-calldata, one-shot authorization path and its limits.
- `04_VERSION_AND_WORKFLOW_BOUNDARIES.md` — pinned v3.3 source versus VDK Preview, and why the unlink/claim discrepancy was a version-boundary mistake.
- `05_PRIOR_ART_AND_NOVELTY_REASSESSMENT.md` — hard-nosed reassessment of the candidate contribution.
- `06_STAGE1_REPRODUCIBLE_TEST_PLAN.md` — precise next experiments and go/no-go criteria.

## Source boundary

The Centrifuge source audit uses public `centrifuge/protocol` commit
`72a8acfdbb2510da72aba6045c054f6b9a8afe7e`, whose commit message is
`sync: v3.3 from protocol-internal live-v3.3 (d51bbf2)` and whose date is
2026-11-04. It is newer than the public `v3.3.0` tag target
`051718ed55e3db59ed713596441e1dc837b8d461`; they are not the same commit.

The VDK documentation refers to a separate Preview architecture. The official
VDK overview says it is still being audited, its interfaces may change before
release, and pools live today use the current vaults. Do not treat VDK Preview
behaviour as the behaviour of the pinned current-vault Solidity source.

## How to apply

From the repository root, extract the ZIP so that `docs/prior_art/` is merged
into the working tree. Or use the accompanying patch file with `git apply`.

Do not commit or push these files until you have reviewed the content and run
`git diff --check`.
