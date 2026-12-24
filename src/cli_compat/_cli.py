"""The `cli-compat` command."""

from __future__ import annotations

import argparse
import importlib.metadata
import io
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from cli_compat._accept import Accepted, read_accepted
from cli_compat._compare import Change, compare, suggested_bump
from cli_compat._load import take_snapshot
from cli_compat._model import CliCompatError, Command, Snapshot

DEFAULT_FILE = "cli-compat.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cli-compat",
        description="Find changes to a command line program that would break its users' scripts.",
        epilog="Exit codes: 0 nothing breaking, 1 breaking changes, 2 couldn't do the job.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {importlib.metadata.version('cli-compat')}",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    snapshot = commands.add_parser("snapshot", help="save what the program accepts now")
    snapshot.add_argument("target", help="where the program is, as package.module:object")
    snapshot.add_argument("-o", "--output", default=DEFAULT_FILE, help="default: %(default)s")

    check = commands.add_parser("check", help="compare the program with the saved snapshot")
    check.add_argument("target", nargs="?", help="default: the target saved in the snapshot")
    check.add_argument("--snapshot", default=DEFAULT_FILE, help="default: %(default)s")
    check.add_argument(
        "--format",
        choices=["text", "json", "github"],
        default="text",
        help="github adds annotations in GitHub Actions; default: %(default)s",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if isinstance(sys.stdout, io.TextIOWrapper):
        # Some consoles can't show every character that a program's options can hold.
        sys.stdout.reconfigure(errors="backslashreplace")
    try:
        if args.command == "snapshot":
            return _snapshot(args.target, Path(args.output))
        return _check(args.target, Path(args.snapshot), args.format)
    except CliCompatError as error:
        print(f"cli-compat: {error}", file=sys.stderr)
        return 2


def _snapshot(target: str, file: Path) -> int:
    taken = take_snapshot(target)
    text = taken.to_json()
    try:
        file.write_text(text, encoding="utf-8", newline="\n")
    except OSError as error:
        raise CliCompatError(f"Couldn't write {file}: {error.strerror}") from None
    # The numbers show whether the right parser was found.
    commands, options = _size(taken.program)
    print(f"Saved {target} to {file} (commands: {commands}, options: {options})")
    return 0


def _size(program: Command) -> tuple[int, int]:
    commands, options = len(program.commands), len(program.options)
    for command in program.commands.values():
        inner_commands, inner_options = _size(command)
        commands, options = commands + inner_commands, options + inner_options
    return commands, options


def _check(target: str | None, file: Path, style: str) -> int:
    try:
        saved = Snapshot.from_json(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise CliCompatError(
            f"There is no {file} (looking from {Path.cwd()}). If you have already saved one, run "
            "this from the folder it is in, or give its place with --snapshot. If not, create it "
            "with 'cli-compat snapshot package.module:object'."
        ) from None
    except (OSError, UnicodeDecodeError, CliCompatError) as error:
        raise CliCompatError(f"Couldn't read {file}: {error}") from None

    accepted = read_accepted(Path("pyproject.toml"))
    now = take_snapshot(target or saved.target)
    changes = compare(saved.program, now.program, saved.framework, now.framework)
    results = [
        (change, next((entry for entry in accepted if entry.covers(change)), None))
        for change in changes
    ]
    unused = [entry for entry in accepted if not any(map(entry.covers, changes))]
    failed = any(change.level == "breaking" and entry is None for change, entry in results)
    if style == "json":
        print(_as_json(results, unused, failed))
    else:
        for change, entry in results:
            print(_as_line(change, entry, file if style == "github" else None))
        if not changes:
            print("No changes found")
        print(f"Suggested version bump: {suggested_bump(changes)}")
        for entry in unused:
            print(f"cli-compat: {_unused(entry, results)}", file=sys.stderr)
    return 1 if failed else 0


def _unused(entry: Accepted, results: list[tuple[Change, Accepted | None]]) -> str:
    text = f"nothing matches the accepted change {entry}."
    places = [f"'{change.where}'" for change, by in results if change.rule == entry.rule and not by]
    if places:
        return f"{text} The same rule did report {', '.join(places)}. Is 'where' right?"
    return f"{text} If no other program needs it, you can remove it."


def _as_line(change: Change, entry: Accepted | None, annotate: Path | None) -> str:
    level = "accepted" if entry else change.level
    text = f"{change.where}: {change.message}"
    if entry:
        text += f" (accepted: {entry.reason})"
    if annotate and change.level == "breaking":
        kind = "notice" if entry else "error"
        file = _escape(annotate.as_posix()).replace(":", "%3A").replace(",", "%2C")
        return f"::{kind} file={file},title={change.rule}::{_escape(text)}"
    return f"{level}: {text} [{change.rule}]"


def _escape(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _as_json(
    results: list[tuple[Change, Accepted | None]], unused: list[Accepted], failed: bool
) -> str:
    report = {
        "format": 1,
        "failed": failed,
        "suggested_bump": suggested_bump(change for change, _ in results),
        "changes": [
            {
                "level": change.level,
                "rule": change.rule,
                "where": change.where,
                "message": change.message,
                "accepted": entry.reason if entry else None,
            }
            for change, entry in results
        ],
        "unused_accepted": [{"rule": entry.rule, "where": entry.where} for entry in unused],
    }
    # Plain ASCII, so that it survives any console on Windows.
    return json.dumps(report, indent=2)
