# Reproducibility Policy

## Evidence Hierarchy

Use executable configuration, code, logs, and data manifests over prose recollections. If a manuscript sentence conflicts with a config value, report both and preserve scope.

## Missing Values

Do not infer:

- dataset versions or split ratios;
- random seeds or repetitions;
- hardware/software versions;
- commands or execution order;
- baseline versions or budgets.

Use `status: incomplete`, list the missing item, and identify the evidence scope that was checked.

## Condition Isolation

Training, validation, test, robustness, and ablation settings must not be blended. A value applies to the object named by `applies_to`.

## Reproducibility Checklist

At minimum, cover:

1. dataset source and version;
2. split and preprocessing;
3. code version and environment;
4. seeds and repetitions;
5. run command;
6. baseline and metric definitions.
