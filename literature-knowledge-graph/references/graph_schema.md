# Knowledge Graph Schema

## Source

Each source requires `source_id`, `title`, `doi`, `authors`, `year`, `license`, `source_sha256`, and `material_path`.

## Node

```json
{
  "node_id": "method-a",
  "type": "method",
  "label": "Method M",
  "aliases": ["M"],
  "attributes": {},
  "evidence": [
    {
      "source_id": "paper-a",
      "paragraph_id": "A-p1",
      "quote": "exact source fragment"
    }
  ],
  "merge_basis": ""
}
```

Allowed node types: `researcher`, `material`, `sample`, `method`, `model`, `dataset`, `task`, `metric`, `finding`, `concept`, `conclusion`, `other`.

## Edge

```json
{
  "edge_id": "edge-a-1",
  "type": "evaluated_on",
  "source": "method-a",
  "target": "sample-a",
  "directed": true,
  "qualifiers": {"condition": "..."},
  "evidence": [{"source_id": "paper-a", "paragraph_id": "A-p1", "quote": "..."}],
  "evidence_strength": "direct",
  "inference_rationale": ""
}
```

Allowed relation types: `uses`, `compares_with`, `outperforms`, `supports`, `contradicts`, `measured_by`, `evaluated_on`, `predicts`, `causes`, `associated_with`, `part_of`, `alias_of`, `cites`, `other`.

## Alias Decision

```json
{
  "label": "Method M",
  "source_id": "paper-a",
  "decision": "kept_separate",
  "canonical_node_id": "method-a",
  "reason": "Different model configuration and sample."
}
```

`merged` decisions require a merged node with `merge_basis` and evidence from the relevant sources. `kept_separate` decisions preserve distinct node IDs.

## Query

```json
{"query_id": "q1", "type": "neighbors", "entity": "Method M"}
```

Query types: `search`, `neighbors`, `path`, `shared_concepts`, `conflicts`, and `evidence`. Each executed result must contain a subgraph and evidence, or an explicit `no_result`.
