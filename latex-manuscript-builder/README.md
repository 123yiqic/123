# LaTeX Manuscript Builder

Copy, edit, compile, diagnose, and verify scientific LaTeX projects.

## Usage

```bash
python3 scripts/prepare_latex.py /input/case.json \
  --case /input/case.json --task /input/task.md --output /app/output
python3 scripts/apply_latex.py --project /app/work/latex-project \
  --patch latex-patch.json
python3 scripts/build_latex.py /app/work/latex-project --main main.tex \
  --engine auto --case /input/case.json --output /app/output
```

The result includes editable source, compiled PDF, page previews, source inventory, compiler diagnostics, and machine-readable verification.
