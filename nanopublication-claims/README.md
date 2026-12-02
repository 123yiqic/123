# Nanopublication Claims

Generate atomic, evidence-linked scientific claims and export them as JSON, JSON-LD, and Turtle.

## Requirements

- Python 3.10+
- dependencies in `requirements.txt`
- Tesseract only for image-only PDF pages

## Usage

```bash
python3 scripts/build_nanopubs.py /input/case.json \
  --case /input/case.json --task /input/task.md --output /app/output
```

Edit or batch-apply `claim_work.json`, then run:

```bash
python3 scripts/finalize_nanopubs.py --case /input/case.json --output /app/output
```

The final output includes normalized claims, JSON-LD, Turtle, a human-readable review, and machine-readable verification. The included PDF parser supplies page/block evidence and OCR fallback.
