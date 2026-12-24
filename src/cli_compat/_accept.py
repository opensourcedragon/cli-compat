"""Breaking changes that were made on purpose, listed in pyproject.toml."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path
from typing import Any

from cli_compat._compare import Change
from cli_compat._model import CliCompatError
from cli_compat._rules import RULES


@dataclass(frozen=True)
class Accepted:
    rule: str
    reason: str
    where: str | None = None
    """None means everywhere in the program."""

    def covers(self, change: Change) -> bool:
        return change.rule == self.rule and self.where in (None, change.where)

    def __str__(self) -> str:
        return f"{self.rule} at {self.where}" if self.where else self.rule


def read_accepted(file: Path) -> list[Accepted]:
    try:
        settings = tomllib.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        raise CliCompatError(f"Couldn't read {file}: {error}") from None
    tool = settings.get("tool", {})
    if isinstance(tool, dict) and "cli_compat" in tool:
        raise CliCompatError(f"{file}: write [tool.cli-compat] with a hyphen, not an underscore.")
    section = tool.get("cli-compat", {}) if isinstance(tool, dict) else {}
    if not isinstance(section, dict) or set(section) - {"accept"}:
        raise CliCompatError(f"{file}: [tool.cli-compat] can only hold 'accept'.")
    entries = section.get("accept", [])
    if not isinstance(entries, list):
        raise CliCompatError(f"{file}: write each entry under [[tool.cli-compat.accept]].")
    return [_entry(file, number, entry) for number, entry in enumerate(entries, 1)]


def _entry(file: Path, number: int, entry: Any) -> Accepted:
    place = f"{file}: [[tool.cli-compat.accept]] number {number}"
    if not isinstance(entry, dict) or not all(isinstance(value, str) for value in entry.values()):
        raise CliCompatError(f"{place} needs text for 'rule', 'reason' and 'where'.")
    if unknown := sorted(set(entry) - {"rule", "reason", "where"}):
        raise CliCompatError(f"{place} has '{unknown[0]}'. Use 'rule', 'reason' and 'where'.")
    if not entry.get("rule") or not entry.get("reason", "").strip():
        raise CliCompatError(f"{place} needs a 'rule' and a 'reason'.")
    rule = entry["rule"]
    if rule not in RULES:
        breaking_rules = [name for name, details in RULES.items() if details.level == "breaking"]
        matches = get_close_matches(rule, breaking_rules, n=1)
        message = f"{place}: there is no rule called '{rule}'."
        if matches:
            message += f" Did you mean '{matches[0]}'?"
        raise CliCompatError(message)
    if RULES[rule].level != "breaking":
        raise CliCompatError(f"{place}: '{rule}' isn't breaking, so leave it out.")
    return Accepted(**entry)
