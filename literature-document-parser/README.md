# Literature Document Parser

Evidence-preserving parsing for scientific PDFs and fixed reading tasks.

## Install

Use Python 3.10+ and install the packages in `requirements.txt`. OCR requires the Tesseract binary with the desired language data (`eng`, and optionally `chi_sim`); the Python package does not bundle the executable.

The skill can be installed by placing this directory wherever the harness discovers skills. Its entry point is relative to the skill root:

```bash
python3 scripts/parse_document.py paper.pdf --task task.md --output output
```

## Inputs

- A PDF path, a directory containing PDFs, or `case.json`.
- Optional `case.json` and `task.md`.
- Optional PDF password and OCR language selection.

## Outputs

- `result.json`: case ID, contract draft, questions, sources, uncertainties, and parsing summary.
- `document.json`: complete page/block/table/formula/figure record.
- `document.md`: page-addressable reading view with block IDs.
- `pages/page-NNNN.png`: rendered evidence pages for visual checks.

The parser returns exit code 2 if no PDF can be parsed. It still writes whatever evidence and error records are available.

## Validation

```bash
python3 scripts/validate_output.py output/result.json --case case.json
```

The validator checks contract preservation, question evidence references, and unresolved placeholders. It does not certify scientific correctness.
