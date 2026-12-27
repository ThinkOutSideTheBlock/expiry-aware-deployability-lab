"""Command-line interface contract tests."""

from __future__ import annotations

import pytest

from expiry_lab.cli import build_parser


def test_cli_reports_package_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as result:
        build_parser().parse_args(["--version"])

    assert result.value.code == 0
    assert capsys.readouterr().out.strip() == "expiry-lab 1.0.1"
