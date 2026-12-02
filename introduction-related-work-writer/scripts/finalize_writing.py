#!/usr/bin/env python3
"""Validate and finalize introduction, related work, gap, and contributions."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from collections import OrderedDict
from pathlib import Path
from typing import Any

from citation_core import format_reference, load_json, render_citation, write_json


VERSION = "1.0.2"
TOKEN_RE = re.compile(r"\[\[CITE:([A-Za-z0-9_-]+)\]\]")
NUMBER_RE = re.compile(r"(?<![A-Za-z])\d+(?:[.,]\d+)?(?:\s*[×x]\s*10\^?[-+]?\d+)?")


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/writing_work.json")
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--output", default="/app/output")
    args = parser.parse_args()
    output_dir = Path(args.output).resolve()
    work = load_json(Path(args.work).resolve())
    case_path = Path(args.case).resolve()
    case = load_json(case_path) if case_path.is_file() else {}
    references = {ref["reference_id"]: ref for ref in work.get("references", [])}
    evidence = {item["evidence_id"]: item for item in work.get("evidence_catalog", [])}
    evidence.update({item["evidence_id"]: item for item in work.get("own_evidence", [])})
    style = work.get("style", {})
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    checks = {
        "four_sections": True,
        "evidence_links": True,
        "citations": True,
        "citation_groups": True,
        "citation_targets": True,
        "related_grouping": True,
        "gap_derivation": True,
        "contributions_mapped": True,
        "numbers_supported": True,
        "reference_metadata": True,
    }
    occurrence_order: list[str] = []
    citation_changes: list[dict[str, Any]] = []
    used_evidence_ids: set[str] = set()

    def evidence_text(ids: list[str], label: str) -> str:
        nonlocal used_evidence_ids
        if not ids:
            checks["evidence_links"] = False
            errors.append({"code": "evidence_missing", "target": label})
            return ""
        text = ""
        for evidence_id in ids:
            if evidence_id not in evidence:
                checks["evidence_links"] = False
                errors.append(
                    {"code": "unknown_evidence", "target": label, "evidence_id": evidence_id}
                )
                continue
            used_evidence_ids.add(evidence_id)
            text += "\n" + str(evidence[evidence_id].get("quote", ""))
        return text

    def render_paragraph(
        paragraph: dict[str, Any], label: str, require_citation: bool = True
    ) -> tuple[str, str]:
        evidence_ids = paragraph.get("evidence_ids", [])
        evidence_value = evidence_text(evidence_ids, label)
        groups = paragraph.get("citation_groups", {})
        text = str(paragraph.get("text") or paragraph.get("paragraph") or "")
        tokens = TOKEN_RE.findall(text)
        if require_citation and not tokens:
            checks["citations"] = False
            errors.append({"code": "citation_missing", "target": label})
        for group_id in tokens:
            group = groups.get(group_id)
            if not group or not group.get("reference_ids"):
                checks["citation_groups"] = False if "citation_groups" in checks else False
                errors.append(
                    {"code": "citation_group_missing", "target": label, "group_id": group_id}
                )
                continue
            for ref_id in group["reference_ids"]:
                if ref_id not in references:
                    checks["citation_targets"] = False
                    errors.append(
                        {"code": "unknown_reference", "target": label, "reference_id": ref_id}
                    )
                elif ref_id not in occurrence_order:
                    occurrence_order.append(ref_id)
        unsupported = set(NUMBER_RE.findall(TOKEN_RE.sub("", text))) - set(
            NUMBER_RE.findall(evidence_value)
        )
        if unsupported:
            checks["numbers_supported"] = False
            errors.append(
                {"code": "unsupported_number", "target": label, "numbers": sorted(unsupported)}
            )

        def replace(match: re.Match[str]) -> str:
            group_id = match.group(1)
            group = groups.get(group_id, {})
            selected = [
                references[ref_id]
                for ref_id in group.get("reference_ids", [])
                if ref_id in references
            ]
            if not selected:
                return match.group(0)
            numbers = {
                ref_id: index for index, ref_id in enumerate(occurrence_order, start=1)
            }
            rendered = render_citation(
                selected, style.get("citation_style", "gbt7714"), numbers
            )
            citation_changes.append(
                {
                    "target": label,
                    "group_id": group_id,
                    "reference_ids": group.get("reference_ids", []),
                    "rendered": rendered,
                }
            )
            return rendered

        return TOKEN_RE.sub(replace, text), evidence_value

    writing = work.get("writing", {})
    background = writing.get("background", [])
    related_groups = writing.get("related_work", {}).get("groups", [])
    gap = writing.get("research_gap", {})
    contributions = writing.get("contributions", [])
    if not background or not related_groups or not gap.get("paragraph") or not contributions:
        checks["four_sections"] = False
        errors.append(
            {
                "code": "required_section_empty",
                "background": len(background),
                "related_groups": len(related_groups),
                "gap": bool(gap.get("paragraph")),
                "contributions": len(contributions),
            }
        )
    if len(related_groups) < 2:
        checks["related_grouping"] = False
        errors.append({"code": "too_few_related_groups", "count": len(related_groups)})

    rendered_background = []
    for index, paragraph in enumerate(background, start=1):
        rendered, _ = render_paragraph(paragraph, f"background.{index}")
        rendered_background.append({**paragraph, "rendered_text": rendered})

    rendered_groups = []
    for group in related_groups:
        if not group.get("axis") or not group.get("comparison_dimension"):
            checks["related_grouping"] = False
            errors.append(
                {"code": "related_group_axis_missing", "group_id": group.get("group_id")}
            )
        rendered, _ = render_paragraph(group, f"related.{group.get('group_id')}")
        if not group.get("reference_ids"):
            checks["related_grouping"] = False
            errors.append(
                {"code": "related_group_without_references", "group_id": group.get("group_id")}
            )
        rendered_groups.append({**group, "rendered_text": rendered})

    if len(gap.get("prior_evidence_ids", [])) < 2:
        checks["gap_derivation"] = False
        errors.append(
            {"code": "gap_needs_multiple_prior_sources", "count": len(gap.get("prior_evidence_ids", []))}
        )
    if not gap.get("own_evidence_ids"):
        checks["gap_derivation"] = False
        errors.append({"code": "gap_without_own_paper_link"})
    gap_for_render = dict(gap)
    gap_for_render["evidence_ids"] = list(
        dict.fromkeys(
            gap.get("prior_evidence_ids", []) + gap.get("own_evidence_ids", [])
        )
    )
    rendered_gap, _ = render_paragraph(gap_for_render, "research_gap")

    rendered_contributions = []
    for contribution in contributions:
        if not contribution.get("own_evidence_ids"):
            checks["contributions_mapped"] = False
            errors.append(
                {
                    "code": "contribution_without_own_evidence",
                    "contribution_id": contribution.get("contribution_id"),
                }
            )
        evidence_text(
            contribution.get("own_evidence_ids", []),
            f"contribution.{contribution.get('contribution_id')}",
        )
        contribution_for_render = dict(contribution)
        contribution_for_render["text"] = contribution.get("statement", "")
        contribution_for_render["evidence_ids"] = contribution.get("own_evidence_ids", [])
        rendered, _ = render_paragraph(
            contribution_for_render,
            f"contribution.{contribution.get('contribution_id')}",
            require_citation=False,
        )
        rendered_contributions.append({**contribution, "rendered_text": rendered})

    if not occurrence_order:
        checks["citation_targets"] = False
        errors.append({"code": "no_citations"})
    numbers = {ref_id: index for index, ref_id in enumerate(occurrence_order, start=1)}
    bibliography = [
        format_reference(
            references[ref_id],
            style.get("citation_style", "gbt7714"),
            numbers.get(ref_id),
        )
        for ref_id in occurrence_order
    ]
    for ref in references.values():
        if ref.get("metadata_status") in {"invalid_doi", "mismatch", "doi_not_found"}:
            checks["reference_metadata"] = False
            errors.append(
                {"code": "invalid_reference_metadata", "reference_id": ref["reference_id"]}
            )

    lines = ["# Introduction", "", "## Background", ""]
    lines.extend(
        item["rendered_text"] + "\n" for item in rendered_background
    )
    lines.extend(["## Related Work", ""])
    for group in rendered_groups:
        lines.extend(
            [
                f"### {group.get('axis')} ({group.get('comparison_dimension')})",
                "",
                group["rendered_text"],
                "",
            ]
        )
    lines.extend(["## Research Gap", "", rendered_gap + "\n", "## Contributions", ""])
    for index, contribution in enumerate(rendered_contributions, start=1):
        lines.append(f"{index}. {contribution['rendered_text']}")
    lines.extend(["", "## References", "", *bibliography])
    manuscript = "\n".join(lines).rstrip() + "\n"
    status = "success" if not errors and not warnings else "partial"
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    contract_values = {}
    if isinstance(contract, dict):
        for field in contract:
            lower = field.lower()
            if "manuscript" in lower or "introduction" in lower or "text" in lower:
                contract_values[field] = manuscript
            elif "reference" in lower or "bibliograph" in lower:
                contract_values[field] = [references[ref_id] for ref_id in occurrence_order]
            elif "contribution" in lower:
                contract_values[field] = rendered_contributions
            elif "gap" in lower:
                contract_values[field] = rendered_gap
            elif "status" in lower:
                contract_values[field] = status
    contract_values.update(work.get("contract_values", {}))
    result = {
        "schema": "introduction-related-work-writer/v1",
        "case_id": work.get("case_id"),
        "status": status,
        "identity": {"created_at": utc_now(), "skill_version": VERSION},
        "output_contract": contract,
        "contract_values": contract_values,
        "style": style,
        "summary": {
            "background_paragraphs": len(rendered_background),
            "related_groups": len(rendered_groups),
            "contributions": len(rendered_contributions),
            "citations": len(citation_changes),
            "errors": len(errors),
            "warnings": len(warnings),
        },
        "manuscript": manuscript,
        "writing": {
            "background": rendered_background,
            "related_work": {"groups": rendered_groups},
            "research_gap": {**gap, "rendered_text": rendered_gap},
            "contributions": rendered_contributions,
        },
        "references": [references[ref_id] for ref_id in occurrence_order],
        "citation_changes": citation_changes,
        "evidence_used": sorted(used_evidence_ids),
        "verification": {"checks": checks, "errors": errors, "warnings": warnings},
        "uncertainties": work.get("uncertainties", []),
    }
    write_json(output_dir / "result.json", result)
    write_json(output_dir / "verification.json", result["verification"])
    write_json(output_dir / "writing.json", result["writing"])
    write_json(output_dir / "evidence_used.json", result["evidence_used"])
    (output_dir / "writing.md").write_text(manuscript, encoding="utf-8")
    print(
        json.dumps(
            {
                "status": status,
                "case_id": result["case_id"],
                "background": len(rendered_background),
                "related_groups": len(rendered_groups),
                "contributions": len(rendered_contributions),
                "errors": len(errors),
                "warnings": len(warnings),
                "result": str(output_dir / "result.json"),
                "manuscript": str(output_dir / "writing.md"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
