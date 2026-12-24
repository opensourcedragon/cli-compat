"""The README says that these aren't handled. If one of them starts to work, update the README."""

from __future__ import annotations

import argparse
import contextlib

import click
import pytest

from cli_compat._argparse import read_argparse
from cli_compat._click import read_click
from cli_compat._compare import compare


def copy(**source: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(exit_on_error=False)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("source", **source)  # type: ignore[arg-type]
    parser.add_argument("target", nargs="+")
    return parser


def test_options_between_argparse_arguments() -> None:
    before, after = copy(), copy(nargs="?")
    line = ["a.txt", "--force", "b.txt"]
    assert before.parse_args(line).source == "a.txt"
    with contextlib.suppress(argparse.ArgumentError, SystemExit):
        assert after.parse_args(line).source != "a.txt"
    changes = compare(read_argparse(before), read_argparse(after))
    assert [change.level for change in changes] == ["addition"]


def test_a_click_choice_that_starts_to_care_about_capitals() -> None:
    def shop(case_sensitive: bool) -> click.Command:
        size = click.Choice(["small"], case_sensitive=case_sensitive)
        return click.Command("shop", params=[click.Option(["--size"], type=size)])

    before, after = shop(False), shop(True)
    assert before.make_context("shop", ["--size", "SMALL"]).params == {"size": "small"}
    with pytest.raises(click.UsageError):
        after.make_context("shop", ["--size", "SMALL"])
    assert compare(read_click(before), read_click(after), "click", "click") == []


def test_a_default_written_as_text_or_as_a_number() -> None:
    before, after = argparse.ArgumentParser(), argparse.ArgumentParser()
    before.add_argument("--copies", type=int, default=1)
    after.add_argument("--copies", type=int, default="1")
    assert before.parse_args([]) == after.parse_args([])
    changes = compare(read_argparse(before), read_argparse(after))
    assert [change.rule for change in changes] == ["default-changed"]


def test_a_click_value_that_starts_with_a_dash() -> None:
    before = click.Command("shop", params=[click.Option(["--offset"])])
    optional = click.Option(["--offset"], is_flag=False, flag_value="1")
    after = click.Command("shop", params=[optional])
    assert before.make_context("shop", ["--offset", "-5"]).params == {"offset": "-5"}
    with pytest.raises(click.UsageError):
        after.make_context("shop", ["--offset", "-5"])
    changes = compare(read_click(before), read_click(after), "click", "click")
    assert [change.level for change in changes] == ["addition"]
