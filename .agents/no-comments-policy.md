# Mandatory rule: no comments in code

Never write a comment in an authored file of this repository: `#` and
docstrings in Python, `#` in TOML and in `.gitignore`. This covers source,
tests, configuration and scripts. Module, class and function docstrings count
as comments, and so does any other string literal used as a statement.

## Instead of a comment

- If code needs a comment to be understood, change the code in the simplest
  way: rename, extract or reduce its complexity.
- If a decision, limitation or source is not evident from the code, write it
  in the place [documentation.md](documentation.md#where-rationale-goes)
  assigns.
- Assign text shown to the user to a variable, as
  [show_replay.py](../show_replay.py) does with its usage message. Do not print
  `__doc__`.
- Separate arrange, act and assert in tests with blank lines, not labels.
- When you change code that carries a comment, remove the comment.

## Exceptions

None. The repository has no shebangs, tool directives, generated files or
third-party files.

## Why

Agents read a comment instead of the code, trust it and stop reviewing the code
critically, so a bug that contradicts the comment goes unnoticed.
