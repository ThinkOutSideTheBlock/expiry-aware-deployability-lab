#!/usr/bin/env bash
set -Eeuo pipefail

PACKAGE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="${CENTRIFUGE_REPO_DIR:-$HOME/centrifuge-v3.3.0-admission-gate-audit}"
EXPECTED="051718ed55e3db59ed713596441e1dc837b8d461"

echo "=== Centrifuge v3.3.0 Wind-down Audit ==="

command -v forge >/dev/null || {
    echo "ERROR: Foundry forge not found"
    exit 1
}

test -d "$REPO_DIR/.git" || {
    echo "ERROR: Centrifuge checkout not found: $REPO_DIR"
    exit 1
}

ACTUAL="$(git -C "$REPO_DIR" rev-parse HEAD)"

echo "Expected commit: $EXPECTED"
echo "Actual commit:   $ACTUAL"

test "$ACTUAL" = "$EXPECTED" || {
    echo "ERROR: Source commit mismatch"
    exit 1
}

echo
echo "[1/5] Build required IR artifact"
cd "$REPO_DIR"
FOUNDRY_PROFILE=ir forge build

test -s out-ir/OnchainPM.sol/OnchainPMFactory.json || {
    echo "ERROR: Required IR artifact missing"
    exit 1
}

echo
echo "[2/5] Install audit tests"
for file in \
    WindDownContinuationAudit.t.sol \
    WindDownVaultAdmissionGateAudit.t.sol
do
    test -s "$PACKAGE_DIR/tests/$file" || {
        echo "ERROR: Missing test file: $file"
        exit 1
    }

    cp -- "$PACKAGE_DIR/tests/$file" test/integration/vaults/
done

echo
echo "[3/5] Upstream redemption test"
forge test \
    --match-path test/integration/vaults/Redeem.t.sol \
    --match-test testRedeem -vvv

echo
echo "[4/5] Upstream hook/claim lifecycle tests"
forge test \
    --match-path test/integration/spoke/HookClaimLifecycle.t.sol -vvv

echo
echo "[5/5] Custom wind-down experiments"
forge test \
    --match-path test/integration/vaults/WindDownContinuationAudit.t.sol -vvv

forge test \
    --match-path test/integration/vaults/WindDownVaultAdmissionGateAudit.t.sol -vvv

echo
echo "SUCCESS: All audit suites completed."
echo "Source: $EXPECTED"
