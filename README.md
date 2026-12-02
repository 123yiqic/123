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

### Nanopublication claims

Path: `nanopublication-claims/`

Converts scientific paragraphs into atomic assertions with exact source evidence and exports normalized JSON, JSON-LD, and Turtle.

### Literature knowledge graph

Path: `literature-knowledge-graph/`

Builds a queryable, evidence-linked graph from two independent JATS/JSON papers while preserving separate source identifiers, paragraph positions, entity-alias decisions, and query evidence.

### Academic language polisher

Path: `academic-language-polisher/`

Produces complete sentence-aligned academic revisions with a persistent glossary, preserved claims and protected source tokens, and a traceable change log.

### Academic citation manager

Path: `academic-citation-manager/`

Audits citations and reference libraries, merges duplicate records, updates numbering, formats citations, and keeps the manuscript and bibliography synchronized.

### Introduction and related-work writer

Path: `introduction-related-work-writer/`

Builds evidence-linked background, comparison-axis related work, a cited research gap, and contributions mapped to the current paper.

### Methods and experiment writer

Path: `methods-experiment-writer/`

Builds reproducible methods and experimental setup sections from real code, configuration, logs, data descriptions, and manuscript evidence.

### LaTeX manuscript builder

Path: `latex-manuscript-builder/`

Edits, compiles, diagnoses, and verifies scientific LaTeX projects while delivering editable source, PDF previews, and compiler evidence.

## Validation

Each skill contains a `SKILL.md`, executable scripts, reference documentation, and a reproducible self-test. Run a skill's `scripts/self_test.py` after installing its Python requirements.
