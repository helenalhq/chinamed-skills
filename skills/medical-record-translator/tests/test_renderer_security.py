"""Synthetic regression tests; no real medical information or network calls."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('render_translation', ROOT / 'scripts/render_translation.py')
renderer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(renderer)


class RenderSecurityTests(unittest.TestCase):
    def test_reject_resource_markup(self):
        for markup in (
            '<img src="https://example.invalid/pixel.png">',
            '![image](http://127.0.0.1/example)',
            '<img src="file:///nonexistent/example.png">',
            '<img src="data:image/png;base64,AA==">',
            '<img src="../../example.png">',
            '<style>body { background: url(https://example.invalid/img) }</style>',
            '<svg><image href="https://example.invalid/image" /></svg>',
            '<iframe src="https://example.invalid/frame"></iframe>',
            '<link rel="stylesheet" href="https://example.invalid/theme.css">',
        ):
            with self.subTest(markup=markup):
                with self.assertRaises(ValueError):
                    renderer.render_markdown_fragment(markup)

    def test_safe_table_and_no_resource_attributes(self):
        markup = '<table><tr><th colspan="2">中文</th></tr><tr><td rowspan="2" style="background:url(https://example.invalid)" onclick="placeholder()">A &amp; B</td><td><mark>English</mark></td></tr><tr><td>End</td></tr></table>'
        result = renderer.render_markdown_fragment(markup)
        self.assertIn('colspan="2"', result)
        self.assertIn('rowspan="2"', result)
        self.assertIn('A &amp; B', result)
        self.assertIn('<mark>English</mark>', result)
        self.assertNotIn('style=', result)
        self.assertNotIn('onclick=', result)
        self.assertNotIn('example.invalid', result)

    def test_unbounded_span_is_rejected(self):
        with self.assertRaises(ValueError):
            renderer.render_markdown_fragment('<table><tr><td colspan="99999">bad</td></tr></table>')

    def test_no_implicit_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'synthetic.md'
            source.write_text('# Fictional sample', encoding='utf-8')
            with self.assertRaises(ValueError):
                renderer.render_markdown_to_pdf(source)
            self.assertFalse((source.parent / 'translation.pdf').exists())

    def test_does_not_overwrite_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'synthetic.md'
            source.write_text('# Fictional sample', encoding='utf-8')
            target = source.parent / 'translation.pdf'
            target.write_bytes(b'protected synthetic sentinel')
            with self.assertRaises(FileExistsError):
                renderer.render_markdown_to_pdf(source, output_dir=Path(directory))
            self.assertEqual(target.read_bytes(), b'protected synthetic sentinel')

    def test_does_not_follow_destination_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source = path / 'synthetic.md'
            source.write_text('# Fictional sample', encoding='utf-8')
            sentinel = path / 'outside.synthetic'
            sentinel.write_bytes(b'protected synthetic sentinel')
            target = source.parent / 'translation.pdf'
            target.symlink_to(sentinel)
            with self.assertRaises(FileExistsError):
                renderer.render_markdown_to_pdf(source, output_dir=path)
            self.assertEqual(sentinel.read_bytes(), b'protected synthetic sentinel')
            self.assertTrue(target.is_symlink())

    def test_reject_intermediate_output_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'synthetic.md'
            source.write_text('# Fictional sample', encoding='utf-8')
            real = root / 'real'
            real.mkdir(mode=0o700)
            (real / 'private').mkdir(mode=0o700)
            (root / 'redirect').symlink_to(real, target_is_directory=True)
            with self.assertRaises((ValueError, OSError)):
                renderer.render_markdown_to_pdf(source, output_dir=root / 'redirect' / 'private')
            self.assertFalse((real / 'private' / 'translation.pdf').exists())

    def test_reject_nonprivate_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'synthetic.md'
            source.write_text('# Fictional sample', encoding='utf-8')
            public = root / 'public'
            public.mkdir(mode=0o755)
            with self.assertRaises(ValueError):
                renderer.render_markdown_to_pdf(source, output_dir=public)
            self.assertFalse((public / 'translation.pdf').exists())

    def test_reject_destination_not_yet_created(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'synthetic.md'
            source.write_text('# Fictional sample', encoding='utf-8')
            with self.assertRaises(FileNotFoundError):
                renderer.render_markdown_to_pdf(source, output_dir=root / 'not-created')
            self.assertFalse((root / 'not-created').exists())

    def test_fetcher_denies_all_schemes(self):
        from weasyprint.urls import FatalURLFetchingError
        for url in ('https://example.invalid/resource', 'http://127.0.0.1/example',
                    'file:///nonexistent/example', 'data:image/png;base64,AA==', 'relative.img'):
            with self.subTest(url=url), self.assertRaises(FatalURLFetchingError):
                renderer.deny_resource_fetch(url)

    def test_fetcher_is_wired_into_actual_renderer(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'synthetic.md'
            source.write_text('# Fictional sample', encoding='utf-8')
            # Deliberately replace the trusted bundled stylesheet in this isolated test only.
            with patch.object(renderer, 'CSS_PATH', root / 'synthetic.css'):
                (root / 'synthetic.css').write_text('body { background-image: url(https://example.invalid/test.png); }', encoding='utf-8')
                with self.assertRaises(ValueError):
                    renderer.render_markdown_to_pdf(source, output_dir=root)
            self.assertFalse((root / 'translation.pdf').exists())

    def test_reject_large_input_before_markdown_processing(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source = path / 'synthetic.md'
            source.write_bytes(b'A' * (1_000_001))
            with patch.object(renderer, 'build_html_document', side_effect=AssertionError('large input reached renderer')):
                with self.assertRaises(ValueError):
                    renderer.render_markdown_to_pdf(source, output_dir=path)

    def test_normal_pdf_export_and_privacy(self):
        from pypdf import PdfReader
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            result = renderer.render_markdown_to_pdf(ROOT / 'examples/sample_translation.md', output_dir=path, language='zh-CN')
            self.assertTrue(result.read_bytes().startswith(b'%PDF'))
            self.assertEqual(result.stat().st_mode & 0o777, 0o600)
            text = '\n'.join(p.extract_text() or '' for p in PdfReader(result).pages)
            for expected in ('P1-B2', 'P1-B3', 'Penicillin allergy', '[低置信度]', 'Page 1 /'):
                self.assertIn(expected, text)
            self.assertNotIn('sample_translation.md', text)

    def test_old_renderer_dependencies_are_refused(self):
        from importlib import metadata
        actual_version = metadata.version
        def outdated(name):
            return '62.3' if name.lower() == 'weasyprint' else actual_version(name)
        with patch('importlib.metadata.version', side_effect=outdated):
            with self.assertRaises(RuntimeError):
                renderer.load_weasyprint_html()

    def test_old_checker_dependency_is_refused(self):
        from importlib import metadata
        checker_spec = importlib.util.spec_from_file_location('check_rendered_pdf', ROOT / 'scripts/check_rendered_pdf.py')
        checker = importlib.util.module_from_spec(checker_spec)
        checker_spec.loader.exec_module(checker)
        real_version = metadata.version
        def outdated(name):
            return '5.4.0' if name.lower() == 'pypdf' else real_version(name)
        with patch('importlib.metadata.version', side_effect=outdated):
            with self.assertRaises(RuntimeError):
                checker.extract_pdf_text(Path('/nonexistent/synthetic.pdf'))

    def test_default_output_name_is_independent_of_sensitive_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'fictional-patient-name.md'
            source.write_text('# Fictional sample', encoding='utf-8')
            result = renderer.render_markdown_to_pdf(source, output_dir=root, language='en')
            self.assertEqual(result.name, 'translation.pdf')

    def test_language_selection_metadata(self):
        html = renderer.build_html_document('## Sample', 'Sample', 'synthetic.md', language='en')
        self.assertIn('<html lang="en">', html)
        self.assertNotIn('synthetic.md', html)


if __name__ == '__main__':
    unittest.main()
