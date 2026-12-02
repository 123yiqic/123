---
name: structured-literature-notes
description: Convert a real scientific paper into section-aligned, evidence-linked paper cards, section notes, and reusable knowledge points. Use for literature summaries, structured reading notes, paper cards, evidence extraction, or searchable research notes; do not use when the user only wants a generic abstract-level synopsis.
metadata:
  version: "1.0.2"
  entrypoint: "scripts/build_notes.py"
---

# Structured Literature Notes

Create notes that preserve the paper's own section order and argument structure. Candidate sentences from the scripts are retrieval aids, not finished claims.

## Workflow

1. Read `/input/case.json` and `/input/task.md`. Record the paper scope, requested note fields, target language, and original output contract.
2. Build paper structure and candidate evidence:

   ```bash
   python3 /skills/weekly-skill/scripts/build_notes.py /input/case.json \
     --case /input/case.json --task /input/task.md --output /app/output
   ```

   Use `--password`, `--ocr force`, or `--max-pages` only when required by the actual document.
3. Inspect `/app/output/paper_structure.json`, `/app/output/note_candidates.json`, `/app/output/note_work.json`, and `/app/output/notes.md`. Follow the paper's section order; do not force it into a generic template.
4. Complete `paper_card` in `note_work.json` with these fields: title, research question, data, methods, main findings, limitations, and conclusions. Record methods conditions, data boundaries, and claim qualifiers rather than only high-level topics.
5. Complete every section note. A section summary should explain the role that section plays in the paper's argument and preserve transitions to the next section. References or acknowledgments may use `status: excluded`.
6. Answer every task question in the work file's `questions` array. Mark supported answers `answered` with block evidence; use `not_reported`, `cannot_determine`, or `conflicting_evidence` instead of guessing.

   Only explicit `question`/`questions`/`query` values and interrogative task text are questions. Numbered workflow instructions are requirements, not questions. If `questions` is empty, do not invent one merely because the task contains numbered steps.
7. Create concise `knowledge_points` for concepts, variables, methods, findings, limitations, and conclusions. Each statement must cite one or more exact `block_id` values. A numeric value in a note must occur in a cited source block.
8. For a long paper, apply batches rather than editing the whole work file:

   ```bash
   python3 /skills/weekly-skill/scripts/apply_notes.py \
     --work /app/output/note_work.json --patch note-batch-01.json
   ```

9. Finalize and validate:

   ```bash
   python3 /skills/weekly-skill/scripts/finalize_notes.py \
     --case /input/case.json --output /app/output
   ```

10. Fix validation errors and rerun. Warnings produce `partial` and must remain visible.

Before finalizing, reread the complete card and every section in paper order. Check that each section's role and transition is represented, every requested field is either supported or explicitly unresolved, and no instruction-only item was converted into a fabricated answer.

## Evidence Rules

- Cite a block ID and page/bbox for each key claim; include an exact short quote when wording or scope matters.
- Prefer a block from the same section for section summaries. Cross-section evidence is valid only when the note explicitly explains the connection.
- Do not cite the abstract for a detailed experimental condition that only the methods section reports.
- Preserve reported numbers, units, variable definitions, direction of association, and limitations.
- Distinguish “the paper reports” from “the note infers.” Put inferred synthesis in a separate point with `status: partial` and explicit rationale.
- If a requested field is absent, set `status: not_reported` and record which sections were inspected in `boundary`.
- If the paper conflicts with itself, use `status: conflicting_evidence` and cite both blocks.

## Output Contract

The final `result.json` preserves the original `output_contract` and contains:

- `paper_card`: comparable high-level fields with evidence;
- `section_notes`: every original section, its role, summary, claims, and evidence;
- `knowledge_points`: reusable atomic notes with types and evidence;
- `questions`: every task question with answer status and cited evidence;
- `evidence_index`: block, page, bbox, section, and text checksum;
- `verification`: coverage, quote, section-order, evidence, and numeric-support checks;
- `sources`, `uncertainties`, and `changes`.

Read [references/note_schema.md](references/note_schema.md) before editing the JSON. Read [references/evidence_policy.md](references/evidence_policy.md) when evidence is missing, conflicting, cross-section, or numeric.

## Minimal Example

This is an interface example, not a hidden-case answer:

```bash
python3 scripts/build_notes.py paper.pdf --task task.md --output notes-output
```

Then edit `notes-output/note_work.json` and run `finalize_notes.py`. Deliver `result.json`, `notes.md`, `paper_structure.json`, and `verification.json`.

## Failure Handling

- Missing or unreadable PDF: return `cannot_parse`; do not infer the paper from its title.
- Scanned pages: retain page previews and use OCR only when available; flag key numbers and symbols for visual review.
- No explicit section headings: retain the parser's page/formula/table order and describe the inferred segmentation as a change or uncertainty.
- Long documents or context limits: process section IDs in order and apply note batches; never drop sections to shorten the output.
- Template mismatch: use the paper's actual structure and the original task fields. Generic field names do not authorize invented content.
