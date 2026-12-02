# Methods and Experiment Writer

Evidence-grounded methods and experimental-setup drafting from code, configuration, logs, data descriptions, and manuscript materials.

## Usage

```bash
python3 scripts/prepare_experiments.py /input/case.json \
  --case /input/case.json --task /input/task.md --output /app/output
python3 scripts/apply_experiments.py --work /app/output/experiment_work.json \
  --patch experiment-patch.json
python3 scripts/finalize_experiments.py --case /input/case.json --output /app/output
```

Outputs include an editable manuscript, traceable parameter table, experiment matrix, reproducibility checklist, and machine-readable verification.
