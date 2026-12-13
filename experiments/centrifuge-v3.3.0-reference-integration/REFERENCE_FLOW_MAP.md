# Reference Flow Map: Async Deposit and Redeem

## Actors and state owners

| Actor | State / responsibility |
|---|---|
| `AsyncVault` | User-facing ERC-7540 request and claim entrypoints |
| `AsyncRequestManager` | Per-vault / per-controller pending and claimable amounts, prices, request state |
| `SpokeRegistry` | Pool request-manager pointer, vault linkage and vault details |
| `Spoke` | Outbound request, escrow, reserve, issue/revoke and withdrawal operations |
| `SpokeHandler` | Inbound Hub-originated callbacks |
| `MockAdapter` | Captures outbound Spoke-to-Hub messages in the test harness |
| `MockCentrifugeChainDirect` | Test-only remote-side simulator that directly calls the real `SpokeHandler` callback route |

## State transition sequence

```text
Investor
  │ requestDeposit / ERC-20 transfer
  ▼
AsyncVault ──► AsyncRequestManager
                    │ pendingDepositRequest += assets
                    │ Spoke.request (captured by test adapter)
                    │ Spoke.noteDeposit + Spoke.reserve
                    ▼
            [Hub processing represented by test helper]
                    │ approved / issued / fulfilled callbacks
                    ▼
SpokeHandler ──► AsyncRequestManager.callback
                    │ fulfilled deposit request
                    ▼
Investor claims shares via AsyncVault.deposit
                    │
                    ├─────────────────────────────────────────┐
                    ▼                                         │
          Investor share balance                              │
                    │ requestRedeem                            │
                    ▼                                         │
AsyncVault ──► AsyncRequestManager.requestRedeem               │
                    │ pendingRedeemRequest += shares           │
                    │ Spoke.request                             │
                    │ Spoke.transferSharesFrom -> pool escrow   │
                    ▼                                         │
            [Hub processing represented by test helper]        │
                    │ RevokedShares + FulfilledRedeemRequest   │
                    ▼                                         │
SpokeHandler ──► AsyncRequestManager.callback                  │
                    │ Spoke.reserve / revoke                   │
                    │ maxWithdraw += fulfilled assets          │
                    │ pendingRedeemRequest -= fulfilled shares │
                    ▼                                         │
Investor claims via AsyncVault.withdraw                        │
                    │ AsyncRequestManager._processRedeem       │
                    │ Spoke.withdrawReserved                    │
                    ▼                                         │
             Investor receives assets                          │
```

## Project-model mapping

The fixture emits observations, not inferred canonical events. The adapter maps those observations to the following normalized reference facts for comparison with the v0.3 simulator:

| Observation keys | Normalized fact | Candidate project system |
|---|---|---|
| `deposit_claimed_shares`, `deposit_pending_assets` | `reference.deposit_claimed` | Token enforcement / servicing projection (shares delivered; deposit request drained) |
| `redeem_request_pending_shares`, `redeem_request_escrow_shares`, `redeem_request_max_withdraw` | `reference.redeem_requested` | Token enforcement (shares committed; no cash yet claimable) |
| `redeem_fulfilled_pending_shares`, `redeem_fulfilled_max_withdraw`, `redeem_fulfilled_max_redeem`, `redeem_fulfilled_escrow_shares`, `redeem_fulfilled_reserved_assets` | `reference.redeem_fulfilled` | Payment (reserved cash available) + token enforcement (redeem request fulfilled) |
| `claim_user_asset_balance`, `claim_remaining_max_withdraw`, `claim_remaining_max_redeem`, `claim_user_share_balance` | `reference.redeem_claimed` | Payment (cash claim) + token enforcement (redeemable balance consumed) |

The mapping is deliberately many-to-many. No single project subsystem is treated as the canonical owner of all reference state.
