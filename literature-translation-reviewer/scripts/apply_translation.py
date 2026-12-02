#!/usr/bin/env python3
"""Merge a translated batch into translation_work.json without touching source fields."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


EDITABLE_UNIT_FIELDS = {
    "translated_text",
    "translated_rows",
    "status",
    "glossary_terms",
    "relation_checks",
    "translation_rationale",
    "uncertainty",
}
EDITABLE_GLOSSARY_FIELDS = {
    "target_term",
    "translation_status",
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
    parser.add_argument("--work", default="/app/output/translation_work.json")
    parser.add_argument("--patch", required=True)
    args = parser.parse_args(argv)
    work_path = Path(args.work).resolve()
    patch_path = Path(args.patch).resolve()
    work = load_json(work_path)
    patch = load_json(patch_path)

    glossary = {
        item.get("source_term"): item for item in work.get("glossary", [])
    }
    unknown_terms: list[str] = []
    for item in patch.get("glossary", []):
        source_term = item.get("source_term")
        if source_term not in glossary:
            unknown_terms.append(str(source_term))
            continue
        for field in EDITABLE_GLOSSARY_FIELDS:
            if field in item:
                glossary[source_term][field] = item[field]

    units = {item.get("unit_id"): item for item in work.get("units", [])}
    unknown_units: list[str] = []
    for item in patch.get("units", []):
        unit_id = item.get("unit_id")
        if unit_id not in units:
            unknown_units.append(str(unit_id))
            continue
        for field in EDITABLE_UNIT_FIELDS:
            if field in item:
                units[unit_id][field] = item[field]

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
    if patch.get("global_uncertainties"):
        work.setdefault("global_uncertainties", []).extend(
            patch["global_uncertainties"]
        )
    if patch.get("contract_values") and isinstance(patch["contract_values"], dict):
        work.setdefault("contract_values", {}).update(patch["contract_values"])
    work.setdefault("revision_notes", []).append(
        {
            "patch": str(patch_path),
            "glossary_updates": len(patch.get("glossary", [])),
            "unit_updates": len(patch.get("units", [])),
        }
    )
    write_json(work_path, work)
    print(
        json.dumps(
            {
                "status": "merged",
                "glossary_updates": len(patch.get("glossary", [])),
                "unit_updates": len(patch.get("units", [])),
                "work": str(work_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
