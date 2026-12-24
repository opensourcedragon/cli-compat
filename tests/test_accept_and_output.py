"""Accepting a breaking change, and the output meant for other programs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from helpers import run

BEFORE = """
import argparse
parser = argparse.ArgumentParser()
parser.add_argument("--size")
parser.add_argument("--name", default="a")
"""
AFTER = """
import argparse
parser = argparse.ArgumentParser()
parser.add_argument("--name", default="b: 100%,\\n")
"""
ENTRY = """
[[tool.cli-compat.accept]]
rule = "option-removed"
where = "--size"
reason = "Nobody needs it since 2.0"
"""


@pytest.fixture
def shop(tmp_path: Path) -> Path:
    (tmp_path / "shop.py").write_text(BEFORE, encoding="utf-8")
    assert run(tmp_path, "snapshot", "shop:parser").returncode == 0
    (tmp_path / "shop.py").write_text(AFTER, encoding="utf-8")
    return tmp_path


def accept(folder: Path, text: str) -> None:
    (folder / "pyproject.toml").write_text('[project]\nname = "shop"\n' + text, encoding="utf-8")


def test_accepting_one_change_leaves_the_others(shop: Path) -> None:
    accept(shop, ENTRY)
    result = run(shop, "check")
    assert result.returncode == 1
    assert (
        "accepted: --size: was removed (accepted: Nobody needs it since 2.0) [option-removed]"
        in result.stdout
    )
    assert "breaking: --name: has a different default" in result.stdout


def test_a_rule_can_be_accepted_everywhere(shop: Path) -> None:
    accept(
        shop,
        ENTRY + '[[tool.cli-compat.accept]]\nrule = "default-changed"\nreason = "Not promised"\n',
    )
    result = run(shop, "check")
    assert (result.returncode, result.stderr) == (0, "")
    # It still breaks scripts, so it still needs a major version.
    assert result.stdout.endswith("Suggested version bump: major\n")


def test_an_entry_that_is_no_longer_needed_is_mentioned(shop: Path) -> None:
    accept(shop, ENTRY)
    assert run(shop, "snapshot", "shop:parser").returncode == 0
    result = run(shop, "check")
    assert result.returncode == 0
    assert (
        "nothing matches the accepted change option-removed at --size. "
        "If no other program needs it, you can remove it."
    ) in result.stderr


def test_a_mistyped_place_is_explained(shop: Path) -> None:
    accept(shop, ENTRY.replace('"--size"', '"order --size"'))
    result = run(shop, "check")
    assert result.returncode == 1
    assert (
        "nothing matches the accepted change option-removed at order --size. "
        "The same rule did report '--size'. Is 'where' right?"
    ) in result.stderr


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (ENTRY.replace("reason", "# reason"), "needs a 'rule' and a 'reason'"),
        (ENTRY.replace("Nobody needs it since 2.0", " "), "needs a 'rule' and a 'reason'"),
        (ENTRY.replace("option-removed", "option-gone"), "there is no rule called 'option-gone'"),
        (
            ENTRY.replace("option-removed", "option-remove"),
            "there is no rule called 'option-remove'. Did you mean 'option-removed'?\n",
        ),
        (ENTRY.replace("option-removed", "xyzzy"), "there is no rule called 'xyzzy'.\n"),
        (
            ENTRY.replace("option-removed", "visibility-change"),
            "there is no rule called 'visibility-change'.\n",
        ),
        (ENTRY.replace("option-removed", "option-added"), "'option-added' isn't breaking"),
        (ENTRY.replace("where", "place"), "has 'place'. Use 'rule', 'reason' and 'where'."),
        (ENTRY.replace('"--size"', "3"), "needs text for 'rule', 'reason' and 'where'"),
        ("[tool.cli-compat]\naccept = 3\n", "write each entry under [[tool.cli-compat.accept]]"),
        ("[tool.cli-compat]\nignore = []\n", "[tool.cli-compat] can only hold 'accept'"),
        (ENTRY.replace("cli-compat", "cli_compat"), "write [tool.cli-compat] with a hyphen"),
        ("[tool", "Couldn't read pyproject.toml"),
    ],
)
def test_a_mistake_in_the_settings_is_explained(shop: Path, text: str, message: str) -> None:
    accept(shop, text)
    result = run(shop, "check")
    assert result.returncode == 2
    assert message in result.stderr
    assert "Traceback" not in result.stderr


def test_json(shop: Path) -> None:
    accept(shop, ENTRY + ENTRY.replace("--size", "--colour"))
    result = run(shop, "check", "--format", "json")
    assert result.returncode == 1
    assert json.loads(result.stdout) == {
        "format": 1,
        "failed": True,
        "suggested_bump": "major",
        "changes": [
            {
                "level": "breaking",
                "rule": "option-removed",
                "where": "--size",
                "message": "was removed",
                "accepted": "Nobody needs it since 2.0",
            },
            {
                "level": "breaking",
                "rule": "default-changed",
                "where": "--name",
                "message": 'has a different default: "b: 100%,\\n", and it was "a"',
                "accepted": None,
            },
        ],
        "unused_accepted": [{"rule": "option-removed", "where": "--colour"}],
    }


def test_github_annotations(shop: Path) -> None:
    accept(shop, ENTRY)
    result = run(shop, "check", "--format", "github")
    assert result.returncode == 1
    assert result.stdout.splitlines() == [
        "::notice file=cli-compat.json,title=option-removed::--size: was removed "
        "(accepted: Nobody needs it since 2.0)",
        "::error file=cli-compat.json,title=default-changed::--name: has a different default: "
        '"b: 100%25,\\n", and it was "a"',
        "Suggested version bump: major",
    ]
