---
name: literature-knowledge-graph
description: Build an evidence-linked, queryable knowledge graph from two independent scientific papers supplied as JATS/JSON paragraph materials. Use for entity and relation extraction, cross-paper alias decisions, source-grounded graph construction, graph queries, and incremental updates; do not use for ungrounded topic maps or summaries.
metadata:
  version: "1.0.2"
  entrypoint: "scripts/build_graph.py"
---

# Literature Knowledge Graph

Construct a graph whose nodes and edges resolve to the actual paper `source_id`, JATS `paragraph_id`, and an exact source quotation. Treat two papers as independent evidence sources even when their topic or method names match.

## Workflow

1. Read `/input/case.json` and `/input/task.md`. Treat `corpus-manifest.json`, `material.json`, `primary-material.json`, `secondary-material.json`, and any source XML/JSON as the factual inputs.
2. Index the corpus:

   ```bash
   python3 /skills/weekly-skill/scripts/build_graph.py /input/case.json \
     --case /input/case.json --task /input/task.md --output /app/output
   ```

3. Inspect `/app/output/sources.json`, `/app/output/paragraphs.json`, `/app/output/entity_candidates.json`, and `/app/output/graph_notes.md`. Candidate entities are retrieval aids; verify them against their paragraph.
4. Create typed nodes and directed edges. Every substantive node and edge must include `source_id`, `paragraph_id`, and an exact `quote`.
5. Add alias decisions:

   - Merge only when source evidence shows the same object.
   - Keep generic methods, samples, model instances, datasets, and conditions separate unless identity is established.
   - Record both `merged` and `kept_separate` decisions with node IDs and evidence.

6. Create at least three executable queries. Useful query shapes are `neighbors`, `shared_concepts`, `conflicts`, `path`, `search`, and `evidence`. A no-result query must remain explicitly `no_result`.
7. Apply graph batches:

   ```bash
   python3 /skills/weekly-skill/scripts/apply_graph.py \
     --work /app/output/graph_work.json --patch graph-batch-01.json
   ```

8. Finalize, validate, and execute queries:

   ```bash
   python3 /skills/weekly-skill/scripts/finalize_graph.py \
     --case /input/case.json --output /app/output
   ```

9. Repair validation errors and rerun. Preserve existing node IDs when adding another paper or batch.

Before delivery, rerun the complete workflow on the actual supplied files and verify that `result.json`, normalized graph exports, and executed query results are all present. If the runtime raises an infrastructure error, preserve the created outputs and retry with a new package identity; do not replace the failure with fabricated graph data.

## Evidence Rules

- Use `source_id + paragraph_id + quote`; do not create PDF pages.
- Never transfer the first paper's DOI, title, or authors to the second paper.
- A direct edge must have evidence from one paper. A cross-paper edge is allowed only as `evidence_strength: inferred`, with an explicit rationale and qualifiers.
- Do not combine different samples, temperatures, values, or datasets into one conclusion.
- Record source conflicts and “cannot determine” results explicitly.
- Numeric values in node attributes or edge qualifiers must occur in their cited paragraph.

Read [references/graph_schema.md](references/graph_schema.md) for fields and controlled vocabularies. Read [references/evidence_alignment.md](references/evidence_alignment.md) for alias and cross-paper rules. Read [references/query_examples.md](references/query_examples.md) when defining the required queries.

## Outputs

- `result.json`: structured result, sources, graph, queries, verification, uncertainty, and contract fields;
- `graph.json`: normalized node/edge graph;
- `graph.jsonld` and `graph.ttl`: RDF-compatible exports;
- `graph.dot`: Graphviz edge list;
- `query_results.json`: executed subgraphs and evidence;
- `graph.md`: human-readable review.

## Minimal Example

This is an interface example, not a hidden-case answer:

```bash
python3 scripts/build_graph.py /input/case.json --case /input/case.json \
  --task /input/task.md --output /app/output
python3 scripts/apply_graph.py --work /app/output/graph_work.json \
  --patch graph-batch.json
python3 scripts/finalize_graph.py --case /input/case.json --output /app/output
```

## Failure Handling

- Missing paragraph IDs: retain paths and mark generated IDs as derived; do not call them original JATS IDs.
- Unreadable material: return `cannot_parse`; do not infer a graph from the topic label.
- Conflicting aliases: keep separate nodes unless identity is established.
- Query no result: retain the query and mark `no_result`; do not invent a relationship.
- Incremental update: preserve existing IDs and add merge/conflict records rather than renumbering the graph.
