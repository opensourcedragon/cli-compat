"""Things that should hold for any program, tried on random ones.

The programs use few names, so that two random ones have a lot in common.
"""

from __future__ import annotations

import argparse
import contextlib
import io
from typing import Any

import click
import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from cli_compat._argparse import read_argparse
from cli_compat._click import read_click
from cli_compat._compare import Change, compare
from cli_compat._model import Argument, Command, Option, Snapshot

LETTERS = ["-a", "-b", "-c"]
WORDS = ["--size", "--sizes", "--si", "--box", "--no-box"]
VALUES = ["x", "y", "1"]
counts = st.sampled_from([(0, 0), (0, 1), (1, 1), (2, 2), (0, None), (1, None)])
defaults = st.sampled_from([None, False, True, 0, 1, "", "x", [], ["x"], {"type": "a.B"}])
choices = st.none() | st.lists(st.sampled_from([*VALUES, 1, 2]), min_size=1, unique=True)


@st.composite
def commands(draw: st.DrawFn, depth: int = 2) -> Command:
    """Any description of a program, whether or not a framework could make it."""
    free = draw(st.permutations(LETTERS + WORDS))
    options = []
    for size in draw(st.lists(st.integers(1, 3), max_size=4)):
        spellings, free = free[:size], free[size:]
        if spellings:
            low, high = draw(counts)
            options.append(
                Option(
                    name=draw(st.sampled_from(["size", "box", "a", "b"])),
                    spellings=spellings,
                    required=draw(st.booleans()),
                    repeatable=draw(st.booleans()),
                    min_values=low,
                    max_values=high,
                    default=draw(defaults),
                    choices=draw(choices),
                    hidden=draw(st.booleans()),
                )
            )
    names = draw(st.lists(st.sampled_from(["source", "target", "mode"]), unique=True))
    arguments = [
        Argument(
            name,
            *draw(counts),
            default=draw(defaults),
            choices=draw(choices),
            takes_remainder=draw(st.booleans()),
        )
        for name in names
    ]
    subcommands = {}
    if depth:
        free = draw(st.permutations(["order", "refund", "buy", "o"]))
        for size in draw(st.lists(st.integers(1, 2), max_size=2)):
            (name, *aliases), free = free[:size], free[size:]
            subcommands[name] = draw(commands(depth - 1))
            subcommands[name].aliases = aliases
    return Command(
        hidden=draw(st.booleans()),
        abbreviations=draw(st.booleans()),
        needs_command=draw(st.booleans()),
        options=options,
        arguments=arguments,
        commands=subcommands,
    )


@given(commands())
def test_a_program_compared_with_itself(program: Command) -> None:
    assert compare(program, program) == []
    saved = Snapshot("shop:parser", "argparse", program).to_json()
    assert compare(program, Snapshot.from_json(saved).program) == []


# What each rule turns into when old and new are swapped.
OPPOSITES = [
    ({"command-removed"}, {"command-added"}),
    ({"command-now-required"}, {"command-now-optional"}),
    ({"option-removed"}, {"option-added", "required-option-added"}),
    ({"option-spelling-removed"}, {"option-spelling-added"}),
    ({"option-now-required"}, {"option-now-optional"}),
    ({"option-not-repeatable"}, {"option-now-repeatable"}),
    ({"choice-removed"}, {"choice-added"}),
    ({"abbreviations-off"}, {"abbreviations-on"}),
    ({"argument-removed"}, {"argument-added", "argument-inserted", "required-argument-added"}),
    ({"argument-now-required"}, {"argument-now-optional"}),
    ({"argument-takes-remainder"}, {"argument-stops-taking-remainder"}),
    # These are breaking both ways.
    ({"option-renamed"}, {"option-renamed"}),
    ({"option-reused"}, {"option-reused"}),
    ({"default-changed"}, {"default-changed"}),
    ({"arguments-reordered"}, {"arguments-reordered"}),
    ({"arguments-shared-differently"}, {"arguments-shared-differently"}),
    ({"visibility-changed"}, {"visibility-changed"}),
    ({"argument-renamed"}, {"argument-renamed"}),
]


def count(changes: list[Change], rules: set[str]) -> int:
    # A required option whose every spelling belonged to something else is reported as well as the
    # spellings. The other way round there is nothing more to say about it.
    reused = {each.where for each in changes if each.rule == "option-reused"}
    return sum(
        each.rule in rules and not (each.rule == "required-option-added" and each.where in reused)
        for each in changes
    )


@given(commands(), commands())
@settings(max_examples=500)
def test_swapping_old_and_new(old: Command, new: Command) -> None:
    there, back = compare(old, new), compare(new, old)
    for rules, opposites in OPPOSITES:
        assert count(there, rules) == count(back, opposites), rules
        assert count(back, rules) == count(there, opposites), rules
    # Something only added is something removed the other way round, so that has to be breaking.
    if there and all(change.level == "addition" for change in there):
        assert any(change.level == "breaking" for change in back)
    assert bool(there) == bool(back)


# The next part builds real programs and gives them real arguments.


KINDS = ["flag", "value", "optional", "two", "append", "many"]


@st.composite
def option_specs(draw: st.DrawFn, spellings: list[str]) -> dict[str, Any]:
    return {
        "spellings": spellings,
        "kind": draw(st.sampled_from(KINDS)),
        "required": draw(st.sampled_from([False, False, True])),
        "default": draw(st.sampled_from(["unset", None, "x"])),
        "choices": draw(st.sampled_from([None, None, ["x"], ["x", "y"]])),
    }


@st.composite
def argument_specs(draw: st.DrawFn, name: str, kinds: list[str]) -> dict[str, Any]:
    return {
        "name": name,
        "kind": draw(st.sampled_from(kinds)),
        "choices": draw(st.sampled_from([None, None, ["x", "y"]])),
    }


@st.composite
def versions(draw: st.DrawFn) -> tuple[dict[str, Any], dict[str, Any]]:
    """A program and a later version of it, with a few things changed."""
    free = draw(st.permutations([*LETTERS, "--size", "--sizes", "--box"]))
    options = []
    for size in draw(st.lists(st.integers(1, 2), min_size=1, max_size=3)):
        spellings, free = free[:size], free[size:]
        options.append(draw(option_specs(spellings)))
    # Click allows only one argument that takes any number of values.
    fixed = ["value", "optional", "two"]
    kinds = draw(st.sampled_from([(fixed, fixed), (fixed, ["many", "some"]), (["many"], fixed)]))
    names = ["source", "target"][: draw(st.integers(0, 2))]
    arguments = [draw(argument_specs(name, kind)) for name, kind in zip(names, kinds, strict=False)]
    old = {"options": options, "arguments": arguments}

    new = {"options": [*options], "arguments": [*arguments]}
    for _ in range(draw(st.integers(1, 2))):
        change = draw(st.sampled_from(["add option", "add argument", "option", "argument"]))
        if change == "add option" and free:
            new["options"].append(draw(option_specs(free[:1])))
            free = free[1:]
        elif change == "add argument" and len(new["arguments"]) < 3:
            extra = draw(argument_specs(f"extra{len(new['arguments'])}", fixed))
            new["arguments"].insert(draw(st.integers(0, len(new["arguments"]))), extra)
        elif change in ("option", "argument") and new[change + "s"]:
            i = draw(st.integers(0, len(new[change + "s"]) - 1))
            part = new[change + "s"][i]
            if change == "option":
                other = draw(option_specs(part["spellings"]))
            else:
                alike = fixed if part["kind"] in fixed else ["many", "some"]
                other = draw(argument_specs(part["name"], alike))
            field = draw(st.sampled_from(["kind", "kind", *part]))
            new[change + "s"][i] = {**part, field: other[field]}
    return old, new


NARGS = {"value": None, "append": None, "optional": "?", "two": 2, "many": "*", "some": "+"}


def dest(option: dict[str, Any]) -> str:
    return max(option["spellings"], key=len).strip("-")


def argparse_program(spec: dict[str, Any]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(add_help=False)
    for option in spec["options"]:
        extra: dict[str, Any] = {"required": option["required"], "dest": dest(option)}
        if option["kind"] == "flag":
            extra["action"] = "store_true"
        else:
            extra |= {"nargs": NARGS[option["kind"]], "choices": option["choices"]}
            if option["kind"] == "append":
                extra["action"] = "append"
            elif option["default"] != "unset":
                extra["default"] = option["default"]
            if option["kind"] == "optional":
                extra["const"] = "True"  # The same as a flag, so that the two can be compared
        parser.add_argument(*option["spellings"], **extra)
    for each in spec["arguments"]:
        parser.add_argument(each["name"], nargs=NARGS[each["kind"]], choices=each["choices"])
    return parser


def argparse_run(
    parser: argparse.ArgumentParser, line: list[str], mixed: bool = False
) -> dict[str, Any] | None:
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            return vars((parser.parse_intermixed_args if mixed else parser.parse_args)(line))
        except SystemExit:
            return None


def click_program(spec: dict[str, Any]) -> click.Command:
    parameters: list[click.Parameter] = []
    for option in spec["options"]:
        extra: dict[str, Any] = {"required": option["required"]}
        if option["kind"] == "flag":
            extra["is_flag"] = True
        else:
            limited = option["choices"] and option["kind"] != "optional"
            extra["type"] = click.Choice(option["choices"]) if limited else str
            if option["kind"] in ("append", "many"):
                extra["multiple"] = True
            elif option["kind"] == "two":
                extra["nargs"] = 2
            elif option["default"] != "unset":
                extra["default"] = option["default"]
            elif option["kind"] == "optional":
                extra |= {"is_flag": False, "flag_value": "True"}
        parameters.append(click.Option([*option["spellings"], dest(option)], **extra))
    for each in spec["arguments"]:
        nargs = {"value": 1, "optional": 1, "two": 2, "many": -1, "some": -1}[each["kind"]]
        parameters.append(
            click.Argument(
                [each["name"]],
                nargs=nargs,
                required=each["kind"] not in ("optional", "many"),
                type=click.Choice(each["choices"]) if each["choices"] else str,
            )
        )
    return click.Command("shop", params=parameters, add_help_option=False)


def click_run(program: click.Command, line: list[str]) -> dict[str, Any] | None:
    try:
        return program.make_context("shop", list(line)).params
    except click.UsageError:
        return None


def given_values(spec: dict[str, Any], values: dict[str, Any]) -> dict[str, list[str]]:
    """What each option and argument got. One value and a list with one value count as the same."""

    def flat(value: Any) -> list[str]:
        if isinstance(value, list | tuple):
            return [each for item in value for each in flat(item)]
        return [] if value is None or value is False else [str(value)]

    found = {}
    for option in spec["options"]:
        for spelling in option["spellings"]:
            value = values[dest(option)]
            # In argparse, an option with "*" and no values gives []. It was there, like a flag.
            found[spelling] = ["True"] if value == [] else flat(value)
    for i, argument in enumerate(spec["arguments"]):
        found[f"argument {i}"] = flat(values[argument["name"]])
    return found


FRAMEWORKS = {
    "argparse": (argparse_program, read_argparse, argparse_run),
    "click": (click_program, read_click, click_run),
}


@st.composite
def versions_and_lines(draw: st.DrawFn) -> tuple[dict[str, Any], dict[str, Any], list[list[str]]]:
    """Two versions, and command lines made mostly from what the old one accepts."""
    old, new = draw(versions())
    spellings = [each for option in old["options"] for each in option["spellings"]]
    letters = [min(option["spellings"], key=len)[1:] for option in old["options"]]
    letters = [each for each in letters if len(each) == 1]
    together = [f"-{one}{two}" for one in letters for two in [*letters, "x"] if one != two]
    shortened = [each[:-1] for each in spellings if len(each) > 2]
    attached = [f"{each}=x" for each in spellings if len(each) > 2]
    unusual = st.sampled_from([*together, *shortened, *attached, "--", "1", "-5"])
    word = st.one_of(st.sampled_from(spellings), st.sampled_from(["x", "y"]), unusual)
    return old, new, draw(st.lists(st.lists(word, max_size=5), min_size=5, max_size=20))


@pytest.mark.parametrize("framework", FRAMEWORKS)
@given(versions_and_lines())
@settings(max_examples=1500, deadline=None)
def test_what_worked_still_works(
    framework: str, case: tuple[dict[str, Any], dict[str, Any], list[list[str]]]
) -> None:
    """If nothing is reported as breaking, whatever the old version accepts means the same now."""
    old, new, lines = case
    make, read, run = FRAMEWORKS[framework]
    before, after = make(old), make(new)  # type: ignore[operator]
    reads = read(before), read(after)  # type: ignore[operator]
    changes = compare(*reads, framework, framework)
    assume(all(change.level != "breaking" for change in changes))
    repeatable, value_now_optional = set(), set()
    for one, other in zip(reads[0].options, reads[1].options, strict=False):
        if other.repeatable and not one.repeatable:
            repeatable.update(one.spellings)
        if one.min_values and not other.min_values:
            value_now_optional.update(one.spellings)
    for line in lines:
        worked = run(before, line)  # type: ignore[operator]
        if worked is None:
            continue
        was = given_values(old, worked)
        dashes = any(value.startswith("-") for name in value_now_optional for value in was[name])
        if framework == "click" and dashes:
            continue  # A known limitation, in the README.
        works = run(after, line)  # type: ignore[operator]
        if framework == "argparse" and any(each.rule.startswith("argument-") for each in changes):
            # Options between the arguments can change what argparse gives to each. That is also a
            # known limitation, so this only looks at what happens without that.
            if "--" in line:
                continue  # argparse loses track of this when it's asked to allow mixing.
            works = argparse_run(after, line, mixed=True)
        if works is None and sum(word[:2] in repeatable or word in repeatable for word in line) > 1:
            continue  # All the values are checked now, and not only the last one.
        assert works is not None, (line, changes)
        now = given_values(new, works)
        for name, values in was.items():
            got = now[name]
            if name in repeatable and len(got) > 1:
                got = got[-1:]  # Only the last one counted before. The rule says so.
            assert got == values, (line, changes)
