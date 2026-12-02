#!/usr/bin/env python3
"""Merge citation edits into citation_work.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


UNIT_FIELDS = {
    "text_template",
    "annotated_text",
    "citation_groups",
    "status",
    "claim_note",
    "changes",
    "uncertainty",
}
REFERENCE_FIELDS = {
    "title",
    "authors",
    "year",
    "journal",
    "volume",
    "issue",
    "pages",
    "publisher",
    "doi",
    "url",
    "entry_type",
    "metadata_status",
    "verification_note",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/citation_work.json")
    parser.add_argument("--patch", required=True)
    args = parser.parse_args(argv)
    work_path = Path(args.work).resolve()
    work = load_json(work_path)
    patch = load_json(Path(args.patch).resolve())
    if patch.get("style"):
        work.setdefault("style", {}).update(patch["style"])
    ref_map = {ref["reference_id"]: ref for ref in work.get("references", [])}
    for update in patch.get("references", []):
        reference_id = update.get("reference_id")
        if reference_id not in ref_map:
            continue
        for field in REFERENCE_FIELDS:
            if field in update:
                ref_map[reference_id][field] = update[field]
    unit_map = {unit["unit_id"]: unit for unit in work.get("units", [])}
    unknown_units = []
    for update in patch.get("units", []):
        unit_id = update.get("unit_id")
        if unit_id not in unit_map:
            unknown_units.append(str(unit_id))
            continue
        for field in UNIT_FIELDS:
            if field in update:
                unit_map[unit_id][field] = update[field]
    if patch.get("merge_decisions"):
        work.setdefault("merge_decisions", []).extend(patch["merge_decisions"])
    if patch.get("uncertainties"):
        work.setdefault("uncertainties", []).extend(patch["uncertainties"])
    if patch.get("contract_values") and isinstance(patch["contract_values"], dict):
        work.setdefault("contract_values", {}).update(patch["contract_values"])
    work.setdefault("revision_notes", []).append(
        {
            "unit_updates": len(patch.get("units", [])),
            "reference_updates": len(patch.get("references", [])),
        }
    )
    if unknown_units:
        print(
            json.dumps(
                {"status": "rejected", "unknown_units": unknown_units},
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
                "references": len(patch.get("references", [])),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
