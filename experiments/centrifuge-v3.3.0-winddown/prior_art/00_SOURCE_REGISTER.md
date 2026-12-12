# Stage 1 — Prior Art Source Register

Audit date: 2026-11-21
Status: Initial audit; not exhaustive.
Branch: research/winddown-prior-art

## Standards

### ERC-7540 — Asynchronous ERC-4626 Tokenized Vaults
Status: Final
Created: 2023-10-18
Source:
https://eips.ethereum.org/EIPS/eip-7540
Repository:
https://github.com/ethereum/ERCs/blob/master/ERCS/erc-7540.md
Audit scope:
- Pending, Claimable, Claimed lifecycle
- Request IDs and controllers
- Asynchronous deposit and redemption
- Claim semantics and security considerations

### ERC-7887 — Cancelation for ERC-7540 Tokenized Vaults
Status: Draft
Created: 2025-02-18
Source:
https://eips.ethereum.org/EIPS/eip-7887
Repository:
https://github.com/ethereum/ERCs/blob/master/ERCS/erc-7887.md
Audit scope:
- Asynchronous deposit and redeem cancellation
- Cancellation Pending, Claimable, Claimed
- Blocking new requests during pending cancellation
- Refund/claim semantics

### ETSI GS PDL 033 V1.1.1
Published: 2025-06
Source:
https://www.etsi.org/deliver/etsi_gs/PDL/001_099/033/01.01.01_60/gs_pdl033v010101p.pdf
Relevant section:
6.8 — Terminatability considerations
PDF pages: 129-130
Audit scope:
- Graceful shutdown
- Pending transaction processing
- Grace periods and notifications
- Governance-controlled termination
- State preservation and finalization

## Protocols and Implementations

### Centrifuge Protocol
Repository:
https://github.com/centrifuge/protocol
Pinned source commit:
72a8acfdbb2510da72aba6045c054f6b9a8afe7e

Files inspected:
- src/vaults/AsyncRequestManager.sol
- src/vaults/BaseVaults.sol
- src/core/spoke/SpokeRegistry.sol
- src/core/spoke/README.md
- test/integration/spoke/HookClaimLifecycle.t.sol
- test/integration/vaults/Redeem.t.sol

Relevant source links:
https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/vaults/AsyncRequestManager.sol
https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/src/vaults/BaseVaults.sol
https://github.com/centrifuge/protocol/blob/72a8acfdbb2510da72aba6045c054f6b9a8afe7e/test/integration/spoke/HookClaimLifecycle.t.sol

Current VDK operational documentation:
https://docs.centrifuge.io/developer/vault-development-kit/operations/changing-terms/
https://docs.centrifuge.io/developer/vault-development-kit/operations/incident-response/
https://docs.centrifuge.io/developer/vault-development-kit/operations/roles-and-control/
https://docs.centrifuge.io/developer/security/pool-access-levels/

### Chainlink Digital Transfer Agent (DTA)
Official documentation:
https://docs.chain.link/dta-technical-standard/concepts/request-lifecycle
https://docs.chain.link/dta-technical-standard/concepts/architecture

Documentation repository snapshot:
smartcontractkit/documentation
Commit:
2362efd3c3a64dc67f073b7632d3666d704336b3

Public SDK repository:
https://github.com/smartcontractkit/crec-sdk-ext-dta

Audit scope:
- Request Management / Request Settlement separation
- Manual and automatic request lifecycles
- Cancellation and processing lock
- Failed settlement behavior
- Local and cross-chain interaction

Important limitation:
The current audit is documentation/SDK-level. Do not describe it as a full Solidity source audit.

## Academic Prior Art

### Cross-chain payment protocols with success guarantees
Vincent Gramoli, 2023.
DOI: 10.1007/s00446-023-00446-0
https://link.springer.com/article/10.1007/s00446-023-00446-0

Relevance:
- Timed automata for cross-chain payment
- Termination guarantees under synchrony assumptions
- Eventually terminating variants under weaker assumptions

### An Overview of Termination in the Ethereum Blockchain
Olivieri, Pasetto, Negrini and Ferrara.
BlockTEA 2025 proceedings, published 2026.
DOI: 10.1007/978-3-032-12335-0_14
https://doi.org/10.1007/978-3-032-12335-0_14

Relevance:
- Smart-contract termination mechanisms
- Soft/hard termination, pause, interruption and kill-switch patterns

### Blockchain Based Auditable Access Control For Business Processes With Event Driven Policies
IEEE Transactions on Dependable and Secure Computing, 2024.
DOI: 10.1109/TDSC.2024.3356811
https://doi.org/10.1109/TDSC.2024.3356811

Relevance:
- Event-driven access-control policies
- Distributed workflows spanning organizational domains
