# Architecture

## Pipeline

[`Pipeline`](../src/scraper/pipeline.py) runs four stages for each replay:

| Stage | File | Input and output |
| --- | --- | --- |
| Download | [downloader.py](../src/scraper/downloader.py) | Replay ID to a `.log` file |
| Parse | [parser.py](../src/scraper/parser.py) | Log to a list of `GameState` |
| Enrich | [enricher.py](../src/scraper/enricher.py) | `GameState` to the same state with damage data |
| Store | [storage.py](../src/scraper/storage.py) | `TrainingSample` to JSON files |

- The stages do not import each other. They share only the Pydantic models in
  [src/models/](../src/models/): `battle.py` holds Pokémon and field data,
  `state.py` holds game states and training samples.
- [`__main__.py`](../src/scraper/__main__.py) is the CLI over `Pipeline`.
- [show_replay.py](../show_replay.py) prints the parsed states of one downloaded
  replay. It uses only the parser, so it never shows damage data.

## Replay and format IDs

- A replay ID is the last segment of the replay URL, such as
  `gen9vgc2025regh-2491965917`. The code never interprets it: it becomes both
  the URL `<BASE_URL>/<id>.log` and the file name `<id>.log`, without
  validation.
- `search` and `batch` take a Showdown format ID, such as `gen9vgc2025regh`.
  Stored samples hold the display name of the `|tier|` line instead, such as
  `[Gen 9] VGC 2025 Reg H`.
- Checked against the live search on 2026-12-29: the format
  `gen9vgc2025recent`, which is the default in the code and the example in the
  CLI help, returns no replays, and the `num` parameter sent for `--limit` does
  not change the size of a page.

## Download

- An existing `.log` file is reused without a request, also with `--force`.
- A 404 is final. Other HTTP errors and connection errors are retried with
  exponential backoff.
- A search that gets an HTTP error returns an empty list, so it looks the same
  as a search without results. A connection error during a search propagates.

## Parse

- Player `p1` is always the ally and `p2` the rival.
- The parser emits one state at each `|turn|` line and one at `|win|`. A state
  carries the number of the turn that has just finished; 0 is the state before
  the first turn. `|tie|` is not handled, so a tied battle lacks its last state.
- The moves of an ally are the ones it has used so far in the log, not its full
  move set.
- Level, nature and EVs are never read from the log. Ally states carry the
  defaults: level 100, nature `unknown` and zero EVs.
- `Side.active` is typed as `PartialPokemon`, so a stored sample has the moves
  and level of an ally only in `ally.team`, not in `ally.active`.
- Items and abilities are read only from `|poke|` lines, and are not carried to
  the entry created when the Pokémon enters the battle.
- A Pokémon that leaves the field is recorded as fainted with 0 HP until it
  returns, and it keeps its boosts. Its first entry into battle adds a second
  entry to the team instead of updating the one from the preview.
- Line types without a case in `parse_log` are ignored without a warning,
  including Terastallization.
- A status outside the `Status` literal in
  [battle.py](../src/models/battle.py) raises a validation error, which stops
  the whole run and not only that replay.

## Calculator contract

The calculator is an external executable, `0necrit-calc`, passed with
`--calc-binary`. It is not part of this repository. Without the option, or if
the path does not exist, states are stored unchanged and `available_moves` stays
empty.

`enricher.py` expects this contract:

- One process per state. The request is JSON on stdin and the response is JSON
  on stdout.
- With one calculation, the request and the response are a single object. With
  more than one, both are arrays in the same order.
- A request has `attacker`, `defender`, `move` and `field`, as built by
  `_build_calc_request`. Tailwind is not sent.
- A response has `damage_range` (`[min, max]`), `ohko_probability` and
  `twohko_probability`, the last two as fractions of 1.
- Exit code 0 means success. A non-zero exit code, invalid JSON or a timeout is
  logged as a warning and leaves the three fields as `null`.

The tests replace the process with a mock, so they do not prove that a given
binary follows the contract. A response with other keys also leaves the fields
as `null`, without a warning. Check both sides when you change either of them.

`available_moves` has one list per active ally with known moves. An active ally
without known moves gets no list, so the index of a list is not always the index
of its Pokémon in `ally.active`, although `_build_requests` treats it as such.

## Stored files

Paths are relative to `--output-dir`, `data` by default. Every command creates
the directories, including `search` and `summary`.

| Path | Content |
| --- | --- |
| `replays/<replay_id>.log` | Downloaded log |
| `dataset/raw/<replay_id>_turn<NNNN>.json` | One `TrainingSample`, with the turn padded to four digits |
| `dataset/processed.txt` | One processed replay ID per line |
| `dataset/<split>.jsonl` | One `TrainingSample` per line |
| `dataset/metadata.json` | Dataset totals |

- The CLI writes only the first three. `DatasetStorage` offers JSONL files,
  splits and metadata as methods that no command calls.
- A replay listed in `processed.txt` is skipped unless `--force` is given.
- JSONL files are opened in append mode, so calling `split` twice duplicates
  samples.
- `split` shuffles samples, not replays, so turns of one battle can end up in
  different splits.
- The pipeline never fills `decision` or `result` in a sample, so the results
  shown by `summary` are empty.

## CLI output and exit codes

Results go to stdout. Logs and the totals of `search` and `download` go to
stderr.

| Command | Exit code |
| --- | --- |
| `process`, `batch` | 0 if no replay failed, 1 if any failed. Skipped replays are not failures |
| `search`, `download`, `summary` | 0, also when a search or a download fails |
| Invalid arguments | 2 |
| `show_replay.py` | 1 without arguments; 0 otherwise, also when the file is not found |

An unhandled exception ends any command with a traceback and exit code 1.
