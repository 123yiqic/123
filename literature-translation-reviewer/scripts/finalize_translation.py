#!/usr/bin/env python3
"""Validate translated units and write the final evidence-linked result."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any


VERSION = "1.0.0"
NUMBER_RE = re.compile(r"(?<![A-Za-z])\d+(?:[.,]\d+)?(?:\s*[×x]\s*10\^?[-+]?\d+)?")
CITATION_RE = re.compile(
    r"\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]|"
    r"\([A-Z][A-Za-z' -]+(?:\s+et\s+al\.)?,?\s+\d{4}[a-z]?\)"
)
FORMULA_RE = re.compile(
    r"\$\$?.*?\$\$?|\\\(.+?\\\)|\\\[.+?\\\]|\\begin\{[^}]+\}.*?\\end\{[^}]+\}",
    re.DOTALL,
)
LABEL_RE = re.compile(
    r"\b(?:Fig(?:ure)?|Table|Eq(?:uation)?|Section|Sec\.)\s*[A-Z]?\d+(?:[a-z])?\b",
    re.I,
)
ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9-]{1,12}\b")
TARGET_MARKERS = {
    "zh-CN": {
        "negation": ["不", "未", "无", "没有", "不能", "无法", "并非", "而非", "不得"],
        "hedging": ["可能", "也许", "提示", "表明", "似乎", "潜在", "或许", "推测"],
        "causality": ["因为", "由于", "因此", "从而", "导致", "说明", "使得", "源于"],
        "limitation": ["仅", "只有", "限制", "局限", "假设", "本研究", "范围"],
        "comparison": ["高于", "低于", "较大", "较小", "大于", "小于", "相比", "增加", "减少"],
    },
    "en": {
        "negation": ["not", "no", "never", "without", "cannot", "rather than", "neither", "nor"],
        "hedging": ["may", "might", "could", "suggest", "indicate", "likely", "appear", "potential", "possible"],
        "causality": ["because", "therefore", "thus", "hence", "due to", "result in", "lead to"],
        "limitation": ["only", "limited", "limitation", "assume", "in this study", "restricted"],
        "comparison": ["higher", "lower", "greater", "less", "than", "compared", "increase", "decrease"],
    },
}


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def token_counter(text: str, pattern: re.Pattern[str]) -> Counter[str]:
    return Counter(match.group(0).strip() for match in pattern.finditer(text))


def protected_counter(text: str) -> dict[str, Counter[str]]:
    return {
        "numbers": Counter(NUMBER_RE.findall(text)),
        "citations": Counter(CITATION_RE.findall(text)),
        "formulas": Counter(FORMULA_RE.findall(text)),
        "labels": Counter(LABEL_RE.findall(text)),
        "acronyms": Counter(ACRONYM_RE.findall(text)),
    }


def translated_text(work: dict[str, Any], unit: dict[str, Any]) -> str:
    if unit.get("kind") == "table":
        rows = work.get("translated_rows", [])
        if rows:
            return "\n".join("\t".join("" if cell is None else str(cell) for cell in row) for row in rows)
    return str(work.get("translated_text") or "")


def has_marker(text: str, markers: list[str], language: str) -> bool:
    lower = text.lower() if language == "en" else text
    return any(marker.lower() in lower for marker in markers)


def infer_contract_values(
    contract: Any,
    agent_values: Any,
    translation: list[dict[str, Any]],
    glossary: list[dict[str, Any]],
    case_id: str,
    status: str,
) -> dict[str, Any]:
    values = dict(agent_values) if isinstance(agent_values, dict) else {}
    if not isinstance(contract, dict):
        return values
    for key in contract:
        if key in values and values[key] not in (None, "", [], {}):
            continue
        lower = key.lower()
        if lower in {"translation", "translations", "bilingual", "bilingual_translation"}:
            values[key] = translation
        elif lower in {"glossary", "terminology", "terms"}:
            values[key] = glossary
        elif lower in {"case_id", "id"}:
            values[key] = case_id
        elif lower in {"status", "run_status"}:
            values[key] = status
        elif lower in {"translated_text", "translation_text"}:
            values[key] = "\n\n".join(
                item.get("translated_text", "") for item in translation
            )
    return values


def bilingual_markdown(result: dict[str, Any]) -> str:
    lines = [
        f"# 文献双语对照 / Literature Translation: {result['case_id']}",
        "",
        f"- 状态 / Status: **{result['status']}**",
        f"- 目标语言 / Target language: `{result['identity']['target_language']}`",
        f"- 完整度 / Coverage: {result['verification']['coverage_ratio']:.1%}",
        "",
        "## 术语表 / Glossary",
        "",
        "| 原文术语 | 译文术语 | 依据 |",
        "|---|---|---|",
    ]
    for term in result.get("glossary", []):
        source = str(term.get("source_term", "")).replace("|", "\\|")
        target = str(term.get("target_term", "")).replace("|", "\\|")
        evidence = ", ".join(term.get("evidence_units", [])[:3])
        lines.append(f"| {source} | {target} | {evidence} |")
    lines.extend(["", "## 双语段落 / Aligned paragraphs", ""])
    for unit in result.get("translation", []):
        lines.extend(
            [
                f"### {unit['unit_id']} · p.{unit['page']} · {unit['kind']}",
                "",
                "**原文 / Source**",
                "",
                unit.get("source_text", ""),
                "",
                "**译文 / Translation**",
                "",
                unit.get("translated_text", "") or "[未翻译 / untranslated]",
                "",
                f"- Evidence: `{unit.get('block_id')}` · bbox `{unit.get('bbox')}`",
            ]
        )
        if unit.get("translation_rationale"):
            lines.append(f"- 译法 / Rationale: {unit['translation_rationale']}")
        if unit.get("relation_checks"):
            lines.append(
                "- 关系校验 / Relation checks: "
                + json.dumps(unit["relation_checks"], ensure_ascii=False)
            )
        if unit.get("uncertainty"):
            lines.append(
                "- 不确定项 / Uncertainty: "
                + "; ".join(str(item) for item in unit["uncertainty"])
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/translation_work.json")
    parser.add_argument("--units", default="/app/output/translation_units.json")
    parser.add_argument("--manifest", default="/app/output/translation_manifest.json")
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--output", default="/app/output")
    args = parser.parse_args(argv)

    output_dir = Path(args.output).resolve()
    work = load_json(Path(args.work).resolve())
    units = load_json(Path(args.units).resolve())
    manifest = load_json(Path(args.manifest).resolve())
    case_path = Path(args.case).resolve()
    case = load_json(case_path) if case_path.is_file() else {}
    unit_map = {unit["unit_id"]: unit for unit in units}
    work_units = work.get("units", [])
    work_map = {unit["unit_id"]: unit for unit in work_units}
    target_language = work.get("target_language") or manifest.get("target_language") or "zh-CN"
    markers = TARGET_MARKERS.get("en" if target_language == "en" else "zh-CN")
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    checks = {
        "coverage": True,
        "source_integrity": True,
        "glossary_complete": True,
        "glossary_consistency": True,
        "protected_tokens": True,
        "relations": True,
        "no_placeholders": True,
    }
    completed_units = 0
    translation: list[dict[str, Any]] = []
    protected_totals = {
        "numbers": 0,
        "citations": 0,
        "formulas": 0,
    }

    missing = sorted(set(unit_map) - set(work_map))
    extra = sorted(set(work_map) - set(unit_map))
    if missing or extra:
        checks["coverage"] = False
        errors.append({"code": "unit_set_mismatch", "missing": missing, "extra": extra})

    glossary = work.get("glossary", [])
    for term in glossary:
        if term.get("required") and not str(term.get("target_term") or "").strip():
            checks["glossary_complete"] = False
            errors.append(
                {"code": "missing_glossary_translation", "term": term.get("source_term")}
            )
    glossary_map = {
        term["source_term"].lower(): term
        for term in glossary
        if term.get("source_term")
    }

    for source_unit in units:
        unit_id = source_unit["unit_id"]
        entry = work_map.get(unit_id, {})
        source = source_unit["source_text"]
        target = translated_text(entry, source_unit)
        status = entry.get("status", "pending")
        if entry.get("source_sha256") != source_unit.get("source_sha256") or sha256_text(source) != source_unit.get(
            "source_sha256"
        ):
            checks["source_integrity"] = False
            errors.append({"code": "source_changed", "unit_id": unit_id})

        if source_unit.get("kind") == "formula":
            if target.strip() != source.strip():
                checks["protected_tokens"] = False
                errors.append({"code": "formula_changed", "unit_id": unit_id})
            if status == "not_applicable":
                completed_units += 1
        elif status == "pending" or not target.strip() or "[待翻译 / TODO]" in target:
            checks["coverage"] = False
            checks["no_placeholders"] = False
            errors.append({"code": "unit_untranslated", "unit_id": unit_id})
        elif status == "cannot_translate":
            if not entry.get("uncertainty"):
                checks["coverage"] = False
                errors.append({"code": "cannot_translate_without_reason", "unit_id": unit_id})
            warnings.append({"code": "unit_not_translated", "unit_id": unit_id})
        else:
            completed_units += 1

        if source_unit.get("kind") == "table":
            source_rows = source_unit.get("table_rows", [])
            target_rows = entry.get("translated_rows", [])
            if source_rows and (
                len(source_rows) != len(target_rows)
                or any(len(source_row) != len(target_row) for source_row, target_row in zip(source_rows, target_rows))
            ):
                checks["coverage"] = False
                errors.append({"code": "table_shape_changed", "unit_id": unit_id})

        source_tokens = protected_counter(source)
        target_tokens = protected_counter(target)
        for kind in protected_totals:
            protected_totals[kind] += sum(source_tokens[kind].values())
        for kind, counts in source_tokens.items():
            missing_tokens = counts - target_tokens[kind]
            if missing_tokens:
                checks["protected_tokens"] = False
                errors.append(
                    {
                        "code": "protected_token_missing",
                        "unit_id": unit_id,
                        "kind": kind,
                        "tokens": list(missing_tokens.elements()),
                    }
                )

        for source_term, term in glossary_map.items():
            if source_term not in source.lower():
                continue
            target_term = str(term.get("target_term") or "").strip()
            if target_term and target.lower().count(target_term.lower()) < source.lower().count(source_term):
                checks["glossary_consistency"] = False
                errors.append(
                    {
                        "code": "glossary_term_mismatch",
                        "unit_id": unit_id,
                        "source_term": term.get("source_term"),
                        "expected_target_term": target_term,
                    }
                )

        relation_checks = entry.get("relation_checks", {})
        for category in source_unit.get("relations", {}):
            if status == "translated" and not str(relation_checks.get(category) or "").strip():
                checks["relations"] = False
                errors.append(
                    {
                        "code": "relation_review_missing",
                        "unit_id": unit_id,
                        "category": category,
                    }
                )
            if status == "translated" and category in {"negation", "hedging", "causality"}:
                if not has_marker(target, markers[category], target_language):
                    checks["relations"] = False
                    errors.append(
                        {
                            "code": "relation_marker_missing",
                            "unit_id": unit_id,
                            "category": category,
                        }
                    )
            elif status == "translated" and category in {"limitation", "comparison"}:
                if not has_marker(target, markers[category], target_language):
                    warnings.append(
                        {
                            "code": "relation_marker_review",
                            "unit_id": unit_id,
                            "category": category,
                        }
                    )

        if status == "translated" and source.strip() and target.strip() and target_language != "en":
            ratio = len(target) / max(1, len(source))
            if ratio < 0.20 or ratio > 5.0:
                warnings.append(
                    {"code": "length_ratio_outlier", "unit_id": unit_id, "ratio": round(ratio, 3)}
                )

        translation.append(
            {
                "unit_id": unit_id,
                "block_id": source_unit.get("block_id"),
                "page": source_unit.get("page"),
                "bbox": source_unit.get("bbox"),
                "kind": source_unit.get("kind"),
                "source_text": source,
                "translated_text": target,
                "translated_rows": entry.get("translated_rows", []),
                "status": status,
                "glossary_terms": entry.get("glossary_terms", []),
                "relation_checks": relation_checks,
                "translation_rationale": entry.get("translation_rationale", ""),
                "uncertainty": entry.get("uncertainty", []),
                "source_sha256": source_unit.get("source_sha256"),
            }
        )

    coverage_ratio = completed_units / max(1, len(units))
    if errors or warnings:
        final_status = "partial"
    else:
        final_status = "success"
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    prior_result_path = output_dir / "result.json"
    prior = load_json(prior_result_path) if prior_result_path.is_file() else {}
    contract_values = infer_contract_values(
        contract,
        work.get("contract_values", prior.get("contract_values", {})),
        translation,
        glossary,
        str(work.get("case_id") or manifest.get("case_id") or ""),
        final_status,
    )
    parse_result_path = output_dir / "parse" / "result.json"
    parse_result = load_json(parse_result_path) if parse_result_path.is_file() else {}
    uncertainties = list(parse_result.get("uncertainties", []))
    uncertainties.extend(work.get("global_uncertainties", []))
    for item in translation:
        for note in item.get("uncertainty", []):
            uncertainties.append({"unit_id": item["unit_id"], "message": str(note)})
    result = {
        "schema": "literature-translation-reviewer/v1",
        "identity": {
            "case_id": work.get("case_id") or manifest.get("case_id"),
            "created_at": utc_now(),
            "target_language": target_language,
            "skill_version": VERSION,
        },
        "case_id": work.get("case_id") or manifest.get("case_id"),
        "status": final_status,
        "task": prior.get("task", ""),
        "output_contract": contract,
        "contract_values": contract_values,
        "summary": {
            "source_documents": len(parse_result.get("documents", [])),
            "translation_units": len(units),
            "completed_units": completed_units,
            "required_glossary_terms": sum(bool(term.get("required")) for term in glossary),
            "errors": len(errors),
            "warnings": len(warnings),
        },
        "glossary": glossary,
        "translation": translation,
        "verification": {
            "checks": checks,
            "coverage_ratio": coverage_ratio,
            "errors": errors,
            "warnings": warnings,
            "protected_token_counts": protected_totals,
        },
        "sources": prior.get("sources", []),
        "uncertainties": uncertainties,
        "changes": [
            {
                "change": "translation_completed_and_verified",
                "detail": "Applied the reviewed glossary, preserved protected source tokens, and aligned every translated unit to its page and bbox.",
            }
        ]
        + ([{"change": "validation_requires_fixes", "detail": f"{len(errors)} validation error(s) remain."}] if errors else []),
    }
    write_json(output_dir / "verification.json", result["verification"])
    write_json(output_dir / "result.json", result)
    (output_dir / "bilingual.md").write_text(bilingual_markdown(result), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": final_status,
                "case_id": result["case_id"],
                "coverage_ratio": coverage_ratio,
                "errors": len(errors),
                "warnings": len(warnings),
                "result": str(output_dir / "result.json"),
                "bilingual": str(output_dir / "bilingual.md"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
