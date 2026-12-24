"""Every kind of change that can be reported, each with an example.

`docs/rules.md` is made from this list by `python tests/rules_page.py`. The tests check that page,
and that each example gives the change it is there to explain.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Level = Literal["breaking", "addition", "harmless"]


@dataclass(frozen=True)
class Rule:
    level: Level
    meaning: str
    before: str
    """Lines that set up `parser`, an argparse parser that has no options yet."""
    after: str


_SIZE = 'parser.add_argument("--size")'
_VERBOSE = 'parser.add_argument("-v", "--verbose", action="store_true")'
_COPY = 'parser.add_argument("source")\nparser.add_argument("target")'
_COMMANDS = "commands = parser.add_subparsers()\n"
_WORDS = (
    'parser.add_argument("words", nargs="*")\nparser.add_argument("--force", action="store_true")'
)
_REMAINDER = (
    'parser.add_argument("words", nargs=argparse.REMAINDER)\n'
    'parser.add_argument("--force", action="store_true")'
)

RULES: dict[str, Rule] = {
    # Commands
    "command-removed": Rule(
        "breaking",
        "A command, or one of its aliases, is gone. A renamed command is reported as one removed "
        "and one added.",
        _COMMANDS + 'commands.add_parser("order")\ncommands.add_parser("refund")',
        _COMMANDS + 'commands.add_parser("order")',
    ),
    "command-now-required": Rule(
        "breaking",
        "The program used to work without a command, and now needs one.",
        _COMMANDS + 'commands.add_parser("order")',
        'commands = parser.add_subparsers(dest="command", required=True)\n'
        'commands.add_parser("order")',
    ),
    "command-added": Rule(
        "addition",
        "There is a new command, or a new alias for one.",
        _COMMANDS + 'commands.add_parser("order")',
        _COMMANDS + 'commands.add_parser("order", aliases=["buy"])',
    ),
    "command-now-optional": Rule(
        "addition",
        "The program used to need a command, and now works without one.",
        'commands = parser.add_subparsers(dest="command", required=True)\n'
        'commands.add_parser("order")',
        _COMMANDS + 'commands.add_parser("order")',
    ),
    # Options
    "option-removed": Rule(
        "breaking",
        "An option is gone, and nothing shows what replaced it.",
        _SIZE,
        "",
    ),
    "option-renamed": Rule(
        "breaking",
        "None of an option's old spellings work, but another option now sets the same value in the "
        "program. If that name changed too, it's reported as one removed and one added.",
        _SIZE,
        'parser.add_argument("--dimensions", dest="size")',
    ),
    "option-spelling-removed": Rule(
        "breaking",
        "One way to write an option is gone. The others still work.",
        'parser.add_argument("--colour", "--color")',
        'parser.add_argument("--colour")',
    ),
    "option-reused": Rule(
        "breaking",
        "A spelling now belongs to a different option, so scripts still run but do something else.",
        _VERBOSE,
        'parser.add_argument("--verbose", action="store_true")\n'
        'parser.add_argument("-v", "--version", action="store_true")',
    ),
    "required-option-added": Rule(
        "breaking",
        "There is a new option that has to be given. In Click, an option that prompts counts as "
        "required, because a script has nobody to answer.",
        "",
        'parser.add_argument("--size", required=True)',
    ),
    "option-now-required": Rule(
        "breaking",
        "An option that could be left out now has to be given.",
        _SIZE,
        'parser.add_argument("--size", required=True)',
    ),
    "option-needs-more-values": Rule(
        "breaking",
        "An option needs more values than before. A flag that now takes a value is one case.",
        _SIZE,
        'parser.add_argument("--size", nargs=2)',
    ),
    "option-takes-fewer-values": Rule(
        "breaking",
        "An option no longer accepts as many values as before.",
        'parser.add_argument("--size", nargs="+")',
        _SIZE,
    ),
    "option-swallows-arguments": Rule(
        "breaking",
        "An option can take more values than before, and something that people write after it can "
        "become one of them. In `--size 3 photo.jpg`, the file name now becomes a second size. If "
        "the flag `-a` starts to take a value that can be left out, `-ab` no longer means `-a -b`.",
        'parser.add_argument("photo")\nparser.add_argument("--size")',
        'parser.add_argument("photo")\nparser.add_argument("--size", nargs="+")',
    ),
    "option-not-repeatable": Rule(
        "breaking",
        "Giving an option twice used to add up. Now the last one wins.",
        'parser.add_argument("--size", action="append")',
        _SIZE,
    ),
    "option-added": Rule("addition", "There is a new option.", "", _SIZE),
    "option-spelling-added": Rule(
        "addition",
        "There is another way to write an existing option, or a way to turn it off, such as "
        "`--no-strict`.",
        _SIZE,
        'parser.add_argument("-s", "--size")',
    ),
    "option-now-optional": Rule(
        "addition",
        "An option that had to be given can now be left out.",
        'parser.add_argument("--size", required=True)',
        _SIZE,
    ),
    "option-takes-more-values": Rule(
        "addition",
        "An option accepts numbers of values that it didn't before, and there is nothing after "
        "it that it could swallow.",
        _SIZE,
        'parser.add_argument("--size", nargs="+")',
    ),
    "option-now-repeatable": Rule(
        "addition",
        "Giving an option twice now adds up. Before, the last one won.",
        _SIZE,
        'parser.add_argument("--size", action="append")',
    ),
    # Values
    "choice-removed": Rule(
        "breaking",
        "A value that used to be accepted isn't any more. Adding a list of choices where anything "
        "was allowed counts too.",
        'parser.add_argument("--size", choices=["small", "large"])',
        'parser.add_argument("--size", choices=["small"])',
    ),
    "default-changed": Rule(
        "breaking",
        "Scripts that leave the option out now get something else. No default, `False` and an "
        "empty list count as the same.",
        'parser.add_argument("--size", default="small")',
        'parser.add_argument("--size", default="large")',
    ),
    "choice-added": Rule(
        "addition",
        "There is another value to choose, or any value is now allowed.",
        'parser.add_argument("--size", choices=["small"])',
        'parser.add_argument("--size", choices=["small", "large"])',
    ),
    # Shortened options
    "abbreviation-ambiguous": Rule(
        "breaking",
        "argparse lets people shorten `--verbose` to `--verb`, as long as nothing else starts the "
        "same way. A new option can break that. If you never promised it, accept this rule for the "
        "whole program, or turn it off with `allow_abbrev=False`.",
        'parser.add_argument("--verbose", action="store_true")',
        'parser.add_argument("--verbose", action="store_true")\n'
        'parser.add_argument("--verbatim", action="store_true")',
    ),
    "abbreviations-off": Rule(
        "breaking",
        "Options can't be shortened any more. Moving from argparse to Click or Typer does this "
        "too.",
        _SIZE,
        "parser.allow_abbrev = False\n" + _SIZE,
    ),
    "abbreviations-on": Rule(
        "addition",
        "Options can now be shortened.",
        "parser.allow_abbrev = False\n" + _SIZE,
        _SIZE,
    ),
    # Arguments
    "argument-removed": Rule(
        "breaking",
        "An argument is gone.",
        _COPY,
        'parser.add_argument("source")',
    ),
    "arguments-reordered": Rule(
        "breaking",
        "The same arguments are read in a different order.",
        _COPY,
        'parser.add_argument("target")\nparser.add_argument("source")',
    ),
    "arguments-shared-differently": Rule(
        "breaking",
        "An argument takes a different number of values, and that changes what the others get. In "
        "this example, a single value used to be the target, and is now the source.",
        'parser.add_argument("source", nargs="?")\nparser.add_argument("target")',
        'parser.add_argument("source", nargs="?")\nparser.add_argument("target", nargs="?")',
    ),
    "argument-inserted": Rule(
        "breaking",
        "A new argument comes before an existing one, or after one that takes any number of "
        "values. Values that people already give can end up in the wrong place, even if "
        "it's optional.",
        'parser.add_argument("source")',
        'parser.add_argument("mode", nargs="?")\nparser.add_argument("source")',
    ),
    "required-argument-added": Rule(
        "breaking",
        "There is a new argument at the end that has to be given.",
        'parser.add_argument("source")',
        _COPY,
    ),
    "argument-now-required": Rule(
        "breaking",
        "An argument that could be left out now has to be given.",
        'parser.add_argument("source", nargs="?")',
        'parser.add_argument("source")',
    ),
    "argument-needs-more-values": Rule(
        "breaking",
        "An argument needs more values than before.",
        'parser.add_argument("source", nargs=2)',
        'parser.add_argument("source", nargs=3)',
    ),
    "argument-takes-fewer-values": Rule(
        "breaking",
        "An argument no longer accepts as many values as before.",
        'parser.add_argument("source", nargs="+")',
        'parser.add_argument("source")',
    ),
    "argument-takes-remainder": Rule(
        "breaking",
        "An argparse argument starts taking everything that follows it, including options. "
        "In this example, `shop x --force` now puts `--force` in `words`.",
        _WORDS,
        _REMAINDER,
    ),
    "argument-stops-taking-remainder": Rule(
        "breaking",
        "An argparse argument stops taking everything that follows it. Options that used to be "
        "passed as values can now be parsed as options or rejected.",
        _REMAINDER,
        _WORDS,
    ),
    "argument-added": Rule(
        "addition",
        "There is a new argument at the end that can be left out.",
        'parser.add_argument("source")',
        'parser.add_argument("source")\nparser.add_argument("target", nargs="?")',
    ),
    "argument-now-optional": Rule(
        "addition",
        "An argument that had to be given can now be left out.",
        'parser.add_argument("source")',
        'parser.add_argument("source", nargs="?")',
    ),
    "argument-takes-more-values": Rule(
        "addition",
        "An argument accepts numbers of values that it didn't before.",
        'parser.add_argument("source")',
        'parser.add_argument("source", nargs="+")',
    ),
    # No effect on scripts
    "argument-renamed": Rule(
        "harmless",
        "An argument has a new name in the same place. People give it by position, so scripts "
        "still work. Check that it still means the same thing.",
        'parser.add_argument("source")',
        'parser.add_argument("path")',
    ),
    "visibility-changed": Rule(
        "harmless",
        "An option or command was hidden from the help, or is shown again. It works either way.",
        _SIZE,
        'parser.add_argument("--size", help=argparse.SUPPRESS)',
    ),
}
