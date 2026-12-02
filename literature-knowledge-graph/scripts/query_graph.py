#!/usr/bin/env python3
"""Run one query against a validated graph_work.json file."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from graph_core import load_json, run_query


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/graph_work.json")
    parser.add_argument("--type", required=True)
    parser.add_argument("--entity", default="")
    parser.add_argument("--from-node", default="")
    parser.add_argument("--to-node", default="")
    args = parser.parse_args()
    work = load_json(Path(args.work).resolve())
    result = run_query(
        {"nodes": work.get("nodes", []), "edges": work.get("edges", [])},
        {
            "query_id": "cli-query",
            "type": args.type,
            "entity": args.entity,
            "from_node": args.from_node,
            "to_node": args.to_node,
        },
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "success" else 2


if __name__ == "__main__":
    raise SystemExit(main())
