# Agentic Science Skills

Reusable Codex/Claude-compatible skills for scientific literature workflows.

## Skills

### Literature document parser

Path: `literature-document-parser/`

Extracts page-addressable scientific PDF text with multi-column reading order, tables, formulas, figure locations, OCR fallback, and evidence-linked JSON.

### Literature translation reviewer

Path: `literature-translation-reviewer/`

Produces bilingual paragraph alignments with a persistent glossary and checks for protected numbers, units, formulas, citations, negation, hedging, and limitations.

### Structured literature notes

Path: `structured-literature-notes/`

Builds section-aligned paper cards, section summaries, and reusable knowledge points with exact page/block evidence and numeric-support checks.

## Validation

Each skill contains a `SKILL.md`, executable scripts, reference documentation, and a reproducible self-test. Run a skill's `scripts/self_test.py` after installing its Python requirements.
