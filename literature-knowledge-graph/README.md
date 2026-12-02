# Literature Knowledge Graph

Evidence-linked graph construction for two independent JATS/JSON papers.

## Usage

```bash
python3 scripts/build_graph.py /input/case.json \
  --case /input/case.json --task /input/task.md --output /app/output
```

Then apply one or more graph patches and finalize:

```bash
python3 scripts/apply_graph.py --work /app/output/graph_work.json \
  --patch graph-batch.json
python3 scripts/finalize_graph.py --case /input/case.json --output /app/output
```

The graph exporter writes JSON, JSON-LD, Turtle, Graphviz DOT, query results, and a Markdown review. Source evidence uses `source_id + paragraph_id`, not PDF page numbers.
