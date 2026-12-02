---
name: academic-language-polisher
description: Polish academic manuscripts and sections sentence by sentence while preserving claims, limitations, numbers, units, citations, formulas, and terminology. Use for grammar, syntax, academic tone, terminology consistency, Chinese-English expression quality, and auditable revision logs; do not use for ungrounded rewriting or summaries.
metadata:
  version: "1.0.2"
  entrypoint: "scripts/prepare_polish.py"
---

# Academic Language Polisher

Return both a complete polished manuscript and a sentence-level change log. Improve language without changing the author's factual claims, evidence strength, or source references.

## Workflow

1. Read `/input/case.json` and `/input/task.md`. Identify source files, target language, genre, audience, journal/style constraints, and requested sections.
2. Prepare sentence-level editable units:

   ```bash
   python3 /skills/weekly-skill/scripts/prepare_polish.py /input/case.json \
     --case /input/case.json --task /input/task.md --output /app/output
   ```

   The script supports plain text, Markdown, LaTeX, JSON text fields, and DOCX paragraph extraction.
3. Inspect `/app/output/polish_units.json`, `/app/output/polish_work.json`, and `/app/output/polish.md`.
4. Complete the style guide and glossary before rewriting. Set `target_term`, `status: chosen`, and a short note for required terminology.
5. Polish every unit in source order. Make the minimum edit needed for grammar, syntax, clarity, concision, cohesion, or register. Keep the full meaning and all qualifiers.
6. For every changed sentence, add at least one traceable change record with:

   - `before`;
   - `after`;
   - controlled `type`;
   - a concrete `reason`.

7. Apply batches:

   ```bash
   python3 /skills/weekly-skill/scripts/apply_polish.py \
     --work /app/output/polish_work.json --patch polish-batch-01.json
   ```

8. Finalize and validate:

   ```bash
   python3 /skills/weekly-skill/scripts/finalize_polish.py \
     --case /input/case.json --output /app/output
   ```

9. Repair validation errors and rerun. A `partial` result must identify the unresolved segment and reason.

10. Perform an independent read-back before delivery. Compare every revised sentence with its source for claim scope, hedging, negation, comparison direction, quantity, citation, and cross-reference. If an edit cannot be defended at sentence level, restore the source wording and record the unresolved issue.

## Editing Rules

- Do not add claims, mechanisms, evidence, comparisons, or implications absent from the source.
- Preserve `may`, `might`, `could`, `suggest`, `indicate`, `only`, `under`, and other hedging or scope words.
- Preserve association versus causation, comparison direction, denominators, conditions, and units.
- Keep numeric values, units, citations, figure/table labels, and formulas exact unless the task explicitly requests conversion; conversions require a visible record.
- Maintain one term for one concept throughout the manuscript.
- Preserve section order, citation markers, paragraph boundaries, and output-format commands.
- Do not silently “fix” a factual inconsistency. Flag it.
- Do not replace the task with generic writing advice; deliver the complete polished text.

Read [references/style_guide.md](references/style_guide.md) for register-specific decisions. Read [references/change_schema.md](references/change_schema.md) before editing `polish_work.json`.

## Final Outputs

- `result.json`: polished text, sentence records, change log, glossary, verification, sources, and contract fields;
- `polished.md` and `polished.txt`: complete edited manuscript;
- `polished.docx`: editable Word copy for DOCX input when `python-docx` is installed;
- `change_log.md`: reviewer-facing sentence comparisons and rationales;
- `changes.json`: machine-readable revision records;
- `verification.json`: protected-token, relation, terminology, and log checks.

The polished manuscript, sentence records, change log, and contract values must describe the same final text. DOCX input additionally requires an editable `polished.docx` when `python-docx` is available; never claim an export that was not produced.

## Minimal Example

This is an illustrative interface example, not a fixed-case answer:

```bash
python3 scripts/prepare_polish.py draft.md --task task.md --output polish-output
python3 scripts/apply_polish.py --work polish-output/polish_work.json \
  --patch revisions.json
python3 scripts/finalize_polish.py --case case.json --output polish-output
```

## Failure Handling

- Missing or unreadable draft: return `cannot_parse`; do not generate manuscript content from the title.
- Mixed or unknown encoding: preserve the unreadable span and mark uncertainty.
- Citation/formula-heavy text: parse protected tokens before editing and keep them unchanged.
- Target register unclear: use conservative formal academic prose and note the assumption.
- Glossary conflict: stop using either term consistently until the conflict is recorded; do not silently merge distinct concepts.
