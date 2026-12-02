#!/usr/bin/env python3
"""Merge edited or new nanopublication claims into claim_work.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


CLAIM_FIELDS = {
    "assertion",
    "evidence",
    "confidence",
    "uncertainty",
    "status",
}
PUBLICATION_FIELDS = {
    "paper_id",
    "title",
    "authors",
    "year",
    "doi",
    "version",
    "license",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/claim_work.json")
    parser.add_argument("--patch", required=True)
    args = parser.parse_args(argv)
    work_path = Path(args.work).resolve()
    work = load_json(work_path)
    patch = load_json(Path(args.patch).resolve())
    publication_patch = patch.get("publication", {})
    if isinstance(publication_patch, dict):
        for field in PUBLICATION_FIELDS:
            if field in publication_patch:
                work["publication"][field] = publication_patch[field]

    claim_map = {claim["claim_id"]: claim for claim in work.get("claims", [])}
    new_claims: list[dict[str, Any]] = []
    for item in patch.get("claims", []):
        claim_id = item.get("claim_id")
        if claim_id in claim_map:
            for field in CLAIM_FIELDS:
                if field in item:
                    claim_map[claim_id][field] = item[field]
        else:
            claim = dict(item)
            if not claim.get("claim_id"):
                claim["claim_id"] = f"np-new-{len(claim_map)+len(new_claims)+1:03d}"
            claim_map[claim["claim_id"]] = claim
            new_claims.append(claim)
    work["claims"] = list(claim_map.values())
    if patch.get("global_uncertainties"):
        work.setdefault("global_uncertainties", []).extend(patch["global_uncertainties"])
    if patch.get("contract_values") and isinstance(patch["contract_values"], dict):
        work.setdefault("contract_values", {}).update(patch["contract_values"])
    work.setdefault("revision_notes", []).append(
        {
            "publication_fields": len(publication_patch) if isinstance(publication_patch, dict) else 0,
            "claim_updates": len(patch.get("claims", [])),
        }
    )
    write_json(work_path, work)
    print(
        json.dumps(
            {
                "status": "merged",
                "claims_updated": len(patch.get("claims", [])),
                "work": str(work_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
