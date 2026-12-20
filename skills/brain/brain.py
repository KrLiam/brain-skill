#!/usr/bin/env python3
"""Tool for a project brain: typed markdown notes and JSON collections in brain/.

Usage, from anywhere inside the project:
    python3 -I brain.py init             # create brain/ in the current directory
    python3 -I brain.py check            # validate notes, data and the index
    python3 -I brain.py index            # regenerate the generated block of index.md
    python3 -I brain.py new TYPE NAME    # create a note skeleton
    python3 -I brain.py links NAME       # links to and from a note or record
    python3 -I brain.py types            # note types, required fields and collections

Global option: --root PATH. Without it, the tool uses the nearest brain/
folder (with a types.md) in the current directory or one of its parents.
check exits with 0 when there are no errors (warnings do not fail) and 1 otherwise.

Standard library only. Frontmatter is a subset of YAML:
`key: value`, inline lists `[a, b]` or lists of `- item` lines.
"""

import argparse
import datetime as dt
import json
import re
import shutil
import sys
from pathlib import Path

LINK_RE = re.compile(r"\[\[([^\]\n]+)\]\]")
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
TYPE_RE = re.compile(r"^(\w+)(?:\((.*)\))?$")
START = "<!-- generated:start -->"
END = "<!-- generated:end -->"
BASE_TYPES = {"text", "number", "integer", "boolean", "date", "url", "enum", "list", "note", "ref"}
TEMPLATES = Path(__file__).resolve().parent / "templates"


# ---------- parsing ----------

def read_frontmatter(text):
    """Return (dict, body, error). Values are str or list[str]."""
    if not text.startswith("---\n"):
        return {}, text, "no frontmatter (the file must start with ---)"
    end = text.find("\n---", 4)
    if end < 0:
        return {}, text, "frontmatter without the closing ---"
    block = text[4:end]
    body = text[end + 4:].lstrip("\n")
    data, key = {}, None
    for n, line in enumerate(block.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m_item = re.match(r"^\s+-\s+(.*)$", line)
        if m_item and key is not None and isinstance(data.get(key), list):
            data[key].append(_clean(m_item.group(1)))
            continue
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not m:
            return data, body, f"frontmatter, line {n} not understood: {line!r}"
        key, value = m.group(1), m.group(2).strip()
        if value == "":
            data[key] = []
        elif value.startswith("[") and value.endswith("]") and not re.fullmatch(r"\[\[[^\]]+\]\]", value):
            inner = value[1:-1].strip()
            data[key] = [_clean(v) for v in inner.split(",")] if inner else []
        else:
            data[key] = _clean(value)
    return data, body, None


def _clean(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def read_field_table(text):
    """Read the first table whose header starts with 'Field'. Return a list of fields."""
    fields, inside = [], False
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            if inside:
                break
            continue
        cells = [c.strip().strip("`") for c in s.strip("|").split("|")]
        if not inside:
            if cells and cells[0].lower() == "field":
                inside = True
            continue
        if set("".join(cells)) <= set("-: "):
            continue
        if len(cells) < 3:
            continue
        fields.append({
            "name": cells[0],
            "type": cells[1],
            "required": cells[2].lower() in ("yes", "y", "x", "✓"),
            "description": cells[3] if len(cells) > 3 else "",
        })
    return fields


def sections_by_h2(text):
    """Split markdown into {h2_title: content}."""
    parts, current, buf = {}, None, []
    for line in text.splitlines():
        m = re.match(r"^## +(.+?)\s*$", line)
        if m:
            if current is not None:
                parts[current] = "\n".join(buf)
            current, buf = m.group(1), []
        elif current is not None:
            buf.append(line)
    if current is not None:
        parts[current] = "\n".join(buf)
    return parts


def find_root(start=None):
    """Nearest brain/ with a types.md in start or one of its parents."""
    here = Path(start or Path.cwd()).resolve()
    for d in (here, *here.parents):
        if (d / "brain" / "types.md").is_file():
            return d / "brain"
        if d.name == "brain" and (d / "types.md").is_file():
            return d
    return None


class Brain:
    def __init__(self, root):
        self.root = Path(root)
        self.errors, self.warnings = [], []
        self.types = {}        # type -> {"fields": [...], "sections": [...], "description": str}
        self.common = []       # fields shared by every note
        self.notes = {}        # name -> {"type", "fm", "body", "path"}
        self.collections = {}  # collection -> {"key", "description", "fields", "records", "schema", "data"}

    def error(self, where, msg):
        self.errors.append(f"{self._rel(where)}: {msg}")

    def warning(self, where, msg):
        self.warnings.append(f"{self._rel(where)}: {msg}")

    def _rel(self, p):
        try:
            return str(Path(p).relative_to(self.root.parent))
        except ValueError:
            return str(p)

    # ----- loading -----

    def load(self):
        if not self.root.is_dir():
            sys.exit(f"folder {self.root} does not exist (create it with: brain.py init)")
        self._load_types()
        self._load_notes()
        self._load_collections()

    def _load_types(self):
        path = self.root / "types.md"
        if not path.exists():
            self.error(path, "file does not exist")
            return
        sections = sections_by_h2(path.read_text(encoding="utf-8"))
        for title, content in sections.items():
            m = re.match(r"^`?([a-z0-9-]+)`?$", title)
            if not m:
                continue
            name = m.group(1)
            fields = read_field_table(content)
            m_sec = re.search(r"^Sections:\s*(.+)$", content, re.M)
            secs = [s.strip() for s in m_sec.group(1).split(",")] if m_sec else []
            desc = next((s.strip() for s in content.splitlines()
                         if s.strip() and not s.startswith("|") and not s.startswith("Sections:")), "")
            for f in fields:
                self._check_type_decl(path, f"{name}.{f['name']}", f["type"])
            if name == "common":
                self.common = fields
            else:
                self.types[name] = {"fields": fields, "sections": secs, "description": desc}
        if not self.types:
            self.error(path, "no note types defined (## <type> sections with a field table)")

    def _check_type_decl(self, where, field, ftype):
        m = TYPE_RE.match(ftype.replace(" ", "") if not ftype.startswith("enum") else ftype)
        if not m or m.group(1) not in BASE_TYPES:
            self.error(where, f"field {field}: unknown type {ftype!r}")
            return
        base, arg = m.group(1), m.group(2)
        if base == "list":
            if not arg:
                self.error(where, f"field {field}: list without an item type")
            else:
                self._check_type_decl(where, field, arg)
        if base in ("enum", "ref") and not arg:
            self.error(where, f"field {field}: {base} needs an argument")

    def _load_notes(self):
        folder = self.root / "notes"
        if not folder.is_dir():
            return
        for path in sorted(folder.rglob("*.md")):
            rel = path.relative_to(folder).parts
            name = path.stem
            if len(rel) != 2:
                self.error(path, "note outside notes/<type>/<name>.md")
                continue
            folder_type = rel[0]
            if not NAME_RE.match(name):
                self.error(path, f"name {name!r} does not match the pattern (lowercase ASCII letters, digits and hyphens)")
            if name in self.notes:
                self.error(path, f"duplicate name: {self._rel(self.notes[name]['path'])} already exists")
                continue
            fm, body, err = read_frontmatter(path.read_text(encoding="utf-8"))
            if err:
                self.error(path, err)
            self.notes[name] = {"type": folder_type, "fm": fm, "body": body, "path": path}

    def _load_collections(self):
        schema_dir, data_dir = self.root / "schemas", self.root / "data"
        schemas = {p.stem: p for p in sorted(schema_dir.glob("*.md"))} if schema_dir.is_dir() else {}
        data = {p.stem: p for p in sorted(data_dir.glob("*.json"))} if data_dir.is_dir() else {}
        for name in sorted(set(data) - set(schemas)):
            self.error(data[name], f"collection without a schema: create schemas/{name}.md")
        for name, path in schemas.items():
            fm, body, err = read_frontmatter(path.read_text(encoding="utf-8"))
            if err:
                self.error(path, err)
            if fm.get("collection") != name:
                self.error(path, f"frontmatter 'collection' must be {name!r}")
            fields = read_field_table(body)
            if not fields:
                self.error(path, "no field table (| Field | Type | Required | Description |)")
            for f in fields:
                self._check_type_decl(path, f["name"], f["type"])
            key = fm.get("key")
            if not key or key not in [f["name"] for f in fields]:
                self.error(path, f"'key' ({key!r}) must be one of the table's fields")
            records = []
            if name in data:
                try:
                    records = json.loads(data[name].read_text(encoding="utf-8"))
                except json.JSONDecodeError as e:
                    self.error(data[name], f"invalid JSON: {e}")
                    records = []
                if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
                    self.error(data[name], "the file must be a list of objects")
                    records = []
            else:
                self.warning(path, f"schema without data: data/{name}.json does not exist")
            self.collections[name] = {
                "key": key, "description": fm.get("description", ""), "fields": fields,
                "records": records, "schema": path, "data": data.get(name),
            }

    # ----- validation -----

    def check(self):
        self._check_notes()
        self._check_collections()
        self._check_links()
        self._check_index()

    def _check_value(self, where, field, ftype, value):
        """Validate a value (str/list from frontmatter, or JSON). Return an error message or None."""
        m = TYPE_RE.match(ftype if ftype.startswith("enum") else ftype.replace(" ", ""))
        base, arg = m.group(1), m.group(2)
        if base == "list":
            if not isinstance(value, list):
                return f"{field}: expected a list"
            for v in value:
                e = self._check_value(where, field, arg, v)
                if e:
                    return e
            return None
        if isinstance(value, list):
            return f"{field}: expected a single value, not a list"
        if base == "text":
            return None if isinstance(value, str) and value.strip() else f"{field}: empty text"
        if base in ("number", "integer"):
            if isinstance(value, bool):
                return f"{field}: expected {base}"
            if isinstance(value, str):
                try:
                    value = float(value) if base == "number" else int(value)
                except ValueError:
                    return f"{field}: {value!r} is not {'a number' if base == 'number' else 'an integer'}"
            if base == "integer" and not (isinstance(value, int) or float(value).is_integer()):
                return f"{field}: {value!r} is not an integer"
            return None if isinstance(value, (int, float)) else f"{field}: expected {base}"
        if base == "boolean":
            ok = isinstance(value, bool) or str(value).lower() in ("true", "false", "yes", "no")
            return None if ok else f"{field}: {value!r} is not a boolean"
        if base == "date":
            try:
                dt.date.fromisoformat(str(value))
                return None
            except ValueError:
                return f"{field}: {value!r} is not a YYYY-MM-DD date"
        if base == "url":
            return None if re.match(r"^https?://\S+$", str(value)) else f"{field}: {value!r} is not an http(s) URL"
        if base == "enum":
            options = [o.strip() for o in arg.split(",")]
            return None if str(value) in options else f"{field}: {value!r} not in {options}"
        if base == "note":
            mm = re.fullmatch(r"\[\[([^\]]+)\]\]", str(value))
            if not mm:
                return f"{field}: expected a [[name]] link, got {value!r}"
            target = mm.group(1)
            if ":" in target:
                return f"{field}: expected a note, got record {target!r}"
            if target not in self.notes:
                return f"{field}: note [[{target}]] does not exist"
            if arg and self.notes[target]["type"] != arg:
                return f"{field}: [[{target}]] is a {self.notes[target]['type']}, expected {arg}"
            return None
        if base == "ref":
            col = self.collections.get(arg)
            if col is None:
                return f"{field}: collection {arg!r} does not exist"
            keys = {str(r.get(col["key"])) for r in col["records"]}
            return None if str(value) in keys else f"{field}: {arg}:{value} does not exist"
        return f"{field}: type {ftype!r} not supported"

    def _check_fields(self, where, fields, values, allow_extra=False):
        names = {f["name"] for f in fields}
        for f in fields:
            v = values.get(f["name"])
            empty = v is None or v == "" or v == []
            if empty:
                if f["required"]:
                    self.error(where, f"required field missing: {f['name']}")
                continue
            e = self._check_value(where, f["name"], f["type"], v)
            if e:
                self.error(where, e)
        if not allow_extra:
            for k in values:
                if k not in names:
                    self.error(where, f"field not in the schema: {k}")

    def note_fields(self, ntype):
        return [{"name": "type", "type": "text", "required": True}] + self.common + self.types[ntype]["fields"]

    def _check_notes(self):
        for name, n in self.notes.items():
            path, ntype = n["path"], n["type"]
            if ntype not in self.types:
                self.error(path, f"type {ntype!r} is not in types.md")
                continue
            if n["fm"].get("type") != ntype:
                self.error(path, f"frontmatter 'type' must be {ntype!r} (the note's folder)")
            self._check_fields(path, self.note_fields(ntype), n["fm"])
            titles = re.findall(r"^## +(.+?)\s*$", n["body"], re.M)
            for s in self.types[ntype]["sections"]:
                if s not in titles:
                    self.error(path, f"missing section '## {s}'")
            if not re.search(r"^# +\S", n["body"], re.M):
                self.error(path, "missing the '# ...' title after the frontmatter")

    def _check_collections(self):
        for name, c in self.collections.items():
            seen = set()
            for i, r in enumerate(c["records"]):
                where = f"{self._rel(c['data'])}[{i}]"
                k = r.get(c["key"])
                if k in seen:
                    self.errors.append(f"{where}: duplicate key {k!r}")
                seen.add(k)
                before = len(self.errors)
                self._check_fields(c["data"], c["fields"], r)
                # prefix the record index to the new messages
                self.errors[before:] = [e.replace(self._rel(c["data"]) + ":", where + ":", 1) for e in self.errors[before:]]

    def targets(self):
        """Everything a [[...]] link can point to: note names and collection:key."""
        t = set(self.notes)
        for name, c in self.collections.items():
            t |= {f"{name}:{r.get(c['key'])}" for r in c["records"]}
        return t

    def outgoing_links(self):
        """source -> set(targets). Source: a note name, or collection:key for records."""
        out = {}
        for name, n in self.notes.items():
            text = n["body"] + "\n" + json.dumps(n["fm"], ensure_ascii=False)
            out[name] = set(LINK_RE.findall(text))
        for col, c in self.collections.items():
            for r in c["records"]:
                src = f"{col}:{r.get(c['key'])}"
                out[src] = set(LINK_RE.findall(json.dumps(r, ensure_ascii=False)))
                for f in c["fields"]:
                    m = TYPE_RE.match(f["type"].replace(" ", ""))
                    target_col = m.group(2) if m and m.group(1) == "ref" else None
                    if m and m.group(1) == "list" and m.group(2).startswith("ref("):
                        target_col = m.group(2)[4:-1]
                    if target_col and r.get(f["name"]) is not None:
                        vals = r[f["name"]] if isinstance(r[f["name"]], list) else [r[f["name"]]]
                        out[src] |= {f"{target_col}:{v}" for v in vals}
        return out

    def _check_links(self):
        targets = self.targets()
        out = self.outgoing_links()
        incoming = {t: set() for t in targets}
        for src, dests in out.items():
            for d in dests:
                if d not in targets:
                    where = self.notes[src]["path"] if src in self.notes else self.root / "data" / (src.split(":")[0] + ".json")
                    self.error(where, f"broken link [[{d}]]" + (f" (in {src})" if src not in self.notes else ""))
                elif d != src:
                    incoming[d].add(src)
        for name, n in self.notes.items():
            if not incoming.get(name) and not out.get(name):
                self.warning(n["path"], "orphan note: no links to or from another note or record")

    # ----- index -----

    def index_block(self):
        lines = [START, "<!-- Generated by brain.py index. Do not edit by hand. -->", ""]
        for ntype in self.types:
            notes = sorted(n for n, d in self.notes.items() if d["type"] == ntype)
            lines.append(f"### {ntype} ({len(notes)})")
            lines.append("")
            if not notes:
                lines.append("_No notes._")
            for n in notes:
                fm = self.notes[n]["fm"]
                status = f" `{fm['status']}`" if isinstance(fm.get("status"), str) else ""
                lines.append(f"- [[{n}]]{status}: {fm.get('summary', '')}")
            lines.append("")
        lines.append(f"### Collections ({len(self.collections)})")
        lines.append("")
        if not self.collections:
            lines.append("_No collections._")
        for name, c in sorted(self.collections.items()):
            lines.append(f"- `data/{name}.json` ({len(c['records'])} records, schema in `schemas/{name}.md`): {c['description']}")
        lines += ["", END]
        return "\n".join(lines)

    def _index_parts(self):
        path = self.root / "index.md"
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        return path, text, text.find(START), text.find(END)

    def _check_index(self):
        path, text, i, j = self._index_parts()
        if not text:
            self.error(path, "index.md does not exist")
        elif i < 0 or j < 0:
            self.error(path, f"missing the {START} and {END} markers")
        elif text[i:j + len(END)] != self.index_block():
            self.error(path, "index is out of date: run brain.py index")

    def write_index(self, quiet=False):
        path, text, i, j = self._index_parts()
        if i < 0 or j < 0:
            sys.exit(f"{path}: missing the {START} and {END} markers")
        new = text[:i] + self.index_block() + text[j + len(END):]
        if new != text:
            path.write_text(new, encoding="utf-8")
            if not quiet:
                print(f"{self._rel(path)} updated")
        elif not quiet:
            print(f"{self._rel(path)} already up to date")

    # ----- new note -----

    def new_note(self, ntype, name, summary=None):
        if ntype not in self.types:
            sys.exit(f"type {ntype!r} is not in types.md; types: {', '.join(self.types)}")
        if not NAME_RE.match(name):
            sys.exit(f"name {name!r} does not match the pattern (lowercase ASCII letters, digits and hyphens)")
        if name in self.notes:
            sys.exit(f"note {name!r} already exists: {self._rel(self.notes[name]['path'])}")
        values = {"type": ntype, "summary": summary or "", "created": dt.date.today().isoformat()}
        lines = ["---"]
        for f in self.note_fields(ntype):
            if f["required"] or f["name"] in values:
                lines.append(f"{f['name']}: {values.get(f['name'], '')}".rstrip())
        lines += ["---", f"# {name.replace('-', ' ').capitalize()}", ""]
        for s in self.types[ntype]["sections"]:
            lines += [f"## {s}", ""]
        path = self.root / "notes" / ntype / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines), encoding="utf-8")
        print(f"{self._rel(path)} created: fill in the empty fields and sections, then run brain.py index")


def init(target):
    root = Path(target)
    if (root / "types.md").exists():
        sys.exit(f"{root} already has a brain")
    for sub in ("notes", "schemas", "data"):
        (root / sub).mkdir(parents=True, exist_ok=True)
        if not any((root / sub).iterdir()):
            (root / sub / ".gitkeep").touch()
    for f in ("index.md", "types.md"):
        if not (root / f).exists():
            shutil.copyfile(TEMPLATES / f, root / f)
    b = Brain(root)
    b.load()
    b.write_index(quiet=True)
    print(f"brain created in {root}: describe what belongs in it in the Scope section of index.md")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", help="brain folder (default: nearest brain/ upwards from here)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    sub.add_parser("check")
    sub.add_parser("index")
    sub.add_parser("types")
    p_new = sub.add_parser("new")
    p_new.add_argument("type")
    p_new.add_argument("name")
    p_new.add_argument("--summary")
    p_links = sub.add_parser("links")
    p_links.add_argument("target")
    args = ap.parse_args()

    if args.cmd == "init":
        init(args.root or "brain")
        return

    root = args.root or find_root()
    if root is None:
        sys.exit("no brain/ with a types.md here or in a parent folder (create one with: brain.py init)")
    b = Brain(root)
    b.load()

    if args.cmd == "index":
        if b.errors:
            print("\n".join("ERROR " + e for e in b.errors))
            sys.exit(1)
        b.write_index()
    elif args.cmd == "check":
        b.check()
        for w in b.warnings:
            print("WARNING " + w)
        for e in b.errors:
            print("ERROR " + e)
        print(f"{len(b.notes)} notes, {len(b.collections)} collections, "
              f"{sum(len(c['records']) for c in b.collections.values())} records: "
              f"{len(b.errors)} errors, {len(b.warnings)} warnings")
        sys.exit(1 if b.errors else 0)
    elif args.cmd == "new":
        b.new_note(args.type, args.name, args.summary)
    elif args.cmd == "types":
        for name, t in b.types.items():
            req = [f["name"] for f in b.common + t["fields"] if f["required"]]
            print(f"note {name}: {t['description']}\n  required: {', '.join(req)}"
                  + (f"\n  sections: {', '.join(t['sections'])}" if t["sections"] else ""))
        for name, c in b.collections.items():
            print(f"collection {name} (key {c['key']}, {len(c['records'])} records): {c['description']}")
    elif args.cmd == "links":
        target = args.target.strip("[]")
        if target not in b.targets():
            sys.exit(f"{target!r} is neither a note nor a record")
        out = b.outgoing_links()
        print("links to:", ", ".join(sorted(out.get(target, ()))) or "(nothing)")
        inc = sorted(s for s, d in out.items() if target in d and s != target)
        print("linked from:", ", ".join(inc) or "(nothing)")


if __name__ == "__main__":
    main()
