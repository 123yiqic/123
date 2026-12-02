#!/usr/bin/env python3
"""Validate editable structured notes and produce the evidence-linked final result."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path
from typing import Any


VERSION = "1.0.2"
REQUIRED_CARD_FIELDS = [
    "title",
    "research_question",
    "data",
    "methods",
    "main_findings",
    "limitations",
    "conclusions",
]
ALLOWED_CARD_STATUS = {
    "supported",
    "partial",
    "not_reported",
    "conflicting_evidence",
    "pending",
}
NUMBER_RE = re.compile(r"(?<![A-Za-z])\d+(?:[.,]\d+)?")


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def block_text(block: dict[str, Any]) -> str:
    if block.get("text"):
        return str(block["text"])
    rows = block.get("rows", [])
    return "\n".join("\t".join("" if cell is None else str(cell) for cell in row) for row in rows)


def evidence_block_ids(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    result: list[str] = []
    for item in value:
        if isinstance(item, str):
            result.append(item)
        elif isinstance(item, dict) and item.get("block_id"):
            result.append(str(item["block_id"]))
    return list(dict.fromkeys(result))


def numbers(text: str) -> set[str]:
    return set(NUMBER_RE.findall(text))


def infer_contract_values(
    contract: Any,
    supplied: Any,
    paper_card: dict[str, Any],
    section_notes: list[dict[str, Any]],
    knowledge_points: list[dict[str, Any]],
    case_id: str,
    status: str,
) -> dict[str, Any]:
    values = dict(supplied) if isinstance(supplied, dict) else {}
    if not isinstance(contract, dict):
        return values
    for field in contract:
        if field in values and values[field] not in (None, "", [], {}):
            continue
        lower = field.lower()
        if "section" in lower or "chapter" in lower:
            values[field] = section_notes
        elif "knowledge" in lower or "point" in lower or "note" in lower:
            values[field] = knowledge_points
        elif "card" in lower or "summary" in lower:
            values[field] = paper_card
        elif lower in {"case_id", "id"}:
            values[field] = case_id
        elif lower in {"status", "run_status"}:
            values[field] = status
    return values


def notes_markdown(result: dict[str, Any]) -> str:
    title = result["paper_card"].get("title", {}).get("value") or result["case_id"]
    lines = [
        f"# 结构化论文笔记 / Structured Literature Notes: {title}",
        "",
        f"- 案例 / Case: `{result['case_id']}`",
        f"- 状态 / Status: **{result['status']}**",
        f"- 证据校验 / Evidence checks: {sum(result['verification']['checks'].values())}/{len(result['verification']['checks'])}",
        "",
        "## 论文卡片 / Paper card",
        "",
        "| 字段 | 内容 | 证据 |",
        "|---|---|---|",
    ]
    for field in REQUIRED_CARD_FIELDS:
        entry = result["paper_card"].get(field, {})
        value = entry.get("value", "")
        if isinstance(value, list):
            value = "; ".join(str(item) for item in value)
        value = str(value).replace("|", "\\|")
        evidence = ", ".join(evidence_block_ids(entry.get("evidence"))) or ", ".join(
            str(item) for item in entry.get("boundary", [])
        )
        lines.append(
            f"| {field} | {value} | {evidence or entry.get('status', '')} |"
        )
    lines.extend(["", "## 章节笔记 / Section notes", ""])
    for section in result["section_notes"]:
        lines.extend(
            [
                f"### {section['section_id']} · {section['heading']}",
                "",
                section.get("summary", ""),
                "",
                f"- Role: `{section.get('role')}` · p.{section.get('page_start')}–{section.get('page_end')}",
                f"- Evidence: {', '.join(section.get('evidence_block_ids', [])) or 'none'}",
            ]
        )
        if section.get("key_claims"):
            lines.append("- Key claims: " + "; ".join(section["key_claims"]))
        if section.get("uncertainty"):
            lines.append("- Uncertainty: " + "; ".join(section["uncertainty"]))
        lines.append("")
    lines.extend(["## 知识点 / Knowledge points", ""])
    for point in result["knowledge_points"]:
        evidence = ", ".join(evidence_block_ids(point.get("evidence")))
        lines.extend(
            [
                f"### {point['point_id']} · {point['type']}",
                "",
                point.get("statement", ""),
                "",
                f"- Section: `{point.get('section_id')}` · Evidence: {evidence}",
            ]
        )
        if point.get("terms"):
            lines.append("- Terms: " + ", ".join(point["terms"]))
        if point.get("uncertainty"):
            lines.append("- Uncertainty: " + "; ".join(point["uncertainty"]))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/note_work.json")
    parser.add_argument("--structure", default="/app/output/paper_structure.json")
    parser.add_argument("--parse", default="/app/output/parse/result.json")
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--output", default="/app/output")
    args = parser.parse_args(argv)
    output_dir = Path(args.output).resolve()
    work = load_json(Path(args.work).resolve())
    sections_source = load_json(Path(args.structure).resolve())
    parse_result = load_json(Path(args.parse).resolve())
    case_path = Path(args.case).resolve()
    case = load_json(case_path) if case_path.is_file() else {}
    blocks = {
        block["block_id"]: block
        for document in parse_result.get("documents", [])
        for block in document.get("blocks", [])
    }
    section_by_block = {
        block_id: section["section_id"]
        for section in sections_source
        for block_id in section.get("block_ids", [])
    }
    section_map = {section["section_id"]: section for section in sections_source}
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    checks = {
        "paper_card_complete": True,
        "section_coverage": True,
        "knowledge_points_present": True,
        "questions_answered": True,
        "evidence_resolves": True,
        "quotes_exact": True,
        "numbers_supported": True,
        "section_order_preserved": True,
    }

    def verify_evidence(
        evidence: Any,
        *,
        label: str,
        statement: str = "",
        allow_empty: bool = False,
        support_text: str = "",
    ) -> list[str]:
        ids = evidence_block_ids(evidence)
        if not ids and not allow_empty:
            checks["evidence_resolves"] = False
            errors.append({"code": "missing_evidence", "target": label})
        resolved_texts: list[str] = []
        for item in evidence if isinstance(evidence, list) else []:
            block_id = item if isinstance(item, str) else item.get("block_id")
            if block_id not in blocks:
                checks["evidence_resolves"] = False
                errors.append(
                    {"code": "unknown_block", "target": label, "block_id": block_id}
                )
                continue
            block = blocks[block_id]
            text = block_text(block)
            resolved_texts.append(text)
            if isinstance(item, dict) and item.get("quote"):
                quote = str(item["quote"])
                if normalize_text(quote) not in normalize_text(text):
                    checks["quotes_exact"] = False
                    errors.append(
                        {
                            "code": "quote_not_in_block",
                            "target": label,
                            "block_id": block_id,
                        }
                    )
        if statement and resolved_texts:
            resolved_texts.append(support_text)
            unsupported = numbers(statement) - {
                value for text in resolved_texts for value in numbers(text)
            }
            if unsupported:
                checks["numbers_supported"] = False
                errors.append(
                    {
                        "code": "unsupported_number",
                        "target": label,
                        "numbers": sorted(unsupported),
                    }
                )
        return resolved_texts

    paper_card = work.get("paper_card", {})
    for field in REQUIRED_CARD_FIELDS:
        entry = paper_card.get(field, {})
        status = entry.get("status", "pending")
        value = entry.get("value")
        if status not in ALLOWED_CARD_STATUS:
            checks["paper_card_complete"] = False
            errors.append(
                {"code": "invalid_card_status", "field": field, "status": status}
            )
        if status == "pending" or value in (None, "", []):
            checks["paper_card_complete"] = False
            errors.append({"code": "card_field_incomplete", "field": field})
        if status == "not_reported":
            if not entry.get("boundary"):
                checks["paper_card_complete"] = False
                errors.append(
                    {"code": "not_reported_without_boundary", "field": field}
                )
            warnings.append({"code": "field_not_reported", "field": field})
        else:
            statement = (
                " ".join(str(item) for item in value)
                if isinstance(value, list)
                else str(value or "")
            )
            verify_evidence(
                entry.get("evidence", []),
                label=f"paper_card.{field}",
                statement=statement,
            )

    section_notes = work.get("section_notes", [])
    note_map = {note.get("section_id"): note for note in section_notes}
    source_order = [section["section_id"] for section in sections_source]
    work_order = [note.get("section_id") for note in section_notes]
    if work_order != source_order:
        checks["section_order_preserved"] = False
        errors.append(
            {
                "code": "section_order_mismatch",
                "expected": source_order,
                "actual": work_order,
            }
        )
    if set(source_order) - set(note_map):
        checks["section_coverage"] = False
        errors.append(
            {
                "code": "sections_missing",
                "missing": sorted(set(source_order) - set(note_map)),
            }
        )

    final_sections: list[dict[str, Any]] = []
    for section in sections_source:
        note = note_map.get(section["section_id"])
        if note is None:
            continue
        summary = str(note.get("summary") or "").strip()
        status = note.get("status", "pending")
        role = note.get("role", section.get("role"))
        excluded = status == "excluded" and role in {
            "references",
            "acknowledgments",
            "supplementary",
        }
        if not summary and not excluded:
            checks["section_coverage"] = False
            errors.append(
                {
                    "code": "section_summary_missing",
                    "section_id": section["section_id"],
                }
            )
        statement = summary + " " + " ".join(str(item) for item in note.get("key_claims", []))
        verify_evidence(
            note.get("evidence_block_ids", []),
            label=f"section.{section['section_id']}",
            statement=statement,
            allow_empty=excluded,
            support_text=section.get("heading", ""),
        )
        for block_id in note.get("evidence_block_ids", []):
            if block_id in section_by_block and section_by_block[block_id] != section["section_id"]:
                errors.append(
                    {
                        "code": "evidence_outside_section",
                        "section_id": section["section_id"],
                        "block_id": block_id,
                    }
                )
        final_sections.append(
            {
                **section,
                "summary": summary,
                "key_claims": note.get("key_claims", []),
                "evidence_block_ids": note.get("evidence_block_ids", []),
                "status": status,
                "uncertainty": note.get("uncertainty", []),
            }
        )

    reviewed_points: list[dict[str, Any]] = []
    all_points = work.get("knowledge_points", [])
    for point in all_points:
        status = point.get("status", "candidate")
        if status in {"candidate", "skipped"}:
            continue
        statement = str(point.get("statement") or "").strip()
        if not statement:
            errors.append(
                {"code": "knowledge_statement_missing", "point_id": point.get("point_id")}
            )
            continue
        verify_evidence(
            point.get("evidence", []),
            label=f"knowledge.{point.get('point_id')}",
            statement=statement,
        )
        if point.get("section_id") not in section_map:
            errors.append(
                {
                    "code": "unknown_section",
                    "point_id": point.get("point_id"),
                    "section_id": point.get("section_id"),
                }
            )
        reviewed_points.append(point)
    if len(reviewed_points) < 3:
        checks["knowledge_points_present"] = False
        errors.append(
            {
                "code": "too_few_knowledge_points",
                "count": len(reviewed_points),
                "required": 3,
            }
        )

    questions_result: list[dict[str, Any]] = []
    for question in work.get("questions", []):
        question_id = question.get("question_id")
        answer = str(question.get("answer") or "").strip()
        question_status = question.get("status", "pending")
        if question_status == "pending" or not answer:
            checks["questions_answered"] = False
            errors.append({"code": "question_unanswered", "question_id": question_id})
        if question_status not in {
            "answered",
            "not_reported",
            "cannot_determine",
            "conflicting_evidence",
        }:
            checks["questions_answered"] = False
            errors.append(
                {
                    "code": "question_status_invalid",
                    "question_id": question_id,
                    "status": question_status,
                }
            )
        evidence_ids = evidence_block_ids(question.get("evidence", []))
        if question_status == "answered" and not evidence_ids:
            checks["questions_answered"] = False
            errors.append(
                {"code": "question_answer_without_evidence", "question_id": question_id}
            )
        for block_id in evidence_ids:
            if block_id not in blocks:
                checks["questions_answered"] = False
                errors.append(
                    {
                        "code": "question_evidence_unknown",
                        "question_id": question_id,
                        "block_id": block_id,
                    }
                )
        questions_result.append(question)

    status = "success" if not errors and not warnings else "partial"
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    contract_values = infer_contract_values(
        contract,
        work.get("contract_values", {}),
        paper_card,
        final_sections,
        reviewed_points,
        str(work.get("case_id", "")),
        status,
    )
    prior_result_path = output_dir / "result.json"
    prior = load_json(prior_result_path) if prior_result_path.is_file() else {}
    evidence_index = {
        block_id: {
            "page": block.get("page"),
            "bbox": block.get("bbox"),
            "type": block.get("type"),
            "section_id": section_by_block.get(block_id),
            "text_sha256": __import__("hashlib").sha256(
                block_text(block).encode("utf-8")
            ).hexdigest(),
        }
        for block_id, block in blocks.items()
    }
    uncertainties = list(work.get("uncertainties", []))
    for note in final_sections:
        for value in note.get("uncertainty", []):
            uncertainties.append(
                {"section_id": note["section_id"], "message": str(value)}
            )
    result = {
        "schema": "structured-literature-notes/v1",
        "case_id": work.get("case_id"),
        "status": status,
        "task": prior.get("task", ""),
        "identity": {
            "created_at": utc_now(),
            "skill_version": VERSION,
        },
        "output_contract": contract,
        "contract_values": contract_values,
        "summary": {
            "sections": len(final_sections),
            "knowledge_points": len(reviewed_points),
            "ignored_candidate_points": sum(
                point.get("status", "candidate") in {"candidate", "skipped"}
                for point in all_points
            ),
            "errors": len(errors),
            "warnings": len(warnings),
        },
        "paper_card": paper_card,
        "section_notes": final_sections,
        "knowledge_points": reviewed_points,
        "questions": questions_result,
        "evidence_index": evidence_index,
        "sources": prior.get("sources", []),
        "verification": {
            "checks": checks,
            "errors": errors,
            "warnings": warnings,
        },
        "uncertainties": uncertainties,
        "changes": [
            {
                "change": "validated_structured_notes",
                "detail": "Checked section coverage, exact source quotes, evidence block existence, and numeric support.",
            }
        ],
    }
    write_json(output_dir / "result.json", result)
    write_json(output_dir / "verification.json", result["verification"])
    (output_dir / "notes.md").write_text(notes_markdown(result), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": status,
                "case_id": result["case_id"],
                "sections": len(final_sections),
                "knowledge_points": len(reviewed_points),
                "errors": len(errors),
                "warnings": len(warnings),
                "result": str(output_dir / "result.json"),
                "notes": str(output_dir / "notes.md"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
