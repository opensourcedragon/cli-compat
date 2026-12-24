"""Make docs/rules.md from the list of rules: python tests/rules_page.py"""

from __future__ import annotations

from pathlib import Path

from cli_compat._rules import RULES

PAGE = Path(__file__).parent.parent / "docs" / "rules.md"

INTRO = """\
# Rules

<!-- Made by `python tests/rules_page.py` from src/cli_compat/_rules.py. Don't edit it by hand. -->

Every change that cli-compat can report. The examples use argparse, and they are run as tests. The
same rules cover Click and Typer, apart from argparse-specific features such as shortened options
and arguments that take everything that follows them (`argparse.REMAINDER`).
"""

LEVELS = {
    "breaking": "Scripts that use the program can stop working, or do something else. Suggests a "
    "major version.",
    "addition": "Everything that worked still works. Suggests a minor version.",
    "harmless": "People who use the program from scripts won't notice. Suggests a patch version.",
}


def page() -> str:
    parts = [INTRO]
    for level, meaning in LEVELS.items():
        parts.append(f"## {level.capitalize()}\n\n{meaning}\n")
        for name, rule in RULES.items():
            if rule.level == level:
                before = rule.before or "# nothing yet"
                after = rule.after or "# nothing left"
                parts.append(
                    f"### {name}\n\n{rule.meaning}\n\n"
                    f"```python\n# Before\n{before}\n\n# After\n{after}\n```\n"
                )
    return "\n".join(parts)


if __name__ == "__main__":
    PAGE.parent.mkdir(exist_ok=True)
    PAGE.write_text(page(), encoding="utf-8", newline="\n")
