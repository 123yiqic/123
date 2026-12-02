---
name: literature-translation-reviewer
description: Translate scientific papers or defined paper sections into evidence-linked bilingual text with an enforced glossary, complete paragraph coverage, and checks for numbers, units, formulas, citations, negation, hedging, and limitations. Use for scientific literature translation, bilingual review, terminology normalization, or translation QA; do not use for summaries that omit the source text.
metadata:
  version: "1.0.2"
  entrypoint: "scripts/prepare_translation.py"
---

# Literature Translation Reviewer

Produce a faithful, reviewable translation of the actual supplied document. The scripts extract source units and verify protected content; the calling agent performs the translation and decides unresolved terminology.

## Workflow

1. Read `/input/case.json` and `/input/task.md`. Identify the requested scope, target language, output contract, and any supplied terminology. Treat conflicts between the task and the paper as evidence, not as permission to guess.
2. Prepare source units and glossary candidates:

   ```bash
   python3 /skills/weekly-skill/scripts/prepare_translation.py /input/case.json \
     --case /input/case.json --task /input/task.md --output /app/output
   ```

   Add only task-required options such as `--password`, `--ocr force`, `--max-pages`, or `--target-language en`.
3. Read `/app/output/translation_units.json`, `/app/output/translation_work.json`, and `/app/output/bilingual.md`. The source text and evidence locators are fixed; do not edit them.
4. Complete the glossary before translating. For every required term, set `target_term`, `translation_status` to `chosen`, and a short `note` explaining the choice. Prefer terms supplied by the task, then the paper's own definition, then a conventional discipline term. Preserve acronyms unless the task explicitly requires localization.
5. Translate every unit in `translation_work.json`. For a long document, write a batch patch and apply it rather than holding the full translation in one response:

   ```bash
   python3 /skills/weekly-skill/scripts/apply_translation.py \
     --work /app/output/translation_work.json --patch batch-01.json
   ```

   A patch may contain glossary updates and units with only editable fields. Translate the complete paragraph or table cell structure, not just its first sentence. Keep `unit_id`, `source_sha256`, page, bbox, and row shape. Use nearby `context_before` and `context_after` only to resolve referents; do not merge them into the translation.
6. For each source relation detected in a unit, fill the corresponding `relation_checks` explanation. Preserve:

   - referents and scope of `this`, `these`, `such`, and comparable expressions;
   - negation, exceptions, limitations, assumptions, and conditions;
   - causal direction, contrast, and hedging strength;
   - Arabic numerals, units, figure/table/equation labels, citations, and formulas in their source notation.

7. Add a concise `translation_rationale` when a term or relation is non-obvious. Put genuine uncertainty in `uncertainty`; do not silently omit it.
8. Finalize and validate:

   ```bash
   python3 /skills/weekly-skill/scripts/finalize_translation.py \
     --case /input/case.json --output /app/output
   ```

9. If validation reports an error, correct the translation work and rerun the command. A `partial` result is acceptable only when the unresolved unit/field and reason are explicit.

## Delivery Gate

Do not deliver until all applicable gates pass:

- `summary.completed_units == summary.translation_units`; only formula units marked `not_applicable` are exempt.
- Every `verification.checks` value is `true`, including source integrity, glossary completeness and consistency, protected tokens, relation checks, coverage, and placeholder removal.
- Every paragraph, caption, heading, table row, citation marker, number, unit, and formula number has a page, block ID, and bbox in `result.json`.
- Tables retain the same row and column shape as the source, and every required glossary term uses the locked target term at each occurrence.
- Any warning is reviewed in `verification.json`. A genuine limitation is listed in `uncertainties` with its unit ID; it is never silently omitted.
- The final `bilingual.md` contains the full source and translated unit side by side and no `[待翻译 / TODO]` marker.

If the source contains unreadable OCR, an encrypted page, an image-only table, or a formula that cannot be transcribed, preserve the locator and mark the affected unit `cannot_translate` with a concrete reason.

## Translation Rules

- Preserve paragraph order, section order, captions, table headers, equation numbers, and citation markers.
- Do not translate formula-only blocks. For table units, return a translated row array with exactly the same row and column count.
- Use source notation for numeric values and units unless conversion is explicitly requested. State any requested conversion and show the source value.
- Do not invent missing clauses from OCR damage, torn pages, or an unreadable table. Mark `cannot_translate` with evidence and uncertainty.
- Do not rewrite the paper into a summary. The bilingual output must allow a reviewer to compare each translated unit with its source.
- Keep terminology stable across title, abstract, body, captions, tables, and conclusions. A later synonym is not accepted merely because it is locally fluent.

The output contract and validation rules are in [references/output_schema.md](references/output_schema.md). Read [references/translation_policy.md](references/translation_policy.md) when handling scientific terminology, references, equations, OCR defects, or ambiguous relations.

## Minimal Example

This is an interface example, not a fixed-case answer:

```bash
python3 scripts/prepare_translation.py source.pdf \
  --task task.md --output ./translation-output
```

Then edit `translation-output/translation_work.json`, run `finalize_translation.py`, and deliver:

- `result.json`: structured bilingual result, glossary, sources, verification, uncertainty, and contract fields;
- `bilingual.md`: human-readable paragraph-aligned review copy;
- `translation_units.json`: immutable source units and evidence locators;
- `verification.json`: machine-readable completeness and fidelity checks.

## Failure Handling

- No readable PDF: return `cannot_parse`; do not translate from the filename or domain label.
- Image-only or low-confidence page: run OCR when available, retain page previews, and flag important digits or symbols for visual confirmation.
- Missing target terminology: use a provisional term only when defensible, record it in the glossary, and mark the uncertainty.
- Translation exceeds the model context: process units in page order while carrying the fixed glossary and neighboring context. Never drop unit IDs to save space.
- Formula or citation mismatch: restore the exact source token; do not “normalize” it into a different citation style.
