# chinamed-agent-skills

Agent skills for ChinaMed medical travel services. Compatible with Claude Code, Cursor, Copilot, and 40+ AI coding agents via `npx skills`.

## Skills

### medical-record-translator

Structure-preserving translation of medical records, lab reports, discharge summaries, and prescriptions. Chinese-first, original-preserving, and doctor-readable. Supports both text PDFs and scanned PDFs with vision-capable model routing. Outputs constrained Markdown with optional PDF export.

### hospital-recommendation-report

Generate premium English hospital recommendation reports for medical travel to China. Produces a self-contained deliverable with exactly 3 recommended hospitals, specialist-direction guidance, cost/logistics advice, evidence notes, and PDF export. Bundles Fudan rankings baseline and specialty mapping.

### china-medical-journey-assistant

Initial consultation and hospital shortlisting for international patients considering treatment in China. Provides evidence-aware answers for clinical routing, visa eligibility, and travel planning. Not for paid reports or definitive medical advice.

## Install

Install all skills:

```bash
npx skills add chinamed/chinamed-agent-skills
```

Install a specific skill:

```bash
npx skills add chinamed/chinamed-agent-skills --skill medical-record-translator
npx skills add chinamed/chinamed-agent-skills --skill hospital-recommendation-report
npx skills add chinamed/chinamed-agent-skills --skill china-medical-journey-assistant
```

Global install (Claude Code only):

```bash
npx skills add chinamed/chinamed-agent-skills -a claude-code -g
```

## Requirements

- **medical-record-translator**: Python 3 with `markdown`, `weasyprint`, `pypdf` (see `skills/medical-record-translator/scripts/requirements-render.txt`)
- **hospital-recommendation-report**: Python 3 with `reportlab` (for PDF export)

## License

MIT
