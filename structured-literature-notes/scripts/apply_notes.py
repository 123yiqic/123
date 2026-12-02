#!/usr/bin/env python3
"""Merge a structured-note batch into note_work.json without changing evidence sources."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


SECTION_FIELDS = {
    "role",
    "summary",
    "key_claims",
    "evidence_block_ids",
    "status",
    "uncertainty",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/note_work.json")
    parser.add_argument("--patch", required=True)
    args = parser.parse_args(argv)
    work_path = Path(args.work).resolve()
    patch = load_json(Path(args.patch).resolve())
    work = load_json(work_path)

    paper_card_patch = patch.get("paper_card", {})
    if isinstance(paper_card_patch, dict):
        for field, value in paper_card_patch.items():
            if field not in work["paper_card"]:
                continue
            if isinstance(value, dict):
                work["paper_card"][field].update(value)
            else:
                work["paper_card"][field]["value"] = value

    section_map = {
        section["section_id"]: section for section in work.get("section_notes", [])
    }
    unknown_sections: list[str] = []
    for item in patch.get("section_notes", []):
        section_id = item.get("section_id")
        if section_id not in section_map:
            unknown_sections.append(str(section_id))
            continue
        for field in SECTION_FIELDS:
            if field in item:
                section_map[section_id][field] = item[field]

    point_map = {
        point["point_id"]: point for point in work.get("knowledge_points", [])
    }
    new_points: list[dict[str, Any]] = []
    for item in patch.get("knowledge_points", []):
        point_id = item.get("point_id")
        if point_id in point_map:
            for field, value in item.items():
                if field != "point_id":
                    point_map[point_id][field] = value
        else:
            point = dict(item)
            if not point.get("point_id"):
                point["point_id"] = f"kp-new-{len(point_map)+len(new_points)+1:03d}"
            new_points.append(point)
            point_map[point["point_id"]] = point
    work["knowledge_points"] = list(point_map.values())
    question_map = {
        item.get("question_id"): item for item in work.get("questions", [])
    }
    unknown_questions = []
    for item in patch.get("questions", []):
        question_id = item.get("question_id")
        if question_id not in question_map:
            unknown_questions.append(str(question_id))
            continue
        question_map[question_id].update(item)
    work["questions"] = list(question_map.values())
    unknown_sections = unknown_sections + unknown_questions
    if patch.get("uncertainties"):
        work.setdefault("uncertainties", []).extend(patch["uncertainties"])
    if patch.get("contract_values") and isinstance(patch["contract_values"], dict):
        work.setdefault("contract_values", {}).update(patch["contract_values"])
    work.setdefault("revision_notes", []).append(
        {
            "paper_card_fields": len(paper_card_patch) if isinstance(paper_card_patch, dict) else 0,
            "section_updates": len(patch.get("section_notes", [])),
            "knowledge_point_updates": len(patch.get("knowledge_points", [])),
        }
    )
    if unknown_sections:
        print(
            json.dumps(
                {"status": "rejected", "unknown_ids": unknown_sections},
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
                "section_updates": len(patch.get("section_notes", [])),
                "knowledge_point_updates": len(patch.get("knowledge_points", [])),
                "work": str(work_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
