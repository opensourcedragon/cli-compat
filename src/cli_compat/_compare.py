"""Compare two versions of a program."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from cli_compat._model import Argument, Command, Option
from cli_compat._rules import RULES, Level

PROGRAM = "(program)"


@dataclass(frozen=True)
class Change:
    rule: str
    where: str
    """The command, then the option or argument, such as `remote add --tags` or `copy <source>`."""
    message: str

    @property
    def level(self) -> Level:
        return RULES[self.rule].level


def suggested_bump(changes: Iterable[Change]) -> str:
    levels = {change.level for change in changes}
    return "major" if "breaking" in levels else "minor" if "addition" in levels else "patch"


def compare(
    old: Command, new: Command, old_framework: str = "argparse", new_framework: str = "argparse"
) -> list[Change]:
    return _Comparison(old, new, "", (old_framework, new_framework)).changes


class _Comparison:
    """Compares one command, and then the commands inside it."""

    def __init__(self, old: Command, new: Command, path: str, frameworks: tuple[str, str]) -> None:
        self.old, self.new, self.path, self.frameworks = old, new, path, frameworks
        self.changes: list[Change] = []
        self._options()
        self._abbreviations()
        self._arguments()
        self._commands()

    def add(self, rule: str, item: str, message: str) -> None:
        where = f"{self.path} {item}".strip() or PROGRAM
        self.changes.append(Change(rule, where, message))

    # Options

    def _options(self) -> None:
        old_owner = {
            spelling: option for option in self.old.options for spelling in option.spellings
        }
        new_owner = {
            spelling: option for option in self.new.options for spelling in option.spellings
        }
        self.pairs = _pair_options(self.old.options, self.new.options)
        paired_new = {id(after) for _, after in self.pairs}
        after_of = {id(before): after for before, after in self.pairs}

        for before in self.old.options:
            after = after_of.get(id(before))
            kept = after.spellings if after else []
            lost = [spelling for spelling in before.spellings if spelling not in kept]
            for spelling in lost:
                if spelling in new_owner:
                    now, was = main_spelling(new_owner[spelling]), main_spelling(before)
                    detail = "" if now == was else f": {now} instead of {was}"
                    self.add("option-reused", spelling, f"now means something else{detail}")
            gone = [spelling for spelling in lost if spelling not in new_owner]
            if after is None:
                if gone:
                    name = _main(gone)
                    others = [spelling for spelling in gone if spelling != name]
                    self.add("option-removed", name, "was removed" + _also(others))
                continue
            if len(lost) == len(before.spellings):
                self.add(
                    "option-renamed",
                    main_spelling(before),
                    f"was renamed to {main_spelling(after)}",
                )
            else:
                for spelling in gone:
                    others = [each for each in before.spellings if each not in lost]
                    message = f"was removed, but {' and '.join(others)} still works"
                    self.add("option-spelling-removed", spelling, message)
                for spelling in after.spellings:
                    if spelling not in old_owner:
                        message = f"was added to {main_spelling(before)}"
                        self.add("option-spelling-added", spelling, message)
            self._option(before, after)

        for after in self.new.options:
            if id(after) in paired_new:
                continue
            fresh = [spelling for spelling in after.spellings if spelling not in old_owner]
            name = _main(fresh or after.spellings)
            others = [spelling for spelling in fresh if spelling != name]
            if after.required:
                self.add("required-option-added", name, "is new and has to be given")
            elif fresh:
                self.add("option-added", name, "was added" + _also(others))

    def _option(self, before: Option, after: Option) -> None:
        name = main_spelling(after)
        if after.required and not before.required:
            self.add("option-now-required", name, "now has to be given")
        if before.required and not after.required:
            self.add("option-now-optional", name, "can now be left out")
        if before.repeatable and not after.repeatable:
            self.add("option-not-repeatable", name, "only keeps the last value if given twice")
        if after.repeatable and not before.repeatable:
            self.add("option-now-repeatable", name, "keeps every value if given more than once")
        if before.hidden != after.hidden:
            self._visibility(name, after.hidden)

        counts = f"takes {_count(after)}, and used to take {_count(before)}"
        if after.min_values > before.min_values:
            self.add("option-needs-more-values", name, counts)
        elif _limit(after) < _limit(before):
            self.add("option-takes-fewer-values", name, counts)
        elif _limit(after) > _limit(before) and (
            self.old.arguments or self.old.commands or self._combines(before)
        ):
            self.add("option-swallows-arguments", name, f"{counts}, so it can take what follows")
        elif (after.min_values, after.max_values) != (before.min_values, before.max_values):
            self.add("option-takes-more-values", name, counts)

        self._choices(name, before, after)
        # A flag that is on can't be compared with the default of an option that takes a value.
        same_kind = (before.max_values == 0) == (after.max_values == 0)
        both_set = _settle(before) is not None and _settle(after) is not None
        if (same_kind or not both_set) and not (before.required or after.required):
            self._default(name, before, after)

    def _combines(self, flag: Option) -> bool:
        """Whether people can write another flag straight after it, such as `-ab` for `-a -b`."""
        others = [each for each in self.old.options if each is not flag and each.name != "help"]
        return (
            flag.max_values == 0
            and _has_letter(flag)
            and (flag.repeatable or any(map(_has_letter, others)))
        )

    def _choices(self, name: str, before: Option | Argument, after: Option | Argument) -> None:
        if before.choices is None and after.choices is None:
            return
        if before.choices is None:
            self.add("choice-removed", name, f"now only accepts {_list(after.choices)}")
        elif after.choices is None:
            self.add("choice-added", name, "now accepts any value")
        else:
            old, new = _choice_set(before.choices), _choice_set(after.choices)
            if old - new:
                self.add("choice-removed", name, f"no longer accepts {_shorten(old - new)}")
            if new - old:
                self.add("choice-added", name, f"now also accepts {_shorten(new - old)}")

    def _default(self, name: str, before: Option | Argument, after: Option | Argument) -> None:
        old, new = _settle(before), _settle(after)
        # True and 1 are equal in Python, and they aren't the same default.
        if json.dumps(_typed(old), sort_keys=True) != json.dumps(_typed(new), sort_keys=True):
            message = f"has a different default: {_show(after.default)}, and it was "
            message += _show(before.default)
            self.add("default-changed", name, message)

    def _visibility(self, name: str, hidden: bool) -> None:
        self.add(
            "visibility-changed", name, f"is {'hidden from' if hidden else 'shown in'} the help"
        )

    # Shortened options

    def _abbreviations(self) -> None:
        if self.old.abbreviations and not self.new.abbreviations:
            if _long_spellings(self.old):
                self.add("abbreviations-off", "", "options can't be shortened any more")
            return
        if self.new.abbreviations and not self.old.abbreviations:
            if _long_spellings(self.new):
                self.add("abbreviations-on", "", "options can now be shortened")
            return
        if not self.old.abbreviations:
            return
        old_all = {spelling for option in self.old.options for spelling in option.spellings}
        old_long, new_long = _long_spellings(self.old), _long_spellings(self.new)
        for before, after in self.pairs:
            for spelling in before.spellings:
                if spelling not in old_long or spelling not in after.spellings:
                    continue
                # From the longest down, so that the first one that broke is the clearest to report.
                shortest = 3 if spelling[0] == spelling[1] else 2
                for length in range(len(spelling) - 1, shortest - 1, -1):
                    short = spelling[:length]
                    if short in old_all or _starting(short, old_long) != [spelling]:
                        break
                    if short in after.spellings:
                        continue
                    others = [each for each in _starting(short, new_long) if each != spelling]
                    others += [short] if short in _all_spellings(self.new) - set(others) else []
                    if others:
                        message = f"can't be shortened to {short} any more, because of "
                        message += " and ".join(others)
                        self.add("abbreviation-ambiguous", spelling, message)
                        break

    # Arguments

    def _arguments(self) -> None:
        old, new = self.old.arguments, self.new.arguments
        pairs: dict[int, int] = {}  # position before: position now
        for i, before in enumerate(old):
            for j, after in enumerate(new):
                if after.name == before.name and j not in pairs.values():
                    pairs[i] = j
                    break
        moved = list(pairs.values())
        for i in range(min(len(old), len(new))):
            if i not in pairs and i not in pairs.values():
                pairs[i] = i
                message = f"is now called <{new[i].name}>"
                self.add("argument-renamed", f"<{old[i].name}>", message)

        for i, before in enumerate(old):
            if i not in pairs:
                self.add("argument-removed", f"<{before.name}>", "was removed")
        if moved != sorted(moved):
            now = " ".join(f"<{new[j].name}>" for j in sorted(moved))
            was = " ".join(f"<{old[i].name}>" for i in sorted(pairs) if pairs[i] in moved)
            self.add("arguments-reordered", "", f"reads {now} in that order, and it was {was}")
        for j, after in enumerate(new):
            if j in pairs.values():
                continue
            name = f"<{after.name}>"
            existing = {pairs[i]: old[i] for i in pairs}
            if any(position > j for position in existing):
                self.add("argument-inserted", name, "is new and comes before existing arguments")
            elif any(argument.max_values is None for argument in existing.values()):
                message = "is new and comes after an argument that takes any number of values"
                self.add("argument-inserted", name, message)
            elif after.min_values:
                self.add("required-argument-added", name, "is new and has to be given")
            else:
                self.add("argument-added", name, "was added, and can be left out")
        for i, j in sorted(pairs.items()):
            self._argument(old[i], new[j])
        if len(old) == len(new) and all(i == j for i, j in pairs.items()):
            self._shares()

    def _argument(self, before: Argument, after: Argument) -> None:
        name = f"<{after.name}>"
        counts = f"takes {_count(after)}, and used to take {_count(before)}"
        fewer = _limit(after) < _limit(before)
        if fewer:
            self.add("argument-takes-fewer-values", name, counts)
        if after.min_values and not before.min_values:
            self.add("argument-now-required", name, "now has to be given")
        elif after.min_values > before.min_values:
            self.add("argument-needs-more-values", name, counts)
        elif before.min_values and not after.min_values:
            self.add("argument-now-optional", name, "can now be left out")
        elif not fewer and (before.min_values, _limit(before)) != (after.min_values, _limit(after)):
            self.add("argument-takes-more-values", name, counts)
        self._choices(name, before, after)
        if not (before.min_values or after.min_values):
            self._default(name, before, after)

    def _shares(self) -> None:
        """Changing how many values one argument takes can change what the others get."""
        old, new = self.old.arguments, self.new.arguments
        # Enough values for every argument to reach its limit, or to have some to spare.
        limits = [max(each.min_values, each.max_values or 0) + 1 for each in [*old, *new]]
        most = sum(map(max, limits[: len(old)], limits[len(old) :]))
        for total in range(1, most + 1):
            was = _share(old, total, self.frameworks[0])
            now = _share(new, total, self.frameworks[1])
            if was is None or now is None or was == now:
                continue
            i = next(i for i in range(len(old)) if was[i] != now[i])
            values = "1 value is" if total == 1 else f"{total} values are"
            message = f"when {values} given, <{new[i].name}> now gets {now[i]} instead of {was[i]}"
            self.add("arguments-shared-differently", "", message)
            return

    # Commands

    def _commands(self) -> None:
        if self.new.needs_command and not self.old.needs_command:
            self.add("command-now-required", "", "now needs a command")
        if self.old.needs_command and not self.new.needs_command:
            self.add("command-now-optional", "", "works without a command")

        old_names, new_names = _all_names(self.old), _all_names(self.new)
        for name in old_names:
            if name not in new_names:
                self.add("command-removed", name, "the command was removed")
        compared = set()
        for name, before in old_names.items():
            after = new_names.get(name)
            # A command and its aliases are compared once, unless they have become separate.
            if after is None or (id(before), id(after)) in compared:
                continue
            compared.add((id(before), id(after)))
            if before.hidden != after.hidden:
                self._visibility(name, after.hidden)
            inner = _Comparison(before, after, f"{self.path} {name}".strip(), self.frameworks)
            self.changes += inner.changes
        for name in new_names:
            if name not in old_names:
                self.add("command-added", name, "the command was added")


def _pair_options(old: list[Option], new: list[Option]) -> list[tuple[Option, Option]]:
    """Work out which option is which, by what users type first, and then by name."""
    candidates = []
    for i, before in enumerate(old):
        for j, after in enumerate(new):
            shared = set(before.spellings) & set(after.spellings)
            if shared and _same_option(before, after, shared):
                score = (before.name == after.name, sum(map(_is_long, shared)), len(shared))
                candidates.append((score, -i, -j))
    pairs: dict[int, int] = {}
    for _, i, j in sorted(candidates, reverse=True):
        if -i not in pairs and -j not in pairs.values():
            pairs[-i] = -j

    # What is left was renamed if the program stores it under the same name. Several options can
    # share a name, such as --json and --text, and then it says nothing.
    old_names = [option.name for option in old]
    new_names = [option.name for option in new]
    for i, name in enumerate(old_names):
        if i not in pairs and old_names.count(name) == new_names.count(name) == 1:
            j = new_names.index(name)
            if j not in pairs.values():
                pairs[i] = j
    return [(old[i], new[j]) for i, j in sorted(pairs.items())]


def _same_option(before: Option, after: Option, shared: set[str]) -> bool:
    if before.name == after.name or any(map(_is_long, shared)):
        return True
    # Only a short flag such as -v is shared. If its name was just that letter, it may have been
    # given a longer name. Otherwise the letter was given to something else.
    letters = {spelling.lstrip("-") for spelling in shared}
    return before.name in letters or after.name in letters


def main_spelling(option: Option) -> str:
    return _main(option.spellings)


def _main(spellings: list[str]) -> str:
    return next(filter(_is_long, spellings), spellings[0])


def _is_long(spelling: str) -> bool:
    return len(spelling) > 2


def _has_letter(option: Option) -> bool:
    return not all(map(_is_long, option.spellings))


def _all_spellings(command: Command) -> set[str]:
    return {spelling for option in command.options for spelling in option.spellings}


def _long_spellings(command: Command) -> list[str]:
    return [each for option in command.options for each in option.spellings if _is_long(each)]


def _starting(start: str, spellings: list[str]) -> list[str]:
    return [spelling for spelling in spellings if spelling.startswith(start)]


def _all_names(command: Command) -> dict[str, Command]:
    names = {}
    for name, subcommand in command.commands.items():
        for each in (name, *subcommand.aliases):
            names[each] = subcommand
    return names


def _share(arguments: list[Argument], total: int, framework: str) -> list[int] | None:
    """How many of the values each argument gets, or None if the program refuses them."""
    shares = [0] * len(arguments)
    left = total
    if framework == "argparse":
        # Each takes as many as it can, and leaves enough for the ones after it.
        for i, argument in enumerate(arguments):
            needed = sum(each.min_values for each in arguments[i + 1 :])
            shares[i] = int(min(_limit(argument), max(left - needed, 0)))
            left -= shares[i]
    else:
        # Click fills them from the start, and then from the end if one takes any number of values.
        unlimited = [i for i, argument in enumerate(arguments) if argument.max_values is None]
        middle = unlimited[0] if unlimited else len(arguments)
        for i in [*range(middle), *range(len(arguments) - 1, middle, -1), *unlimited[:1]]:
            shares[i] = int(min(_limit(arguments[i]), left))
            left -= shares[i]
    enough = all(share >= each.min_values for share, each in zip(shares, arguments, strict=True))
    return shares if enough and not left else None


def _limit(item: Option | Argument) -> float:
    return float("inf") if item.max_values is None else item.max_values


def _count(item: Option | Argument) -> str:
    low, high = item.min_values, item.max_values
    if high is None:
        return f"{low} or more values" if low else "any number of values"
    if high == 0:
        return "no value"
    if low == high:
        return "1 value" if low == 1 else f"{low} values"
    return f"{low} to {high} values"


def _settle(item: Option | Argument) -> Any:
    """Defaults that all mean "nothing was given" are the same."""
    value = item.default
    if value is False or value == [] or (item.max_values == 0 and value == 0):
        return None
    return value


def _typed(value: Any) -> Any:
    """A number and the text that a user would type for it are the same default.

    A program with `type=int` turns the default `"1"` into `1`. `True` is not `1` here, and
    `"True"` is not `True`.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return str(value)
    if isinstance(value, list):
        return [_typed(each) for each in value]
    return value


def _choice_set(choices: list[Any]) -> set[str]:
    found: set[str] = set()
    for choice in choices:
        if isinstance(choice, dict) and "range" in choice:
            found.update(map(str, range(*choice["range"])))
        else:
            found.add(json.dumps(choice, sort_keys=True, ensure_ascii=False))
    return found


def _list(choices: list[Any] | None) -> str:
    return _shorten(_choice_set(choices or []))


def _shorten(values: set[str]) -> str:
    # Numbers in order of size, and then everything else.
    ordered = sorted(
        values, key=lambda text: (not text.isdigit(), len(text) * text.isdigit(), text)
    )
    more = f" and {len(ordered) - 8} more" if len(ordered) > 8 else ""
    return ", ".join(ordered[:8]) + more


def _show(default: Any) -> str:
    if default is None or default == []:
        return "nothing"
    if isinstance(default, dict):
        return f"a {default.get('type')} worked out by the program"
    return json.dumps(default, ensure_ascii=False)


def _also(others: list[str]) -> str:
    return f" (also {', '.join(others)})" if others else ""
