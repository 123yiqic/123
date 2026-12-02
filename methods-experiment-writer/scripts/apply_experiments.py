#!/usr/bin/env python3
"""Merge a methods/experiment writing batch into experiment_work.json."""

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


def merge_items(existing: list[dict[str, Any]], updates: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    mapping = {item.get(key): item for item in existing}
    for item in updates:
        item_id = item.get(key)
        if item_id in mapping:
            mapping[item_id].update(item)
        else:
            mapping[item_id] = dict(item)
    return list(mapping.values())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/experiment_work.json")
    parser.add_argument("--patch", required=True)
    args = parser.parse_args()
    work_path = Path(args.work).resolve()
    work = load_json(work_path)
    patch = load_json(Path(args.patch).resolve())
    if patch.get("methods"):
        methods = patch["methods"]
        if methods.get("overview"):
            work.setdefault("methods", {}).setdefault("overview", {}).update(methods["overview"])
        work.setdefault("methods", {})["steps"] = merge_items(
            work.get("methods", {}).get("steps", []),
            methods.get("steps", []),
            "step_id",
        )
    work["parameter_table"] = merge_items(
        work.get("parameter_table", []), patch.get("parameter_table", []), "parameter_id"
    )
    work["data"] = merge_items(work.get("data", []), patch.get("data", []), "data_id")
    if patch.get("environment"):
        work.setdefault("environment", {}).update(patch["environment"])
    work["baselines"] = merge_items(
        work.get("baselines", []), patch.get("baselines", []), "baseline_id"
    )
    work["metrics"] = merge_items(
        work.get("metrics", []), patch.get("metrics", []), "metric_id"
    )
    work["reproducibility_checklist"] = merge_items(
        work.get("reproducibility_checklist", []),
        patch.get("reproducibility_checklist", []),
        "check_id",
    )
    work["limitations"] = merge_items(
        work.get("limitations", []), patch.get("limitations", []), "limitation_id"
    )
    if patch.get("uncertainties"):
        work.setdefault("uncertainties", []).extend(patch["uncertainties"])
    if patch.get("contract_values") and isinstance(patch["contract_values"], dict):
        work.setdefault("contract_values", {}).update(patch["contract_values"])
    work.setdefault("revision_notes", []).append(
        {
            "steps": len(patch.get("methods", {}).get("steps", [])),
            "parameters": len(patch.get("parameter_table", [])),
        }
    )
    write_json(work_path, work)
    print(
        json.dumps(
            {
                "status": "merged",
                "steps": len(work["methods"]["steps"]),
                "parameters": len(work["parameter_table"]),
                "data": len(work["data"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
