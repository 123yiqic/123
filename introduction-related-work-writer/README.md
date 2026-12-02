# Introduction and Related Work Writer

Evidence-linked drafting for introduction, related work, research gap, and contributions.

## Usage

```bash
python3 scripts/prepare_writing.py /input/case.json \
  --case /input/case.json --task /input/task.md --output /app/output
python3 scripts/apply_writing.py --work /app/output/writing_work.json \
  --patch writing-patch.json
python3 scripts/finalize_writing.py --case /input/case.json --output /app/output
```

The result contains an editable manuscript, grouped related-work synthesis, evidence-mapped gap, evidence-mapped contributions, formatted references, and machine-readable verification.
