"""Plant every kind of change in Click and Typer programs, and expect exactly that change back.

The examples in `_rules.py` do the same for argparse, and `test_rules.py` runs them.
"""

from __future__ import annotations

import argparse
import enum
from collections.abc import Callable
from typing import Annotated, Any

import click
import pytest
import typer

from cli_compat._argparse import read_argparse
from cli_compat._click import read_click, read_typer
from cli_compat._compare import compare
from cli_compat._model import Command
from cli_compat._rules import RULES

ARGPARSE_ONLY = {
    "abbreviation-ambiguous",
    "abbreviations-off",
    "abbreviations-on",
    "argument-takes-remainder",
    "argument-stops-taking-remainder",
}
# In Typer an option always takes the same number of values. A list is given by repeating it.
NOT_IN_TYPER = {"option-swallows-arguments", "option-takes-more-values"}

option, argument, choice = click.option, click.argument, click.Choice


def one(*parameters: Callable[[Any], Any], **settings: Any) -> click.Command:
    """A Click program without commands."""
    function: Any = lambda **values: pytest.fail("the command was run")  # noqa: E731
    for parameter in reversed(parameters):
        function = parameter(function)
    return click.command("shop", **settings)(function)


def many(*names: str, hidden: bool = False, **settings: Any) -> click.Command:
    """A Click program with commands."""
    return click.Group("shop", {name: one(hidden=hidden) for name in names}, **settings)


CLICK: dict[str, tuple[click.Command, click.Command]] = {
    "command-removed": (many("order", "refund"), many("order")),
    "command-now-required": (many("order", invoke_without_command=True), many("order")),
    "command-added": (many("order"), many("order", "refund")),
    "command-now-optional": (many("order"), many("order", invoke_without_command=True)),
    "option-removed": (one(option("--size")), one()),
    "option-renamed": (one(option("--size")), one(option("--dimensions", "size"))),
    "option-spelling-removed": (one(option("-s", "--size")), one(option("--size"))),
    "option-reused": (
        one(option("-v", "--verbose", is_flag=True)),
        one(option("--verbose", is_flag=True), option("-v", "--version", is_flag=True)),
    ),
    "required-option-added": (one(), one(option("--size", required=True))),
    "option-now-required": (one(option("--size")), one(option("--size", required=True))),
    "option-needs-more-values": (one(option("--size")), one(option("--size", nargs=2))),
    "option-takes-fewer-values": (one(option("--size", nargs=2)), one(option("--size"))),
    "option-swallows-arguments": (
        one(option("--log", is_flag=True), argument("photo")),
        one(option("--log", is_flag=False, flag_value="log.txt"), argument("photo")),
    ),
    "option-not-repeatable": (one(option("--size", multiple=True)), one(option("--size"))),
    "option-added": (one(), one(option("--size"))),
    "option-spelling-added": (one(option("--size")), one(option("-s", "--size"))),
    "option-now-optional": (one(option("--size", required=True)), one(option("--size"))),
    "option-takes-more-values": (
        one(option("--log", is_flag=True)),
        one(option("--log", is_flag=False, flag_value="log.txt")),
    ),
    "option-now-repeatable": (one(option("--size")), one(option("--size", multiple=True))),
    "choice-removed": (
        one(option("--size", type=choice(["small", "large"]))),
        one(option("--size", type=choice(["small"]))),
    ),
    "default-changed": (
        one(option("--size", default="small")),
        one(option("--size", default="large")),
    ),
    "choice-added": (
        one(argument("size", type=choice(["small"]))),
        one(argument("size", type=choice(["small", "large"]))),
    ),
    "argument-removed": (one(argument("source"), argument("target")), one(argument("source"))),
    "arguments-reordered": (
        one(argument("source"), argument("target")),
        one(argument("target"), argument("source")),
    ),
    # A single value used to be the source. Click now gives it to the target.
    "arguments-shared-differently": (
        one(argument("source"), argument("target", required=False)),
        one(argument("source", nargs=-1), argument("target", required=False)),
    ),
    "argument-inserted": (one(argument("source")), one(argument("mode"), argument("source"))),
    "required-argument-added": (
        one(argument("source")),
        one(argument("source"), argument("target")),
    ),
    "argument-now-required": (one(argument("source", required=False)), one(argument("source"))),
    "argument-needs-more-values": (
        one(argument("source", nargs=2)),
        one(argument("source", nargs=3)),
    ),
    "argument-takes-fewer-values": (
        one(argument("source", nargs=-1, required=True)),
        one(argument("source")),
    ),
    "argument-added": (
        one(argument("source")),
        one(argument("source"), argument("target", required=False)),
    ),
    "argument-now-optional": (one(argument("source")), one(argument("source", required=False))),
    "argument-takes-more-values": (
        one(argument("source")),
        one(argument("source", nargs=-1, required=True)),
    ),
    "argument-renamed": (one(argument("source")), one(argument("path"))),
    "visibility-changed": (many("order"), many("order", hidden=True)),
}


class Small(enum.Enum):
    small = "small"


class Sizes(enum.Enum):
    small = "small"
    large = "large"


def app(*signatures: str, **settings: Any) -> typer.Typer:
    """A Typer program with a command for each signature, called `a`, `b` and so on.

    With only one, Typer leaves out the name of the command.
    """
    program = typer.Typer(add_completion=False)
    for name, signature in zip("abc", signatures, strict=False):
        namespace = {**globals(), "Annotated": Annotated, "O": typer.Option, "A": typer.Argument}
        exec(f"def {name}({signature}) -> None: raise AssertionError", namespace)
        program.command(**settings)(namespace[name])
    return program


def with_callback(program: typer.Typer, invoke_without_command: bool) -> typer.Typer:
    program.callback(invoke_without_command=invoke_without_command)(lambda: None)
    return program


REPEATED = "size: Annotated[list[str], O()] = []"
TYPER: dict[str, tuple[typer.Typer, typer.Typer]] = {
    "command-removed": (app("", "", ""), app("", "")),
    "command-now-required": (with_callback(app(""), True), with_callback(app(""), False)),
    "command-added": (app("", ""), app("", "", "")),
    "command-now-optional": (with_callback(app(""), False), with_callback(app(""), True)),
    "option-removed": (app("size: str = ''"), app("")),
    "option-renamed": (
        app("size: str = ''"),
        app("size: Annotated[str, O('--dimensions')] = ''"),
    ),
    "option-spelling-removed": (
        app("gift: bool = False"),
        app("gift: Annotated[bool, O('--gift')] = False"),
    ),
    "option-reused": (
        app("verbose: Annotated[bool, O('--verbose', '-v')] = False"),
        app(
            "verbose: Annotated[bool, O('--verbose')] = False,"
            "version: Annotated[bool, O('--version', '-v')] = False"
        ),
    ),
    "required-option-added": (app(""), app("size: Annotated[str, O()]")),
    "option-now-required": (app("size: str = ''"), app("size: Annotated[str, O()]")),
    "option-needs-more-values": (
        app("size: Annotated[str, O()]"),
        app("size: Annotated[tuple[str, str], O()]"),
    ),
    "option-takes-fewer-values": (
        app("size: Annotated[tuple[str, str], O()]"),
        app("size: Annotated[str, O()]"),
    ),
    "option-not-repeatable": (app(REPEATED), app("size: Annotated[str | None, O()] = None")),
    "option-added": (app(""), app("size: str = ''")),
    "option-spelling-added": (
        app("size: str = ''"),
        app("size: Annotated[str, O('--size', '-s')] = ''"),
    ),
    "option-now-optional": (app("size: Annotated[str, O()]"), app("size: str = ''")),
    "option-now-repeatable": (app("size: Annotated[str | None, O()] = None"), app(REPEATED)),
    "choice-removed": (app("size: Sizes = Sizes.small"), app("size: Small = Small.small")),
    "default-changed": (app("size: Sizes = Sizes.small"), app("size: Sizes = Sizes.large")),
    "choice-added": (app("size: Small"), app("size: Sizes")),
    "argument-removed": (app("source: str, target: str"), app("source: str")),
    "arguments-reordered": (
        app("source: str, target: str"),
        app("target: str, source: str"),
    ),
    "arguments-shared-differently": (
        app("source: str, target: Annotated[str, A()] = ''"),
        app("source: Annotated[list[str] | None, A()] = None, target: Annotated[str, A()] = ''"),
    ),
    "argument-inserted": (app("source: str"), app("mode: str, source: str")),
    "required-argument-added": (app("source: str"), app("source: str, target: str")),
    "argument-now-required": (app("source: Annotated[str, A()] = ''"), app("source: str")),
    "argument-needs-more-values": (
        app("source: tuple[str, str]"),
        app("source: tuple[str, str, str]"),
    ),
    "argument-takes-fewer-values": (app("source: list[str]"), app("source: str")),
    "argument-added": (
        app("source: str"),
        app("source: str, target: Annotated[str, A()] = ''"),
    ),
    "argument-now-optional": (app("source: str"), app("source: Annotated[str, A()] = ''")),
    "argument-takes-more-values": (app("source: str"), app("source: list[str]")),
    "argument-renamed": (app("source: str"), app("path: str")),
    "visibility-changed": (app("", ""), app("", "", hidden=True)),
}

# A second change that has to come with the first.
ALSO = {
    "arguments-shared-differently": ["argument-now-optional"],
    "option-reused": ["option-added"],
    "visibility-changed": ["visibility-changed"],  # both commands
}


def check(rule: str, before: Command, after: Command) -> None:
    def found(old: Command, new: Command) -> list[str]:
        return [change.rule for change in compare(old, new, "click", "click")]

    also = ALSO.get(rule, [])
    if rule == "visibility-changed" and len(before.commands) == 1:
        also = []
    assert sorted(found(before, after)) == sorted([rule, *also])
    assert found(before, before) == found(after, after) == []


@pytest.mark.parametrize("rule", CLICK)
def test_planted_in_click(rule: str) -> None:
    before, after = CLICK[rule]
    check(rule, read_click(before), read_click(after))


@pytest.mark.parametrize("rule", TYPER)
def test_planted_in_typer(rule: str) -> None:
    before, after = TYPER[rule]
    check(rule, read_typer(before), read_typer(after))


def test_no_rule_is_left_out() -> None:
    assert set(CLICK) == set(RULES) - ARGPARSE_ONLY
    assert set(TYPER) == set(RULES) - ARGPARSE_ONLY - NOT_IN_TYPER


def test_moving_from_argparse_to_click() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-s", "--size")
    moved = read_click(
        one(option("-s", "--size"), context_settings={"help_option_names": ["-h", "--help"]})
    )
    changes = compare(read_argparse(parser), moved, "argparse", "click")
    assert [change.rule for change in changes] == ["abbreviations-off"]
