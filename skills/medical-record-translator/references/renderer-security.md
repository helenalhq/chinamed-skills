# Renderer security and verification

The renderer deliberately accepts text-only Markdown and a small structural HTML subset. Every HTML token is rebuilt by an allowlist parser. External images, URLs as active links, CSS, SVG, embedded objects, comments and unknown markup are excluded. The Web renderer receives only the bundled inline stylesheet and sanitized structure; a fatal resource-denying fetcher provides defense in depth. It cannot read document-selected files or make network requests through the renderer's resource interface. This is not an OS sandbox; the operator must still use a restricted local process and enforce CPU/memory/time and filesystem isolation.

The default output name is independent of the source filename. Output uses an explicitly approved existing owned 0700 directory, no symlink components, no parent traversal, exclusive 0600 temporary file and atomic non-overwriting finalization. Original documents and any temporary translation source stay under the user's control. PDF checks are for newly generated files only, not arbitrary uploaded PDFs; they do not certify translation fidelity.

## Dependency review (2026-12-29)

- WeasyPrint 70.0 includes upstream fixes for CVE-2026-55073, GHSA-r543-q48m-4c9j and prior related issues: https://github.com/Kozea/WeasyPrint/releases/tag/v70.0
- pypdf 7.4.2 is newer than the 7.4.1 fix for recent decoded-stream memory issues: https://github.com/py-pdf/pypdf/security/advisories/GHSA-rvrg-hgq3-7xhv and https://pypi.org/project/pypdf/7.4.2/
- Markdown 3.11.5 and pydyf 0.13.0 were used for the synthetic tests.
- A dependency audit of the isolated environment reports transitive Pillow 13.0.0 CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9 (ImageMath integer division and modulo; no patched package release reported on the check date). The renderer does not accept document image resources or invoke ImageMath, blocking that document input path. No images/OCR are handled by this PDF export script. This does not establish that the entire dependency graph has no vulnerabilities. Recheck and upgrade when a fixed release is available; keep the restricted process boundary.

Runtime checks reject older or untested versions of the direct renderer and checker packages; update the pins and runtime version checks together after reviewing upstream fixes and rerunning the suite.

Only synthetic records were used. To run the security and layout smoke suite from this directory in an isolated virtual environment with the pinned dependencies and CJK fonts installed:

```bash
python3 -m unittest discover -s tests -v
```

The tests cover unsafe resource-bearing markup, safe merged table cells and markers, bounded input and output scope, file/symlink overwrite prevention, language selection and real PDF export. Never use real patient records for public test fixtures, logs or reports.
