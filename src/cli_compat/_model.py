"""What a command line program accepts, in a form that doesn't depend on the framework."""

from __future__ import annotations

import json
import math
import os
from dataclasses import MISSING, dataclass, field, fields
from enum import Enum
from pathlib import PurePath
from typing import Any

FORMAT = 1


class CliCompatError(Exception):
    """Something the user can fix. The message is shown without a traceback."""


@dataclass
class Option:
    name: str
    """The name the program uses for it, such as `dry_run`."""
    spellings: list[str]
    """Everything a user can type for it, such as `-n` and `--dry-run`."""
    required: bool = False
    repeatable: bool = False
    """Whether giving it twice adds to the first value instead of replacing it."""
    min_values: int = 1
    max_values: int | None = 1
    """None means there is no limit."""
    default: Any = None
    choices: list[Any] | None = None
    hidden: bool = False


@dataclass
class Argument:
    name: str
    min_values: int = 1
    max_values: int | None = 1
    default: Any = None
    choices: list[Any] | None = None
    takes_remainder: bool = False
    """Whether the argument takes everything that follows it, including options."""


@dataclass
class Command:
    aliases: list[str] = field(default_factory=list)
    hidden: bool = False
    abbreviations: bool = False
    """Whether users can shorten long options, as argparse allows."""
    needs_command: bool = False
    """Whether users have to give one of its subcommands."""
    options: list[Option] = field(default_factory=list)
    arguments: list[Argument] = field(default_factory=list)
    commands: dict[str, Command] = field(default_factory=dict)


@dataclass
class Snapshot:
    target: str
    framework: str
    program: Command

    def to_json(self) -> str:
        data = {
            "format": FORMAT,
            "target": self.target,
            "framework": self.framework,
            "program": _short(self.program),
        }
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"

    @classmethod
    def from_json(cls, text: str) -> Snapshot:
        try:
            data = json.loads(text)
        except ValueError as error:
            raise CliCompatError(f"it isn't valid JSON ({error})") from None
        if not isinstance(data, dict) or "format" not in data:
            raise CliCompatError("it isn't a cli-compat snapshot")
        if data["format"] != FORMAT:
            raise CliCompatError(
                f"it uses snapshot format {data['format']}, and this version reads format {FORMAT}"
            )
        try:
            return cls(data["target"], data["framework"], _command(data["program"]))
        except (AttributeError, KeyError, TypeError) as error:
            raise CliCompatError(f"part of it is missing or damaged ({error})") from None


def _short(item: Command | Option | Argument) -> dict[str, Any]:
    """Leave out everything that has its usual value, to keep the file readable."""
    data = {}
    for entry in fields(item):
        value = getattr(item, entry.name)
        usual = entry.default if entry.default_factory is MISSING else entry.default_factory()
        # 0 and False are equal, and a default of 0 has to be kept.
        if value == usual and type(value) is type(usual):
            continue
        if isinstance(item, Command) and entry.name in ("options", "arguments"):
            value = [_short(each) for each in value]
        elif isinstance(item, Command) and entry.name == "commands":
            value = {name: _short(command) for name, command in value.items()}
        data[entry.name] = value
    return data


def _command(data: dict[str, Any]) -> Command:
    parts = dict(data)
    parts["options"] = [Option(**option) for option in data.get("options", [])]
    parts["arguments"] = [Argument(**argument) for argument in data.get("arguments", [])]
    parts["commands"] = {
        name: _command(command) for name, command in data.get("commands", {}).items()
    }
    return Command(**parts)


def plain(value: Any) -> Any:
    """Turn a default or a choice into something JSON can hold and that is the same on every run."""
    if isinstance(value, Enum):
        return plain(value.value)
    if value is None or isinstance(value, bool | int):
        return value
    if isinstance(value, float):
        # JSON has no infinity or NaN, and NaN isn't equal to itself.
        return value if math.isfinite(value) else str(value)
    if isinstance(value, PurePath):
        return _without_folders(str(value)).replace(os.sep, "/")
    if isinstance(value, str):
        return _without_folders(value)
    if isinstance(value, list | tuple):
        return [plain(item) for item in value]
    # Never a repr: it can hold a memory address or a folder on this computer.
    return {"type": f"{type(value).__module__}.{type(value).__qualname__}"}


def plain_choices(choices: Any) -> list[Any] | None:
    if choices is None:
        return None
    if isinstance(choices, range):
        # Port numbers would fill 65,535 lines.
        return [{"range": [choices.start, choices.stop, choices.step]}]
    try:
        items = [plain(choice) for choice in choices]
    except TypeError:
        return None  # argparse accepts anything that supports `in`, even if it can't be listed.
    # The order of a set changes from run to run.
    return sorted(items, key=json.dumps) if isinstance(choices, set | frozenset) else items


def _without_folders(text: str) -> str:
    """Replace the current and home folders, which differ between computers, with `.` and `~`."""
    for folder, short in ((os.getcwd(), "."), (os.path.expanduser("~"), "~")):
        if len(folder) > 3 and (text == folder or text.startswith(folder + os.sep)):
            return short + text[len(folder) :].replace(os.sep, "/")
    return text
