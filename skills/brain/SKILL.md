---
name: brain
description: The project brain in brain/, a memory that persists across sessions and is versioned in git. Use it at the start of a task to look up decisions, domain facts, sources and open questions already recorded, and whenever a session produces something the next ones need (a decision by the user, a verified fact, a way to access a source, an open question, or structured data such as a list of competitors or rules). Also to create, link, fix and validate notes and JSON collections, and to set up a brain in a project that has none.
---

# Project brain (`brain/`)

`brain/` keeps what one session learns and later sessions need to know. It holds two kinds of content:

- **Notes** in markdown, of a few types, with a fixed frontmatter, linked to each other with `[[name]]`.
- **Collections** in JSON, each with its data model described in a markdown file.

```
brain/
  index.md                   # scope of the brain and map of everything; start here
  types.md                   # note types and their frontmatter fields
  notes/<type>/<name>.md     # one claim, decision, source or question per note
  schemas/<collection>.md    # data model of each collection
  data/<collection>.json     # list of the collection's records
```

The tool is `brain.py`, in this skill's folder (`${CLAUDE_SKILL_DIR}`). It finds the nearest `brain/` from the current directory upwards; pass `--root PATH` to use another folder.

```
python3 -I ${CLAUDE_SKILL_DIR}/brain.py check             # validate everything; exits with 1 on errors
python3 -I ${CLAUDE_SKILL_DIR}/brain.py index             # regenerate the generated block of index.md
python3 -I ${CLAUDE_SKILL_DIR}/brain.py new TYPE NAME     # create a note skeleton (--summary "...")
python3 -I ${CLAUDE_SKILL_DIR}/brain.py links NAME        # what links to NAME and what NAME links to
python3 -I ${CLAUDE_SKILL_DIR}/brain.py types             # types, required fields and collections
python3 -I ${CLAUDE_SKILL_DIR}/brain.py init              # create brain/ in the current directory
```

## No brain yet

If the project has no `brain/`, ask the user before creating one. Then, from the project root:

1. Run `init`. It creates the folders, `index.md` and a default `types.md` with the types `decision`, `fact`, `source` and `question`.
2. Fill in the **Scope** section of `index.md` with the user: what goes in the brain, what stays elsewhere in this project (tasks, code docs, data, reports), and any project rules for notes.
3. Adjust `types.md` if the user wants other types or fields, for example a field linking to the issue tracker.
4. Add a line to the project's `CLAUDE.md` saying the project keeps its memory in `brain/` and that the `brain` skill reads and writes it.

## What goes in

The **Scope** section of `index.md` says what belongs in this project's brain and where everything else lives. Follow it. When it is missing, the default is:

| Goes in the brain | Stays where it is |
|---|---|
| Decisions about the project, with the reason | Tasks: in the issue tracker |
| Verified facts about the domain | Code, data and their documentation |
| How to access a source and its pitfalls | Working rules: in `CLAUDE.md` |
| Open questions and hypotheses | Progress on one task: in the task itself |
| Small structured data with no other home (competitors, rules, requirements) | |

When in doubt, ask the user before creating the note. A note nobody will look for is just noise.

## Reading

1. Read `brain/index.md`. It states the scope and lists every note with its one-line summary and every collection.
2. Open only the notes that matter for the task and follow their `[[links]]`. Use `links NAME` to find what cites a note.
3. For data, read `schemas/<collection>.md` first, which gives the meaning of each field, then the JSON (with `python3 -I` or `jq` if it is large).
4. A decision with `status: superseded` no longer holds: follow `superseded_by`.

## Writing notes

1. **Pick the type** in `types.md`. **Do not create a type or field on your own:** propose it to the user with the reason, and only then edit `types.md`.
2. **Search before creating.** If a note on the subject already exists, update it (and its `updated` field) instead of creating another.
3. **File name:** `notes/<type>/<name>.md`, with `name` in lowercase ASCII with hyphens (`api-rate-limit`). The name is unique across the whole brain, because it is the link target. Do not rename notes: links break. `new TYPE NAME` creates the file with the required fields and sections.
4. **Format:**
   ```markdown
   ---
   type: fact
   summary: The API drops connections that have no browser User-Agent.
   created: 2026-01-15
   confidence: high
   sources: [https://example.org/api/docs]
   ---
   # The API needs browser headers

   Short text. Link related notes: see [[example-api]].

   ## Evidence
   Tested on 2026-01-15 ...
   ```
   - The frontmatter accepts only `key: value`, inline lists `[a, b]` (items without commas) or lists of `- item` lines below the key.
   - Links in fields of type `note` are written `[[name]]`, without quotes.
   - The required sections of each type are on its `Sections:` line in `types.md`.
5. **One note, one idea.** The `summary` is a full claim, not a title ("The rate limit is 10 requests per second", not "Rate limit").
6. **Link the note** to at least one other note or record. `check` warns when a note is an orphan.
7. **Decisions are never deleted.** When one changes, create the new one and mark the old one with `status: superseded` and `superseded_by: [[new-one]]`.
8. **Nothing invented.** Every fact has a source or evidence; an unknown field stays out, and the note says what is missing. Follow any rules in the project's `CLAUDE.md` and in the brain's Scope.

## JSON collections

Use a collection when there are many items with the same fields (competitors, rules, requirements), which would be awkward as loose notes.

- **Schema** (`schemas/<collection>.md`): frontmatter with `collection` (equal to the file name), `key` (the identifying field) and `description` (one line, shown in the index). Then free text about the collection (where the data comes from, how to keep it up to date) and the field table:
  ```markdown
  ---
  collection: competitors
  key: id
  description: Vendors that sell to our target customers.
  ---
  | Field | Type | Required | Description |
  |---|---|---|---|
  | id | text | yes | Slug of the vendor |
  | regions | list(enum(north, south)) | no | Regions where it sells |
  | decision | note(decision) | no | `[[name]]` link to the decision about it |
  | parent | ref(competitors) | no | `id` of another record in this collection |
  ```
  Field types are the same as in `types.md`. `ref(<collection>)` points to the key of a record.
- **Data** (`data/<collection>.json`): a list of objects. An unknown field is `null` or absent, never invented. Fields outside the schema are errors.
- **Notes cite records** with `[[<collection>:<key>]]`, for example `[[competitors:acme]]`.
- **Creating a collection or changing a schema:** agree with the user, as for note types. When the schema changes, update the records in the same commit.

## Before finishing

1. Run `index`, then `check`. Leave no errors; fix the warnings or explain why they stay.
2. If the work came from a task in a tracker, mention the notes created or changed in the task's update.
3. Commit the notes together with the work that produced them.
