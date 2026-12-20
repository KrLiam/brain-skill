"""Run with: python3 -I -m unittest discover -s tests"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "skills" / "brain" / "brain.py"


def run(cwd, *args):
    return subprocess.run([sys.executable, "-I", str(TOOL), *args], cwd=cwd, capture_output=True, text=True)


class BrainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        r = run(self.dir, "init")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.brain = self.dir / "brain"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        p = self.brain / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def test_init_is_valid(self):
        r = run(self.dir, "check")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("0 notes", r.stdout)
        self.assertNotEqual(run(self.dir, "init").returncode, 0)

    def test_finds_root_from_subfolder(self):
        sub = self.dir / "a" / "b"
        sub.mkdir(parents=True)
        self.assertEqual(run(sub, "check").returncode, 0)

    def test_new_note_needs_filling(self):
        r = run(self.dir, "new", "decision", "use-postgres", "--summary", "We use Postgres.")
        self.assertEqual(r.returncode, 0, r.stderr)
        text = (self.brain / "notes/decision/use-postgres.md").read_text()
        self.assertIn("## Consequences", text)
        r = run(self.dir, "check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("required field missing: status", r.stdout)
        self.assertNotEqual(run(self.dir, "new", "decision", "use-postgres").returncode, 0)
        self.assertNotEqual(run(self.dir, "new", "nope", "x").returncode, 0)

    def test_notes_collections_and_links(self):
        self.write("notes/fact/api-limit.md",
                   "---\ntype: fact\nsummary: The API allows 10 requests per second.\ncreated: 2026-01-01\n"
                   "confidence: high\nsources: [https://example.org/docs]\n---\n# API limit\n\n"
                   "See [[competitors:acme]].\n\n## Evidence\nTested.\n")
        self.write("schemas/competitors.md",
                   "---\ncollection: competitors\nkey: id\ndescription: Vendors.\n---\n"
                   "| Field | Type | Required | Description |\n|---|---|---|---|\n"
                   "| id | text | yes | |\n| parent | ref(competitors) | no | |\n| fact | note(fact) | no | |\n")
        self.write("data/competitors.json", json.dumps([
            {"id": "acme", "fact": "[[api-limit]]"},
            {"id": "acme-sub", "parent": "acme"},
        ]))
        r = run(self.dir, "check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("index is out of date", r.stdout)
        self.assertEqual(run(self.dir, "index").returncode, 0)
        r = run(self.dir, "check")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("1 notes, 1 collections, 2 records: 0 errors, 0 warnings", r.stdout)
        r = run(self.dir, "links", "acme")
        self.assertNotEqual(r.returncode, 0)
        r = run(self.dir, "links", "competitors:acme")
        self.assertIn("linked from: api-limit, competitors:acme-sub", r.stdout)
        index = (self.brain / "index.md").read_text()
        self.assertIn("- [[api-limit]]: The API allows 10 requests per second.", index)

    def test_errors(self):
        self.write("notes/fact/Bad_Name.md", "---\ntype: decision\nsummary: x\ncreated: 2026-13-01\n"
                   "confidence: maybe\nextra: 1\n---\nno title [[missing]]\n")
        self.write("data/orphans.json", "[]")
        run(self.dir, "index")
        out = run(self.dir, "check").stdout
        for msg in ("does not match the pattern", "frontmatter 'type' must be 'fact'",
                    "is not a YYYY-MM-DD date", "'maybe' not in", "field not in the schema: extra",
                    "missing section '## Evidence'", "missing the '# ...' title",
                    "broken link [[missing]]", "collection without a schema"):
            self.assertIn(msg, out)


if __name__ == "__main__":
    unittest.main()
