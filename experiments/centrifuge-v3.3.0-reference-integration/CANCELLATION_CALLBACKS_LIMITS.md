# Cancellation & Callback Fixture — Limits

- Exact reference source: Centrifuge protocol `v3.3.0`, commit `051718ed55e3db59ed713596441e1dc837b8d461`.
- Outbound cancellation requests are decoded from the upstream test harness `MockAdapter`.
- Inbound callbacks are delivered by `MockCentrifugeChainDirect`, which enters the actual local `SpokeHandler.requestCallback` and `AsyncRequestManager` callback path.
- The test does not run a second chain, a live adapter, or a production bridge.
- The fixtures use one deterministic amount (`100_000_000` base units) and do not exhaust partial cancellations, multiple concurrent request IDs, arbitrary share-token hooks, or all operator roles.
- Passing these tests establishes behavior only for the pinned source, fixture setup, and exercised call paths.
