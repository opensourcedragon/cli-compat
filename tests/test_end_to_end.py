"""Run the installed command on a small program, as a user would."""

from __future__ import annotations

import importlib.metadata
import json
from pathlib import Path

import pytest
from helpers import run

PROGRAM = """
import argparse

print("printed while importing")

def build_parser():
    parser = argparse.ArgumentParser(prog="shop")
    parser.add_argument("--quiet", "-q", action="store_true")
    commands = parser.add_subparsers()
    order = commands.add_parser("order", aliases=["o"])
    order.add_argument("item", nargs="+")
    order.add_argument("--size", choices=["s", "m"], default="m")
    return parser

parser = build_parser()
number = 3
"""


SAVED = "Saved shop:parser to cli-compat.json (commands: 1, options: 4)\n"
PATCH = "No changes found\nSuggested version bump: patch\n"


def test_version(tmp_path: Path) -> None:
    result = run(tmp_path, "--version")
    assert result.returncode == 0
    assert result.stdout.strip() == f"cli-compat {importlib.metadata.version('cli-compat')}"


@pytest.fixture
def shop(tmp_path: Path) -> Path:
    (tmp_path / "shop.py").write_text(PROGRAM, encoding="utf-8")
    result = run(tmp_path, "snapshot", "shop:parser")
    assert (result.returncode, result.stdout) == (0, SAVED)
    return tmp_path


def edit(folder: Path, old: str, new: str) -> None:
    assert old in PROGRAM
    (folder / "shop.py").write_text(PROGRAM.replace(old, new), encoding="utf-8")


def test_snapshot_describes_the_program(shop: Path) -> None:
    saved = json.loads((shop / "cli-compat.json").read_text(encoding="utf-8"))
    assert (saved["format"], saved["target"], saved["framework"]) == (1, "shop:parser", "argparse")
    order = saved["program"]["commands"]["order"]
    assert order["aliases"] == ["o"]
    # Only what is unusual is saved, so that people can read the file.
    assert order["arguments"] == [{"name": "item", "max_values": None}]
    assert order["options"][-1] == {
        "name": "size",
        "spellings": ["--size"],
        "default": "m",
        "choices": ["s", "m"],
    }


def test_an_unchanged_program_has_no_changes(shop: Path) -> None:
    result = run(shop, "check")
    assert (result.returncode, result.stdout) == (0, PATCH)


def test_a_function_that_returns_the_parser(shop: Path) -> None:
    result = run(shop, "check", "shop:build_parser()")
    assert (result.returncode, result.stdout) == (0, PATCH)


@pytest.mark.parametrize(
    ("old", "new", "code", "output"),
    [
        (
            'order.add_argument("--size", choices=["s", "m"], default="m")',
            "",
            1,
            "breaking: order --size: was removed [option-removed]\nSuggested version bump: major\n",
        ),
        (
            "    return parser",
            '    commands.add_parser("refund")\n    return parser',
            0,
            "addition: refund: the command was added [command-added]\n"
            "Suggested version bump: minor\n",
        ),
        (
            '"item"',
            '"product"',
            0,
            "harmless: order <item>: is now called <product> [argument-renamed]\n"
            "Suggested version bump: patch\n",
        ),
        (
            "add_subparsers()",
            'add_subparsers(dest="c", required=True)',
            1,
            "breaking: (program): now needs a command [command-now-required]\n"
            "Suggested version bump: major\n",
        ),
    ],
)
def test_changes(shop: Path, old: str, new: str, code: int, output: str) -> None:
    edit(shop, old, new)
    result = run(shop, "check")
    assert (result.returncode, result.stdout) == (code, output)


MAIN = """
import sys

def main():
    if len(sys.argv) > 1:
        raise SystemExit("got the arguments of cli-compat")
    try:
        args = build_parser().parse_args()
    except Exception:
        pass
    open("ran.txt", "w").close()
"""


def test_a_main_function_is_stopped_before_it_does_anything(shop: Path) -> None:
    (shop / "shop.py").write_text(PROGRAM + MAIN, encoding="utf-8")
    result = run(shop, "check", "shop:main()")
    assert (result.returncode, result.stdout) == (0, PATCH)
    assert not (shop / "ran.txt").exists()


def test_defaults_do_not_depend_on_the_computer(tmp_path: Path) -> None:
    code = """
import argparse, os, pathlib
parser = argparse.ArgumentParser()
parser.add_argument("--home", default=os.path.join(os.path.expanduser("~"), ".shop", "a"))
parser.add_argument("--path", default=pathlib.Path.home() / ".shop")
parser.add_argument("--here", default=os.getcwd())
parser.add_argument("--file", default=pathlib.Path("data/in.txt"))
parser.add_argument("--object", default=object())
parser.add_argument("--nan", default=float("nan"))
parser.add_argument("--set", choices={"b", "a", "c"})
"""
    (tmp_path / "shop.py").write_text(code, encoding="utf-8")
    assert run(tmp_path, "snapshot", "shop:parser").returncode == 0
    saved = json.loads((tmp_path / "cli-compat.json").read_text(encoding="utf-8"))
    options = {option["name"]: option for option in saved["program"]["options"]}
    defaults = {name: option.get("default") for name, option in options.items()}
    assert defaults == {
        "help": None,
        "home": "~/.shop/a",
        "path": "~/.shop",
        "here": ".",
        "file": "data/in.txt",
        "object": {"type": "builtins.object"},
        "nan": "nan",
        "set": None,
    }
    assert options["set"]["choices"] == ["a", "b", "c"]
    assert run(tmp_path, "check").stdout == PATCH


@pytest.mark.parametrize(
    ("target", "message"),
    [
        ("shop", "isn't a target. Write it as package.module:object."),
        ("missing:parser", "Couldn't import missing: ModuleNotFoundError"),
        ("missing:parser", "Run this from the folder that holds it"),
        ("missing.cli:parser", "Run this from the folder that holds it"),
        ("shop.py:parser", "'shop.py' is a file. Write it as a module, such as shop:parser."),
        ("./src/shop/cli.py:app", "such as src.shop.cli:app."),
        ("shop:nothing", "shop has no 'nothing'."),
        ("shop:number", "is of type int. It should be an argparse parser, a Click"),
        ("shop:build_parser", "use 'shop:build_parser()' to call it."),
        ("shop:print()", "shop has no 'print'."),
        ("shop:number()", "can't be called. Leave out the '()'."),
    ],
)
def test_a_bad_target_is_explained(shop: Path, target: str, message: str) -> None:
    result = run(shop, "check", target)
    assert result.returncode == 2
    assert result.stdout == ""
    assert message in result.stderr
    assert "Traceback" not in result.stderr


def test_a_program_that_needs_something_else_is_not_called_missing(shop: Path) -> None:
    (shop / "shop.py").write_text("import not_installed\n", encoding="utf-8")
    result = run(shop, "check")
    assert result.returncode == 2
    assert "No module named 'not_installed'" in result.stderr
    assert "folder" not in result.stderr


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{", "it isn't valid JSON"),
        ("[]", "it isn't a cli-compat snapshot"),
        ('{"format": 99}', "it uses snapshot format 99, and this version reads format 1"),
        ('{"format": 1}', "part of it is missing or damaged"),
        (
            '{"format": 1, "target": "a:b", "framework": "click", "program": {"options": [3]}}',
            "part of it is missing or damaged",
        ),
    ],
)
def test_a_bad_snapshot_is_explained(shop: Path, text: str, message: str) -> None:
    (shop / "cli-compat.json").write_text(text, encoding="utf-8")
    result = run(shop, "check")
    assert result.returncode == 2
    assert message in result.stderr
    assert "Traceback" not in result.stderr


def test_a_missing_snapshot_is_explained(tmp_path: Path) -> None:
    result = run(tmp_path, "check")
    assert result.returncode == 2
    assert f"There is no cli-compat.json (looking from {tmp_path}" in result.stderr
    assert "run this from the folder it is in" in result.stderr
    assert "create it with 'cli-compat snapshot" in result.stderr
