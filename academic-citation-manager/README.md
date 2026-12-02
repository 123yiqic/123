# Academic Citation Manager

Synchronize scientific manuscripts, citation markers, and reference libraries.

## Usage

```bash
python3 scripts/prepare_citations.py /input/case.json \
  --case /input/case.json --task /input/task.md --output /app/output
python3 scripts/verify_references.py --work /app/output/citation_work.json
python3 scripts/apply_citations.py --work /app/output/citation_work.json \
  --patch citation-updates.json
python3 scripts/finalize_citations.py --case /input/case.json --output /app/output
```

Supported library formats include BibTeX, RIS, EndNote, JSON records, and tagged text exports. The result includes a synchronized manuscript, canonical reference list, citation change log, BibTeX/RIS exports, and evidence of unresolved or unverified metadata.
