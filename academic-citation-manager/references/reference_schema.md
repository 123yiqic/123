# Citation Work Schema

## Reference Record

Required fields:

- `reference_id`: stable canonical identifier;
- `entry_type`: `journal_article`, `book`, `chapter`, `conference_paper`, `thesis`, `preprint`, `dataset`, `report`, or `other`;
- `title`, `authors`, `year`;
- available `journal`, `volume`, `issue`, `pages`, `publisher`, `doi`, and `url`.

Deduplication fields:

- `source_keys`: original library keys;
- `versions`: source records that contributed;
- `merge_basis`;
- `metadata_status` and `verification_note`.

## Citation Unit

```json
{
  "unit_id": "u0001",
  "kind": "paragraph",
  "source_text": "Original sentence [1].",
  "text_template": "Original sentence [[CITE:c0001]].",
  "annotated_text": "Original sentence [[CITE:c0001]].",
  "citation_groups": {
    "c0001": {
      "original_marker": "[1]",
      "reference_ids": ["ref-..."],
      "status": "existing",
      "rationale": ""
    }
  },
  "status": "needs_review",
  "changes": [],
  "uncertainty": []
}
```

Accepted group statuses: `existing`, `inserted`, `reordered`, `merged`, `removed`, `verified`, `unresolved`.

The annotated text must keep every referenced token. A token missing from `citation_groups`, or a group with no valid target, prevents finalization.

Allowed styles: `gbt7714`, `apa7`, `ieee`, and `vancouver`.
