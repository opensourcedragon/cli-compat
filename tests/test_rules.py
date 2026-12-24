"""What counts as which kind of change."""

from __future__ import annotations

import argparse

import pytest
from rules_page import PAGE, page

from cli_compat._argparse import read_argparse
from cli_compat._compare import compare, suggested_bump
from cli_compat._model import Command, Snapshot
from cli_compat._rules import RULES


def program(code: str) -> Command:
    parser = argparse.ArgumentParser(prog="shop")
    exec(code, {"argparse": argparse, "parser": parser})
    return read_argparse(parser)


def found(before: str, after: str) -> list[tuple[str, str]]:
    return [(each.rule, each.where) for each in compare(program(before), program(after))]


@pytest.mark.parametrize("name", RULES)
def test_each_example_shows_its_rule(name: str) -> None:
    rule = RULES[name]
    changes = compare(program(rule.before), program(rule.after))
    assert name in [change.rule for change in changes]
    # Only a few need a second change to make sense.
    extra = {
        "option-reused": ["option-added", "abbreviation-ambiguous"],
        "abbreviation-ambiguous": ["option-added"],
        "arguments-shared-differently": ["argument-now-optional"],
    }.get(name, [])
    assert [change.rule for change in changes if change.rule != name] == extra
    bump = {"breaking": "major", "addition": "minor", "harmless": "patch"}[rule.level]
    assert suggested_bump(changes) == bump


def test_the_page_of_rules_is_up_to_date() -> None:
    assert PAGE.read_text(encoding="utf-8") == page(), "run: python tests/rules_page.py"


def test_a_changed_default_shows_both_values() -> None:
    def message(before: str, after: str) -> str:
        (change,) = compare(program(f"{OPTION}({before})"), program(f"{OPTION}({after})"))
        return change.message.removeprefix("has a different default: ")

    flag = '"--wrap", action="store_true"'
    assert message(flag, flag + ", default=True") == "true, and it was false"
    assert message(flag + ", default=True", flag) == "false, and it was true"
    assert message('"-v", action="count", default=0', '"-v", action="count", default=1') == (
        "1, and it was 0"
    )
    assert message('"--size"', '"--size", default="m"') == '"m", and it was nothing'
    assert message('"--size", default=""', '"--size", default="m"') == '"m", and it was ""'


def test_the_bump_is_the_biggest_one_needed() -> None:
    before = 'parser.add_argument("--a")\nparser.add_argument("x")'
    after = 'parser.add_argument("--b")\nparser.add_argument("y")'
    changes = compare(program(before), program(after))
    assert {change.level for change in changes} == {"breaking", "addition", "harmless"}
    assert suggested_bump(changes) == "major"
    assert suggested_bump([]) == "patch"


@pytest.mark.parametrize(
    ("reverse", "rule"),
    [(False, "argument-takes-remainder"), (True, "argument-stops-taking-remainder")],
)
def test_an_argparse_argument_that_takes_the_rest(reverse: bool, rule: str) -> None:
    variadic, remainder = argparse.ArgumentParser(), argparse.ArgumentParser()
    for parser, nargs in ((variadic, "*"), (remainder, argparse.REMAINDER)):
        parser.add_argument("words", nargs=nargs)
        parser.add_argument("--force", action="store_true")
    line = ["x", "--force"]
    assert vars(variadic.parse_args(line)) == {"words": ["x"], "force": True}
    assert vars(remainder.parse_args(line)) == {"words": ["x", "--force"], "force": False}

    before, after = read_argparse(variadic), read_argparse(remainder)
    if reverse:
        before, after = after, before
    assert [(change.rule, change.where, change.level) for change in compare(before, after)] == [
        (rule, "<words>", "breaking")
    ]


def test_remainder_is_saved_and_older_snapshots_still_load() -> None:
    old = Snapshot.from_json(
        '{"format": 1, "target": "shop:parser", "framework": "argparse", '
        '"program": {"abbreviations": true, "options": [{"name": "help", '
        '"spellings": ["-h", "--help"], "min_values": 0, "max_values": 0}], '
        '"arguments": [{"name": "words", "min_values": 0, "max_values": null}]}}'
    )
    assert compare(old.program, program('parser.add_argument("words", nargs="*")')) == []

    new = Snapshot(
        "shop:parser", "argparse", program('parser.add_argument("words", nargs=argparse.REMAINDER)')
    )
    restored = Snapshot.from_json(new.to_json())
    assert compare(new.program, restored.program) == []
    assert [change.rule for change in compare(old.program, restored.program)] == [
        "argument-takes-remainder"
    ]


OPTION = "parser.add_argument"


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        # A flag that starts to need a value, and one that stops taking it.
        (
            f'{OPTION}("--log", action="store_true")',
            f'{OPTION}("--log")',
            [("option-needs-more-values", "--log")],
        ),
        (
            f'{OPTION}("--log")',
            f'{OPTION}("--log", action="store_true")',
            [("option-takes-fewer-values", "--log")],
        ),
        # An optional value can swallow a command as well as an argument.
        (
            f'{OPTION}("--log", action="store_true")\nparser.add_subparsers().add_parser("go")',
            f'{OPTION}("--log", nargs="?")\nparser.add_subparsers().add_parser("go")',
            [("option-swallows-arguments", "--log")],
        ),
        # Flags can be written together, and -ab now gives "b" to -a.
        (
            f'{OPTION}("-a", action="store_true")\n{OPTION}("-b", action="store_true")',
            f'{OPTION}("-a", nargs="?")\n{OPTION}("-b", action="store_true")',
            [("option-swallows-arguments", "-a")],
        ),
        (
            f'{OPTION}("-a", action="count")',
            f'{OPTION}("-a", action="append", nargs="?")',
            [("option-swallows-arguments", "-a")],
        ),
        # -v had no long name. It gets one, so it's still the same option.
        (
            f'{OPTION}("-v", action="store_true")',
            f'{OPTION}("-v", "--verbose", action="store_true")',
            [("option-spelling-added", "--verbose")],
        ),
        # The name used inside the program isn't something users see.
        (f'{OPTION}("--size")', f'{OPTION}("--size", dest="dimensions")', []),
        # Two options swap their short flags.
        (
            f'{OPTION}("-a", "--all")\n{OPTION}("-b", "--box")',
            f'{OPTION}("-b", "--all")\n{OPTION}("-a", "--box")',
            [("option-reused", "-a"), ("option-reused", "-b")],
        ),
        # Several options can set the same value, so that says nothing about a rename.
        (
            f'{OPTION}("--json", dest="how", action="store_true")\n'
            f'{OPTION}("--text", dest="how", action="store_true")',
            f'{OPTION}("--json", dest="how", action="store_true")\n'
            f'{OPTION}("--yaml", dest="how", action="store_true")',
            [("option-removed", "--text"), ("option-added", "--yaml")],
        ),
        # --no-colour is one of the spellings of --colour.
        (
            f'{OPTION}("--colour", action=argparse.BooleanOptionalAction)',
            f'{OPTION}("--colour", action="store_true")',
            [("option-spelling-removed", "--no-colour")],
        ),
        # Defaults
        (
            f'{OPTION}("--n", type=int)',
            f'{OPTION}("--n", type=int, default=0)',
            [("default-changed", "--n")],
        ),
        (
            f'{OPTION}("--n", default=1)',
            f'{OPTION}("--n", default=True)',
            [("default-changed", "--n")],
        ),
        (f'{OPTION}("-v", action="count")', f'{OPTION}("-v", action="count", default=0)', []),
        (f'{OPTION}("--n", action="append")', f'{OPTION}("--n", action="append", default=[])', []),
        (
            f'{OPTION}("n", nargs="?")',
            f'{OPTION}("n", nargs="?", default=2)',
            [("default-changed", "<n>")],
        ),
        # A flag that was off becomes an option that is always set.
        (
            f'{OPTION}("--log", action="store_true")',
            f'{OPTION}("--log", nargs="?", default="log.txt")',
            [("option-takes-more-values", "--log"), ("default-changed", "--log")],
        ),
        # The default of something that has to be given is never used.
        (
            f'{OPTION}("--n", default=1)',
            f'{OPTION}("--n", default=2, required=True)',
            [("option-now-required", "--n")],
        ),
        # Choices
        (f'{OPTION}("--n")', f'{OPTION}("--n", choices="ab")', [("choice-removed", "--n")]),
        (f'{OPTION}("n", choices="ab")', f'{OPTION}("n")', [("choice-added", "<n>")]),
        (f'{OPTION}("--n", choices="ab")', f'{OPTION}("--n", choices=["b", "a"])', []),
        (f'{OPTION}("--n", choices=[1, 2, 3])', f'{OPTION}("--n", choices=range(1, 4))', []),
        (
            f'{OPTION}("--n", choices=range(1, 65536))',
            f'{OPTION}("--n", choices=range(1024, 65536))',
            [("choice-removed", "--n")],
        ),
        # Arguments
        (
            f'{OPTION}("a")\n{OPTION}("b")\n{OPTION}("c")',
            f'{OPTION}("a")\n{OPTION}("c")',
            [("argument-removed", "<b>")],
        ),
        (
            f'{OPTION}("files", nargs="*")',
            f'{OPTION}("files", nargs="*")\n{OPTION}("target", nargs="?")',
            [("argument-inserted", "<target>")],
        ),
        (
            f'{OPTION}("a", nargs="+")',
            f'{OPTION}("a", nargs="*")',
            [("argument-now-optional", "<a>")],
        ),
    ],
)
def test_less_obvious_changes(before: str, after: str, expected: list[tuple[str, str]]) -> None:
    assert found(before, after) == expected


def ambiguous(before: list[str], after: list[str]) -> list[str]:
    def code(options: list[str]) -> str:
        return "\n".join(f'parser.add_argument("{option}")' for option in options)

    changes = compare(program(code(before)), program(code(after)))
    return [change.message for change in changes if change.rule == "abbreviation-ambiguous"]


@pytest.mark.parametrize(
    ("before", "after", "short", "because"),
    [
        (["--verbose"], ["--verbose", "--version"], "--ver", "--version"),
        # The new option is itself a short form of the old one.
        (["--verbose"], ["--verbose", "--verb"], "--verb", "--verb"),
        (["-name"], ["-name", "-n"], "-n", "-n"),
        # --help is there in every parser.
        ([], ["--height"], "--he", "--height"),
    ],
)
def test_ambiguous_abbreviations(
    before: list[str], after: list[str], short: str, because: str
) -> None:
    messages = ambiguous(before, after)
    assert messages == [f"can't be shortened to {short} any more, because of {because}"]
    # And argparse agrees.
    parser = argparse.ArgumentParser(exit_on_error=False)
    for option in after:
        parser.add_argument(option)
    if because != short:
        with pytest.raises((argparse.ArgumentError, SystemExit)):
            parser.parse_args([short, "x"])


def test_abbreviations_that_never_worked_or_still_do() -> None:
    assert ambiguous(["--verbose"], ["--verbose", "--quiet"]) == []
    # --ver could already mean two things.
    assert ambiguous(["--verbose", "--version"], ["--verbose", "--version", "--vertical"]) == []


def test_aliases() -> None:
    def order(aliases: list[str], option: str) -> str:
        return (
            f'order = parser.add_subparsers().add_parser("order", aliases={aliases})\n'
            f'order.add_argument("{option}")'
        )

    # A change inside a command is reported once, not once per alias.
    assert found(order(["o", "buy"], "--size"), order(["o", "buy"], "--amount")) == [
        ("option-removed", "order --size"),
        ("option-added", "order --amount"),
    ]
    assert found(order(["o"], "--size"), order([], "--size")) == [("command-removed", "o")]
    # An alias that becomes a command of its own is compared separately.
    separate = (
        "commands = parser.add_subparsers()\n"
        'commands.add_parser("order").add_argument("--size")\ncommands.add_parser("o")'
    )
    assert found(order(["o"], "--size"), separate) == [("option-removed", "o --size")]


def test_nested_commands_say_where() -> None:
    code = (
        'add = parser.add_subparsers().add_parser("remote").add_subparsers().add_parser("add")\n'
        'add.add_argument("{}")'
    )
    assert found(code.format("url"), code.format("--url"))[-1] == (
        "argument-removed",
        "remote add <url>",
    )
