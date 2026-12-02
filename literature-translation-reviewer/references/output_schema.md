# Translation Output Schema

## Translation Work File

`translation_work.json` is the editable handoff:

- `glossary[]`: `source_term`, `target_term`, `translation_status`, `note`.
- `units[]`: fixed `unit_id`, `source_text`, `source_sha256`, `page`, `bbox`, plus editable `translated_text`, `translated_rows`, `status`, `relation_checks`, `translation_rationale`, and `uncertainty`.
- `contract_values`: optional agent-filled values that follow the original task contract.

`apply_translation.py` accepts a patch with the same top-level `glossary` and `units` arrays, plus optional `global_uncertainties` and `contract_values`. It merges only editable fields and rejects unknown term or unit IDs, so batch translation cannot alter source evidence.

Allowed unit statuses:

| Status | Meaning |
|---|---|
| `pending` | Not translated; validation fails. |
| `translated` | Complete and ready for checks. |
| `cannot_translate` | Faithful translation is blocked; uncertainty is mandatory. |
| `not_applicable` | Formula-only content retained exactly. |

For a table, `translated_rows` must have the same outer and inner dimensions as source `table_rows`. For a formula, `translated_text` must equal the source formula.

## Final Result

`finalize_translation.py` writes `result.json` with:

| Field | Meaning |
|---|---|
| `case_id` | Exact input identifier. |
| `status` | `success`, `partial`, or `needs_translation`. |
| `identity.target_language` | Language used for the translation. |
| `output_contract` | Exact original contract value. |
| `contract_values` | Values keyed to original contract fields. |
| `glossary` | Final source-to-target terminology. |
| `translation` | Paragraph/table/formula units with source, target, page, bbox, rationale, relations, and uncertainty. |
| `verification` | Coverage, source integrity, glossary, protected-token, and relation checks. |
| `sources` | Original PDF path, checksum, page count, and parse status. |
| `uncertainties` | Parse and translation limitations. |
| `changes` | Translation and correction actions. |

## Validation Codes

- `unit_untranslated`: fill the target text or mark a justified `cannot_translate`.
- `source_changed`: restore the immutable source and checksum.
- `missing_glossary_translation`: choose a target term.
- `glossary_term_mismatch`: use the chosen glossary term in that unit.
- `protected_token_missing`: restore the exact number, unit, citation, label, acronym, or formula.
- `formula_changed`: copy the formula block exactly.
- `table_shape_changed`: preserve row and column counts.
- `relation_review_missing`: explain the detected relation.
- `relation_marker_missing`: restore negation, hedging, or causal force.

Warnings still require review and cause a `partial` result until resolved.
