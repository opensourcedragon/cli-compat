# cli-compat

Find out whether a change to your Python command line program would break the scripts of people who use it.
Works with argparse, Click and Typer.

People put your program in cron jobs, Makefiles and CI. If you rename an option, make an argument required or
change a default, their scripts stop working, or quietly do something else. In a code review, a change like that
can look harmless.

cli-compat saves a description of everything your program accepts: commands, options, arguments, defaults and
choices. It then compares each new version with that file, and tells you what would break and whether the next
version should be a major, minor or patch one.

It's a new project: this is the first version, and it isn't on PyPI yet.

## Quick start

You need Python 3.11 or later, and Git for as long as the package has to come from GitHub. Install cli-compat in
the same environment as your program, because it has to import it. It has no dependencies of its own.

```sh
pip install git+https://github.com/opensourcedragon/cli-compat
```

To try it, save this small program as `shop.py`:

```python
import argparse

parser = argparse.ArgumentParser(prog="shop")
parser.add_argument("item")
parser.add_argument("--size", default="small")
parser.add_argument("--wrap", action="store_true")

if __name__ == "__main__":
    print(parser.parse_args())
```

In the same folder, save a snapshot of what it accepts. `shop:parser` means the object called `parser` in the
module `shop`:

```console
$ cli-compat snapshot shop:parser
Saved shop:parser to cli-compat.json (commands: 0, options: 3)
```

The three options are `--size`, `--wrap` and `--help`, which argparse adds.

Now change the program. Here the default size is different, and `--wrap` has a new name:

```python
import argparse

parser = argparse.ArgumentParser(prog="shop")
parser.add_argument("item")
parser.add_argument("--size", default="medium")
parser.add_argument("--gift-wrap", action="store_true")

if __name__ == "__main__":
    print(parser.parse_args())
```

Compare it with the snapshot:

```console
$ cli-compat check
breaking: --size: has a different default: "medium", and it was "small" [default-changed]
breaking: --wrap: was removed [option-removed]
addition: --gift-wrap: was added [option-added]
Suggested version bump: major
```

`shop tea --wrap` would now fail, and `shop tea` would order a different size without saying so.

With your own program, commit `cli-compat.json` with your code and run `cli-compat check` on every change. After
each release, save a new snapshot to compare the next one with.

If you have more than one program, give each its own file with `cli-compat snapshot shop:parser -o shop.json` and
`cli-compat check --snapshot shop.json`.

## What the result means

Every change is one of three kinds. [The list of rules](https://github.com/opensourcedragon/cli-compat/blob/main/docs/rules.md)
has them all, each with an example.

| Kind | Meaning | Suggested version |
| --- | --- | --- |
| breaking | Scripts can stop working or do something else | major |
| addition | Everything that worked still works | minor |
| harmless | Scripts won't notice | patch |

| Exit code | Meaning |
| --- | --- |
| 0 | No breaking changes, or you accepted them all |
| 1 | At least one breaking change |
| 2 | The check couldn't be done, and the message says why |

## Which program to name

| Your program | What to write |
| --- | --- |
| A Click command or group, or a Typer app | `shop.cli:app` |
| An argparse parser | `shop.cli:parser` |
| A function that returns an argparse parser | `shop.cli:build_parser()` |
| A `main()` that builds an argparse parser and uses it | `shop.cli:main()` |

**It imports your program but never runs its commands.** Importing runs any code at the top level of
your modules. A function is only called if you add the brackets, and it is stopped as soon as it asks
argparse to read the arguments. Anything it does before that does happen, so check that your `main()`
does nothing important first. If your `main()` uses more than one parser, the first one is read. The function
must work without arguments. If yours needs some, write a small function that calls it, and name that one.

Run cli-compat from the folder that holds `shop`, or install your program first, for example with
`pip install -e .`. If the package is in a `src` folder, install it. Anything your program prints while it's being
imported goes to the error output, so it doesn't get mixed up with the result.

## Accepting a breaking change

Add an entry to `pyproject.toml`, in the folder where you run the check. For `--wrap` in the quick start:

```toml
[[tool.cli-compat.accept]]
rule = "option-removed"
where = "--wrap"
reason = "Renamed to --gift-wrap in 2.0"
```

The rule is the name in square brackets at the end of the line. `where` is the part after the kind, such as `--wrap`
or, for an option of a command, `order --size`. The check now shows that change as accepted, and passes once nothing
else is breaking. It still suggests a major version.

If you mistype a rule name, the check suggests the closest breaking rule when it finds a close match.

Leave out `where` to accept a rule for the whole program. That suits `abbreviation-ambiguous`: argparse
lets people shorten `--verbose` to `--verb`, so nearly any new option can break someone. If you never
promised that, say so once:

```toml
[[tool.cli-compat.accept]]
rule = "abbreviation-ambiguous"
reason = "Shortened options aren't supported"
```

Once you've released the change and saved a new snapshot, the entry matches nothing any more. The check then tells
you that you can remove it. Entries apply to every program that you check from that folder.

## A real example

This is what it says about Flask's own command, comparing version 2.1.3 with 2.3.0:

```text
addition: --env-file: was added (also -e) [option-added]
addition: --app: was added (also -A) [option-added]
addition: --debug: was added (also --no-debug) [option-added]
addition: routes --sort: now also accepts "domain" [choice-added]
breaking: run --eager-loading: was removed (also --lazy-loading) [option-removed]
addition: run --debug: was added (also --no-debug) [option-added]
Suggested version bump: major
```

Flask's changelog does say that `--eager-loading` was removed. cli-compat was also tried on past releases of black,
httpie, mkdocs and twine, with one false alarm. [The stress test](https://github.com/opensourcedragon/cli-compat/blob/main/docs/stress-test.md)
has the details.

## GitHub Actions

Breaking changes show up as annotations on the pull request. They point to `cli-compat.json`, and not to the code
that changed. Commit that file first.

```yaml
# Save this as .github/workflows/cli-compat.yml
name: CLI compatibility

on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read

jobs:
  cli-compat:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.14"
      - run: pip install . git+https://github.com/opensourcedragon/cli-compat
      - run: cli-compat check --format github
```

If your program isn't a package that `pip install .` can install, install what it imports instead, for
example with `pip install -r requirements.txt`.

A pull request that also saves a new snapshot passes, because the program then matches the file. If
`cli-compat.json` changes outside a release, ask why.

## pre-commit

```yaml
# Save this as .pre-commit-config.yaml
repos:
  - repo: local
    hooks:
      - id: cli-compat
        name: Check the command line for breaking changes
        entry: cli-compat check
        # Your program has to be importable, so this uses the environment you commit from.
        language: system
        files: \.py$
        pass_filenames: false
```

## Use the result in a script

`cli-compat check --format json` prints the result as JSON, with the same exit codes. For the quick start above, it
begins like this:

```json
{
  "format": 1,
  "failed": true,
  "suggested_bump": "major",
  "changes": [
    {
      "level": "breaking",
      "rule": "default-changed",
      "where": "--size",
      "message": "has a different default: \"medium\", and it was \"small\"",
      "accepted": null
```

`accepted` holds your reason if you accepted the change. After the changes, `unused_accepted` lists entries in
`pyproject.toml` that match nothing.

## What it doesn't cover

- Programs that aren't written in Python, or that use another framework.
- What the program does and prints. Only what it accepts is compared.
- The type of a value, such as text becoming a whole number, and limits such as a smallest number.
- Whether a Click or Typer choice accepts capitals and small letters alike (`case_sensitive`).
- A default written as text and the same one written as a number, such as `"1"` and `1`, count as different.
- Options that can't be used together, and environment variables that set an option.
- A default that is worked out when the program starts, such as the number of processors, can differ
  between your computer and CI. Folders inside your home folder or the current folder are handled.
  For others, accept `default-changed` for that option.
- If either version works out a default when it runs, or uses an object of its own to stand for one,
  the two can't be compared. A change is then reported as breaking, even if it makes no difference.
- In Click, an option whose value becomes optional no longer accepts a value that starts with a dash,
  such as `--offset -5`. This is reported as an addition.
- An option that starts to keep every value is an addition. A script that gives it twice, and counted on
  the last one winning, does change.
- If an argparse argument becomes optional, people who write options between the arguments, as in
  `copy a.txt --force b.txt`, can get an error or different values. This is reported as an addition.
- An argparse argument that starts to take everything after it, options included
  (`argparse.REMAINDER`), is treated like one that takes any number of values.
- A renamed command, or an option whose name also changed inside the program, is reported as one
  removed and one added.

## Similar tools

- [cliguard](https://github.com/Bryandero98/cliguard) runs on Node.js and covers several JavaScript
  frameworks and Cobra, as well as Click for Python.
- [usage diff](https://usage.jdx.dev/cli/diff) compares programs in any language that can describe
  themselves as a "usage spec".

## Contributing

Bug reports and pull requests are welcome, above all a real change that was missed or wrongly reported.
[CONTRIBUTING.md](https://github.com/opensourcedragon/cli-compat/blob/main/CONTRIBUTING.md) shows how, and
[these issues](https://github.com/opensourcedragon/cli-compat/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)
are a good place to start.

## License

MIT
