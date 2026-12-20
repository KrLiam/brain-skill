# brain skill

A Claude Code skill that gives a project a **brain**: a `brain/` folder of typed markdown notes and JSON collections that Claude reads at the start of a task and writes to whenever a session learns something the next ones need. It lives in the project's git history, next to the work.

- **Notes** are short markdown files with a fixed frontmatter, one idea each, linked with `[[name]]`. Their types and fields are declared in `brain/types.md`, so each project can have its own.
- **Collections** are JSON lists of records, each with its data model in `brain/schemas/<collection>.md`. Notes cite records with `[[collection:key]]`.
- **`brain.py`** (standard library only) validates fields, required sections, links and collections, and keeps an index of everything in `brain/index.md`.

## Install

Pick one:

- **Personal skill**, available in every project:
  ```sh
  ln -s ~/repos/brain-skill/skills/brain ~/.claude/skills/brain
  ```
- **One project**: copy `skills/brain/` to the project's `.claude/skills/brain/`.
- **Plugin**: the repo is also a plugin marketplace. In Claude Code:
  ```
  /plugin marketplace add <git URL or local path of this repo>
  /plugin install brain@brain-skill
  ```

## Use

In a project without a brain, ask Claude to set one up, or run from the project root:

```sh
python3 -I ~/.claude/skills/brain/brain.py init
```

This creates:

```
brain/
  index.md                   # scope of the brain (written by you) and a generated map
  types.md                   # note types: decision, fact, source, question
  notes/<type>/<name>.md
  schemas/<collection>.md
  data/<collection>.json
```

Then fill in the **Scope** section of `brain/index.md`: what belongs in this brain and where the rest of the project's knowledge lives (issues, docs, data). That section is where project-specific rules go; the skill itself stays generic.

Other commands, run from anywhere inside the project:

```sh
brain.py check              # validate; exits 1 on errors
brain.py index              # regenerate the index block in index.md
brain.py new fact api-limit --summary "The API allows 10 requests per second."
brain.py links api-limit    # incoming and outgoing links
brain.py types              # types, required fields, collections
```

## Customizing types

Edit `brain/types.md`. Each `## <type>` section with a `| Field | Type | Required | Description |` table defines a type, and its `Sections:` line lists the headings a note must have. `## common` applies to every type. Field types: `text`, `number`, `integer`, `boolean`, `date`, `url`, `enum(a, b)`, `note`, `note(<type>)`, `ref(<collection>)` and `list(<type>)`.

## Tests

```sh
python3 -I -m unittest discover -s tests
```

## License

MIT. See `LICENSE`.
