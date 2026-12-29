import importlib.util
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "render_report.py"
SPEC = importlib.util.spec_from_file_location("renderer", SCRIPT)
renderer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(renderer)

def sample():
    return {
        "report_id": "synthetic-case", "created_at": "2026-01-01",
        "output_language": "en", "patient": {
            "country": "Example country", "condition_summary": "Fictional administrative inquiry",
        },
        "summary": {"top_takeaway": "Ask the hospital which department handles the inquiry."},
        "hospitals": [{"name_en": "Example Hospital", "name_zh": "示例医院", "city": "Example City",
                       "why_recommended": ["Fictional test option."]}],
        "evidence_notes": ["Synthetic example; not a medical recommendation."],
    }


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.out = self.root / "output"
        self.out.mkdir(mode=0o700)

    def test_no_forced_promotion(self):
        doc = renderer.build_markdown_report(sample())
        self.assertNotIn("ChinaMed Select", doc)
        self.assertNotIn("chinamed.cc", doc)
        self.assertIn("does not replace medical advice", doc)

    def test_traversal_and_non_basename_rejected(self):
        for value in ("../escape", str(self.root / "escape"), "../a", "a/b", r"a\b", "a%2fb", ".."):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    renderer.write_report_files(sample(), self.out, value, True)
        self.assertEqual([], list(self.out.iterdir()))
        self.assertFalse((self.root / "escape.md").exists())

    def test_existing_destination_is_never_overwritten(self):
        existing = self.out / "report.md"
        existing.write_text("sentinel")
        with self.assertRaises(FileExistsError):
            renderer.write_report_files(sample(), self.out, "report", True)
        self.assertEqual("sentinel", existing.read_text())

    def test_symlink_or_hardlink_destination_is_never_written(self):
        target = self.root / "target.md"
        target.write_text("sentinel")
        for name, link in (("symlink", lambda dst: dst.symlink_to(target)), ("hardlink", lambda dst: os.link(target, dst))):
            dest = self.out / f"{name}.md"
            link(dest)
            with self.assertRaises(FileExistsError):
                renderer.write_report_files(sample(), self.out, name, True)
            self.assertEqual("sentinel", target.read_text())

    def test_symlink_output_directory_rejected(self):
        link = self.root / "alias"
        link.symlink_to(self.out, target_is_directory=True)
        with self.assertRaises(OSError):
            renderer.write_report_files(sample(), link, "report", True)
        self.assertEqual([], list(self.out.iterdir()))

    def test_public_output_directory_rejected(self):
        self.out.chmod(0o755)
        with self.assertRaises(PermissionError):
            renderer.write_report_files(sample(), self.out, "report", True)
        self.assertEqual([], list(self.out.iterdir()))

    def test_unsupported_or_missing_language_does_not_silently_force_english(self):
        for value in (None, "ru"):
            payload = sample()
            payload["output_language"] = value
            with self.assertRaises(ValueError):
                renderer.write_report_files(payload, self.out, "report", True)
        self.assertEqual([], list(self.out.iterdir()))

    def test_markdown_untrusted_markup_is_literal(self):
        payload = sample()
        payload["summary"]["top_takeaway"] = "<img src='file:///synthetic'> ![x](https://example.invalid/a)\n# Another section"
        payload["patient"]["name"] = "DO-NOT-EXPORT"
        doc = renderer.build_markdown_report(payload)
        self.assertNotIn("<img", doc)
        self.assertNotIn("![x](", doc)
        self.assertNotIn("\n# Another section", doc)
        self.assertNotIn("DO-NOT-EXPORT", doc)

    def test_cli_report_id_is_metadata_not_output_path(self):
        payload = sample()
        payload["report_id"] = "../escape"
        path = self.root / "input.json"
        path.write_text(json.dumps(payload))
        result = subprocess.run([sys.executable, str(SCRIPT), str(path), "--output-dir", str(self.out), "--skip-pdf"], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.out / "hospital-report.md").is_file())
        self.assertFalse((self.root / "escape.md").exists())

    def test_pdf_preexisting_refuses_both_exports(self):
        existing = self.out / "report.pdf"
        existing.write_text("sentinel")
        with self.assertRaises(FileExistsError):
            renderer.write_report_files(sample(), self.out, "report", False)
        self.assertEqual("sentinel", existing.read_text())
        self.assertFalse((self.out / "report.md").exists())

    def test_pdf_old_dependency_refuses_both_exports(self):
        with patch.object(renderer, "version", return_value="4.4.10"):
            with self.assertRaises(RuntimeError):
                renderer.write_report_files(sample(), self.out, "report", False)
        self.assertEqual([], list(self.out.iterdir()))

    def test_pdf_input_markup_is_escaped_and_no_resource_resolution(self):
        payload = sample()
        payload["summary"]["top_takeaway"] = (
            "<img src='https://example.invalid/synthetic'> "
            "<img src='file:///synthetic-local-image'>"
        )
        from PIL import Image, ImageMath
        from reportlab.lib import utils
        # A synthetic probe; no actual image, network or crash payload is supplied.
        with (
            patch.object(utils, "rlUrlRead", side_effect=AssertionError("Network is not permitted")),
            patch.object(Image, "open", side_effect=AssertionError("Images are not permitted")),
            patch.object(ImageMath, "lambda_eval", side_effect=AssertionError("ImageMath is not permitted")),
            patch.object(ImageMath, "unsafe_eval", side_effect=AssertionError("ImageMath is not permitted")),
        ):
            md, pdf = renderer.write_report_files(payload, self.out, "report", False)
        self.assertNotIn("<img", md.read_text())
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))

    def test_real_markdown_and_pdf_are_private_and_neutral(self):
        md, pdf = renderer.write_report_files(sample(), self.out, "report", False)
        self.assertTrue(md.is_file())
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))
        self.assertEqual(md.stat().st_mode & 0o777, 0o600)
        self.assertEqual(pdf.stat().st_mode & 0o777, 0o600)
        self.assertIn("Example Hospital", md.read_text())
        self.assertNotIn("ChinaMed Select", md.read_text())
        self.assertNotIn(b"chinamed.cc", pdf.read_bytes())

if __name__ == "__main__":
    unittest.main()
