# Stage 1 — Reproducible Permission and Continuation Test Plan

Audit date: 2026-11-21
Purpose: convert the source findings into tests before designing an experiment.

## 1. Scope to freeze

For the first code-grounded test harness, select one exact scope:

- Protocol: Centrifuge current-vault v3.3 source.
- Source commit: `72a8acfdbb2510da72aba6045c054f6b9a8afe7e`.
- Primary flow: asynchronous redemption (not simultaneous deposit + redemption).
- Chain topology: one Hub and one Spoke first; then add a second Spoke only if
  cross-chain ordering materially changes the outcome.
- Out of scope initially: real legal enforceability, actual institutional
  custody, real-world liquidity data, full bridge security proofs and VDK
  Preview contract execution.

The VDK Preview may be used as a separately labelled documentation comparator,
not merged into the current-vault state machine.

## 2. Required function inventory

Before writing a simulator, complete a function-by-function table for:

### Request and claim path

- `BaseVaults.requestRedeem`
- `AsyncRequestManager.requestRedeem`
- `Spoke.request`
- Hub request ingestion / order creation
- `BatchRequestManager.approveRedeems` / fulfilment logic
- `Hub.requestCallback`
- `SpokeHandler.requestCallback`
- `AsyncRequestManager.callback`
- `AsyncRequestManager.fulfillRedeemRequest`
- `BaseVaults.withdraw` and `redeem`
- `AsyncRequestManager.withdraw` and `redeem`
- `Spoke.withdrawReserved`
- `Escrow.unreserve`, `Escrow.withdraw`, `Escrow.authTransferTo`

### Cancellation/refund path

- `BaseVaults.cancelRedeemRequest`
- `AsyncRequestManager.cancelRedeemRequest`
- Hub cancellation processing
- cancellation callback
- `BaseVaults.claimCancelRedeemRequest`
- `AsyncRequestManager.claimCancelRedeemRequest`
- `Spoke.withdrawShares`
- `Escrow.authTransferTo`

### Authority change path

- `Hub.updateManager` with `ManagerKind.Spoke`
- `SpokeHandler.updateManager`
- `SpokeRegistry.updateManager`
- `Hub.setRequestManager`
- `SpokeHandler.setRequestManager`
- `SpokeRegistry.setRequestManager`
- `Hub.setSpokePolicy`
- `SpokeHandler.setPolicy`
- `SpokeRegistry.setPolicy`
- `Hub.authorizeSpokeCall` / `Hub.unauthorizeSpokeCall`
- `SpokeHandler.authorize` / `unauthorize`
- `SpokeRegistry.authorize` / `unauthorize` / `consumeAuthorization`
- `SpokeRegistry.unlinkVault`

For every method record: caller check, role check, policy check, state check,
asset/share movement, event emitted, cross-chain message, retry path and
whether it is needed for an outstanding request.

## 3. Minimal scenario matrix

Run all scenarios from a fixed initial state and use identical request amounts,
asset balances, event schedule and fault seed across compared policies.

| Scenario | Trigger | Required observation |
|---|---|---|
| S0 Normal completion | No shutdown or failure | Baseline completion and authority exposure |
| S1 Role revoked before payout claim | Revoke Spoke Manager after callback marks request claimable | Is claim blocked? Which exact call fails? |
| S2 Vault unlinked before payout claim | `isLinked=false` while a claimable request remains | Confirm `_checkIsLinked` failure in current-vault source |
| S3 Role and link both retained | Keep required legacy role/link until claims finish | Cost and exposure of broad retention |
| S4 Exact-call authorization | Policy requires exact calldata for a chosen Spoke action | Does this constrain receiver/asset/amount/reserve bucket? |
| S5 Stale exact-call authorization | Grant a one-shot authorization, then cancel/change obligation state before consuming it | Can it be revoked or invalidated safely? |
| S6 Duplicate callback | Deliver same fulfillment/cancellation callback twice | No duplicate claimable balance or payout |
| S7 Delayed callback vs role revocation | Delay callback, revoke role on one side first | Does the system strand a request or reject a valid callback? |
| S8 Reordered grant/revoke messages | Authorization and revocation messages are delivered out of order | Can stale authority reappear or remain live? |
| S9 Manager replacement with open orders | Replace request manager while orders/callbacks remain | Does state/callback routing break? |
| S10 Insufficient escrow liquidity | Claim is ready but escrow liquidity is short | Does recovery remain possible and measurable? |

Some of these behaviours are currently documented as assumptions or accepted
risks in the v3.3 bounty scope. Treat that as a reason to model the behaviour,
not as permission to claim a newly discovered vulnerability.

## 4. Policy variants to compare

A. **Broad-role retention** — retain the existing Spoke Manager and keep the
   vault in the state required by the selected implementation until all claims
   are paid.

B. **Immediate revocation** — revoke the relevant manager role at the shutdown
   trigger. This is a negative baseline; it may block completion.

C. **Exact-calldata policy** — retain/register a manager actor but require a
   pre-authorized exact call for the relevant guarded methods. This must be
   implemented using the existing primitive, not advertised as a new primitive.

D. **Obligation-bound continuation policy** — a research prototype only. It
   must check an obligation ID, state, remaining amount, asset, receiver and
   terminal condition before allowing a call. It must also define temporal
   expiry and safe revocation under delayed messages.

E. **VDK Preview operational sequence** — a documentation-only comparator
   until released source and verified implementation are available. Do not
   execute this state machine using current-vault source.

## 5. Metrics to define before running experiments

- `obligation_completion_ratio`: value of obligations reaching a valid terminal
  state / value of obligations outstanding at the shutdown trigger.
- `unresolved_value_time`: sum over obligations of remaining value multiplied
  by elapsed time until terminal resolution; clearly identify units.
- `privileged_exposure_time`: duration that an actor retains each privileged
  function family after new admission is stopped, preferably risk-weighted by
  function class rather than just wall-clock seconds.
- `unauthorized_execution_attempts`: number of denied calls by policy/role,
  separated by denial reason.
- `stale_authorization_count`: unconsumed authorizations whose associated
  obligation is no longer open or whose permitted state transition is no
  longer current.
- `recovery_latency`: elapsed time between a failed operation and successful
  terminal completion/recovery.
- `manual_intervention_count`: number of explicit human/governance/admin
  actions needed to finish or recover the request.
- `cross_chain_message_cost`: measured gas/fees only where measured from a
  reproducible EVM or actual public transactions; otherwise report synthetic
  relative units and say so.

Avoid composite scores until every component and its weighting is justified.

## 6. Required safety and liveness properties

Safety candidates:

- no double payout;
- no double refund;
- no payout and refund for the same obligation;
- no receiver substitution outside the obligation's authorized beneficiary
  rules;
- no amount above remaining obligation value;
- no new request accepted after the explicit admission-stop condition;
- no stale or duplicate authorization can execute an already completed or
  cancelled obligation;
- no cross-pool or cross-asset confusion.

Liveness candidates (state assumptions explicitly):

- every valid outstanding obligation has at least one path to a terminal
  resolved state while required infrastructure is eventually available;
- every failed message has a defined retry/recovery path;
- a role or vault replacement does not silently orphan in-flight callbacks;
- revocation cannot permanently block the only permitted route to complete
  existing obligations unless an explicit legal/security freeze requires it.

Do not assert liveness without assumptions about message delivery, adapters,
keeper availability, liquidity, policy governance and freeze state.

## 7. Stage 1 go/no-go gate

GO to Stage 2 only if all conditions pass:

1. Exact deployed/current source boundary and request lifecycle are pinned.
2. The permission surface for every call in the redemption path is mapped.
3. A minimal test proves which role/link/policy conditions are necessary for
   each step.
4. Existing exact-calldata authorization and Onchain PM script restrictions
   are implemented as baselines, not re-invented.
5. Academic prior art has been expanded beyond least-privilege terminology to
   capability revocation, temporal authorizations, cross-chain payment,
   transaction finality and asynchronous financial obligations.
6. The candidate obligation-state binding is shown to add a constraint or
   measurable property not already offered by prior art.

If condition 6 fails, do not build a novel authorization mechanism. Reframe the
work as a transparent protocol-specific comparative evaluation or abandon this
use case in favour of a better-supported gap.
