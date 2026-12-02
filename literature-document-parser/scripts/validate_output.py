#!/usr/bin/env python3
"""Structural validation for literature-document-parser results."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def contract_of(case: Any) -> Any:
    return case.get("output_contract", {}) if isinstance(case, dict) else {}


def unresolved(value: Any) -> bool:
    return value is None or value == "" or value == [] or value == {}


def unresolved_paths(value: Any, path: str = "contract_values") -> list[str]:
    if isinstance(value, dict):
        if not value:
            return [path]
        found: list[str] = []
        for key, item in value.items():
            found.extend(unresolved_paths(item, f"{path}.{key}"))
        return found
    if isinstance(value, list):
        return [path] if not value else []
    if value is None or value == "":
        return [path]
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", help="Parser result.json")
    parser.add_argument("--case", help="Original case.json")
    parser.add_argument("--strict", action="store_true", help="Treat unresolved answers as failures")
    args = parser.parse_args(argv)

    result_path = Path(args.result).resolve()
    errors: list[str] = []
    warnings: list[str] = []
    try:
        result = load_json(result_path)
    except Exception as exc:
        print(json.dumps({"status": "failed", "errors": [f"Cannot read result: {exc}"]}))
        return 2

    if not isinstance(result, dict):
        errors.append("result.json must contain a JSON object")
        result = {}
    if not result.get("case_id"):
        errors.append("case_id is missing")
    if result.get("status") not in {"success", "partial", "cannot_parse"}:
        errors.append("status must be success, partial, or cannot_parse")

    documents = result.get("documents", [])
    block_ids: set[str] = set()
    page_refs: set[tuple[int, int]] = set()
    if not isinstance(documents, list):
        errors.append("documents must be an array")
        documents = []
    for document_index, document in enumerate(documents):
        if not isinstance(document, dict):
            errors.append(f"documents[{document_index}] must be an object")
            continue
        if not document.get("source_sha256"):
            errors.append(f"documents[{document_index}].source_sha256 is missing")
        parsed_pages = int(document.get("parsed_page_count") or 0)
        for block in document.get("blocks", []):
            block_id = block.get("block_id")
            page = block.get("page")
            if block_id:
                block_ids.add(str(block_id))
            if isinstance(page, int) and page >= 1:
                page_refs.add((document_index, page))
            if not (
                isinstance(block.get("bbox"), list)
                and len(block["bbox"]) == 4
            ):
                errors.append(f"Block {block_id!r} has no four-value bbox")
        if parsed_pages and not any(
            isinstance(block.get("page"), int) and 1 <= block["page"] <= parsed_pages
            for block in document.get("blocks", [])
        ):
            warnings.append(f"Document {document_index} has no in-range text/table/figure blocks")

    questions = result.get("questions", [])
    if not isinstance(questions, list):
        errors.append("questions must be an array")
        questions = []
    for index, question in enumerate(questions):
        if not isinstance(question, dict):
            errors.append(f"questions[{index}] must be an object")
            continue
        if unresolved(question.get("answer")):
            warnings.append(f"questions[{index}] has no reviewed answer")
        if question.get("status") == "needs_agent_review":
            warnings.append(f"questions[{index}] is still marked needs_agent_review")
        evidence = question.get("evidence", [])
        if not evidence:
            errors.append(f"questions[{index}] has no evidence")
            continue
        for evidence_index, item in enumerate(evidence):
            block_id = item.get("block_id") if isinstance(item, dict) else None
            if block_id and block_ids and str(block_id) not in block_ids:
                errors.append(
                    f"questions[{index}].evidence[{evidence_index}] references unknown block {block_id!r}"
                )
            if not isinstance(item, dict) or not isinstance(item.get("page"), int):
                errors.append(
                    f"questions[{index}].evidence[{evidence_index}] has no physical page"
                )
                continue
            has_quote = bool(str(item.get("quote") or "").strip())
            has_bbox = (
                isinstance(item.get("bbox"), list)
                and len(item["bbox"]) == 4
            )
            if not has_quote and not has_bbox:
                message = (
                    f"questions[{index}].evidence[{evidence_index}] has neither a quote nor a tight bbox"
                )
                if args.strict:
                    errors.append(message)
                else:
                    warnings.append(message)

    original_contract = None
    if args.case:
        try:
            original_contract = contract_of(load_json(Path(args.case).resolve()))
        except Exception as exc:
            errors.append(f"Cannot inspect case contract: {exc}")
    if original_contract is not None and result.get("output_contract") != original_contract:
        errors.append("output_contract does not exactly preserve the original case contract")

    contract = result.get("output_contract", {})
    values = result.get("contract_values", {})
    if isinstance(contract, dict) and not isinstance(values, dict):
        errors.append("contract_values must be an object when output_contract is an object")
    elif isinstance(contract, dict):
        for path in unresolved_paths(values):
            warnings.append(f"contract field {path!r} is unresolved")

    if args.strict and warnings:
        errors.extend(f"strict: {warning}" for warning in warnings)
    report = {
        "status": "success" if not errors else "failed",
        "result": str(result_path),
        "case_id": result.get("case_id"),
        "documents": len(documents),
        "blocks": len(block_ids),
        "questions": len(questions),
        "errors": errors,
        "warnings": warnings,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
