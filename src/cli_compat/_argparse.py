"""Read an argparse parser.

argparse has no public way to list a parser's options, so this relies on `_actions`. Keep every use
of argparse's private names in this file.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any
from unittest import mock

from cli_compat._model import Argument, Command, Option, plain, plain_choices

_REPEATABLE = (
    argparse._AppendAction,  # `extend` is a kind of append
    argparse._AppendConstAction,
    argparse._CountAction,
)


def read_argparse(parser: argparse.ArgumentParser) -> Command:
    command = Command(abbreviations=parser.allow_abbrev)
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            command.needs_command = action.required
            _add_subcommands(command, action.choices)
            continue
        low, high = _value_count(action.nargs)
        default = None if action.default is argparse.SUPPRESS else plain(action.default)
        choices = plain_choices(action.choices)
        if action.option_strings:
            command.options.append(
                Option(
                    name=action.dest,
                    spellings=list(action.option_strings),
                    required=action.required,
                    repeatable=isinstance(action, _REPEATABLE),
                    min_values=low,
                    max_values=high,
                    default=default,
                    choices=choices,
                    hidden=action.help is argparse.SUPPRESS,
                )
            )
        else:
            command.arguments.append(
                Argument(
                    action.dest,
                    low,
                    high,
                    default,
                    choices,
                    takes_remainder=action.nargs == argparse.REMAINDER,
                )
            )
    return command


def _add_subcommands(command: Command, parsers: dict[str, argparse.ArgumentParser]) -> None:
    seen: dict[int, Command] = {}
    for name, parser in parsers.items():
        if id(parser) in seen:
            seen[id(parser)].aliases.append(name)
        else:
            seen[id(parser)] = command.commands[name] = read_argparse(parser)


def _value_count(nargs: int | str | None) -> tuple[int, int | None]:
    if nargs is None:
        return 1, 1
    if isinstance(nargs, int):
        return nargs, nargs
    if nargs == argparse.OPTIONAL:
        return 0, 1
    if nargs == argparse.ONE_OR_MORE:
        return 1, None
    # "*" and argparse.REMAINDER
    return 0, None


class _Reached(BaseException):
    """Not an Exception, so that a program's own `except Exception` can't catch it."""

    def __init__(self, parser: argparse.ArgumentParser) -> None:
        self.parser = parser


def call_until_parsing(function: Callable[[], Any]) -> Any:
    """Call a function, but stop it when argparse is asked to read the arguments.

    Many programs build their parser inside `main()`. This gets the parser without going on to do
    what the program does.
    """

    def stop(parser: argparse.ArgumentParser, *args: Any, **kwargs: Any) -> None:
        raise _Reached(parser)

    # Every public way to parse goes through one of these two.
    with (
        mock.patch.object(argparse.ArgumentParser, "parse_known_args", stop),
        mock.patch.object(argparse.ArgumentParser, "parse_known_intermixed_args", stop),
    ):
        try:
            return function()
        except _Reached as reached:
            return reached.parser
