#!/usr/bin/env python3
"""Prepare evidence-linked translation units and a glossary from a real PDF."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


VERSION = "1.0.2"
STOPWORDS = {
    "about", "above", "after", "again", "against", "among", "also", "because",
    "been", "before", "being", "between", "both", "could", "does", "during",
    "each", "from", "further", "have", "having", "here", "however", "into",
    "more", "most", "other", "over", "such", "than", "that", "their", "there",
    "these", "they", "this", "those", "through", "under", "using", "very",
    "were", "where", "which", "while", "with", "within", "would", "study",
    "paper", "result", "results", "method", "methods", "figure", "figures",
}
NUMBER_UNIT_RE = re.compile(
    r"(?<![A-Za-z])(?:\d+(?:[.,]\d+)?(?:\s*[×x]\s*10\^?[-+]?\d+)?)"
    r"(?:\s*(?:%|‰|°C|°F|K|Pa|kPa|MPa|GPa|mM|μM|nM|mol|mmol|kg|mg|μg|"
    r"km|cm|mm|μm|nm|ms|μs|ns|s|min|h|Hz|kHz|MHz|GHz|V|mV|A|mA|"
    r"W|kW|J|kJ|N|m/s|m2/s|mol/L|mg/L|eV|Da|kDa|ppm|ppb))?"
)
CITATION_RE = re.compile(
    r"\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]|"
    r"\([A-Z][A-Za-z' -]+(?:\s+et\s+al\.)?,?\s+\d{4}[a-z]?\)"
)
FORMULA_RE = re.compile(
    r"\$\$?.*?\$\$?|\\\(.+?\\\)|\\\[.+?\\\]|\\begin\{[^}]+\}.*?\\end\{[^}]+\}",
    re.DOTALL,
)
ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9-]{1,12}\b")
DEFINITION_PATTERNS = [
    re.compile(
        r"(?P<expansion>[A-Za-z][A-Za-z0-9 ,'\-]{2,100}?)\s*\(\s*(?P<acronym>[A-Z][A-Z0-9-]{1,12})\s*\)"
    ),
    re.compile(
        r"(?P<acronym>[A-Z][A-Z0-9-]{1,12})\s*\(\s*(?P<expansion>[A-Za-z][A-Za-z0-9 ,'\-]{2,100}?)\s*\)"
    ),
]
SENTENCE_BREAK_RE = re.compile(r"(?<=[.!?。！？])\s+(?=[A-Z0-9(\u4e00-\u9fff])")
RELATION_PATTERNS = {
    "negation": re.compile(
        r"\b(?:not|no|never|none|without|cannot|can't|failed to|rather than|neither|nor)\b",
        re.I,
    ),
    "hedging": re.compile(
        r"\b(?:may|might|could|suggest(?:s|ed)?|indicat(?:e|es|ed)|likely|appears?|appeared|"
        r"potential(?:ly)?|probably|possibly)\b",
        re.I,
    ),
    "causality": re.compile(
        r"\b(?:because|therefore|thus|hence|due to|result(?:s|ed)? in|leads? to|"
        r"driven by|owing to)\b",
        re.I,
    ),
    "limitation": re.compile(
        r"\b(?:only|limited|limitation|assum(?:e|es|ed|ption)|"
        r"under (?:the )?(?:condition|assumption)|in this study|restricted to)\b",
        re.I,
    ),
    "comparison": re.compile(
        r"\b(?:higher|lower|greater|less|larger|smaller|than|compared (?:with|to)|"
        r"relative to|increase|decrease)\b",
        re.I,
    ),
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


def infer_target_language(value: str) -> str:
    lower = value.lower()
    if any(token in lower for token in ["translate into english", "英文", "英语", "英文译文"]):
        return "en"
    return "zh-CN"


def sentence_spans(text: str) -> list[dict[str, Any]]:
    spans: list[dict[str, Any]] = []
    cursor = 0
    for match in SENTENCE_BREAK_RE.finditer(text):
        end = match.start()
        content = text[cursor:end].strip()
        if content:
            start = cursor + len(text[cursor:end]) - len(text[cursor:end].lstrip())
            spans.append({"start": start, "end": start + len(content), "source": content})
        cursor = match.end()
    content = text[cursor:].strip()
    if content:
        start = cursor + len(text[cursor:]) - len(text[cursor:].lstrip())
        spans.append({"start": start, "end": start + len(content), "source": content})
    return spans or [{"start": 0, "end": len(text), "source": text}]


def protected_spans(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    patterns = [
        ("formula", FORMULA_RE),
        ("citation", CITATION_RE),
        ("number_unit", NUMBER_UNIT_RE),
        ("doi_or_url", re.compile(r"(?:https?://\S+|doi:\s*\S+|10\.\d{4,9}/\S+)", re.I)),
        ("label", re.compile(r"\b(?:Fig(?:ure)?|Table|Eq(?:uation)?|Section|Sec\.)\s*[A-Z]?\d+(?:[a-z])?\b", re.I)),
        ("acronym", ACRONYM_RE),
    ]
    for kind, pattern in patterns:
        for match in pattern.finditer(text):
            value = match.group(0).strip()
            if not value:
                continue
            found.append(
                {
                    "kind": kind,
                    "source": value,
                    "start": match.start(),
                    "end": match.end(),
                }
            )
    found.sort(key=lambda item: (item["start"], -(item["end"] - item["start"])))
    deduped: list[dict[str, Any]] = []
    occupied: list[tuple[int, int]] = []
    for item in found:
        if any(item["start"] < end and item["end"] > start for start, end in occupied):
            continue
        occupied.append((item["start"], item["end"]))
        deduped.append(item)
    return deduped


def relation_cues(text: str) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {}
    for category, pattern in RELATION_PATTERNS.items():
        matches = [
            {"source": match.group(0), "start": match.start(), "end": match.end()}
            for match in pattern.finditer(text)
        ]
        if matches:
            result[category] = matches
    return result


def split_long_paragraph(text: str, limit: int = 4200) -> list[str]:
    if len(text) <= limit:
        return [text]
    sentences = sentence_spans(text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        value = sentence["source"]
        if current and len(current) + 1 + len(value) > limit:
            chunks.append(current)
            current = value
        else:
            current = f"{current} {value}".strip()
    if current:
        chunks.append(current)
    return chunks or [text]


def block_rows(block: dict[str, Any]) -> list[list[str]]:
    rows = block.get("rows", [])
    result: list[list[str]] = []
    for row in rows:
        result.append(["" if cell is None else str(cell).strip() for cell in row])
    return result


def is_formula_block(text: str) -> bool:
    """Reject sentence-like paragraphs merely containing scientific notation."""
    compact = text.strip()
    if len(compact) > 320:
        return False
    word_count = len(re.findall(r"[A-Za-z]{2,}", compact))
    if word_count > 45:
        return False
    latex = bool(re.search(r"\\(?:frac|sum|int|partial|begin|alpha|beta|gamma|theta)", compact))
    equation = bool(re.search(r"(?<![<>!])=(?!=)", compact))
    numbered = bool(re.search(r"\(\d+[a-z]?\)\s*$", compact))
    math_symbols = len(re.findall(r"[=<>≤≥≈∑∫∂∇√±×÷_^{}]", compact))
    return latex or (("=" in compact or numbered) and math_symbols >= 2) or (
        math_symbols >= 6 and word_count <= 18
    )


def build_units(parse_result: dict[str, Any]) -> list[dict[str, Any]]:
    units: list[dict[str, Any]] = []
    for doc_index, document in enumerate(parse_result.get("documents", []), start=1):
        blocks = [
            block
            for block in document.get("blocks", [])
            if block.get("type") != "figure"
            and (block.get("text") or block.get("rows"))
        ]
        block_index = {block.get("block_id"): index for index, block in enumerate(blocks)}
        for block in blocks:
            source = str(block.get("text") or "")
            rows = block_rows(block) if block.get("type") == "table" else []
            if not source and rows:
                source = "\n".join("\t".join(row) for row in rows)
            if not source:
                continue
            effective_kind = block.get("type", "text")
            if effective_kind == "formula" and not is_formula_block(source):
                effective_kind = "text"
            index = block_index.get(block.get("block_id"), 0)
            previous = blocks[index - 1].get("text", "") if index > 0 else ""
            following = blocks[index + 1].get("text", "") if index + 1 < len(blocks) else ""
            chunks = split_long_paragraph(source)
            for chunk_index, chunk in enumerate(chunks, start=1):
                unit_id = f"d{doc_index}-{block.get('block_id', 'b')}"
                if len(chunks) > 1:
                    unit_id += f"-part{chunk_index}"
                translatable = effective_kind != "formula"
                units.append(
                    {
                        "unit_id": unit_id,
                        "block_id": block.get("block_id"),
                        "document_index": doc_index,
                        "source_path": document.get("source_path"),
                        "page": block.get("page"),
                        "bbox": block.get("bbox"),
                        "kind": effective_kind,
                        "source_text": chunk,
                        "source_sha256": sha256_text(chunk),
                        "sentence_spans": sentence_spans(chunk),
                        "protected": protected_spans(chunk),
                        "relations": relation_cues(chunk),
                        "context_before": previous[:1000],
                        "context_after": following[:1000],
                        "table_rows": rows if effective_kind == "table" and chunk_index == 1 else [],
                        "translatable": translatable,
                        "quality_flags": (
                            [f"ocr_confidence:{block.get('confidence')}"]
                            if block.get("source") == "ocr"
                            else []
                        ),
                    }
                )
    return units


def candidate_terms(units: list[dict[str, Any]]) -> list[dict[str, Any]]:
    occurrences: dict[str, list[str]] = defaultdict(list)
    definitions: dict[str, dict[str, str]] = {}
    display_terms: dict[str, str] = {}
    for unit in units:
        text = unit["source_text"]
        for pattern in DEFINITION_PATTERNS:
            for match in pattern.finditer(text):
                expansion = re.sub(r"\s+", " ", match.group("expansion")).strip(" ,;")
                acronym = match.group("acronym").strip()
                if len(expansion.split()) > 1:
                    definitions.setdefault(
                        acronym,
                        {
                            "expansion": expansion,
                            "definition_source": match.group(0),
                            "evidence_unit": unit["unit_id"],
                        },
                    )
                    occurrences[acronym].append(unit["unit_id"])
                    display_terms[acronym] = acronym
        for acronym in ACRONYM_RE.findall(text):
            if (
                acronym not in STOPWORDS
                and (
                    acronym in definitions
                    or (len(acronym) <= 5 and len(text) >= 1)
                )
            ):
                occurrences[acronym].append(unit["unit_id"])
                display_terms[acronym] = acronym
        words = re.findall(r"\b[A-Za-z][A-Za-z-]{4,}\b", text)
        for word in words:
            lower = word.lower()
            if (
                lower not in STOPWORDS
                and (
                    len(word) >= 9
                    or re.search(r"(?:tion|ment|ity|esis|osis|ase|gen|graphy|metry|ology)$", lower)
                )
            ):
                occurrences[lower].append(unit["unit_id"])
                display_terms.setdefault(lower, lower)

    candidates: list[dict[str, Any]] = []
    for term, unit_ids in occurrences.items():
        unique_units = list(dict.fromkeys(unit_ids))
        definition = definitions.get(term.upper())
        count = len(unit_ids)
        if term.isupper() and not definition and count < 2:
            continue
        if not definition and count < 2:
            continue
        candidates.append(
            {
                "source_term": display_terms.get(term, term),
                "expansion": definition["expansion"] if definition else "",
                "definition_source": definition["definition_source"] if definition else "",
                "evidence_units": unique_units[:12],
                "occurrence_count": count,
                "required": bool(definition),
                "target_term": "",
                "translation_status": "pending",
                "note": "",
            }
        )
    candidates.sort(
        key=lambda term: (
            not bool(term["definition_source"]),
            -term["occurrence_count"],
            term["source_term"].lower(),
        )
    )
    candidates = candidates[:80]
    for index, term in enumerate(candidates):
        if index < 40:
            term["required"] = True
    return candidates


def work_entry(unit: dict[str, Any]) -> dict[str, Any]:
    return {
        "unit_id": unit["unit_id"],
        "kind": unit["kind"],
        "page": unit["page"],
        "bbox": unit["bbox"],
        "source_text": unit["source_text"],
        "source_sha256": unit["source_sha256"],
        "sentence_spans": unit.get("sentence_spans", []),
        "protected": unit.get("protected", []),
        "relations": unit.get("relations", {}),
        "table_rows": unit.get("table_rows", []),
        "context_before": unit.get("context_before", ""),
        "context_after": unit.get("context_after", ""),
        "translatable": unit["translatable"],
        "translated_text": unit["source_text"] if unit["kind"] == "formula" else "",
        "translated_rows": [],
        "status": "not_applicable" if unit["kind"] == "formula" else "pending",
        "glossary_terms": [],
        "relation_checks": {
            category: "" for category in unit.get("relations", {})
        },
        "translation_rationale": "",
        "uncertainty": [],
    }


def contract_values_skeleton(contract: Any) -> Any:
    """Preserve the contract's nested containers while leaving values unresolved."""
    if isinstance(contract, dict):
        return {key: contract_values_skeleton(value) for key, value in contract.items()}
    if isinstance(contract, list):
        return []
    return None


def result_draft(
    case_id: str,
    case: Any,
    task: str,
    target_language: str,
    units: list[dict[str, Any]],
    glossary: list[dict[str, Any]],
    parse_result: dict[str, Any],
) -> dict[str, Any]:
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    sources = [
        {
            "kind": "pdf",
            "path": source.get("path"),
            "sha256": source.get("sha256"),
            "page_count": source.get("page_count"),
            "status": source.get("status"),
        }
        for source in parse_result.get("sources", [])
    ]
    return {
        "schema": "literature-translation-reviewer/v1",
        "identity": {
            "case_id": case_id,
            "created_at": utc_now(),
            "target_language": target_language,
            "skill_version": VERSION,
        },
        "case_id": case_id,
        "status": "needs_translation",
        "task": task,
        "output_contract": contract,
        "contract_values": contract_values_skeleton(contract),
        "summary": {
            "source_documents": len(parse_result.get("documents", [])),
            "translation_units": len(units),
            "required_glossary_terms": sum(bool(term["required"]) for term in glossary),
            "completed_units": 0,
        },
        "glossary": glossary,
        "translation": [],
        "sources": sources,
        "parse_status": parse_result.get("status"),
        "uncertainties": list(parse_result.get("uncertainties", [])),
        "changes": [
            {
                "change": "prepared_translation_units",
                "detail": "Created evidence-linked source units and glossary candidates from the actual PDF.",
            }
        ],
    }


def bilingual_template(
    case_id: str, target_language: str, units: list[dict[str, Any]]
) -> str:
    lines = [
        f"# 文献翻译工作稿 / Translation Work: {case_id}",
        "",
        f"- 目标语言 / Target language: `{target_language}`",
        "- 状态 / Status: **待翻译 / needs translation**",
        "- 说明：每个单元必须保留 `unit_id` 和证据定位；公式单元不翻译。",
        "",
    ]
    for unit in units:
        lines.extend(
            [
                f"## {unit['unit_id']}",
                "",
                f"**原文 / Source** · p.{unit['page']} · bbox `{unit['bbox']}`",
                "",
                unit["source_text"],
                "",
                "**译文 / Translation**",
                "",
                "[待翻译 / TODO]",
                "",
            ]
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="PDF, directory, or case.json")
    parser.add_argument("--case")
    parser.add_argument("--task")
    parser.add_argument("--parsed", help="Existing parser result.json")
    parser.add_argument("--output", default="/app/output")
    parser.add_argument("--target-language", default="auto")
    parser.add_argument("--password")
    parser.add_argument("--ocr", choices=["auto", "force", "never"], default="auto")
    parser.add_argument("--ocr-langs", default="auto")
    parser.add_argument("--dpi", type=int, default=220)
    parser.add_argument("--max-pages", type=int)
    args = parser.parse_args(argv)

    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    case_path = Path(args.case).resolve() if args.case else None
    task_path = Path(args.task).resolve() if args.task else None
    case: Any = {}
    task_text = ""
    case_id = Path(args.input).stem
    if case_path:
        case = load_json(case_path)
        if isinstance(case, dict):
            case_id = str(case.get("case_id") or case.get("id") or case_id)
    elif Path(args.input).is_file() and Path(args.input).name.lower() == "case.json":
        case_path = Path(args.input).resolve()
        case = load_json(case_path)
        if isinstance(case, dict):
            case_id = str(case.get("case_id") or case.get("id") or case_id)
    if task_path:
        task_text = task_path.read_text(encoding="utf-8-sig")
    elif case_path and (case_path.parent / "task.md").is_file():
        task_path = case_path.parent / "task.md"
        task_text = task_path.read_text(encoding="utf-8-sig")
    target_language = (
        infer_target_language(task_text)
        if args.target_language == "auto"
        else args.target_language
    )

    if args.parsed:
        parse_result = load_json(Path(args.parsed).resolve())
    else:
        parse_dir = output_dir / "parse"
        command = [
            sys.executable,
            str(Path(__file__).with_name("parse_document.py")),
            args.input,
            "--output",
            str(parse_dir),
            "--ocr",
            args.ocr,
            "--ocr-langs",
            args.ocr_langs,
            "--dpi",
            str(max(72, args.dpi)),
        ]
        if case_path:
            command.extend(["--case", str(case_path)])
        if task_path:
            command.extend(["--task", str(task_path)])
        if args.password:
            command.extend(["--password", args.password])
        if args.max_pages:
            command.extend(["--max-pages", str(args.max_pages)])
        completed = subprocess.run(command, check=False)
        parse_result_path = parse_dir / "result.json"
        if completed.returncode != 0 or not parse_result_path.is_file():
            draft = {
                "schema": "literature-translation-reviewer/v1",
                "case_id": case_id,
                "status": "cannot_parse",
                "output_contract": case.get("output_contract", {}) if isinstance(case, dict) else {},
                "summary": {},
                "errors": [
                    {
                        "stage": "pdf_parse",
                        "detail": "The source PDF could not be parsed; no translation was invented.",
                        "exit_code": completed.returncode,
                    }
                ],
            }
            write_json(output_dir / "result.json", draft)
            print(json.dumps({"status": "cannot_parse", "result": str(output_dir / "result.json")}))
            return 2
        parse_result = load_json(parse_result_path)

    units = build_units(parse_result)
    glossary = candidate_terms(units)
    work = {
        "schema": "literature-translation-work/v1",
        "case_id": case_id,
        "target_language": target_language,
        "glossary": glossary,
        "units": [work_entry(unit) for unit in units],
        "global_uncertainties": [],
        "revision_notes": [],
    }
    manifest = {
        "schema": "literature-translation-manifest/v1",
        "case_id": case_id,
        "generated_at": utc_now(),
        "target_language": target_language,
        "parse_result": "parse/result.json",
        "units_file": "translation_units.json",
        "work_file": "translation_work.json",
        "unit_count": len(units),
        "glossary_candidate_count": len(glossary),
    }
    write_json(output_dir / "translation_units.json", units)
    write_json(output_dir / "translation_work.json", work)
    write_json(output_dir / "translation_manifest.json", manifest)
    write_json(
        output_dir / "result.json",
        result_draft(case_id, case, task_text, target_language, units, glossary, parse_result),
    )
    (output_dir / "bilingual.md").write_text(
        bilingual_template(case_id, target_language, units), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": "needs_translation",
                "case_id": case_id,
                "target_language": target_language,
                "units": len(units),
                "glossary_candidates": len(glossary),
                "work_file": str(output_dir / "translation_work.json"),
                "result": str(output_dir / "result.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
