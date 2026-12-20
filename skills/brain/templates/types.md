# Note types

Defines the brain's note types and the frontmatter fields of each. `brain.py check` reads this file: every `## <type>` section with a `| Field | Type | Required | Description |` table is a type, and its `Sections:` line lists the `##` headings a note of that type must have. The `## common` section applies to every type.

**Do not add a type or change a field without agreeing with the user.** Few types is what keeps the brain organized. Before proposing a type, check whether the information fits an existing one or a collection in `data/`.

Field types: `text`, `number`, `integer`, `boolean`, `date` (YYYY-MM-DD), `url`, `enum(a, b, c)`, `note` or `note(<type>)` (a `[[name]]` link), `ref(<collection>)` (the key of a record) and `list(<type>)`. The Required column takes `yes` or `no`.

## common

| Field | Type | Required | Description |
|---|---|---|---|
| summary | text | yes | One sentence stating what the note claims. Goes into `index.md` |
| created | date | yes | Creation date |
| updated | date | no | Date of the last change to the content |

## decision

A choice made about the project, with the reason. Never delete a reversed decision: set its status and point to the one that replaces it.

Sections: Context, Decision, Consequences

| Field | Type | Required | Description |
|---|---|---|---|
| status | enum(active, superseded, revoked) | yes | |
| superseded_by | note(decision) | no | Expected when `status: superseded` |
| decided_by | text | no | Who decided (the user, a review, etc.) |

## fact

A verified fact or lesson about the domain or the project that matters to later sessions. One note states one thing.

Sections: Evidence

| Field | Type | Required | Description |
|---|---|---|---|
| confidence | enum(high, medium, low) | yes | High: primary source or tested. Low: inference |
| sources | list(url) | no | Documents that support the fact |

## source

How to access a data source, service or system: endpoints, format, limits and pitfalls.

Sections: How to access

| Field | Type | Required | Description |
|---|---|---|---|
| url | url | no | Main address, when there is a single one (do not invent one: leave it out) |
| access | enum(api, html, javascript, file, manual) | yes | `javascript`: needs a browser. `manual`: needs a person (login, captcha, request) |
| verified | date | no | Last time access was tested |

## question

An open question or hypothesis the project still has to answer. Once answered, point to the note with the answer.

| Field | Type | Required | Description |
|---|---|---|---|
| status | enum(open, answered, dropped) | yes | |
| answer | note | no | The `fact` or `decision` note with the answer |
