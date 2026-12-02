# Structured Note Schema

## Work File

`note_work.json` contains:

- `paper_card`: objects keyed by title, research_question, data, methods, main_findings, limitations, and conclusions.
- `section_notes`: one entry per `paper_structure.json` section, in source order.
- `knowledge_points`: atomic notes. Candidate points seeded by the script are not final until promoted with `status: supported` or `partial`.
- `uncertainties`, `contract_values`, and `revision_notes`.

Paper-card entry:

```json
{
  "value": "field value",
  "status": "supported",
  "evidence": [{"block_id": "p2-b0010", "quote": "exact source text"}],
  "boundary": [],
  "uncertainty": []
}
```

Allowed card statuses are `supported`, `partial`, `not_reported`, `conflicting_evidence`, and `pending`. Only `not_reported` may have no supporting block, and it must include a non-empty `boundary`.

Section note:

```json
{
  "section_id": "d1-s004",
  "heading": "3 Methods",
  "role": "methods",
  "summary": "The section defines ...",
  "key_claims": ["..."],
  "evidence_block_ids": ["p3-b0015"],
  "status": "supported",
  "uncertainty": []
}
```

Knowledge point:

```json
{
  "point_id": "kp-001",
  "type": "finding",
  "statement": "The measured value was 2.5 × 10^-5 m2 s-1.",
  "evidence": [{"block_id": "p4-b0021", "quote": "reached 2.5 × 10^-5 m2 s-1"}],
  "section_id": "d1-s005",
  "terms": ["diffusion coefficient"],
  "status": "supported",
  "uncertainty": []
}
```

## Final Result

`finalize_notes.py` writes `result.json`, `verification.json`, and `notes.md`. The result keeps all original contract fields in `output_contract` and places task-mapped values in `contract_values`.

The final knowledge-point list excludes untouched candidates. At least three reviewed knowledge points are required.
