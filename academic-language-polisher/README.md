# Academic Language Polisher

Auditable sentence-level polishing for scientific manuscripts.

## Usage

```bash
python3 scripts/prepare_polish.py /input/case.json \
  --case /input/case.json --task /input/task.md --output /app/output
python3 scripts/apply_polish.py --work /app/output/polish_work.json \
  --patch revisions.json
python3 scripts/finalize_polish.py --case /input/case.json --output /app/output
```

The result includes the complete polished manuscript, sentence-by-sentence comparison, a change log with rationales, a terminology table, protected-token verification, and source mapping. Input formats include text, Markdown, LaTeX, JSON text fields, and DOCX paragraph extraction. DOCX sources also receive an editable `polished.docx` when `python-docx` is installed.
