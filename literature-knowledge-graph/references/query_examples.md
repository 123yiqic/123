# Query Examples

## Neighbors

```json
{"query_id": "q1", "type": "neighbors", "entity": "Method M"}
```

Returns the node(s) with that label, adjacent nodes, connecting edges, and evidence.

## Shared Concepts

```json
{"query_id": "q2", "type": "shared_concepts"}
```

Returns concepts represented in multiple sources or with explicit cross-paper merge evidence.

## Conflicts

```json
{"query_id": "q3", "type": "conflicts"}
```

Returns conflict records and related nodes. If no conflict is recorded, status is `no_result`.

## Path

```json
{"query_id": "q4", "type": "path", "from_node": "method-a", "to_node": "metric-a"}
```

Returns the shortest graph path and evidence. If no path exists, status is `no_result`.

## Evidence

```json
{"query_id": "q5", "type": "evidence", "entity": "Sample A"}
```

Returns the selected node/edge subgraph and its source quotations.
