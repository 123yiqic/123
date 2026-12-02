#!/usr/bin/env python3
"""Merge a polished sentence batch into polish_work.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


UNIT_FIELDS = {
    "polished_text",
    "status",
    "changes",
    "glossary_terms",
    "relation_checks",
    "rationale",
    "uncertainty",
}
GLOSSARY_FIELDS = {
    "source_term",
    "target_term",
    "allowed_variants",
    "status",
    "note",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/polish_work.json")
    parser.add_argument("--patch", required=True)
    args = parser.parse_args(argv)
    work_path = Path(args.work).resolve()
    work = load_json(work_path)
    patch = load_json(Path(args.patch).resolve())
    if patch.get("style_guide"):
        work.setdefault("style_guide", {}).update(patch["style_guide"])
    glossary_map = {
        item.get("source_term"): item for item in work.get("glossary", [])
    }
    unknown_terms: list[str] = []
    for item in patch.get("glossary", []):
        source_term = item.get("source_term")
        if source_term not in glossary_map:
            unknown_terms.append(str(source_term))
            continue
        for field in GLOSSARY_FIELDS:
            if field in item:
                glossary_map[source_term][field] = item[field]
    unit_map = {item["unit_id"]: item for item in work.get("units", [])}
    unknown_units: list[str] = []
    for item in patch.get("units", []):
        unit_id = item.get("unit_id")
        if unit_id not in unit_map:
            unknown_units.append(str(unit_id))
            continue
        for field in UNIT_FIELDS:
            if field in item:
                unit_map[unit_id][field] = item[field]
    if patch.get("global_uncertainties"):
        work.setdefault("global_uncertainties", []).extend(patch["global_uncertainties"])
    if patch.get("contract_values") and isinstance(patch["contract_values"], dict):
        work.setdefault("contract_values", {}).update(patch["contract_values"])
    work.setdefault("revision_notes", []).append(
        {
            "unit_updates": len(patch.get("units", [])),
            "glossary_updates": len(patch.get("glossary", [])),
        }
    )
    if unknown_terms or unknown_units:
        print(
            json.dumps(
                {
                    "status": "rejected",
                    "unknown_terms": unknown_terms,
                    "unknown_units": unknown_units,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1
    write_json(work_path, work)
    print(
        json.dumps(
            {
                "status": "merged",
                "units": len(patch.get("units", [])),
                "glossary": len(patch.get("glossary", [])),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
