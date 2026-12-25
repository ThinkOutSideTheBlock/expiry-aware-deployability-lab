# v1.0.0 Release and Bundle Instructions

## Verify the release artifacts

From the release root, check the published checksums before using an archive:

```bash
sha256sum -c SHA256SUMS
```

The Git bundle contains the repository history, local branch heads, and version tags. Verify and inspect it before importing:

```bash
git bundle verify expiry-aware-deployability-lab-v1.0.0.bundle
git bundle list-heads expiry-aware-deployability-lab-v1.0.0.bundle
```

Clone the bundle to a new directory:

```bash
git clone expiry-aware-deployability-lab-v1.0.0.bundle expiry-aware-deployability-lab
cd expiry-aware-deployability-lab
git status --short --branch
git tag --list 'v*' --sort=version:refname
```

The clone initially treats the bundle file as its `origin`. Point it to the GitHub repository only after reviewing the refs:

```bash
git remote set-url origin https://github.com/ThinkOutSideTheBlock/expiry-aware-deployability-lab.git
git fetch origin --tags
```

The bundle retains the separate `research/winddown-prior-art` branch as an unmerged research reference. It is not merged into `main` and is not part of the v1.0.0 release scope.

## Verify the working tree

Use Python 3.10 or newer, create a virtual environment, and install the development dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m compileall -q src scripts
ruff check .
pytest -q
```

Run the historical and stage validators documented in the root [`README.md`](../README.md). In particular, the v0.3 validator needs the full Git history and `--historical-git`; the v0.4 mapping validator should be directed to a temporary output directory to avoid overwriting frozen evidence.

## Build the Python distributions

```bash
python -m pip install build
python -m build --sdist --wheel
```

To smoke-test the wheel in a separate environment:

```bash
python -m venv .venv-release
.venv-release/bin/python -m pip install dist/*.whl
.venv-release/bin/expiry-lab --help
```

The source distribution includes the design records, scripts, tests, experiment fixtures, and versioned outputs. The wheel contains the installable Python package and console entry point.

## Publish to the existing GitHub repository

Do not use a force push. First compare the remote and bundled `main` histories:

```bash
git fetch origin --tags
git log --oneline --decorate origin/main..main
git log --oneline --decorate main..origin/main
```

If the remote has no new commits, publish the accepted main history and tags with a normal fast-forward push:

```bash
git push -u origin main
git push origin --tags
```

Do not use `git push --all` unless you deliberately intend to publish every local feature and research branch. The separate prior-art branch is not required for the v1.0.0 release.

Upload the wheel and source distribution from `dist/` as release assets for the `v1.0.0` GitHub release. The Git bundle, source archive, and `SHA256SUMS` provide independent local recovery and integrity checks.

## Release boundaries

The bundle is prepared locally; it does not push, merge on GitHub, create a remote release, or execute GitHub Actions. The configured CI workflow must be green on the target repository before describing the remote publication as complete. No production, legal, privacy-preserving, protocol-novelty, or empirically measured network-security claim is made by this release.
