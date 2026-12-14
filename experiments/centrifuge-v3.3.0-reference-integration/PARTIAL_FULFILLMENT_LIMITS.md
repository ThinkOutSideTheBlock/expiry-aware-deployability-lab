# Partial Fulfillment Fixture — Limits

- This is a deterministic reference test, not a live multi-chain execution.
- Hub responses are driven through Centrifuge's `MockCentrifugeChainDirect` helper; outbound transport is not a live adapter.
- The fixture checks the pinned request-manager and vault behavior under two ordered partial callbacks. It does not yet test callback reordering, duplicate callbacks, failures, timeouts, or adversarial transport conditions; those belong in later resilience work.
- The Deposit test uses a 6-decimal asset and 18-decimal share token to match the upstream partial-deposit scenario.
- The Redeem extension adds 50m of test-generated liquidity. The fixture mints the ERC20 units to the escrow and records the same increment through `Spoke.noteDeposit`, using a temporary test-only manager role. This keeps `ERC20.balanceOf(escrow)` consistent with the `Escrow.holding.total` ledger required by the later claim path.
- The original upstream partial-redemption test checks sequential weighted-price accumulation but does not perform the final claim. The claim in this fixture is an additional check against the pinned `AsyncRequestManager` → `Spoke.withdrawReserved` → `Escrow` path.
- The injected 50m is controlled test liquidity, not evidence of how production yield is generated, authorized, or delivered.
- The observed weighted prices and claim results are properties of this fixture configuration, not universal protocol constants.
- No production security, legal receivable transfer, or live bridge guarantee is claimed.
