# Build and testing

[pyproject.toml](../pyproject.toml) is the source of the supported Python
versions, the dependencies and the Ruff and pytest settings. There is no CI, so
these local checks are the only gate.

## Setup

Create and activate a virtual environment, then install the package with its
development tools:

```sh
python -m venv .venv
python -m pip install -e ".[dev]"
```

## Run

Run everything from the repository root. The code imports itself as `src`, which
resolves only from there.

```sh
python -m src.scraper --help
python show_replay.py <replay_id>
```

Do not use the `showdown-scraper` command that the installation creates: it
fails with `No module named 'src'`, because the package configuration installs
the contents of `src/` and not `src` itself.

`process`, `search`, `batch` and `download` call the public Showdown server. To
try the pipeline, use `process` with one or two IDs: `batch` handles whole
search pages, because [`--limit` has no effect](architecture.md#replay-and-format-ids).
Pass `--output-dir` before the command to keep trial data out of `data/`.

## Checks

```sh
python -m ruff check .
python -m pytest
```

- `ruff check` fails today because of older findings in
  [show_replay.py](../show_replay.py) and
  [parser.py](../src/scraper/parser.py). Do not add new ones, and compare its
  output with the base branch before you report a result.
- `ruff format` is not used. Do not reformat files with it.

## Tests

- Tests live in [tests/](../tests/), one file per stage plus one for the
  pipeline.
- Tests never use the network or a real calculator. Patch
  `httpx.AsyncClient.get` and `asyncio.create_subprocess_exec` as the existing
  tests do.
- Write files only under the `tmp_path` fixture.
- Mark asynchronous tests with `@pytest.mark.asyncio`. pytest-asyncio runs in
  strict mode.
- Cover every behavior change with a test.
