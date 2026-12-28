# chinamed-skills

Agent skills for ChinaMed medical travel services. Compatible with Claude Code, Cursor, Copilot, and 40+ AI coding agents via `npx skills`.

## For patients and families

### [China Medical Travel & Health Checkups | Medora](skills/medora-china-care-inquiry/SKILL.md)

Install identifier: `medora-china-care-inquiry`.

Planning a checkup in China, asking about hospital costs, or helping a family member without recent medical reports? Prepare a short, editable message in your language. You review it and contact Medora China yourself. The first coordination inquiry is free. This skill cannot provide a diagnosis, send a message, book care, or make a payment.

```bash
npx skills add helenalhq/chinamed-skills --skill medora-china-care-inquiry
```

Try asking your assistant in your own words.

- [English](https://www.medorachina.com/contact) · “Help me ask how to arrange a checkup for my father in Guangzhou. We have no reports yet.”
- [Русский](https://www.medorachina.com/contact/ru) · «Помоги спросить, что нужно для предварительной оценки стоимости обследования в Китае».
- [中文](https://www.medorachina.com/contact/zh) · “想帮家人咨询来华就医，还没有病历。帮我写一段简短的咨询。”

Keep names, contact information and records out of the prompt. Enter contact details only on the official site when ready.

### [China Medical Journey Assistant](skills/china-medical-journey-assistant/SKILL.md)

Use for information about medical travel to China, hospital options and rankings, specialty context, general health checkups, entry rules and travel planning. It is an exploratory aid, not medical advice or a formal hospital recommendation report. For an explicit request to contact a hospital, ask for an estimate, or arrange a checkup, it offers the optional draft-only inquiry skill above. No automatic submission.

```bash
npx skills add helenalhq/chinamed-skills --skill china-medical-journey-assistant
```

## Other skills

### medical-record-translator

Structure-preserving translation of medical records, lab reports, discharge summaries, and prescriptions. Chinese-first, original-preserving, and doctor-readable. Supports both text PDFs and scanned PDFs with vision-capable model routing. Outputs constrained Markdown with optional PDF export.

### hospital-recommendation-report

Generate premium English hospital recommendation reports for medical travel to China. Produces a self-contained deliverable with exactly 3 recommended hospitals, specialist-direction guidance, cost/logistics advice, evidence notes, and PDF export. Bundles Fudan rankings baseline and specialty mapping.

## Install

Install all skills:

```bash
npx skills add helenalhq/chinamed-skills
```

Install a specific skill:

```bash
npx skills add helenalhq/chinamed-skills --skill medical-record-translator
npx skills add helenalhq/chinamed-skills --skill hospital-recommendation-report
npx skills add helenalhq/chinamed-skills --skill china-medical-journey-assistant
```

Global install (Claude Code only):

```bash
npx skills add helenalhq/chinamed-skills -a claude-code -g
```

## Requirements

- **medical-record-translator**: Python 3 with `markdown`, `weasyprint`, `pypdf` (see `skills/medical-record-translator/scripts/requirements-render.txt`)
- **hospital-recommendation-report**: Python 3 with `reportlab` (for PDF export)

## License

MIT
