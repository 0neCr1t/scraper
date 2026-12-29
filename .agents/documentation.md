# Maintaining documentation

## Structure

- The root [AGENTS.md](../AGENTS.md) is the only index. It holds reading
  conditions and links, never rules. Do not add another index or a README
  inside `.agents/`.
- Each file in `.agents/` covers one topic, has a kebab-case name and is linked
  from the index. Add, move or delete a document and its index row in the same
  change.
- State a rule once and link to it elsewhere.
- Write in English, in imperative sentences an agent can act on, wrapped at
  about 80 columns except for tables and links.

## Accuracy

- Verify every claim and command against the code and
  [pyproject.toml](../pyproject.toml), and run it when reading is not enough.
- Never describe something that does not exist as existing.
- Do not copy versions, counts or lists that have a maintained source. Link the
  file that holds them.
- Give the date of a check against an external service.
- When a change alters behavior, commands or files described here, update the
  document in the same change.

## Where rationale goes

- Contracts, formats and limitations of the pipeline go in
  [architecture.md](architecture.md).
- Setup, commands and testing constraints go in
  [build-and-testing.md](build-and-testing.md).
- A decision between real alternatives that the code does not explain goes in an
  ADR. Do not write one for each comment you remove.

## ADRs

There are no ADRs yet. The first one creates `.agents/decisions/` and a
`Decisions` section in the index.

- Name the file `NNNN-kebab-title.md`, with the next four-digit number.
- Include, in this order: a title, `Status`, `Date`, `Context`, `Decision`,
  `Alternatives considered` and `Consequences`.
- Do not rewrite an accepted decision. Write a new ADR and mark the old one as
  superseded.

## Before finishing

- Check that every relative link and anchor resolves.
- Read the diff for rules that were lost or that contradict another document.
