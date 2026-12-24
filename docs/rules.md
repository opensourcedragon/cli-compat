# Rules

<!-- Made by `python tests/rules_page.py` from src/cli_compat/_rules.py. Don't edit it by hand. -->

Every change that cli-compat can report. The examples use argparse, and they are run as tests. The
same rules cover Click and Typer, apart from argparse-specific features such as shortened options
and arguments that take everything that follows them (`argparse.REMAINDER`).

## Breaking

Scripts that use the program can stop working, or do something else. Suggests a major version.

### command-removed

A command, or one of its aliases, is gone. A renamed command is reported as one removed and one added.

```python
# Before
commands = parser.add_subparsers()
commands.add_parser("order")
commands.add_parser("refund")

# After
commands = parser.add_subparsers()
commands.add_parser("order")
```

### command-now-required

The program used to work without a command, and now needs one.

```python
# Before
commands = parser.add_subparsers()
commands.add_parser("order")

# After
commands = parser.add_subparsers(dest="command", required=True)
commands.add_parser("order")
```

### option-removed

An option is gone, and nothing shows what replaced it.

```python
# Before
parser.add_argument("--size")

# After
# nothing left
```

### option-renamed

None of an option's old spellings work, but another option now sets the same value in the program. If that name changed too, it's reported as one removed and one added.

```python
# Before
parser.add_argument("--size")

# After
parser.add_argument("--dimensions", dest="size")
```

### option-spelling-removed

One way to write an option is gone. The others still work.

```python
# Before
parser.add_argument("--colour", "--color")

# After
parser.add_argument("--colour")
```

### option-reused

A spelling now belongs to a different option, so scripts still run but do something else.

```python
# Before
parser.add_argument("-v", "--verbose", action="store_true")

# After
parser.add_argument("--verbose", action="store_true")
parser.add_argument("-v", "--version", action="store_true")
```

### required-option-added

There is a new option that has to be given. In Click, an option that prompts counts as required, because a script has nobody to answer.

```python
# Before
# nothing yet

# After
parser.add_argument("--size", required=True)
```

### option-now-required

An option that could be left out now has to be given.

```python
# Before
parser.add_argument("--size")

# After
parser.add_argument("--size", required=True)
```

### option-needs-more-values

An option needs more values than before. A flag that now takes a value is one case.

```python
# Before
parser.add_argument("--size")

# After
parser.add_argument("--size", nargs=2)
```

### option-takes-fewer-values

An option no longer accepts as many values as before.

```python
# Before
parser.add_argument("--size", nargs="+")

# After
parser.add_argument("--size")
```

### option-swallows-arguments

An option can take more values than before, and something that people write after it can become one of them. In `--size 3 photo.jpg`, the file name now becomes a second size. If the flag `-a` starts to take a value that can be left out, `-ab` no longer means `-a -b`.

```python
# Before
parser.add_argument("photo")
parser.add_argument("--size")

# After
parser.add_argument("photo")
parser.add_argument("--size", nargs="+")
```

### option-not-repeatable

Giving an option twice used to add up. Now the last one wins.

```python
# Before
parser.add_argument("--size", action="append")

# After
parser.add_argument("--size")
```

### choice-removed

A value that used to be accepted isn't any more. Adding a list of choices where anything was allowed counts too.

```python
# Before
parser.add_argument("--size", choices=["small", "large"])

# After
parser.add_argument("--size", choices=["small"])
```

### default-changed

Scripts that leave the option out now get something else. No default, `False` and an empty list count as the same.

```python
# Before
parser.add_argument("--size", default="small")

# After
parser.add_argument("--size", default="large")
```

### abbreviation-ambiguous

argparse lets people shorten `--verbose` to `--verb`, as long as nothing else starts the same way. A new option can break that. If you never promised it, accept this rule for the whole program, or turn it off with `allow_abbrev=False`.

```python
# Before
parser.add_argument("--verbose", action="store_true")

# After
parser.add_argument("--verbose", action="store_true")
parser.add_argument("--verbatim", action="store_true")
```

### abbreviations-off

Options can't be shortened any more. Moving from argparse to Click or Typer does this too.

```python
# Before
parser.add_argument("--size")

# After
parser.allow_abbrev = False
parser.add_argument("--size")
```

### argument-removed

An argument is gone.

```python
# Before
parser.add_argument("source")
parser.add_argument("target")

# After
parser.add_argument("source")
```

### arguments-reordered

The same arguments are read in a different order.

```python
# Before
parser.add_argument("source")
parser.add_argument("target")

# After
parser.add_argument("target")
parser.add_argument("source")
```

### arguments-shared-differently

An argument takes a different number of values, and that changes what the others get. In this example, a single value used to be the target, and is now the source.

```python
# Before
parser.add_argument("source", nargs="?")
parser.add_argument("target")

# After
parser.add_argument("source", nargs="?")
parser.add_argument("target", nargs="?")
```

### argument-inserted

A new argument comes before an existing one, or after one that takes any number of values. Values that people already give can end up in the wrong place, even if it's optional.

```python
# Before
parser.add_argument("source")

# After
parser.add_argument("mode", nargs="?")
parser.add_argument("source")
```

### required-argument-added

There is a new argument at the end that has to be given.

```python
# Before
parser.add_argument("source")

# After
parser.add_argument("source")
parser.add_argument("target")
```

### argument-now-required

An argument that could be left out now has to be given.

```python
# Before
parser.add_argument("source", nargs="?")

# After
parser.add_argument("source")
```

### argument-needs-more-values

An argument needs more values than before.

```python
# Before
parser.add_argument("source", nargs=2)

# After
parser.add_argument("source", nargs=3)
```

### argument-takes-fewer-values

An argument no longer accepts as many values as before.

```python
# Before
parser.add_argument("source", nargs="+")

# After
parser.add_argument("source")
```

### argument-takes-remainder

An argparse argument starts taking everything that follows it, including options. In this example, `shop x --force` now puts `--force` in `words`.

```python
# Before
parser.add_argument("words", nargs="*")
parser.add_argument("--force", action="store_true")

# After
parser.add_argument("words", nargs=argparse.REMAINDER)
parser.add_argument("--force", action="store_true")
```

### argument-stops-taking-remainder

An argparse argument stops taking everything that follows it. Options that used to be passed as values can now be parsed as options or rejected.

```python
# Before
parser.add_argument("words", nargs=argparse.REMAINDER)
parser.add_argument("--force", action="store_true")

# After
parser.add_argument("words", nargs="*")
parser.add_argument("--force", action="store_true")
```

## Addition

Everything that worked still works. Suggests a minor version.

### command-added

There is a new command, or a new alias for one.

```python
# Before
commands = parser.add_subparsers()
commands.add_parser("order")

# After
commands = parser.add_subparsers()
commands.add_parser("order", aliases=["buy"])
```

### command-now-optional

The program used to need a command, and now works without one.

```python
# Before
commands = parser.add_subparsers(dest="command", required=True)
commands.add_parser("order")

# After
commands = parser.add_subparsers()
commands.add_parser("order")
```

### option-added

There is a new option.

```python
# Before
# nothing yet

# After
parser.add_argument("--size")
```

### option-spelling-added

There is another way to write an existing option, or a way to turn it off, such as `--no-strict`.

```python
# Before
parser.add_argument("--size")

# After
parser.add_argument("-s", "--size")
```

### option-now-optional

An option that had to be given can now be left out.

```python
# Before
parser.add_argument("--size", required=True)

# After
parser.add_argument("--size")
```

### option-takes-more-values

An option accepts numbers of values that it didn't before, and there is nothing after it that it could swallow.

```python
# Before
parser.add_argument("--size")

# After
parser.add_argument("--size", nargs="+")
```

### option-now-repeatable

Giving an option twice now adds up. Before, the last one won.

```python
# Before
parser.add_argument("--size")

# After
parser.add_argument("--size", action="append")
```

### choice-added

There is another value to choose, or any value is now allowed.

```python
# Before
parser.add_argument("--size", choices=["small"])

# After
parser.add_argument("--size", choices=["small", "large"])
```

### abbreviations-on

Options can now be shortened.

```python
# Before
parser.allow_abbrev = False
parser.add_argument("--size")

# After
parser.add_argument("--size")
```

### argument-added

There is a new argument at the end that can be left out.

```python
# Before
parser.add_argument("source")

# After
parser.add_argument("source")
parser.add_argument("target", nargs="?")
```

### argument-now-optional

An argument that had to be given can now be left out.

```python
# Before
parser.add_argument("source")

# After
parser.add_argument("source", nargs="?")
```

### argument-takes-more-values

An argument accepts numbers of values that it didn't before.

```python
# Before
parser.add_argument("source")

# After
parser.add_argument("source", nargs="+")
```

## Harmless

People who use the program from scripts won't notice. Suggests a patch version.

### argument-renamed

An argument has a new name in the same place. People give it by position, so scripts still work. Check that it still means the same thing.

```python
# Before
parser.add_argument("source")

# After
parser.add_argument("path")
```

### visibility-changed

An option or command was hidden from the help, or is shown again. It works either way.

```python
# Before
parser.add_argument("--size")

# After
parser.add_argument("--size", help=argparse.SUPPRESS)
```
