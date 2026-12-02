# Literature Translation Reviewer

Evidence-linked scientific translation with a persistent glossary and automated bilingual QA.

## Requirements

- Python 3.10+
- dependencies in `requirements.txt`
- Tesseract with appropriate language data only for image-only pages

## Usage

```bash
python3 scripts/prepare_translation.py /input/case.json \
  --case /input/case.json --task /input/task.md --output /app/output
```

Complete the glossary and every unit in `translation_work.json`, then run:

```bash
python3 scripts/finalize_translation.py \
  --case /input/case.json --output /app/output
```

The final evidence record is `result.json`; the human review copy is `bilingual.md`. The preparation script reuses the included PDF parser to recover page order, tables, formulas, bboxes, and OCR fallback evidence.
