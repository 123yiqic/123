---
name: introduction-related-work-writer
description: Draft a source-grounded introduction and related-work section from a manuscript and verified reference library. Use for research background, comparison-axis synthesis, gap derivation, contribution statements, citation placement, and evidence checks; do not use for generic literature summaries or ungrounded novelty claims.
metadata:
  version: "1.0.2"
  entrypoint: "scripts/prepare_writing.py"
---

# Introduction and Related Work Writer

Create a coherent introduction with four linked parts: background, related work, research gap, and contributions. Every external claim must resolve to a supplied reference record and evidence passage; every contribution must resolve to the current paper's own evidence.

## Workflow

1. Read `/input/case.json` and `/input/task.md`. Identify the manuscript, reference library, optional literature abstracts/full texts, citation style, audience, and language.
2. Prepare references, evidence, and a comparison matrix:

   ```bash
   python3 /skills/weekly-skill/scripts/prepare_writing.py /input/case.json \
     --case /input/case.json --task /input/task.md --output /app/output
   ```

3. Inspect `/app/output/references.json`, `/app/output/evidence_catalog.json`, `/app/output/own_evidence.json`, `/app/output/candidate_groups.json`, and `/app/output/writing_plan.md`.
4. Draft background paragraphs. Each should identify the concrete problem, relevant constraint, and why it remains unresolved; avoid generic importance statements.
5. Group related work by at least two comparison axes such as modeling route, data/evaluation regime, theory, or application boundary. A group should synthesize trade-offs across works instead of summarizing papers one by one.
6. Build the research gap from cited limitations or conflicts. Require at least two prior evidence sources and link the gap to at least one own-paper evidence item.
7. Write contribution statements that map individually to actual methods, experiments, figures, tables, or results in the current paper.
8. Use citation placeholders in paragraph text:

   ```text
   [[CITE:group-id]]
   ```

   Each group maps to one or more verified `reference_id` values.
9. Apply writing batches:

   ```bash
   python3 /skills/weekly-skill/scripts/apply_writing.py \
     --work /app/output/writing_work.json --patch writing-batch-01.json
   ```

10. Finalize and validate:

    ```bash
    python3 /skills/weekly-skill/scripts/finalize_writing.py \
      --case /input/case.json --output /app/output
    ```

11. Repair missing evidence, unsupported numbers, or invalid citations and rerun.

12. Perform a final four-pass read-back over the rendered manuscript:

    - Background: one concrete problem and why it remains unresolved.
    - Related work: at least two comparison axes with trade-offs synthesized across works.
    - Gap: derived from cited limitations and connected to current-paper evidence.
    - Contributions: each statement maps to a method, experiment, figure, table, or result.

    Every citation marker must bind to a verified reference group, and every contribution must remain inside the scope supported by the current paper. Deliver complete prose, not an outline or a plan.

## Writing Rules

- Do not cite a work merely because it is topically nearby.
- Do not derive a gap from an empty library. Mark the gap unsupported if prior evidence is insufficient.
- Do not describe a preprint, conference, or journal version as independent evidence.
- Do not turn an association into causation or a local result into a general claim.
- Do not state a contribution without a corresponding own-paper evidence ID.
- Keep all numerical values traceable to cited or own evidence.
- Preserve citation numbering and bibliography consistency.

Read [references/writing_schema.md](references/writing_schema.md) for the structured format. Read [references/evidence_policy.md](references/evidence_policy.md) for grouping and gap rules.

## Outputs

- `result.json`: complete writing, links to sources, verification, and contract fields;
- `writing.md`: editable introduction/related-work manuscript;
- `writing.json`: structured background, grouped related work, gap, and contributions;
- `evidence_used.json`: evidence IDs used in the final text;
- `verification.json`: evidence, citation, grouping, gap, contribution, and numeric checks.

## Minimal Example

This is an illustrative interface example, not a fixed-case answer:

```bash
python3 scripts/prepare_writing.py case.json --case case.json \
  --manuscript paper.md --references library.bib \
  --output writing-output
python3 scripts/apply_writing.py --work writing-output/writing_work.json \
  --patch writing-patch.json
python3 scripts/finalize_writing.py --case case.json --output writing-output
```

## Failure Handling

- Empty or unavailable literature: state that no defensible related-work synthesis can be produced.
- Missing limitation evidence: do not claim a gap; mark it as needing evidence.
- Citation metadata invalid: preserve the supplied record but expose the issue.
- Own results missing: keep the contribution tentative or remove it.
