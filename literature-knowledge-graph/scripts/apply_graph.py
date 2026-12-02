#!/usr/bin/env python3
"""Merge a knowledge-graph patch into graph_work.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def merge_by_id(
    existing: list[dict[str, Any]],
    updates: list[dict[str, Any]],
    id_field: str,
) -> list[dict[str, Any]]:
    mapping = {item.get(id_field): item for item in existing}
    for update in updates:
        value = update.get(id_field)
        if value in mapping:
            mapping[value].update(update)
        else:
            mapping[value] = dict(update)
    return list(mapping.values())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/graph_work.json")
    parser.add_argument("--patch", required=True)
    args = parser.parse_args(argv)
    work_path = Path(args.work).resolve()
    work = load_json(work_path)
    patch = load_json(Path(args.patch).resolve())
    work["nodes"] = merge_by_id(work.get("nodes", []), patch.get("nodes", []), "node_id")
    work["edges"] = merge_by_id(work.get("edges", []), patch.get("edges", []), "edge_id")
    work["conflicts"] = work.get("conflicts", []) + patch.get("conflicts", [])
    aliases = work.get("alias_resolutions", [])
    alias_map = {
        (str(item.get("label", "")).lower(), str(item.get("source_id", ""))): item
        for item in aliases
    }
    for item in patch.get("alias_resolutions", []):
        key = (str(item.get("label", "")).lower(), str(item.get("source_id", "")))
        alias_map[key] = item
    work["alias_resolutions"] = list(alias_map.values())
    work["queries"] = merge_by_id(
        work.get("queries", []), patch.get("queries", []), "query_id"
    )
    if patch.get("uncertainties"):
        work.setdefault("uncertainties", []).extend(patch["uncertainties"])
    if patch.get("contract_values") and isinstance(patch["contract_values"], dict):
        work.setdefault("contract_values", {}).update(patch["contract_values"])
    work.setdefault("revision_notes", []).append(
        {
            "nodes_patched": len(patch.get("nodes", [])),
            "edges_patched": len(patch.get("edges", [])),
            "queries_patched": len(patch.get("queries", [])),
        }
    )
    write_json(work_path, work)
    print(
        json.dumps(
            {
                "status": "merged",
                "nodes": len(work["nodes"]),
                "edges": len(work["edges"]),
                "queries": len(work["queries"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
