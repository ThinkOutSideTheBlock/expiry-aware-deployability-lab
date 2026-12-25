#!/usr/bin/env python3
"""Validate file hashes and Git ancestry in a v0.6/v0.7 stage manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def git(*args: str) -> str:
    completed = subprocess.run(
        ["git", "-c", f"safe.directory={ROOT}", *args],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("v0.6.0", "v0.7.0"), required=True)
    args = parser.parse_args()
    manifest_path = ROOT / "outputs" / args.stage / "run_manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"missing manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    if manifest.get("manifest_schema") != "expiry-lab-stage-run-v1":
        raise SystemExit("unsupported stage manifest schema")
    if manifest.get("stage") != args.stage:
        raise SystemExit("manifest stage does not match the requested stage")
    git_data = manifest.get("git", {})
    if git_data.get("working_tree_dirty") is not False or git_data.get("dirty_paths") != []:
        raise SystemExit("manifest does not record a clean source tree")
    code_commit = git_data.get("code_commit")
    if not isinstance(code_commit, str) or len(code_commit) != 40:
        raise SystemExit("manifest code_commit is missing or malformed")
    subprocess.run(
        ["git", "-c", f"safe.directory={ROOT}", "merge-base", "--is-ancestor", code_commit, "HEAD"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )

    outputs = manifest.get("outputs", {})
    if not outputs:
        raise SystemExit("manifest contains no output hashes")
    output_dir = manifest_path.parent
    for filename, metadata in outputs.items():
        path = output_dir / filename
        if not path.is_file():
            raise SystemExit(f"manifest output is missing: {filename}")
        if path.stat().st_size != metadata.get("bytes"):
            raise SystemExit(f"output byte count mismatch: {filename}")
        if sha256(path) != metadata.get("sha256"):
            raise SystemExit(f"output SHA-256 mismatch: {filename}")
    print(f"{args.stage} manifest validation passed ({len(outputs)} output hashes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
