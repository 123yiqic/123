---
name: latex-manuscript-builder
description: Edit, diagnose, compile, and verify scientific LaTeX projects with templates, equations, tables, labels, citations, bibliographies, compiler logs, multi-pass builds, and rendered PDF previews. Use when asked to write or repair LaTeX, adapt a manuscript to a journal/conference template, fix compile errors, or deliver editable source plus PDF.
metadata:
  version: "1.0.1"
  entrypoint: "scripts/prepare_latex.py"
---

# LaTeX Manuscript Builder

Work on a project copy, preserve editable source, compile with shell escape disabled, and accept the build only after source checks, compiler exit, PDF existence, and page rendering all pass.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, the main `.tex`, included files, bibliography, class/package files, and asset requirements.
2. Copy and inventory the project:

   ```bash
   python3 /skills/weekly-skill/scripts/prepare_latex.py /input/case.json \
     --case /input/case.json --task /input/task.md \
     --work /app/work/latex-project --output /app/output
   ```

3. Inspect `/app/output/latex_work.json` and `/app/output/source_inventory.json`. Check the detected main file, engine, packages, labels, refs, citations, inputs, figure/table/equation counts, and missing references.
4. Make auditable edits in the project copy:

   ```bash
   python3 /skills/weekly-skill/scripts/apply_latex.py \
     --project /app/work/latex-project --patch latex-patch.json
   ```

   A patch may apply exact `find`/`replace` edits or create/replace project files. All paths must remain inside the project.
5. Compile and validate:

   ```bash
   python3 /skills/weekly-skill/scripts/build_latex.py /app/work/latex-project \
     --main main.tex --engine auto --passes 3 --timeout 300 \
     --case /input/case.json --output /app/output
   ```

6. Read `/app/output/verification.json`, `/app/output/compile.log`, and `/app/output/compile_report.json`. Fix the root cause rather than suppressing warnings.
7. Rerun until the compiler exits successfully, all references/citations resolve, the PDF is valid, and page previews exist. If the environment lacks a compiler/font/package, keep the source and report the exact blocker.

## LaTeX Rules

- Preserve the target template's required class, packages, fields, section order, and file layout.
- Fix brace/environment errors before changing content.
- Keep equation symbols, numbering, labels, units, and sub/superscripts aligned with the source.
- Check tables for overfull boxes, column specification, merged cells, and captions.
- Every `\ref`, `\eqref`, `\autoref`, and citation key must resolve.
- Run enough passes for labels, citations, and bibliography convergence.
- Do not use shell escape or run untrusted code through TeX.
- If the requested engine fails and Tectonic is available, retry through the
  compatible XeTeX path and record the fallback in the build report.
- Do not deliver a screenshot or extracted PDF as the only result; include editable `.tex` and assets.

Read [references/latex_build_schema.md](references/latex_build_schema.md) for work/output fields. Read [references/compiler_troubleshooting.md](references/compiler_troubleshooting.md) when compilation fails or warnings remain.

## Outputs

- `source/`: editable project files and assets;
- `manuscript.pdf`: successfully compiled PDF when available;
- `previews/`: rendered page images;
- `compile.log` and `compile_report.json`: actual compiler commands, exit codes, and diagnostics;
- `result.json`: source, PDF, verification, changes, uncertainty, and contract fields;
- `verification.json`: labels, references, citations, inputs, compiler, and PDF checks.

Unresolved labels or citation keys remain errors even if a PDF file was emitted.

## Failure Handling

- Missing TeX engine/package/font: preserve source, report the missing dependency, and use an available engine only when compatible.
- Undefined references/citations: never remove them silently; resolve or mark them unresolved.
- Overfull tables/boxes: adjust source layout and recompile; do not merely suppress the warning.
- Template class missing: stop before inventing a replacement template.
- Invalid PDF: treat the build as failed even if a partial file exists.
