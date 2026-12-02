#!/usr/bin/env python3
"""Shared validation, query, and export logic for literature knowledge graphs."""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict, deque
from pathlib import Path
from typing import Any


NODE_TYPES = {
    "researcher",
    "material",
    "sample",
    "method",
    "model",
    "dataset",
    "task",
    "metric",
    "finding",
    "concept",
    "conclusion",
    "other",
}
RELATION_TYPES = {
    "uses",
    "compares_with",
    "outperforms",
    "supports",
    "contradicts",
    "measured_by",
    "evaluated_on",
    "predicts",
    "causes",
    "associated_with",
    "part_of",
    "alias_of",
    "cites",
    "other",
}
NUMBER_RE = re.compile(r"(?<![A-Za-z])\d+(?:[.,]\d+)?(?:\s*[×x]\s*10\^?[-+]?\d+)?")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def paragraph_map(paragraphs: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    return {
        (item["source_id"], item["paragraph_id"]): item
        for item in paragraphs
    }


def evidence_sources(links: list[dict[str, Any]]) -> set[str]:
    return {
        str(link.get("source_id"))
        for link in links
        if link.get("source_id")
    }


def validate_evidence(
    links: Any,
    paragraphs: dict[tuple[str, str], dict[str, Any]],
    label: str,
    errors: list[dict[str, Any]],
    checks: dict[str, bool],
    attribute_text: str = "",
) -> list[dict[str, Any]]:
    if not isinstance(links, list) or not links:
        checks["evidence_binding"] = False
        errors.append({"code": "missing_evidence", "target": label})
        return []
    valid: list[dict[str, Any]] = []
    supporting_text = ""
    for index, link in enumerate(links):
        if not isinstance(link, dict):
            checks["evidence_binding"] = False
            errors.append({"code": "invalid_evidence", "target": label, "index": index})
            continue
        key = (str(link.get("source_id")), str(link.get("paragraph_id")))
        if key not in paragraphs:
            checks["evidence_binding"] = False
            errors.append(
                {
                    "code": "unknown_paragraph",
                    "target": label,
                    "source_id": key[0],
                    "paragraph_id": key[1],
                }
            )
            continue
        paragraph = paragraphs[key]
        source_text = paragraph.get("text", "")
        quote = str(link.get("quote") or "")
        if not quote or normalize_text(quote) not in normalize_text(source_text):
            checks["quotes_exact"] = False
            errors.append(
                {
                    "code": "quote_not_in_paragraph",
                    "target": label,
                    "source_id": key[0],
                    "paragraph_id": key[1],
                }
            )
        supporting_text += "\n" + source_text
        valid.append(
            {
                **link,
                "section": link.get("section") or paragraph.get("section", ""),
                "jats_path": paragraph.get("jats_path", ""),
                "derived_paragraph_id": paragraph.get("derived_paragraph_id", False),
            }
        )
    unsupported = set(NUMBER_RE.findall(attribute_text)) - set(NUMBER_RE.findall(supporting_text))
    if unsupported:
        checks["numbers_supported"] = False
        errors.append(
            {
                "code": "unsupported_number",
                "target": label,
                "numbers": sorted(unsupported),
            }
        )
    return valid


def validate_graph(
    work: dict[str, Any], sources: list[dict[str, Any]], paragraphs_list: list[dict[str, Any]]
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    checks = {
        "source_coverage": True,
        "node_evidence": True,
        "edge_evidence": True,
        "evidence_binding": True,
        "quotes_exact": True,
        "numbers_supported": True,
        "graph_connectivity": True,
        "alias_decisions": True,
        "cross_source_isolation": True,
        "node_types": True,
        "relation_types": True,
        "query_coverage": True,
    }
    source_ids = {source["source_id"] for source in sources}
    paragraphs = paragraph_map(paragraphs_list)
    nodes = work.get("nodes", [])
    edges = work.get("edges", [])
    if len(nodes) < 6:
        checks["graph_connectivity"] = False
        errors.append({"code": "too_few_nodes", "count": len(nodes), "required": 6})
    if len(edges) < 4:
        checks["graph_connectivity"] = False
        errors.append({"code": "too_few_edges", "count": len(edges), "required": 4})

    node_map: dict[str, dict[str, Any]] = {}
    node_source_map: dict[str, set[str]] = {}
    for node in nodes:
        node_id = node.get("node_id")
        if not node_id or node_id in node_map:
            errors.append({"code": "invalid_or_duplicate_node_id", "node_id": node_id})
            continue
        if not node.get("label"):
            errors.append({"code": "node_label_missing", "node_id": node_id})
        if node.get("type") not in NODE_TYPES:
            checks["node_types"] = False
            errors.append(
                {"code": "invalid_node_type", "node_id": node_id, "type": node.get("type")}
            )
        links = node.get("evidence", [])
        attribute_text = " ".join(
            [
                str(node.get("label", "")),
                *[str(value) for value in node.get("attributes", {}).values()],
            ]
        )
        node["evidence"] = validate_evidence(
            links,
            paragraphs,
            f"node.{node_id}",
            errors,
            checks,
            attribute_text=attribute_text,
        )
        sources_for_node = evidence_sources(node["evidence"])
        if not sources_for_node or not sources_for_node <= source_ids:
            checks["evidence_binding"] = False
            errors.append({"code": "invalid_node_source", "node_id": node_id})
        if len(sources_for_node) > 1 and not node.get("merge_basis"):
            checks["alias_decisions"] = False
            errors.append({"code": "merged_node_without_basis", "node_id": node_id})
        node_map[node_id] = node
        node_source_map[node_id] = sources_for_node

    for edge in edges:
        edge_id = edge.get("edge_id")
        source_node = edge.get("source")
        target_node = edge.get("target")
        if source_node not in node_map or target_node not in node_map:
            checks["graph_connectivity"] = False
            errors.append(
                {
                    "code": "edge_endpoint_missing",
                    "edge_id": edge_id,
                    "source": source_node,
                    "target": target_node,
                }
            )
        if edge.get("type") not in RELATION_TYPES:
            checks["relation_types"] = False
            errors.append(
                {"code": "invalid_edge_type", "edge_id": edge_id, "type": edge.get("type")}
            )
        links = edge.get("evidence", [])
        attribute_text = json.dumps(edge.get("qualifiers", {}), ensure_ascii=False)
        edge["evidence"] = validate_evidence(
            links,
            paragraphs,
            f"edge.{edge_id}",
            errors,
            checks,
            attribute_text=attribute_text,
        )
        edge_sources = evidence_sources(edge["evidence"])
        if not edge_sources or not edge_sources <= source_ids:
            checks["evidence_binding"] = False
            errors.append({"code": "invalid_edge_source", "edge_id": edge_id})
        if len(edge_sources) > 1 and not (
            edge.get("evidence_strength") == "inferred"
            and str(edge.get("inference_rationale") or "").strip()
        ):
            checks["cross_source_isolation"] = False
            errors.append(
                {
                    "code": "cross_source_edge_not_marked_inferred",
                    "edge_id": edge_id,
                }
            )
        if edge.get("evidence_strength") == "direct" and len(edge_sources) > 1:
            checks["cross_source_isolation"] = False
            errors.append({"code": "direct_edge_spans_sources", "edge_id": edge_id})

    represented_sources = {
        source
        for source_set in node_source_map.values()
        for source in source_set
    }
    if source_ids - represented_sources:
        checks["source_coverage"] = False
        errors.append(
            {"code": "sources_without_nodes", "sources": sorted(source_ids - represented_sources)}
        )
    edge_sources = {
        source
        for edge in edges
        for source in evidence_sources(edge.get("evidence", []))
    }
    if source_ids - edge_sources:
        checks["source_coverage"] = False
        errors.append(
            {
                "code": "sources_without_edges",
                "sources": sorted(source_ids - edge_sources),
            }
        )

    for conflict in work.get("conflicts", []):
        conflict_id = conflict.get("conflict_id")
        for node_id in conflict.get("node_ids", []):
            if node_id not in node_map:
                errors.append(
                    {
                        "code": "conflict_node_missing",
                        "conflict_id": conflict_id,
                        "node_id": node_id,
                    }
                )
        conflict["evidence"] = validate_evidence(
            conflict.get("evidence", []),
            paragraphs,
            f"conflict.{conflict_id}",
            errors,
            checks,
        )

    aliases = work.get("alias_resolutions", [])
    alias_map = {
        (str(item.get("label", "")).lower(), str(item.get("source_id", ""))): item
        for item in aliases
    }
    for index, node_a in enumerate(nodes):
        for node_b in nodes[index + 1 :]:
            label_a = str(node_a.get("label", "")).lower().strip()
            label_b = str(node_b.get("label", "")).lower().strip()
            sources_a = node_source_map.get(node_a.get("node_id"), set())
            sources_b = node_source_map.get(node_b.get("node_id"), set())
            if label_a and label_a == label_b and sources_a and sources_b and sources_a.isdisjoint(sources_b):
                if not any(
                    (label_a, source) in alias_map
                    for source in sources_a | sources_b
                ):
                    checks["alias_decisions"] = False
                    warnings.append(
                        {
                            "code": "cross_paper_alias_decision_missing",
                            "label": label_a,
                            "sources": sorted(sources_a | sources_b),
                        }
                    )

    queries = work.get("queries", [])
    if len(queries) < 3:
        checks["query_coverage"] = False
        errors.append({"code": "too_few_queries", "count": len(queries), "required": 3})
    return (
        {
            "checks": checks,
            "errors": errors,
            "warnings": warnings,
            "node_count": len(nodes),
            "edge_count": len(edges),
            "source_count": len(sources),
        },
        errors,
        warnings,
    )


def _collect_subgraph(
    node_ids: set[str], nodes: dict[str, dict[str, Any]], edges: list[dict[str, Any]]
) -> dict[str, Any]:
    sub_edges = [
        edge
        for edge in edges
        if edge.get("source") in node_ids or edge.get("target") in node_ids
    ]
    evidence: list[dict[str, Any]] = []
    for node_id in node_ids:
        node = nodes.get(node_id)
        if node:
            evidence.extend(node.get("evidence", []))
    for edge in sub_edges:
        evidence.extend(edge.get("evidence", []))
    return {
        "nodes": [nodes[node_id] for node_id in node_ids if node_id in nodes],
        "edges": sub_edges,
        "evidence": evidence,
    }


def run_query(graph: dict[str, Any], query: dict[str, Any]) -> dict[str, Any]:
    nodes = {node["node_id"]: node for node in graph.get("nodes", [])}
    edges = graph.get("edges", [])
    query_type = query.get("type")
    search_value = str(query.get("entity") or query.get("label") or "").lower().strip()
    selected: set[str] = set()
    if query_type == "search":
        selected = {
            node_id
            for node_id, node in nodes.items()
            if search_value
            and (
                search_value in node.get("label", "").lower()
                or any(search_value in str(alias).lower() for alias in node.get("aliases", []))
            )
        }
    elif query_type == "neighbors":
        root_ids = {
            node_id
            for node_id, node in nodes.items()
            if search_value
            and (
                search_value == node.get("label", "").lower()
                or search_value == node_id.lower()
            )
        }
        selected |= root_ids
        for edge in edges:
            if edge.get("source") in root_ids:
                selected.add(edge.get("target"))
            if edge.get("target") in root_ids:
                selected.add(edge.get("source"))
    elif query_type == "path":
        start = str(query.get("from_node") or "")
        goal = str(query.get("to_node") or "")
        adjacency: dict[str, set[str]] = defaultdict(set)
        for edge in edges:
            adjacency[edge["source"]].add(edge["target"])
            adjacency[edge["target"]].add(edge["source"])
        queue = deque([(start, [start])])
        visited = {start}
        found_path: list[str] = []
        while queue:
            current, path_ids = queue.popleft()
            if current == goal:
                found_path = path_ids
                break
            for neighbor in adjacency[current]:
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, path_ids + [neighbor]))
        selected = set(found_path)
    elif query_type == "shared_concepts":
        labels_to_sources: dict[str, set[str]] = defaultdict(set)
        for node in nodes.values():
            source_set = {
                link.get("source_id")
                for link in node.get("evidence", [])
                if link.get("source_id")
            }
            labels_to_sources[node.get("label", "").lower()].update(source_set)
        selected = {
            node_id
            for node_id, node in nodes.items()
            if len(labels_to_sources.get(node.get("label", "").lower(), set())) > 1
            or len(
                {
                    link.get("source_id")
                    for link in node.get("evidence", [])
                    if link.get("source_id")
                }
            )
            > 1
        }
    elif query_type == "conflicts":
        graph_json = json.dumps(graph.get("conflicts", []), ensure_ascii=False).lower()
        selected = {
            node_id
            for node_id, node in nodes.items()
            if node.get("label", "").lower() in graph_json
        }
    elif query_type == "evidence":
        selected = {
            node_id
            for node_id, node in nodes.items()
            if search_value and search_value in node.get("label", "").lower()
        }
    result = _collect_subgraph(selected, nodes, edges)
    matching_conflicts = []
    if query_type == "conflicts":
        matching_conflicts = graph.get("conflicts", [])
    result.update(
        {
            "query_id": query.get("query_id"),
            "type": query_type,
            "query": query,
            "status": "success" if selected or matching_conflicts else "no_result",
            "subgraph_node_count": len(result["nodes"]),
            "subgraph_edge_count": len(result["edges"]),
            "conflicts": matching_conflicts,
        }
    )
    return result


def graph_jsonld(graph: dict[str, Any]) -> dict[str, Any]:
    return {
        "@context": {
            "kg": "https://w3id.org/playground/kg#",
            "prov": "http://www.w3.org/ns/prov#",
            "id": "@id",
            "type": "@type",
            "source": {"@id": "prov:wasDerivedFrom", "@type": "@id"},
            "target": {"@id": "kg:target", "@type": "@id"},
            "evidence": "kg:evidence",
        },
        "@graph": [
            *[
                {
                    "id": node["node_id"],
                    "type": "kg:" + node["type"],
                    "label": node["label"],
                    "aliases": node.get("aliases", []),
                    "attributes": node.get("attributes", {}),
                    "evidence": node.get("evidence", []),
                    "merge_basis": node.get("merge_basis", ""),
                }
                for node in graph.get("nodes", [])
            ],
            *[
                {
                    "id": edge["edge_id"],
                    "type": "kg:" + edge["type"],
                    "source": edge["source"],
                    "target": edge["target"],
                    "directed": edge.get("directed", True),
                    "qualifiers": edge.get("qualifiers", {}),
                    "evidence_strength": edge.get("evidence_strength", "direct"),
                    "evidence": edge.get("evidence", []),
                }
                for edge in graph.get("edges", [])
            ],
        ],
    }


def escape_turtle(value: Any) -> str:
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def graph_turtle(graph: dict[str, Any]) -> str:
    lines = [
        "@prefix kg: <https://w3id.org/playground/kg#> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "@prefix prov: <http://www.w3.org/ns/prov#> .",
        "",
    ]
    for node in graph.get("nodes", []):
        lines.extend(
            [
                f"<{node['node_id']}> a kg:{node['type']} ;",
                f'  rdfs:label "{escape_turtle(node["label"])}" .',
            ]
        )
    for edge in graph.get("edges", []):
        lines.append(
            f"<{edge['edge_id']}> a kg:{edge['type']} ; "
            f"kg:source <{edge['source']}> ; "
            f"kg:target <{edge['target']}> ."
        )
    return "\n".join(lines)


def graph_dot(graph: dict[str, Any]) -> str:
    lines = ["digraph literature_knowledge_graph {", "  rankdir=LR;"]
    for node in graph.get("nodes", []):
        lines.append(
            f'  "{node["node_id"]}" [label="{node["label"].replace(chr(34), chr(39))}\\n{node["type"]}"];'
        )
    for edge in graph.get("edges", []):
        lines.append(
            f'  "{edge["source"]}" -> "{edge["target"]}" [label="{edge["type"]}"];'
        )
    lines.append("}")
    return "\n".join(lines)


def graph_markdown(graph: dict[str, Any], query_results: list[dict[str, Any]]) -> str:
    lines = ["# Literature Knowledge Graph", "", "## Nodes", ""]
    for node in graph.get("nodes", []):
        evidence = "; ".join(
            f"{item['source_id']}:{item['paragraph_id']}"
            for item in node.get("evidence", [])
        )
        lines.append(f"- `{node['node_id']}` · **{node['label']}** · {node['type']} · {evidence}")
    lines.extend(["", "## Edges", ""])
    for edge in graph.get("edges", []):
        evidence = "; ".join(
            f"{item['source_id']}:{item['paragraph_id']}"
            for item in edge.get("evidence", [])
        )
        lines.append(
            f"- `{edge['edge_id']}` · `{edge['source']}` → `{edge['target']}` · {edge['type']} · {evidence}"
        )
    lines.extend(["", "## Queries", ""])
    for result in query_results:
        lines.extend(
            [
                f"### {result.get('query_id')} · {result.get('type')}",
                "",
                f"Status: **{result.get('status')}** · nodes: {result.get('subgraph_node_count')} · edges: {result.get('subgraph_edge_count')}",
                "",
            ]
        )
    return "\n".join(lines)
