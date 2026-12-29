# General rules

This repository is a small Python pipeline that downloads Pokémon Showdown VGC
replays, parses each battle log into one state per turn, optionally adds damage
data from an external calculator binary, and stores the result as JSON training
samples.

## Scope of a change

- Make the smallest change that fulfils the task. Do not refactor, rename or
  reformat code the task does not need.
- Report the unrelated problems you find instead of fixing them.
- Do not change dependencies, versions or lint settings unless the task asks
  for it.
- Do not silence a check to make it pass. Fix the cause.

## Language

- Write documentation, commits, branches and pull requests in English.
- The CLI help, printed output and log messages are in Spanish. Keep them, and
  write new ones, in Spanish.

## Public repository

- Never add secrets, tokens, personal data or paths of a local machine.
- Do not name or link private repositories or unpublished documents.
- Do not commit downloaded replays or generated datasets.
  [.gitignore](../.gitignore) excludes them under the default output directory
  only.

## Git

- The base branch is `dev`. Work in a new branch and open the pull request
  against `dev`.
- Commit messages follow Conventional Commits.
- Never force-push and never push directly to the base branch. Changes reach it
  through a pull request with a squash merge.
- Commit or push only when the user asks for it.

## Delivering work

- Run the checks in [build-and-testing.md](build-and-testing.md) before
  reporting a change as done.
- State what was verified, what was not and why. Report real failures instead
  of working around them.
