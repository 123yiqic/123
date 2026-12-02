---
name: literature-document-parser
description: Parse scientific PDFs and fixed literature-reading cases into evidence-linked text, questions, tables, formulas, figures, and page citations. Use when a task asks to read, answer from, translate, extract parameters from, or verify a paper and its original PDF must be inspected rather than guessed.
metadata:
  version: "1.0.2"
  entrypoint: "scripts/parse_document.py"
---

# Literature Document Parser

Turn a supplied paper into a reviewable reading record. The parser is the evidence layer; the calling agent still answers the case-specific questions and must not treat parser headings or lexical matches as conclusions.

## Workflow

1. Read `/input/case.json` and `/input/task.md` before choosing parameters. Preserve the exact `case_id`, every original `output_contract` field, and any task-specific requirements.
2. Run the deterministic parser from the installed skill root. Use `/app/output` so the final JSON and rendered evidence are available to the evaluator:

   ```bash
   python3 /skills/weekly-skill/scripts/parse_document.py /input/case.json \
     --case /input/case.json --task /input/task.md --output /app/output
   ```

   If the task names one PDF or the case has multiple documents, add `--password`, `--ocr force`, `--ocr never`, `--dpi 300`, or `--max-pages` only when needed. Use the runtime's `TESSERACT_CMD`, or ensure `tesseract` is on `PATH`, for image-only pages.
3. Inspect `/app/output/result.json`, `/app/output/document.json`, and `/app/output/document.md`. Work in the physical page order recorded there. Block IDs such as `p4-b0031` are the citation handles for answers.
4. Answer every requested question or output-contract field in `/app/output/result.json`. For each answer include `status`, the answer, and evidence containing at least one block ID, physical page, and tight bbox or quote. Parser-provided evidence candidates are retrieval hints, not verified answers.
5. Populate `contract_values` from the actual contract rather than replacing it with a generic schema. Preserve nested shape when the contract asks for objects or arrays. Put unresolved fields in `uncertainties`; never fill them by guessing.
6. Run the structural check and fix its failures:

   ```bash
   python3 /skills/weekly-skill/scripts/validate_output.py /app/output/result.json \
     --case /input/case.json --strict
   ```

   The strict gate rejects unanswered questions, unresolved contract fields, unknown block citations, and evidence without a page-level locator. Do not relax `--strict` to make a submission pass; resolve the missing evidence or mark the item explicitly as `not_reported`, `cannot_determine`, or `conflicting_evidence`.

7. Leave the final `result.json`, `document.md`, `document.json`, page previews, run record, and any requested editable artifacts under `/app/output`. Keep failed or partial work; identify the page or contract field that needs review.

## Delivery Gate

Before delivery, confirm all of the following:

- `case_id` and the original `output_contract` round-trip exactly, including nested keys and container types.
- Every task question has a reviewed status, an answer or an explicit unresolved outcome, and at least one page locator.
- Every decisive number, symbol, negation, table cell, formula number, and citation was checked against its block or page preview.
- `document.json` retains physical page order, page counts, empty-page coverage, table row shape, formula notation, and source hashes.
- Strict validation exits with status `success`; any remaining uncertainty names the affected page, block, and contract/question field.

## Evidence Rules

- Cite the smallest useful locator: block ID, physical page, and bbox. Add a short quote when terminology, negation, a number, or a formula is decisive.
- Keep table rows and header relationships. Do not flatten merged or multi-level headers into an unqualified sentence.
- Preserve Greek letters, superscripts, subscripts, inequality signs, units, and equation numbers from the source text. Treat `formula` blocks as transcription evidence, not as proof that a derivation was verified.
- Distinguish `text_layer`, `ocr`, and `embedded_raster`. OCR text is lower confidence and should be checked against its page image when the answer depends on a digit, symbol, or citation.
- Use `not_reported`, `cannot_determine`, or `conflicting_evidence` honestly when the document lacks enough support or the parse is incomplete.
- Header/footer text, page furniture, and reference-list strings are not body evidence unless the question asks for them.

## Output Contract

The parser writes a complete draft with `case_id`, `status`, `input`, `questions`, `documents`, `sources`, `uncertainties`, `changes`, `output_contract`, and `contract_values`. Read [references/output_contract.md](references/output_contract.md) before changing its shape. Read [references/review_policy.md](references/review_policy.md) when pages are image-only, the contract contains questions, or extracted evidence conflicts.

For a minimal input and expected handoff shape, use the example below. It is illustrative and is not a fixed-case answer.

```text
python3 scripts/parse_document.py paper.pdf \
  --task task.md --output ./parse-output
```

The JSON summary is written to `parse-output/result.json`; the page-addressable reading view is written to `parse-output/document.md`. Complete `result.json.questions[*].answer` from cited blocks before delivery.

## Failure Handling

- Encrypted PDF: retry with the case-supplied `--password`; if none works, status `cannot_parse` and do not fabricate text.
- Image-only PDF: keep rendered page images, run Tesseract when available, and report any empty or low-confidence page as partial.
- Malformed table or column merge: inspect the page preview, cite the affected bbox, and use the original text around the block to recover the structure. Do not silently remove the ambiguity.
- Contract mismatch: check the original JSON key names and nesting. Parser `output_contract` must be byte-for-byte equivalent as a JSON value; extra diagnostic fields may remain outside it.
