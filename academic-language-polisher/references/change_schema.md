# Polish Work and Change Schema

Each editable unit contains:

```json
{
  "unit_id": "p001-s001",
  "source_text": "immutable source",
  "source_sha256": "immutable checksum",
  "polished_text": "edited text",
  "status": "changed",
  "changes": [
    {
      "before": "source fragment",
      "after": "edited fragment",
      "type": "grammar",
      "reason": "Correct subject-verb agreement."
    }
  ],
  "glossary_terms": [],
  "relation_checks": {},
  "rationale": "",
  "uncertainty": []
}
```

Allowed change types: `grammar`, `syntax`, `terminology`, `clarity`, `concision`, `tone`, `cohesion`, `formatting`.

Allowed statuses: `pending`, `unchanged`, `changed`, `partial`.

`before` must occur in the source unit and `after` in the polished unit. The finalizer also compares protected numbers/units, citations, labels, formulas, hedging, negation, causality, limitations, and glossary terms.
