#!/usr/bin/env python3
"""Merge an introduction/related-work writing batch into writing_work.json."""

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


def merge_by_id(existing: list[dict[str, Any]], updates: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    result = {item.get(key): item for item in existing}
    for item in updates:
        item_id = item.get(key)
        if item_id in result:
            result[item_id].update(item)
        else:
            result[item_id] = dict(item)
    return list(result.values())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/writing_work.json")
    parser.add_argument("--patch", required=True)
    args = parser.parse_args()
    work_path = Path(args.work).resolve()
    work = load_json(work_path)
    patch = load_json(Path(args.patch).resolve())
    if patch.get("style"):
        work.setdefault("style", {}).update(patch["style"])
    writing = work.setdefault("writing", {})
    writing["background"] = merge_by_id(
        writing.get("background", []), patch.get("background", []), "paragraph_id"
    )
    related = work.setdefault("writing", {}).setdefault("related_work", {"groups": []})
    related["groups"] = merge_by_id(
        related.get("groups", []), patch.get("related_work", {}).get("groups", []), "group_id"
    )
    if patch.get("research_gap"):
        writing.setdefault("research_gap", {}).update(patch["research_gap"])
    writing["contributions"] = merge_by_id(
        writing.get("contributions", []), patch.get("contributions", []), "contribution_id"
    )
    if patch.get("uncertainties"):
        work.setdefault("uncertainties", []).extend(patch["uncertainties"])
    if patch.get("contract_values") and isinstance(patch["contract_values"], dict):
        work.setdefault("contract_values", {}).update(patch["contract_values"])
    if patch.get("references"):
        work["references"] = merge_by_id(
            work.get("references", []), patch["references"], "reference_id"
        )
    work.setdefault("revision_notes", []).append(
        {
            "background_updates": len(patch.get("background", [])),
            "related_groups": len(patch.get("related_work", {}).get("groups", [])),
            "contributions": len(patch.get("contributions", [])),
        }
    )
    write_json(work_path, work)
    print(
        json.dumps(
            {
                "status": "merged",
                "background": len(writing["background"]),
                "related_groups": len(related["groups"]),
                "contributions": len(writing["contributions"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
