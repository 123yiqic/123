#!/usr/bin/env python3
"""Validate a literature knowledge graph, run queries, and export graph files."""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from typing import Any

from graph_core import (
    graph_dot,
    graph_jsonld,
    graph_markdown,
    graph_turtle,
    load_json,
    run_query,
    validate_graph,
    write_json,
)


VERSION = "1.0.0"


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def infer_contract_values(
    contract: Any,
    supplied: Any,
    graph: dict[str, Any],
    query_results: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    case_id: str,
    status: str,
) -> dict[str, Any]:
    values = dict(supplied) if isinstance(supplied, dict) else {}
    if not isinstance(contract, dict):
        return values
    for field in contract:
        if field in values and values[field] not in (None, "", [], {}):
            continue
        lower = field.lower()
        if "query" in lower:
            values[field] = query_results
        elif "graph" in lower or "node" in lower or "edge" in lower or "relation" in lower:
            values[field] = graph
        elif "source" in lower or "paper" in lower or "corpus" in lower:
            values[field] = sources
        elif lower in {"case_id", "id"}:
            values[field] = case_id
        elif lower in {"status", "run_status"}:
            values[field] = status
    return values


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/graph_work.json")
    parser.add_argument("--sources", default="/app/output/sources.json")
    parser.add_argument("--paragraphs", default="/app/output/paragraphs.json")
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--output", default="/app/output")
    args = parser.parse_args(argv)
    output_dir = Path(args.output).resolve()
    work = load_json(Path(args.work).resolve())
    sources = load_json(Path(args.sources).resolve())
    paragraphs = load_json(Path(args.paragraphs).resolve())
    case_path = Path(args.case).resolve()
    case = load_json(case_path) if case_path.is_file() else {}
    graph = {
        "nodes": work.get("nodes", []),
        "edges": work.get("edges", []),
        "alias_resolutions": work.get("alias_resolutions", []),
        "conflicts": work.get("conflicts", []),
    }
    validation, errors, warnings = validate_graph(work, sources, paragraphs)

    # JATS input has paragraph locations, not PDF pages. Surface any accidental page claims.
    for node in graph["nodes"]:
        for link in node.get("evidence", []):
            if link.get("page") not in (None, ""):
                validation["checks"]["evidence_binding"] = False
                errors.append(
                    {
                        "code": "pdf_page_not_allowed",
                        "target": f"node.{node.get('node_id')}",
                    }
                )
    for edge in graph["edges"]:
        for link in edge.get("evidence", []):
            if link.get("page") not in (None, ""):
                validation["checks"]["evidence_binding"] = False
                errors.append(
                    {
                        "code": "pdf_page_not_allowed",
                        "target": f"edge.{edge.get('edge_id')}",
                    }
                )

    queries = work.get("queries", [])
    degree: dict[str, int] = {}
    for edge in graph["edges"]:
        degree[edge["source"]] = degree.get(edge["source"], 0) + 1
        degree[edge["target"]] = degree.get(edge["target"], 0) + 1
    top_node = max(degree, key=degree.get) if degree else ""
    top_label = next(
        (node["label"] for node in graph["nodes"] if node["node_id"] == top_node),
        "",
    )
    prepared_queries = []
    for query in queries:
        item = dict(query)
        if item.get("type") in {"neighbors", "search", "evidence"} and not (
            item.get("entity") or item.get("label")
        ):
            item["entity"] = top_label
        prepared_queries.append(item)
    query_results = [run_query(graph, query) for query in prepared_queries]
    successful_queries = sum(result["status"] == "success" for result in query_results)
    if successful_queries < 2:
        warnings.append(
            {
                "code": "too_few_queries_with_results",
                "successful": successful_queries,
            }
        )
    if any(result["status"] == "no_result" for result in query_results):
        warnings.append(
            {
                "code": "query_no_result",
                "queries": [
                    result["query_id"]
                    for result in query_results
                    if result["status"] == "no_result"
                ],
            }
        )
    status = "success" if not errors and not warnings else "partial"
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    contract_values = infer_contract_values(
        contract,
        work.get("contract_values", {}),
        graph,
        query_results,
        sources,
        str(work.get("case_id", "")),
        status,
    )
    result = {
        "schema": "literature-knowledge-graph/v1",
        "case_id": work.get("case_id"),
        "status": status,
        "identity": {
            "created_at": utc_now(),
            "skill_version": VERSION,
            "evidence_location": "source_id + JATS paragraph_id",
        },
        "output_contract": contract,
        "contract_values": contract_values,
        "summary": {
            "sources": len(sources),
            "nodes": len(graph["nodes"]),
            "edges": len(graph["edges"]),
            "queries": len(query_results),
            "successful_queries": successful_queries,
            "errors": len(errors),
            "warnings": len(warnings),
        },
        "sources": sources,
        "graph": graph,
        "query_results": query_results,
        "incremental_update": work.get(
            "incremental_update",
            {
                "mode": "initial",
                "ids_preserved": True,
                "revision_notes": work.get("revision_notes", []),
            },
        ),
        "verification": validation,
        "uncertainties": work.get("uncertainties", []),
        "changes": [
            {
                "change": "validated_and_queried_graph",
                "detail": "Validated paragraph-linked evidence, alias decisions, cross-paper isolation, and executed query requests.",
            }
        ],
    }
    write_json(output_dir / "result.json", result)
    write_json(output_dir / "verification.json", validation)
    write_json(output_dir / "graph.json", graph)
    write_json(output_dir / "graph.jsonld", graph_jsonld(graph))
    write_json(output_dir / "query_results.json", query_results)
    (output_dir / "graph.ttl").write_text(graph_turtle(graph), encoding="utf-8")
    (output_dir / "graph.dot").write_text(graph_dot(graph), encoding="utf-8")
    (output_dir / "graph.md").write_text(
        graph_markdown(graph, query_results), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": status,
                "case_id": result["case_id"],
                "nodes": len(graph["nodes"]),
                "edges": len(graph["edges"]),
                "queries": len(query_results),
                "successful_queries": successful_queries,
                "errors": len(errors),
                "warnings": len(warnings),
                "result": str(output_dir / "result.json"),
                "graph_jsonld": str(output_dir / "graph.jsonld"),
                "graph_turtle": str(output_dir / "graph.ttl"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
