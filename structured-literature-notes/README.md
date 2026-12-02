# Structured Literature Notes

Section-aligned, evidence-linked literature notes for scientific PDFs.

## Requirements

- Python 3.10+
- dependencies in `requirements.txt`
- Tesseract only for image-only pages

## Usage

```bash
python3 scripts/build_notes.py /input/case.json \
  --case /input/case.json --task /input/task.md --output /app/output
```

Edit `note_work.json`, then run:

```bash
python3 scripts/finalize_notes.py --case /input/case.json --output /app/output
```

The final deliverables are `result.json`, `notes.md`, `paper_structure.json`, and `verification.json`. The bundled PDF parser is reused for section order, tables, formulas, page previews, bboxes, and OCR fallback.
