from __future__ import annotations

import argparse
import os
import re
import secrets
import stat
import sys
from html import escape
from html.parser import HTMLParser
from importlib import metadata
from pathlib import Path
from string import Template


SKILL_ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = SKILL_ROOT / "assets"
TEMPLATE_PATH = ASSETS_DIR / "translation_template.html"
CSS_PATH = ASSETS_DIR / "translation_print.css"
REQUIREMENTS_PATH = Path(__file__).resolve().parent / "requirements-render.txt"
MAX_MARKDOWN_BYTES = 1_000_000
MAX_HTML_CHARS = 4_000_000
MAX_TAGS = 20_000
MAX_DEPTH = 32
SAFE_TAGS = frozenset({
    "h1", "h2", "h3", "h4", "h5", "h6", "p", "div", "span", "br", "hr",
    "strong", "b", "em", "i", "u", "s", "mark", "small", "sub", "sup",
    "ul", "ol", "li", "blockquote", "pre", "code", "dl", "dt", "dd",
    "table", "caption", "thead", "tbody", "tfoot", "tr", "th", "td",
})
VOID_TAGS = frozenset({"br", "hr"})


def dependency_error(package_name: str) -> RuntimeError:
    return RuntimeError(
        f"{package_name} is required for Markdown-to-PDF export. "
        "Install the pinned renderer dependencies in an isolated environment before processing medical documents."
    )


def require_tested_package(name: str, expected: str) -> None:
    try:
        installed = metadata.version(name)
    except metadata.PackageNotFoundError as exc:
        raise dependency_error(name) from exc
    if installed != expected:
        raise RuntimeError(f"{name} must match the tested security release ({expected}); install the current pinned dependencies separately.")


def load_weasyprint_html():
    require_tested_package("weasyprint", "70.0")
    require_tested_package("pydyf", "0.13.0")
    require_tested_package("Pillow", "13.0.0")
    try:
        from weasyprint import HTML
    except ImportError as exc:
        raise dependency_error("WeasyPrint") from exc
    return HTML


def load_markdown_renderer():
    require_tested_package("Markdown", "3.11.5")
    try:
        import markdown as markdown_package
    except ImportError as exc:
        raise dependency_error("Markdown") from exc
    return markdown_package.markdown


class SafeStructure(HTMLParser):
    """Reserialize an allowlisted structure; no input markup/attributes are copied verbatim."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.stack: list[tuple[str, str]] = []
        self.tags = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # A textual link label can carry clinical information. Keep it as inert text.
        output_tag = "span" if tag == "a" else tag
        if output_tag not in SAFE_TAGS:
            raise ValueError("Unsupported markup in translation; use only text and safe structural elements.")
        self.tags += 1
        if self.tags > MAX_TAGS or len(self.stack) >= MAX_DEPTH:
            raise ValueError("Translation has too many or too deeply nested structural elements.")
        if tag == "table" and any(open_tag == "table" for open_tag, _ in self.stack):
            raise ValueError("Nested tables are not supported by the safe renderer.")
        safe_attrs: list[str] = []
        permitted = {"colspan", "rowspan"} if tag in {"td", "th"} else ({"start"} if tag == "ol" else set())
        seen: set[str] = set()
        for name, value in attrs:
            if name not in permitted:
                continue  # URLs, CSS, events, IDs, and all other attributes are discarded.
            upper = 100 if name in {"colspan", "rowspan"} else 10_000
            if name in seen or not value or not re.fullmatch(r"[0-9]{1,5}", value) or not 1 <= int(value) <= upper:
                raise ValueError("Invalid or excessive table span/list number.")
            seen.add(name)
            safe_attrs.append(f' {name}="{int(value)}"')
        self.parts.append(f"<{output_tag}{''.join(safe_attrs)}>")
        if tag not in VOID_TAGS:
            self.stack.append((tag, output_tag))

    def handle_endtag(self, tag: str) -> None:
        if not self.stack or self.stack[-1][0] != tag:
            raise ValueError("Malformed translation markup; close each structural element explicitly.")
        _, output_tag = self.stack.pop()
        self.parts.append(f"</{output_tag}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        self.parts.append(escape(data, quote=False))

    def handle_comment(self, data: str) -> None:
        # Comments are invisible in the review copy and must not contain hidden instructions.
        raise ValueError("Comments are not supported in translation markup.")

    def handle_decl(self, decl: str) -> None:
        raise ValueError("Declarations are not supported in translation markup.")

    def handle_pi(self, data: str) -> None:
        raise ValueError("Processing instructions are not supported in translation markup.")

    def unknown_decl(self, data: str) -> None:
        raise ValueError("Unsupported declaration in translation markup.")

    def finish(self) -> str:
        self.close()
        if self.stack:
            raise ValueError("Unclosed translation markup; review the source structure.")
        return "".join(self.parts)


def render_markdown_fragment(markdown_text: str) -> str:
    if len(markdown_text.encode("utf-8")) > MAX_MARKDOWN_BYTES:
        raise ValueError("Translation exceeds the 1 MB input limit; split it at source document boundaries.")
    markup = load_markdown_renderer()(
        markdown_text,
        extensions=["sane_lists", "tables"],
        output_format="html5",
    )
    if len(markup) > MAX_HTML_CHARS:
        raise ValueError("Translation markup exceeds the output limit.")
    parser = SafeStructure()
    parser.feed(markup)
    return parser.finish()


def extract_document_title(markdown_text: str, fallback: str) -> str:
    match = re.search(r"^#\s+(.+)$", markdown_text, flags=re.MULTILINE)
    if match:
        return match.group(1).strip()
    return fallback


def build_html_document(markdown_text: str, document_title: str, source_name: str = "", *, language: str = "und") -> str:
    # source_name is retained for callers using the old signature; never include the local filename.
    if not re.fullmatch(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8}){0,4}", language):
        raise ValueError("Language must be a simple BCP 47 language tag (for example en or zh-CN).")
    template = Template(TEMPLATE_PATH.read_text(encoding="utf-8"))
    css_text = CSS_PATH.read_text(encoding="utf-8")
    body_html = render_markdown_fragment(markdown_text)
    return template.substitute(
        document_title=escape(document_title),
        language=escape(language),
        css_text=css_text,
        body_html=body_html,
    )


def read_bounded_markdown(path: Path) -> str:
    if path.suffix.lower() not in {".md", ".markdown"}:
        raise ValueError("Select an explicit Markdown translation file.")
    # Do not follow a final symlink or block on a special file supplied in its place.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        st = os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_MARKDOWN_BYTES:
            raise ValueError("Use a regular Markdown file of at most 1 MB.")
        raw = stream.read(MAX_MARKDOWN_BYTES + 1)
    if len(raw) > MAX_MARKDOWN_BYTES:
        raise ValueError("Translation exceeds the 1 MB input limit.")
    return raw.decode("utf-8")


def resolve_output_path(markdown_path: Path, output_dir: Path | None = None, output_path: Path | None = None) -> Path:
    if (output_dir is None) == (output_path is None):
        raise ValueError("Choose exactly one approved destination: --output-dir or --output.")
    target = output_path if output_path is not None else output_dir / "translation.pdf"
    if target.suffix.lower() != ".pdf" or not target.name or len(target.name.encode()) > 240:
        raise ValueError("Output must be a valid PDF filename.")
    if not all(ch.isalnum() or ch in " ._-" for ch in target.stem) or target.stem.strip(" .") == "":
        raise ValueError("Choose a neutral filename made of letters, numbers, spaces, dots, dashes or underscores.")
    if ".." in target.parts:
        raise ValueError("Use the approved directory without parent traversal.")
    # Keep the requested path for no-symlink component traversal, do not resolve away a redirect.
    return target.absolute()


def open_private_directory(path: Path) -> int:
    """Open an existing owned directory without following symlinks in any component."""
    if not path.is_absolute():
        raise ValueError("Use an explicit approved directory.")
    fd = os.open(path.anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for component in path.parts[1:]:
            if component == "..":
                raise ValueError("Parent traversal is not allowed.")
            next_fd = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("Output directory must already exist, be owned by this user, and have mode 0700.")
        return fd
    except BaseException:
        os.close(fd)
        raise


def write_new_pdf(dir_fd: int, filename: str, data: bytes) -> None:
    # Stage output in the private directory, link atomically into the final name. Existing
    # files or symlinks are never overwritten; failed writes leave no partial final PDF.
    temporary = ".translation-" + secrets.token_hex(16) + ".tmp"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dir_fd)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.link(temporary, filename, src_dir_fd=dir_fd, dst_dir_fd=dir_fd, follow_symlinks=False)
    finally:
        os.unlink(temporary, dir_fd=dir_fd)


def deny_resource_fetch(url: str, headers=None):
    # Fail closed for every scheme, including file:, data:, redirects and relative resources.
    from weasyprint.urls import FatalURLFetchingError
    raise FatalURLFetchingError("External and document-selected local resources are disabled.")


def render_markdown_to_pdf(
    markdown_path: Path,
    output_dir: Path | None = None,
    output_path: Path | None = None,
    *,
    language: str = "und",
) -> Path:
    target_path = resolve_output_path(markdown_path, output_dir=output_dir, output_path=output_path)
    dir_fd = open_private_directory(target_path.parent)
    try:
        markdown_text = read_bounded_markdown(markdown_path)
        document_title = extract_document_title(markdown_text, "Medical Record Translation")
        html_document = build_html_document(markdown_text, document_title, language=language)
        # Template and CSS are bundled. No document-selected resources can be resolved.
        html_class = load_weasyprint_html()
        from weasyprint.urls import FatalURLFetchingError
        try:
            html = html_class(string=html_document, url_fetcher=deny_resource_fetch)
            pdf_bytes = html.write_pdf(presentational_hints=False)
        except FatalURLFetchingError:
            raise ValueError("Blocked resource access during PDF rendering; no output was written.") from None
        write_new_pdf(dir_fd, target_path.name, pdf_bytes)
    finally:
        os.close(dir_fd)
    return target_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render an explicitly approved, local medical translation Markdown file to a private PDF.",
    )
    parser.add_argument("input_markdown", help="Path to the authorized translation Markdown file.")
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("--output-dir", help="User-approved directory for the new PDF.")
    destination.add_argument("--output", help="User-approved explicit PDF output path.")
    parser.add_argument("--language", required=True, help="User-selected translation language (such as zh-CN, en, ru).")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        render_markdown_to_pdf(
            Path(args.input_markdown),
            output_dir=Path(args.output_dir) if args.output_dir else None,
            output_path=Path(args.output) if args.output else None,
            language=args.language,
        )
    except RuntimeError:
        print("PDF export failed. Check the tested renderer dependencies and supported local environment.", file=sys.stderr)
        return 2
    except (ValueError, UnicodeError, OSError):
        # Do not disclose record text or identity-bearing file paths to logs.
        print("PDF export refused or failed. Check file type/size, safe markup, selected language, and approved new destination.", file=sys.stderr)
        return 1
    print("PDF export complete in approved destination.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
