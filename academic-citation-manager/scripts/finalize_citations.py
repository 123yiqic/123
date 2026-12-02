#!/usr/bin/env python3
"""Validate citation mappings and emit a synchronized manuscript and bibliography."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from citation_core import (
    REFERENCE_TYPES,
    format_reference,
    load_json,
    normalize_doi,
    normalize_title,
    render_citation,
    write_json,
)


VERSION = "1.0.0"
TOKEN_RE = re.compile(r"\[\[CITE:([A-Za-z0-9_-]+)\]\]")
NUMERIC_MARKER_RE = re.compile(r"\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]")
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def ris_type(entry_type: str) -> str:
    return {
        "journal_article": "JOUR",
        "book": "BOOK",
        "chapter": "CHAP",
        "conference_paper": "CPAPER",
        "thesis": "THES",
        "dataset": "DATA",
    }.get(entry_type, "GEN")


def bibtex_type(entry_type: str) -> str:
    return {
        "journal_article": "article",
        "book": "book",
        "chapter": "incollection",
        "conference_paper": "inproceedings",
        "thesis": "phdthesis",
        "report": "techreport",
        "dataset": "misc",
    }.get(entry_type, "misc")


def to_bibtex(references: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for ref in references:
        key = "ref" + str(len(lines) + 1)
        fields = {
            "title": ref.get("title", ""),
            "author": " and ".join(ref.get("authors", [])),
            "year": ref.get("year", ""),
            "journal": ref.get("journal", ""),
            "volume": ref.get("volume", ""),
            "number": ref.get("issue", ""),
            "pages": ref.get("pages", "").replace("–", "--"),
            "publisher": ref.get("publisher", ""),
            "doi": ref.get("doi", ""),
            "url": ref.get("url", ""),
        }
        lines.append(f"@{bibtex_type(ref.get('entry_type', 'other'))}{{{key},")
        for field, value in fields.items():
            if value:
                lines.append(f"  {field} = {{{value}}},")
        lines.append("}")
        lines.append("")
    return "\n".join(lines)


def to_ris(references: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for ref in references:
        lines.append(f"TY  - {ris_type(ref.get('entry_type', 'other'))}")
        lines.append(f"ID  - {ref['reference_id']}")
        lines.append(f"TI  - {ref.get('title', '')}")
        for author in ref.get("authors", []):
            lines.append(f"AU  - {author}")
        for tag, field in (
            ("PY", "year"),
            ("JO", "journal"),
            ("VL", "volume"),
            ("IS", "issue"),
            ("PB", "publisher"),
            ("DO", "doi"),
            ("UR", "url"),
        ):
            if ref.get(field):
                lines.append(f"{tag}  - {ref[field]}")
        pages = str(ref.get("pages", ""))
        if "–" in pages:
            start, end = pages.split("–", 1)
            lines.append(f"SP  - {start}")
            lines.append(f"EP  - {end}")
        elif pages:
            lines.append(f"SP  - {pages}")
        lines.append("ER  -")
        lines.append("")
    return "\n".join(lines)


def infer_contract_values(
    contract: Any,
    supplied: Any,
    manuscript: str,
    references: list[dict[str, Any]],
    citation_changes: list[dict[str, Any]],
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
        if "manuscript" in lower or "draft" in lower or "text" in lower:
            values[field] = manuscript
        elif "reference" in lower or "bibliograph" in lower:
            values[field] = references
        elif "change" in lower or "log" in lower:
            values[field] = citation_changes
        elif lower in {"case_id", "id"}:
            values[field] = case_id
        elif lower in {"status", "run_status"}:
            values[field] = status
    return values


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/citation_work.json")
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--output", default="/app/output")
    args = parser.parse_args(argv)
    output_dir = Path(args.output).resolve()
    work = load_json(Path(args.work).resolve())
    case_path = Path(args.case).resolve()
    case = load_json(case_path) if case_path.is_file() else {}
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    checks = {
        "reference_metadata": True,
        "reference_deduplication": True,
        "citation_groups": True,
        "citation_targets": True,
        "manuscript_sync": True,
        "numbering": True,
        "bibliography": True,
        "source_snapshot": True,
    }
    refs = work.get("references", [])
    reference_map: dict[str, dict[str, Any]] = {}
    doi_seen: set[str] = set()
    title_seen: set[str] = set()
    for ref in refs:
        reference_id = ref.get("reference_id")
        if not reference_id or reference_id in reference_map:
            errors.append({"code": "invalid_reference_id", "reference_id": reference_id})
            continue
        reference_map[reference_id] = ref
        if not ref.get("title"):
            checks["reference_metadata"] = False
            errors.append({"code": "reference_title_missing", "reference_id": reference_id})
        if not ref.get("year"):
            checks["reference_metadata"] = False
            warnings.append({"code": "reference_year_missing", "reference_id": reference_id})
        if ref.get("entry_type") not in REFERENCE_TYPES:
            checks["reference_metadata"] = False
            errors.append(
                {
                    "code": "invalid_reference_type",
                    "reference_id": reference_id,
                    "entry_type": ref.get("entry_type"),
                }
            )
        doi = normalize_doi(ref.get("doi", ""))
        if doi and not DOI_RE.match(doi):
            checks["reference_metadata"] = False
            errors.append(
                {"code": "invalid_doi", "reference_id": reference_id, "doi": doi}
            )
        title_key = normalize_title(ref.get("title", ""))
        if doi and doi in doi_seen:
            checks["reference_deduplication"] = False
            errors.append({"code": "duplicate_doi", "doi": doi})
        if not doi and title_key and title_key in title_seen:
            checks["reference_deduplication"] = False
            errors.append({"code": "duplicate_title", "title": ref.get("title")})
        doi_seen.add(doi)
        title_seen.add(title_key)
        if ref.get("metadata_status") in {"invalid_doi", "mismatch", "doi_not_found"}:
            errors.append(
                {
                    "code": "reference_metadata_unverified",
                    "reference_id": reference_id,
                    "status": ref.get("metadata_status"),
                }
            )
        elif ref.get("metadata_status") == "unavailable":
            warnings.append(
                {"code": "reference_lookup_unavailable", "reference_id": reference_id}
            )

    units = work.get("units", [])
    occurrence_order: list[str] = []
    citation_changes: list[dict[str, Any]] = []
    citation_audit: list[dict[str, Any]] = []
    for unit in units:
        annotated = str(unit.get("annotated_text") or unit.get("text_template") or "")
        if unit.get("status") == "pending":
            checks["citation_groups"] = False
            errors.append({"code": "unit_pending_review", "unit_id": unit.get("unit_id")})
        group_map = unit.get("citation_groups", {})
        tokens = TOKEN_RE.findall(annotated)
        if unit.get("kind") == "heading" and tokens:
            checks["citation_groups"] = False
            errors.append(
                {"code": "citation_in_heading", "unit_id": unit.get("unit_id")}
            )
        for group_id in tokens:
            group = group_map.get(group_id)
            if not group:
                checks["citation_groups"] = False
                errors.append(
                    {
                        "code": "citation_group_missing",
                        "unit_id": unit.get("unit_id"),
                        "group_id": group_id,
                    }
                )
                continue
            if group.get("status") == "unresolved" or not group.get("reference_ids"):
                checks["citation_targets"] = False
                errors.append(
                    {
                        "code": "citation_unresolved",
                        "unit_id": unit.get("unit_id"),
                        "group_id": group_id,
                    }
                )
                continue
            if (
                (group.get("status") in {"inserted", "new"} or not group.get("original_marker"))
                and not str(group.get("rationale") or "").strip()
            ):
                checks["citation_groups"] = False
                errors.append(
                    {
                        "code": "new_citation_without_rationale",
                        "unit_id": unit.get("unit_id"),
                        "group_id": group_id,
                    }
                )
            citation_audit.append(
                {
                    "unit_id": unit.get("unit_id"),
                    "group_id": group_id,
                    "sentence": unit.get("source_text", ""),
                    "original_marker": group.get("original_marker", ""),
                    "reference_ids": group.get("reference_ids", []),
                    "rationale": group.get("rationale", ""),
                    "status": group.get("status"),
                }
            )
            for ref_id in group.get("reference_ids", []):
                if ref_id not in reference_map:
                    checks["citation_targets"] = False
                    errors.append(
                        {
                            "code": "unknown_reference",
                            "unit_id": unit.get("unit_id"),
                            "reference_id": ref_id,
                        }
                    )
                elif ref_id not in occurrence_order:
                    occurrence_order.append(ref_id)
        for group_id in group_map:
            if group_id not in tokens:
                warnings.append(
                    {
                        "code": "unused_citation_group",
                        "unit_id": unit.get("unit_id"),
                        "group_id": group_id,
                    }
                )
        # Old numeric markers may be legitimate numeric content, so only flag bracket groups.
        if NUMERIC_MARKER_RE.search(annotated) and not tokens:
            warnings.append(
                {"code": "possible_raw_numeric_citation", "unit_id": unit.get("unit_id")}
            )

    if not occurrence_order:
        checks["citation_targets"] = False
        errors.append({"code": "no_citations", "detail": "No resolved citation was rendered."})
    include_uncited = bool(work.get("style", {}).get("include_uncited"))
    bibliography_order = list(occurrence_order)
    if include_uncited:
        for ref_id in reference_map:
            if ref_id not in bibliography_order:
                bibliography_order.append(ref_id)
    numbers = {
        ref_id: index for index, ref_id in enumerate(occurrence_order, start=1)
    }
    style = work.get("style", {})
    citation_style = style.get("citation_style", "gbt7714")
    rendered_units: list[dict[str, Any]] = []
    for unit in units:
        annotated = str(unit.get("annotated_text") or unit.get("text_template") or "")

        def replace_token(match: re.Match[str]) -> str:
            group_id = match.group(1)
            group = unit.get("citation_groups", {}).get(group_id, {})
            refs_in_group = [
                reference_map[ref_id]
                for ref_id in group.get("reference_ids", [])
                if ref_id in reference_map
            ]
            if not refs_in_group:
                return match.group(0)
            rendered = render_citation(refs_in_group, citation_style, numbers)
            citation_changes.append(
                {
                    "unit_id": unit.get("unit_id"),
                    "group_id": group_id,
                    "original": group.get("original_marker", ""),
                    "rendered": rendered,
                    "reference_ids": group.get("reference_ids", []),
                    "change_type": (
                        "insert"
                        if not group.get("original_marker")
                        else "format"
                    ),
                    "reason": group.get("rationale")
                    or "Synchronized the citation to the target style and numbering.",
                }
            )
            return rendered

        rendered_text = TOKEN_RE.sub(replace_token, annotated)
        if TOKEN_RE.search(rendered_text):
            checks["manuscript_sync"] = False
            errors.append(
                {"code": "citation_token_remaining", "unit_id": unit.get("unit_id")}
            )
        rendered_units.append(
            {
                "unit_id": unit.get("unit_id"),
                "kind": unit.get("kind", "paragraph"),
                "paragraph_index": unit.get("paragraph_index"),
                "sentence_index": unit.get("sentence_index"),
                "source_text": unit.get("source_text"),
                "rendered_text": rendered_text,
                "citation_groups": unit.get("citation_groups", {}),
                "status": unit.get("status"),
                "claim_note": unit.get("claim_note", ""),
                "changes": unit.get("changes", []),
                "uncertainty": unit.get("uncertainty", []),
            }
        )

    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for unit in rendered_units:
        grouped[int(unit.get("paragraph_index") or 1)].append(unit)
    body = "\n\n".join(
        " ".join(
            unit["rendered_text"]
            for unit in sorted(grouped[paragraph], key=lambda item: item["sentence_index"])
        )
        for paragraph in sorted(grouped)
    )
    bibliography = [
        format_reference(
            reference_map[ref_id],
            citation_style,
            numbers.get(ref_id),
        )
        for ref_id in bibliography_order
    ]
    heading = "## References" if citation_style != "gbt7714" else "## 参考文献"
    if len(bibliography) != len(bibliography_order):
        checks["bibliography"] = False
        errors.append(
            {
                "code": "bibliography_length_mismatch",
                "expected": len(bibliography_order),
                "actual": len(bibliography),
            }
        )
    manuscript = body.rstrip() + "\n\n" + heading + "\n\n" + "\n\n".join(bibliography) + "\n"
    source_snapshot = work.get("source_snapshot", {})
    if not source_snapshot:
        warnings.append(
            {"code": "source_snapshot_missing", "detail": "No source snapshot metadata."}
        )
    status = "success" if not errors and not warnings else "partial"
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    contract_values = infer_contract_values(
        contract,
        work.get("contract_values", {}),
        manuscript,
        [reference_map[ref_id] for ref_id in bibliography_order],
        citation_changes,
        str(work.get("case_id", "")),
        status,
    )
    result = {
        "schema": "academic-citation-manager/v1",
        "case_id": work.get("case_id"),
        "status": status,
        "identity": {
            "created_at": utc_now(),
            "skill_version": VERSION,
        },
        "output_contract": contract,
        "contract_values": contract_values,
        "style": style,
        "summary": {
            "sentences": len(rendered_units),
            "references_input": len(refs),
            "references_cited": len(occurrence_order),
            "citations": sum(len(unit.get("citation_groups", {})) for unit in units),
            "errors": len(errors),
            "warnings": len(warnings),
        },
        "manuscript": manuscript,
        "body": body,
        "bibliography": bibliography,
        "references": [reference_map[ref_id] for ref_id in bibliography_order],
        "citation_changes": citation_changes,
        "merge_decisions": work.get("merge_decisions", []),
        "verification": {
            "checks": checks,
            "errors": errors,
            "warnings": warnings,
        },
        "sources": source_snapshot,
        "uncertainties": work.get("uncertainties", []),
    }
    write_json(output_dir / "result.json", result)
    write_json(output_dir / "verification.json", result["verification"])
    write_json(output_dir / "citation_changes.json", citation_changes)
    (output_dir / "manuscript.md").write_text(manuscript, encoding="utf-8")
    (output_dir / "references.bib").write_text(
        to_bibtex(result["references"]), encoding="utf-8"
    )
    (output_dir / "references.ris").write_text(
        to_ris(result["references"]), encoding="utf-8"
    )
    (output_dir / "citation_audit.md").write_text(
        "# Citation Audit\n\n"
        + "\n".join(
            f"- `{item['unit_id']}` / `{item['group_id']}` → "
            f"{', '.join(item['reference_ids'])} — {item.get('rationale') or 'existing citation'}"
            for item in citation_audit
        )
        + "\n",
        encoding="utf-8",
    )
    (output_dir / "references.formatted.md").write_text(
        "\n\n".join(bibliography) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": status,
                "case_id": result["case_id"],
                "references": len(result["references"]),
                "citation_changes": len(citation_changes),
                "errors": len(errors),
                "warnings": len(warnings),
                "result": str(output_dir / "result.json"),
                "manuscript": str(output_dir / "manuscript.md"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
