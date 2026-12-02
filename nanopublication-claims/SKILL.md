---
name: nanopublication-claims
description: Convert real scientific papers into atomic, verifiable claims with exact evidence fragments, source provenance, controlled relation types, and machine-readable JSON/JSON-LD/Turtle nanopublications. Use when extracting assertions, evidence alignment, provenance chains, or nanopublication-style knowledge units; do not use for ungrounded paragraph summaries.
metadata:
  version: "1.0.2"
  entrypoint: "scripts/build_nanopubs.py"
---

# Nanopublication Claims

Create small scientific assertions that can be independently checked. Candidate sentences are only a starting point; the agent must resolve subjects, separate compound statements, preserve conditions, and select the minimum sufficient evidence.

## Workflow

1. Read `/input/case.json` and `/input/task.md`. Identify the requested claims, language, output contract, and any source restrictions.
2. Parse the actual paper and prepare candidates plus provenance:

   ```bash
   python3 /skills/weekly-skill/scripts/build_nanopubs.py /input/case.json \
     --case /input/case.json --task /input/task.md --output /app/output
   ```

   Add `--password`, `--ocr force`, or `--max-pages` only when required.
3. Inspect `/app/output/claim_candidates.json`, `/app/output/claim_work.json`, `/app/output/publication.json`, and `/app/output/claims.md`. Correct the publication metadata from the actual source when needed.
   The preparation step records an explicit `at least N claims` requirement in `claim_work.json.requirements`. Without such a requirement, do not invent a minimum count: prioritize complete, evidence-linked assertions over padding.
4. Convert each selected sentence into one independently verifiable assertion. Each assertion must have:

   - `statement`: one proposition;
   - `subject`: an explicit entity or population, never an unresolved pronoun;
   - `predicate`: one controlled relation and optional identifier;
   - `object`: value/entity with units;
   - `qualifiers`: conditions, population, time, comparison baseline, or model limits;
   - `polarity`: `positive` or `negative`.

5. Attach the smallest quotation that directly supports the assertion. Record the source `block_id`, page, bbox, `evidence_type` (`direct` or `inferred`), and a rationale. Use `inferred` only when no single source passage states the claim directly.
6. Assign a confidence level (`high`, `moderate`, `low`) with a concrete basis. Put unresolved ambiguity in `uncertainty`; do not hide it in the statement.
7. Apply batches for a long paper:

   ```bash
   python3 /skills/weekly-skill/scripts/apply_claims.py \
     --work /app/output/claim_work.json --patch claim-batch-01.json
   ```

8. Finalize and export:

   ```bash
   python3 /skills/weekly-skill/scripts/finalize_nanopubs.py \
     --case /input/case.json --output /app/output
   ```

9. Repair validation errors and rerun. Keep warnings and partial claims explicit in the final result.

Before finalizing, reread the publication metadata and every assertion against its source block. Prefer a smaller set of independently verifiable claims over padded or compound statements.

## Atomicity Rules

Split a sentence when it contains separate propositions with different subjects, objects, conditions, or causal direction. Do not split a subject shared by a coordinated value pair if one claim cannot explain the relation. Qualifiers belong to the claim they constrain.

Useful controlled relations:

| Relation | Meaning |
|---|---|
| `increase` | A raises or promotes B. |
| `decrease` | A lowers or inhibits B. |
| `association` | A and B co-vary without causal direction. |
| `causality` | The source states or supports cause and effect. |
| `comparison` | A is higher/lower/different relative to B. |
| `reports_value` | The source reports a measured or observed value. |
| `predicts` | A predicts B. |
| `has_limitation` | The paper states a limitation. |

Read [references/claim_schema.md](references/claim_schema.md) for all fields. Read [references/evidence_and_provenance.md](references/evidence_and_provenance.md) when splitting compound sentences, handling inference, or validating provenance.

## Evidence Rules

- Prefer an exact sentence fragment; a whole paragraph is not “minimal”.
- A number in the assertion or object must occur in its supporting source block.
- Preserve `may`, `only`, `in this study`, population, temperature, baseline, and model conditions.
- Distinguish association from causality and direction of comparison.
- Do not use the abstract for a detailed experimental condition reported only in methods.
- A pronoun subject must be resolved to the actual noun before export.

## Outputs

The final directory contains:

- `result.json`: task-facing result and verification;
- `nanopublications.json`: normalized claim records;
- `nanopublications.jsonld`: JSON-LD with head, assertion, provenance, and publication info;
- `nanopublications.ttl`: Turtle serialization;
- `claims.md`: human-readable review copy;
- `verification.json`: machine-readable validation findings.

The `output_contract` is copied exactly from the input case and `contract_values` is populated without overwriting any values supplied by the agent.

## Minimal Example

This is an interface example, not a hidden-case answer:

```bash
python3 scripts/build_nanopubs.py paper.pdf --task task.md --output claim-output
python3 scripts/apply_claims.py --work claim-output/claim_work.json --patch claims.json
python3 scripts/finalize_nanopubs.py --work claim-output/claim_work.json --output claim-output
```

## Failure Handling

- No readable source: return `cannot_parse`; never infer claims from the title.
- A candidate has no supporting fragment: omit it or mark it unsupported with explicit uncertainty.
- Conflicting evidence: create explicit claims with polarity/qualifiers and cite both blocks.
- A single paragraph exceeds context: process claims in page order and merge via claim batches.
- OCR obscures numbers or negation: inspect the page preview and use `low` confidence or an uncertainty note.
