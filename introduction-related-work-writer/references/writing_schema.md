# Writing Work Schema

## Background Paragraph

```json
{
  "paragraph_id": "bg-1",
  "text": "Problem statement with citation [[CITE:c1]].",
  "evidence_ids": ["lit-ref-...-abstract"],
  "citation_groups": {
    "c1": {
      "reference_ids": ["ref-..."],
      "status": "verified",
      "rationale": "The cited source directly reports the limitation."
    }
  }
}
```

## Related-Work Group

```json
{
  "group_id": "rw-method",
  "axis": "Modeling route",
  "comparison_dimension": "mechanistic constraint versus data dependence",
  "text": "Synthesis across works with citations [[CITE:c2]].",
  "evidence_ids": ["lit-..."],
  "reference_ids": ["ref-a", "ref-b"],
  "citation_groups": {
    "c2": {
      "reference_ids": ["ref-a", "ref-b"],
      "status": "verified",
      "rationale": "Synthesizes their complementary limitations."
    }
  }
}
```

At least two groups are required.

## Research Gap

```json
{
  "paragraph": "The gap derived from prior limits [[CITE:c3]].",
  "citation_groups": {},
  "prior_evidence_ids": ["lit-a", "lit-b"],
  "own_evidence_ids": ["own-p001"]
}
```

## Contribution

```json
{
  "contribution_id": "ct-1",
  "statement": "We introduce ...",
  "own_evidence_ids": ["own-p002"],
  "citation_groups": {}
}
```

Contribution statements may have citation groups when relating the contribution to prior work, but own-paper evidence is mandatory.
