"""Source-side regression checks for the public text-only skill package.

These checks are intentionally outside the published skill folder. They do not
assert that a host/model will obey prose or provide a security sandbox.
"""
import re
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1] / "skills" / "medical-record-translator"
EXPECTED_FILES = {
    "SKILL.md", "references/block-model.md", "references/output-contract.md",
    "references/quality-checklist.md", "examples/sample_translation.md",
}


class PublishedTextOnlyTests(unittest.TestCase):
    def test_package_inventory_is_only_intended_markdown(self):
        actual = {p.relative_to(SKILL).as_posix() for p in SKILL.rglob("*") if p.is_file()}
        self.assertEqual(EXPECTED_FILES, actual)
        self.assertFalse(any(p.is_symlink() for p in SKILL.rglob("*")))
        for p in SKILL.rglob("*.md"):
            self.assertEqual(p.stat().st_mode & 0o111, 0, f"Executable permission: {p.name}")

    def test_manifest_and_references_are_self_contained(self):
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = skill.split("---", 2)[1]
        description = re.search(r"^description:\s*(.+)$", frontmatter, re.M).group(1)
        self.assertIn("name: medical-record-translator", frontmatter)
        self.assertIn('allowed-tools: ""', frontmatter)
        self.assertIn("text", description)
        self.assertNotRegex(description.casefold(), r"\b(pdf|export|file processing|ocr)\b")
        references = set(re.findall(r"\]\(((?:references|examples)/[^)]+\.md)\)", skill))
        self.assertEqual(EXPECTED_FILES - {"SKILL.md"}, references)
        for name in references:
            self.assertTrue((SKILL / name).is_file())

    def test_documentation_does_not_advertise_or_embed_execution(self):
        for file in SKILL.rglob("*.md"):
            text = file.read_text(encoding="utf-8")
            with self.subTest(file=file.name):
                self.assertNotRegex(text, r"(?im)\b(?:scripts|assets)/|requirements-render|renderer-security|```(?:bash|sh|shell|python|html)\b")
                self.assertNotRegex(text, r"(?im)<\s*/?\s*(?:table|tr|th|td|mark|img|script|iframe|svg|style|link|object)\b")
                self.assertNotRegex(text, r"\]\((?:https?:|file:|data:)")
                for name in re.findall(r"\]\(([^)]+\.md)\)", text):
                    target = (file.parent / name).resolve()
                    self.assertTrue(target.is_relative_to(SKILL.resolve()))
                    self.assertTrue(target.is_file(), f"Unresolved relative reference: {name}")

    def test_scope_has_explicit_gate_and_plain_text_fallback(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8").casefold()
        for expected in ("explicit translation request", "user-selected target language",
                         "already available as text in this conversation", "attachment alone",
                         "no tools", "no file writes", "no external transfer", "no automatic ocr",
                         "pdf export is unavailable", "unreadable", "reference translation"):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

    def test_sample_retains_source_target_and_rows_without_active_content(self):
        example = (SKILL / "examples/sample_translation.md").read_text(encoding="utf-8")
        anchors = re.findall(r"^###\s+\[(P\d+-B\d+)\]", example, re.M)
        self.assertEqual(["P1-B1", "P1-B2", "P1-B3"], anchors)
        self.assertIn("Fictional", example)
        self.assertIn("Penicillin allergy", example)
        self.assertIn("青霉素过敏", example)
        self.assertIn("0.25 mg", example)
        self.assertIn("[uncertain]", example)
        rows = [r for r in example.splitlines() if r.startswith("|")]
        self.assertEqual(4, len(rows))
        self.assertTrue(all(row.count("|") == 5 for row in rows))
        self.assertNotRegex(example, r"<[^>]+>")


if __name__ == "__main__":
    unittest.main()
