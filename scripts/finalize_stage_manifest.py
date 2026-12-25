#!/usr/bin/env python3
"""Finalize a v0.6/v0.7 manifest after the source and raw outputs are committed."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def git(*args: str) -> str:
    completed = subprocess.run(
        ["git", f"-c", f"safe.directory={ROOT}", *args],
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

    output_dir = ROOT / "outputs" / args.stage
    if not output_dir.is_dir():
        raise SystemExit(f"missing output directory: {output_dir}")
    dirty_paths = git("status", "--porcelain").splitlines()
    if dirty_paths:
        raise SystemExit(
            "refusing to finalize a manifest with a dirty working tree:\n"
            + "\n".join(dirty_paths)
        )

    files = sorted(
        path for path in output_dir.iterdir()
        if path.is_file() and path.name != "run_manifest.json"
    )
    if not files:
        raise SystemExit(f"no output files found under {output_dir}")

    summary_name = (
        "evidence_recovery_summary.json"
        if args.stage == "v0.6.0"
        else "adversarial_transport_summary.json"
    )
    summary_path = output_dir / summary_name
    if not summary_path.is_file():
        raise SystemExit(f"missing stage summary: {summary_path}")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    manifest = {
        "manifest_schema": "expiry-lab-stage-run-v1",
        "stage": args.stage,
        "git": {
            "branch": git("branch", "--show-current"),
            "code_commit": git("rev-parse", "HEAD"),
            "working_tree_dirty": False,
            "dirty_paths": [],
        },
        "environment": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
        },
        "summary": summary,
        "outputs": {
            path.name: {
                "bytes": path.stat().st_size,
                "sha256": sha256(path),
            }
            for path in files
        },
    }
    if args.stage == "v0.6.0":
        manifest["retrieval_policy"] = {
            "max_attempts": 3,
            "timeout_days": 2,
            "backoff_days": [1, 2],
            "digest": "SHA-256 over exact evidence bytes",
        }
    else:
        manifest["transport_matrix"] = {
            "messages_per_scenario": 32,
            "scenario_count": 6,
            "outage_window_semantics": "inclusive arrival-day windows",
        }

    manifest_path = output_dir / "run_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {manifest_path}")
    print(f"code_commit={manifest['git']['code_commit']}")
    print(f"output_hashes={len(files)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
