---
name: methods-experiment-writer
description: Write reproducible methods and experimental setup sections from actual code, configuration, logs, data descriptions, and manuscript materials. Use for executable method steps, parameters, data splits, environments, seeds, repetitions, baselines, metrics, reproducibility checklists, and concrete limitations; do not invent missing experimental values.
metadata:
  version: "1.0.1"
  entrypoint: "scripts/prepare_experiments.py"
---

# Methods and Experiment Writer

Turn scattered experimental artifacts into an auditable methods section. Every parameter, dataset version, command, seed, baseline, metric, and limitation must resolve to an extracted evidence record.

## Workflow

1. Read `/input/case.json` and `/input/task.md`. Identify code, configuration, logs, data descriptions, manuscript materials, and the requested target section.
2. Extract an evidence catalog:

   ```bash
   python3 /skills/weekly-skill/scripts/prepare_experiments.py /input/case.json \
     --case /input/case.json --task /input/task.md --output /app/output
   ```

3. Inspect `/app/output/sources.json`, `/app/output/evidence_catalog.json`, and `/app/output/evidence_review.md`.
4. Resolve any conflicts before writing. A value in code, config, and logs with different meanings must be marked with its exact scope; never pick one silently.
5. Write the methods overview and at least three ordered executable steps. Each step must state inputs, operation, outputs, decision rule, and evidence IDs.
6. Populate the parameter table with name, value, unit, object/scope, and one source evidence ID. Every number must exist in the cited source text.
7. Describe the experimental setup separately:

   - dataset name, source, version, size, preprocessing, split, and purpose;
   - hardware, software versions, random seeds, repetitions, and commands;
   - baseline names, versions, comparison conditions, and metrics.

8. Build a reproducibility checklist and at least two limitations that identify concrete failure or coverage boundaries.
9. Apply writing batches:

   ```bash
   python3 /skills/weekly-skill/scripts/apply_experiments.py \
     --work /app/output/experiment_work.json --patch experiment-batch-01.json
   ```

10. Finalize:

    ```bash
    python3 /skills/weekly-skill/scripts/finalize_experiments.py \
      --case /input/case.json --output /app/output
    ```

11. Repair missing evidence and rerun. Keep unresolved details explicit rather than filling plausible values.

## Writing Rules

- Do not write unverified parameter values, dataset versions, splits, seeds, or commands.
- Do not combine training, validation, and test conditions into one vague paragraph.
- Do not say “same as baseline” without naming the baseline version and comparison condition.
- Report metric definitions and whether higher/lower is better when relevant.
- Include data source and split values exactly as supplied.
- A limitation must state a concrete boundary; “more work is needed” is not enough.
- Keep implementation facts separate from claims about performance.

Read [references/methods_schema.md](references/methods_schema.md) for the work structure. Read [references/reproducibility_policy.md](references/reproducibility_policy.md) for evidence and missing-value handling.

Validate explicit data splits as a reproducible partition and record any
missing source/size fields as review items rather than inventing values.

## Outputs

- `result.json`: complete methods section, structured experiment matrix, verification, and contract fields;
- `methods.md`: editable scientific section;
- `experiment_matrix.json`: steps, data, environment, baselines, metrics, and limitations;
- `parameter_table.csv`: traceable parameter values;
- `reproducibility_checklist.md`: checklist with source evidence;
- `verification.json`: parameter, step, split, command, metric, and numeric-support checks.

The finalizer also checks percentage splits sum to 100 when all split values
are expressed as percentages.

## Minimal Example

```bash
python3 scripts/prepare_experiments.py case.json --case case.json \
  --task task.md --output experiment-output
python3 scripts/apply_experiments.py --work experiment-output/experiment_work.json \
  --patch experiment-patch.json
python3 scripts/finalize_experiments.py --case case.json --output experiment-output
```

## Failure Handling

- No source files: return `cannot_parse`; do not infer an experimental setup from the paper title.
- Missing dataset version or split: mark it unresolved; the reproducibility check must fail.
- Conflicting parameter values: report each scope and evidence; do not average them.
- Missing commands or seeds: keep the checklist incomplete and flag human confirmation.
- Unsupported numeric value in prose: remove it or cite an evidence record that contains the exact value.
