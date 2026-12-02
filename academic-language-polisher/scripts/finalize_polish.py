#!/usr/bin/env python3
"""Validate polished text and emit a complete manuscript plus sentence-level change log."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


VERSION = "1.0.0"
NUMBER_UNIT_RE = re.compile(
    r"(?<![A-Za-z])\d+(?:[.,]\d+)?(?:\s*[×x]\s*10\^?[-+]?\d+)?"
    r"(?:\s*(?:%|‰|°C|°F|K|Pa|kPa|MPa|GPa|mM|μM|nM|mol|mmol|kg|mg|μg|"
    r"km|cm|mm|μm|nm|ms|μs|ns|s|min|h|Hz|kHz|MHz|GHz|V|mV|A|mA|"
    r"W|kW|J|kJ|N|m/s|m2/s|mol/L|mg/L|eV|Da|kDa|ppm|ppb))?"
)
CITATION_RE = re.compile(
    r"\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]|"
    r"\([A-Z][A-Za-z' -]+(?:\s+et\s+al\.)?,?\s+\d{4}[a-z]?\)"
)
LABEL_RE = re.compile(
    r"\b(?:Fig(?:ure)?|Table|Eq(?:uation)?|Section|Sec\.)\s*[A-Z]?\d+(?:[a-z])?\b",
    re.I,
)
FORMULA_RE = re.compile(
    r"\$\$?.*?\$\$?|\\\(.+?\\\)|\\\[.+?\\\]|\\begin\{[^}]+\}.*?\\end\{[^}]+\}",
    re.DOTALL,
)
HEDGE_RE = re.compile(
    r"\b(?:may|might|could|suggest(?:s|ed)?|indicat(?:e|es|ed)|appears?|likely|"
    r"potential(?:ly)?|probably|possibly|seems?)\b",
    re.I,
)
NEGATION_RE = re.compile(
    r"\b(?:not|no|never|none|without|cannot|neither|nor|rather than)\b",
    re.I,
)
CAUSAL_RE = re.compile(
    r"\b(?:cause|because|therefore|thus|due to|leads? to|result(?:s|ed)? in)\b",
    re.I,
)
LIMITATION_RE = re.compile(
    r"\b(?:only|limited to|under the assumption|in this study|among [^,.;]{1,60}|"
    r"for [^,.;]{1,60})\b",
    re.I,
)
CHANGE_TYPES = {
    "grammar",
    "syntax",
    "terminology",
    "clarity",
    "concision",
    "tone",
    "cohesion",
    "formatting",
}
TARGET_MARKERS = {
    "en": {
        "hedging": ["may", "might", "could", "suggest", "indicate", "likely", "potential", "possible"],
        "negation": ["not", "no", "never", "without", "cannot", "neither", "nor", "rather than"],
        "causality": ["because", "therefore", "thus", "due to", "lead", "result"],
        "limitation": ["only", "limited", "assumption", "in this study", "among", "for"],
    },
    "zh": {
        "hedging": ["可能", "也许", "提示", "表明", "似乎", "潜在", "或许", "推测"],
        "negation": ["不", "未", "无", "没有", "不能", "无法", "并非", "而非", "不得"],
        "causality": ["因为", "由于", "因此", "从而", "导致", "使得"],
        "limitation": ["仅", "只有", "限制", "局限", "假设", "本研究", "范围"],
    },
}


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def token_counter(text: str, pattern: re.Pattern[str]) -> Counter[str]:
    return Counter(match.group(0).strip() for match in pattern.finditer(text))


def markers_present(text: str, category: str, language: str) -> bool:
    values = TARGET_MARKERS["zh" if language.startswith("zh") else "en"][category]
    lower = text.lower() if not language.startswith("zh") else text
    return any(value.lower() in lower for value in values)


def assemble_text(segments: list[dict[str, Any]], polished: bool) -> str:
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for segment in segments:
        grouped[(segment["source_id"], segment["paragraph_index"])].append(segment)
    lines: list[str] = []
    for key in sorted(grouped):
        values = sorted(grouped[key], key=lambda item: item["sentence_index"])
        text = (
            " ".join(item["polished_text"] if polished else item["source_text"] for item in values)
            if values and values[0]["kind"] not in {"heading", "list_item"}
            else "\n".join(item["polished_text"] if polished else item["source_text"] for item in values)
        )
        lines.append(text)
    return "\n\n".join(lines).strip() + "\n"


def change_log_markdown(segments: list[dict[str, Any]]) -> str:
    lines = ["# 学术润色修改记录 / Change Log", ""]
    for segment in segments:
        if segment["status"] == "unchanged":
            continue
        lines.extend(
            [
                f"## {segment['unit_id']}",
                "",
                f"**原文 / Source:** {segment['source_text']}",
                "",
                f"**改文 / Revised:** {segment['polished_text']}",
                "",
            ]
        )
        for change in segment.get("changes", []):
            lines.append(
                f"- **{change.get('type')}** — {change.get('reason')}"
            )
        if segment.get("uncertainty"):
            lines.append("- **Uncertainty:** " + "; ".join(segment["uncertainty"]))
        lines.append("")
    return "\n".join(lines)


def export_docx(
    source_path: Path, segments: list[dict[str, Any]], output_path: Path
) -> dict[str, Any]:
    """Clone the source DOCX and replace non-empty paragraph text in order."""
    try:
        from docx import Document
    except ImportError:
        return {"status": "unavailable", "error": "python-docx is not installed"}
    if source_path.suffix.lower() != ".docx" or not source_path.is_file():
        return {"status": "not_applicable"}
    document = Document(str(source_path))
    paragraphs = [paragraph for paragraph in document.paragraphs if paragraph.text.strip()]
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for segment in segments:
        grouped[int(segment.get("paragraph_index") or 0)].append(segment)
    replaced = 0
    for paragraph_index, values in sorted(grouped.items()):
        if paragraph_index < 1 or paragraph_index > len(paragraphs):
            continue
        replacement = " ".join(
            item["polished_text"]
            for item in sorted(values, key=lambda item: item.get("sentence_index", 0))
        )
        paragraph = paragraphs[paragraph_index - 1]
        if paragraph.runs:
            paragraph.runs[0].text = replacement
            for run in paragraph.runs[1:]:
                run.text = ""
        else:
            paragraph.add_run(replacement)
        replaced += 1
    document.save(str(output_path))
    preview_status = "unavailable"
    for command in ("soffice", "libreoffice"):
        executable = shutil.which(command)
        if not executable:
            continue
        try:
            completed = subprocess.run(
                [
                    executable,
                    "--headless",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    str(output_path.parent),
                    str(output_path),
                ],
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=120,
            )
            if completed.returncode == 0:
                preview_status = "pdf"
                break
        except Exception:
            continue
    return {
        "status": "success",
        "path": str(output_path.name),
        "paragraphs_replaced": replaced,
        "preview_status": preview_status,
    }


def infer_contract_values(
    contract: Any,
    supplied: Any,
    polished_text: str,
    segments: list[dict[str, Any]],
    glossary: list[dict[str, Any]],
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
        if "polish" in lower or "manuscript" in lower or "text" in lower:
            values[field] = polished_text
        elif "change" in lower or "log" in lower:
            values[field] = segments
        elif "glossary" in lower or "term" in lower:
            values[field] = glossary
        elif lower in {"case_id", "id"}:
            values[field] = case_id
        elif lower in {"status", "run_status"}:
            values[field] = status
    return values


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/polish_work.json")
    parser.add_argument("--units", default="/app/output/polish_units.json")
    parser.add_argument("--sources", default="/app/output/sources.json")
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--output", default="/app/output")
    args = parser.parse_args(argv)
    output_dir = Path(args.output).resolve()
    work = load_json(Path(args.work).resolve())
    units = load_json(Path(args.units).resolve())
    sources = load_json(Path(args.sources).resolve())
    case_path = Path(args.case).resolve()
    case = load_json(case_path) if case_path.is_file() else {}
    work_map = {item["unit_id"]: item for item in work.get("units", [])}
    style = work.get("style_guide", {})
    target_language = style.get("target_language", "en")
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    checks = {
        "coverage": True,
        "source_integrity": True,
        "protected_tokens": True,
        "relations": True,
        "glossary_complete": True,
        "glossary_consistent": True,
        "change_log": True,
        "tone": True,
        "no_placeholders": True,
    }
    glossary = work.get("glossary", [])
    for term in glossary:
        if term.get("required") and not str(term.get("target_term") or "").strip():
            checks["glossary_complete"] = False
            errors.append({"code": "glossary_term_missing", "term": term.get("source_term")})
    segments: list[dict[str, Any]] = []
    changed = 0
    for source in units:
        unit_id = source["unit_id"]
        entry = work_map.get(unit_id)
        if entry is None:
            checks["coverage"] = False
            errors.append({"code": "unit_missing", "unit_id": unit_id})
            continue
        polished = str(entry.get("polished_text") or "").strip()
        status = entry.get("status", "pending")
        if not polished or status == "pending" or "[待润色 / TODO]" in polished:
            checks["coverage"] = False
            checks["no_placeholders"] = False
            errors.append({"code": "unit_unpolished", "unit_id": unit_id})
            polished = source["source_text"]
        if entry.get("source_sha256") != source.get("source_sha256") or sha256_text(
            source["source_text"]
        ) != source.get("source_sha256"):
            checks["source_integrity"] = False
            errors.append({"code": "source_changed", "unit_id": unit_id})
        is_changed = normalize_text(polished) != normalize_text(source["source_text"])
        if is_changed:
            changed += 1
            changes = entry.get("changes", [])
            if not changes:
                checks["change_log"] = False
                errors.append({"code": "changed_without_log", "unit_id": unit_id})
            else:
                has_pair = False
                for change in changes:
                    if change.get("type") not in CHANGE_TYPES:
                        checks["change_log"] = False
                        errors.append(
                            {
                                "code": "invalid_change_type",
                                "unit_id": unit_id,
                                "type": change.get("type"),
                            }
                        )
                    if not str(change.get("reason") or "").strip():
                        checks["change_log"] = False
                        errors.append(
                            {"code": "change_reason_missing", "unit_id": unit_id}
                        )
                    before = str(change.get("before") or "")
                    after = str(change.get("after") or "")
                    if (
                        before
                        and after
                        and normalize_text(before) in normalize_text(source["source_text"])
                        and normalize_text(after) in normalize_text(polished)
                    ):
                        has_pair = True
                if not has_pair:
                    checks["change_log"] = False
                    errors.append(
                        {"code": "change_pair_not_traceable", "unit_id": unit_id}
                    )
            if status == "unchanged":
                checks["change_log"] = False
                errors.append({"code": "changed_but_marked_unchanged", "unit_id": unit_id})
        elif status == "changed":
            checks["change_log"] = False
            errors.append({"code": "unchanged_but_marked_changed", "unit_id": unit_id})

        for kind, pattern in (
            ("numbers_units", NUMBER_UNIT_RE),
            ("citations", CITATION_RE),
            ("labels", LABEL_RE),
            ("formulas", FORMULA_RE),
        ):
            missing = token_counter(source["source_text"], pattern) - token_counter(
                polished, pattern
            )
            if missing:
                checks["protected_tokens"] = False
                errors.append(
                    {
                        "code": "protected_token_missing",
                        "unit_id": unit_id,
                        "kind": kind,
                        "tokens": list(missing.elements()),
                    }
                )

        for category in source.get("relations", {}):
            if not markers_present(polished, category, target_language):
                checks["relations"] = False
                errors.append(
                    {
                        "code": "relation_strength_changed",
                        "unit_id": unit_id,
                        "category": category,
                    }
                )

        for term in glossary:
            if not term.get("target_term"):
                continue
            term_source = str(term.get("source_term") or "")
            if term_source.lower() not in source["source_text"].lower():
                continue
            variants = [term["target_term"]] + list(term.get("allowed_variants", []))
            if not any(str(value).lower() in polished.lower() for value in variants):
                checks["glossary_consistent"] = False
                errors.append(
                    {
                        "code": "glossary_term_not_applied",
                        "unit_id": unit_id,
                        "source_term": term_source,
                        "target_term": term["target_term"],
                    }
                )

        if target_language == "en":
            for colloquial in ("a lot of", "basically", "pretty good", "huge"):
                if colloquial in polished.lower():
                    checks["tone"] = False
                    warnings.append(
                        {
                            "code": "colloquial_expression",
                            "unit_id": unit_id,
                            "expression": colloquial,
                        }
                    )
        segments.append(
            {
                **source,
                "polished_text": polished,
                "status": "changed" if is_changed else "unchanged",
                "changes": entry.get("changes", []),
                "glossary_terms": entry.get("glossary_terms", []),
                "relation_checks": entry.get("relation_checks", {}),
                "rationale": entry.get("rationale", ""),
                "uncertainty": entry.get("uncertainty", []),
            }
        )

    polished_text = assemble_text(segments, polished=True)
    source_text = assemble_text(segments, polished=False)
    status = "success" if not errors and not warnings else "partial"
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    prior_path = output_dir / "result.json"
    prior = load_json(prior_path) if prior_path.is_file() else {}
    contract_values = infer_contract_values(
        contract,
        work.get("contract_values", {}),
        polished_text,
        segments,
        glossary,
        str(work.get("case_id", "")),
        status,
    )
    all_changes = [
        {"unit_id": segment["unit_id"], **change}
        for segment in segments
        for change in segment.get("changes", [])
    ]
    result = {
        "schema": "academic-language-polisher/v1",
        "case_id": work.get("case_id"),
        "status": status,
        "task": prior.get("task", ""),
        "identity": {
            "created_at": utc_now(),
            "skill_version": VERSION,
        },
        "output_contract": contract,
        "contract_values": contract_values,
        "style_guide": style,
        "summary": {
            "segments": len(segments),
            "changed_segments": changed,
            "change_records": len(all_changes),
            "source_characters": len(source_text),
            "polished_characters": len(polished_text),
            "errors": len(errors),
            "warnings": len(warnings),
        },
        "polished_text": polished_text,
        "segments": segments,
        "changes": all_changes,
        "glossary": glossary,
        "verification": {
            "checks": checks,
            "errors": errors,
            "warnings": warnings,
        },
        "sources": sources,
        "uncertainties": work.get("global_uncertainties", []),
        "revision_notes": work.get("revision_notes", []),
    }
    write_json(output_dir / "result.json", result)
    write_json(output_dir / "verification.json", result["verification"])
    write_json(output_dir / "changes.json", all_changes)
    (output_dir / "polished.md").write_text(polished_text, encoding="utf-8")
    (output_dir / "polished.txt").write_text(polished_text, encoding="utf-8")
    (output_dir / "change_log.md").write_text(
        change_log_markdown(segments), encoding="utf-8"
    )
    docx_export = {"status": "not_applicable"}
    for source in sources:
        source_path = Path(str(source.get("path", "")))
        if source_path.suffix.lower() == ".docx" and source_path.is_file():
            docx_export = export_docx(
                source_path, segments, output_dir / "polished.docx"
            )
            break
    result["editable_docx"] = docx_export
    write_json(output_dir / "result.json", result)
    print(
        json.dumps(
            {
                "status": status,
                "case_id": result["case_id"],
                "segments": len(segments),
                "changed_segments": changed,
                "errors": len(errors),
                "warnings": len(warnings),
                "result": str(output_dir / "result.json"),
                "polished": str(output_dir / "polished.md"),
                "change_log": str(output_dir / "change_log.md"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
