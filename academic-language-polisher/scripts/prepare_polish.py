#!/usr/bin/env python3
"""Prepare sentence-level academic-polishing units from real writing drafts."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


VERSION = "1.0.2"
TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".tex", ".json", ".docx"}
SENTENCE_BREAK_RE = re.compile(r"(?<=[.!?。！？])\s+(?=[A-Z0-9(\[\u4e00-\u9fff])")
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
ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9-]{1,12}\b")
DEFINITION_RE = re.compile(
    r"(?P<expansion>[A-Za-z][A-Za-z0-9 ,'\-]{2,100}?)\s*\(\s*(?P<acronym>[A-Z][A-Z0-9-]{1,12})\s*\)"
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
COLLOQUIAL_TERMS = {
    "a lot of": "many",
    "a bit": "slightly",
    "basically": "fundamentally",
    "actually": "in fact",
    "pretty": "relatively",
    "huge": "substantial",
    "get": "obtain",
}
STOPWORDS = {
    "about", "above", "after", "again", "also", "among", "because", "been",
    "before", "being", "between", "both", "could", "does", "during", "each",
    "from", "further", "have", "having", "here", "however", "into", "more",
    "most", "other", "over", "such", "than", "that", "their", "there", "these",
    "they", "this", "those", "through", "under", "using", "very", "were",
    "where", "which", "while", "with", "within", "would",
}


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sentence_spans(text: str) -> list[dict[str, Any]]:
    spans: list[dict[str, Any]] = []
    cursor = 0
    for match in SENTENCE_BREAK_RE.finditer(text):
        raw = text[cursor:match.start()]
        value = raw.strip()
        if not value:
            cursor = match.end()
            continue
        prefix = re.search(r"(?:\bet al\.|\be\.g\.|\bi\.e\.|\bvs\.)$", value, re.I)
        if prefix:
            continue
        start = cursor + len(raw) - len(raw.lstrip())
        spans.append({"start": start, "end": start + len(value), "text": value})
        cursor = match.end()
    raw = text[cursor:]
    value = raw.strip()
    if value:
        start = cursor + len(raw) - len(raw.lstrip())
        spans.append({"start": start, "end": start + len(value), "text": value})
    return spans or ([{"start": 0, "end": len(text), "text": text}] if text.strip() else [])


def protected_spans(text: str) -> list[dict[str, Any]]:
    patterns = [
        ("formula", FORMULA_RE),
        ("citation", CITATION_RE),
        ("number_unit", NUMBER_UNIT_RE),
        ("figure_or_table_label", LABEL_RE),
        ("doi_or_url", re.compile(r"(?:https?://\S+|doi:\s*\S+|10\.\d{4,9}/\S+)", re.I)),
        ("acronym", ACRONYM_RE),
    ]
    items: list[dict[str, Any]] = []
    occupied: list[tuple[int, int]] = []
    for kind, pattern in patterns:
        for match in pattern.finditer(text):
            start, end = match.start(), match.end()
            if any(start < used_end and end > used_start for used_start, used_end in occupied):
                continue
            occupied.append((start, end))
            items.append(
                {
                    "kind": kind,
                    "source": match.group(0).strip(),
                    "start": start,
                    "end": end,
                }
            )
    return sorted(items, key=lambda item: item["start"])


def relation_cues(text: str) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for name, pattern in (
        ("hedging", HEDGE_RE),
        ("negation", NEGATION_RE),
        ("causality", CAUSAL_RE),
        ("limitation", LIMITATION_RE),
    ):
        values = [match.group(0) for match in pattern.finditer(text)]
        if values:
            result[name] = values
    return result


def split_blocks(text: str, suffix: str) -> list[dict[str, Any]]:
    if suffix in {".md", ".markdown"}:
        pieces = re.split(r"\n\s*\n", text)
        result = []
        for piece in pieces:
            value = piece.strip()
            if not value:
                continue
            if value.startswith("#"):
                kind = "heading"
            elif re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", value):
                kind = "list_item"
            else:
                kind = "paragraph"
            result.append({"text": value, "kind": kind})
        return result
    if suffix == ".tex":
        pieces = re.split(r"\n\s*\n", text)
        return [
            {
                "text": piece.strip(),
                "kind": "heading" if re.match(r"^\s*\\(?:section|subsection|chapter)\*?{", piece) else "paragraph",
            }
            for piece in pieces
            if piece.strip()
        ]
    return [
        {"text": piece.strip(), "kind": "paragraph"}
        for piece in re.split(r"\n\s*\n", text)
        if piece.strip()
    ]


def docx_paragraphs(path: Path) -> list[dict[str, Any]]:
    with zipfile.ZipFile(path) as archive:
        content = archive.read("word/document.xml")
    root = ET.fromstring(content)
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    result = []
    for paragraph in root.iter(namespace + "p"):
        text = "".join(node.text or "" for node in paragraph.iter(namespace + "t")).strip()
        if text:
            style = next(
                (
                    node.attrib.get(namespace + "val", "")
                    for node in paragraph.iter(namespace + "pStyle")
                ),
                "",
            )
            result.append(
                {
                    "text": text,
                    "kind": "heading" if style.lower().startswith("heading") else "paragraph",
                }
            )
    return result


def json_text_blocks(value: Any, key_path: str = "") -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    if isinstance(value, dict):
        for key, item in value.items():
            lower = key.lower()
            path = f"{key_path}.{key}" if key_path else key
            if isinstance(item, str) and any(
                cue in lower for cue in ("text", "draft", "content", "paragraph", "abstract")
            ):
                blocks.extend(split_blocks(item, ".txt"))
            else:
                blocks.extend(json_text_blocks(item, path))
    elif isinstance(value, list):
        for item in value:
            blocks.extend(json_text_blocks(item, key_path))
    return blocks


def source_blocks(path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return docx_paragraphs(path)
    if suffix == ".json":
        return json_text_blocks(load_json(path))
    return split_blocks(path.read_text(encoding="utf-8-sig"), suffix)


def detect_style(task: str, text: str) -> dict[str, Any]:
    lower = task.lower()
    target_language = "en"
    if any(cue in task for cue in ("润色为中文", "中文润色", "中文稿")):
        target_language = "zh-CN"
    elif any(cue in lower for cue in ("academic english", "polish in english", "english manuscript")):
        target_language = "en"
    elif sum(1 for char in text[:1000] if "\u4e00" <= char <= "\u9fff") > 100:
        target_language = "zh-CN"
    genre = "journal_article"
    for cue, value in (
        ("grant", "grant_proposal"),
        ("基金", "grant_proposal"),
        ("thesis", "thesis"),
        ("学位", "thesis"),
        ("response", "reviewer_response"),
        ("回复", "reviewer_response"),
        ("abstract", "abstract"),
        ("摘要", "abstract"),
    ):
        if cue in lower or cue in task:
            genre = value
            break
    return {
        "target_language": target_language,
        "genre": genre,
        "audience": "domain_expert" if any(cue in lower for cue in ("expert", "journal", "审稿", "期刊")) else "scientific_reader",
        "tone": "formal_academic",
        "person": "first_person_plural" if re.search(r"\bwe\b", text, re.I) else "neutral",
        "spelling": "en-US",
        "minimal_edit": True,
        "retain_hedging": True,
        "retain_citations": True,
    }


def candidate_glossary(units: list[dict[str, Any]]) -> list[dict[str, Any]]:
    occurrences: dict[str, list[str]] = defaultdict(list)
    definitions: dict[str, tuple[str, str, str]] = {}
    for unit in units:
        text = unit["source_text"]
        for match in DEFINITION_RE.finditer(text):
            expansion = re.sub(r"\s+", " ", match.group("expansion")).strip()
            acronym = match.group("acronym")
            definitions[acronym] = (expansion, match.group(0), unit["unit_id"])
            occurrences[acronym].append(unit["unit_id"])
        for acronym in ACRONYM_RE.findall(text):
            if len(acronym) <= 6:
                occurrences[acronym].append(unit["unit_id"])
        for phrase in re.findall(
            r"\b[A-Za-z][A-Za-z-]{5,}(?:\s+[A-Za-z][A-Za-z-]{4,}){0,2}\b",
            text,
        ):
            lower = phrase.lower()
            if lower not in STOPWORDS and len(lower) >= 5:
                occurrences[lower].append(unit["unit_id"])
        for word in re.findall(r"\b[A-Za-z][A-Za-z-]{4,}\b", text):
            lower = word.lower()
            if lower not in STOPWORDS:
                occurrences[lower].append(unit["unit_id"])
    terms = []
    for term, ids in occurrences.items():
        definition = definitions.get(term)
        unique_ids = list(dict.fromkeys(ids))
        if not definition and len(unique_ids) < 2:
            continue
        terms.append(
            {
                "source_term": term,
                "target_term": "",
                "expansion": definition[0] if definition else "",
                "definition_source": definition[1] if definition else "",
                "evidence_units": unique_ids[:12],
                "required": bool(definition or len(unique_ids) >= 2),
                "status": "pending",
                "note": "",
            }
        )
    terms.sort(key=lambda item: (not bool(item["definition_source"]), item["source_term"].lower()))
    return terms[:60]


def prepare_units(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    blocks = source_blocks(path)
    units: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []
    source_id = f"source-{len(path.name)}-{sha256_file(path)[:8]}"
    for paragraph_index, block in enumerate(blocks, start=1):
        text = block["text"]
        sentences = sentence_spans(text) if block["kind"] != "heading" else [{"text": text}]
        for sentence_index, sentence in enumerate(sentences, start=1):
            source_text = sentence["text"]
            unit_id = f"p{paragraph_index:03d}-s{sentence_index:03d}"
            units.append(
                {
                    "unit_id": unit_id,
                    "source_id": source_id,
                    "source_file": str(path),
                    "paragraph_index": paragraph_index,
                    "sentence_index": sentence_index,
                    "kind": block["kind"],
                    "source_text": source_text,
                    "source_sha256": sha256_text(source_text),
                    "sentence_spans": sentence_spans(source_text),
                    "protected": protected_spans(source_text),
                    "relations": relation_cues(source_text),
                    "context_before": sentences[sentence_index - 2]["text"] if sentence_index > 1 else "",
                    "context_after": sentences[sentence_index]["text"] if sentence_index < len(sentences) else "",
                }
            )
    sources.append(
        {
            "source_id": source_id,
            "path": str(path),
            "sha256": sha256_file(path),
            "format": path.suffix.lower().lstrip("."),
            "paragraphs": len(blocks),
        }
    )
    return units, sources


def work_unit(unit: dict[str, Any]) -> dict[str, Any]:
    return {
        "unit_id": unit["unit_id"],
        "source_id": unit["source_id"],
        "kind": unit["kind"],
        "source_text": unit["source_text"],
        "source_sha256": unit["source_sha256"],
        "polished_text": "",
        "status": "pending",
        "changes": [],
        "glossary_terms": [],
        "relation_checks": {key: "" for key in unit["relations"]},
        "rationale": "",
        "uncertainty": [],
    }


def work_draft(
    case_id: str,
    style: dict[str, Any],
    glossary: list[dict[str, Any]],
    units: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "schema": "academic-language-polish-work/v1",
        "case_id": case_id,
        "style_guide": style,
        "glossary": glossary,
        "units": [work_unit(unit) for unit in units],
        "global_uncertainties": [],
        "contract_values": {},
        "revision_notes": [],
    }


def markdown_template(case_id: str, units: list[dict[str, Any]]) -> str:
    lines = [
        f"# 学术润色工作稿 / Academic Polish Work: {case_id}",
        "",
        "> 输出必须是完整润色文本。每个改动句子都要在 changes 中记录类型和理由。",
        "",
    ]
    for unit in units:
        lines.extend(
            [
                f"## {unit['unit_id']} · {unit['kind']}",
                "",
                "**原文 / Source**",
                "",
                unit["source_text"],
                "",
                "**润色 / Polished**",
                "",
                "[待润色 / TODO]",
                "",
            ]
        )
    return "\n".join(lines)


def result_draft(case: Any, case_id: str, task: str, style: dict[str, Any], units: list[dict[str, Any]], sources: list[dict[str, Any]]) -> dict[str, Any]:
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    fields = list(contract) if isinstance(contract, dict) else []
    return {
        "schema": "academic-language-polisher/v1",
        "case_id": case_id,
        "status": "needs_polish",
        "task": task,
        "identity": {
            "created_at": utc_now(),
            "skill_version": VERSION,
        },
        "output_contract": contract,
        "contract_values": {field: None for field in fields},
        "style_guide": style,
        "summary": {"units": len(units), "changed_units": 0},
        "polished_text": "",
        "segments": [],
        "glossary": [],
        "verification": {},
        "sources": sources,
        "uncertainties": [],
        "changes": [
            {
                "change": "prepared_sentence_units",
                "detail": "Extracted editable sentence units and protected source content from the actual draft.",
            }
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Draft file, directory, or case.json")
    parser.add_argument("--case")
    parser.add_argument("--task")
    parser.add_argument("--output", default="/app/output")
    parser.add_argument("--target-language")
    args = parser.parse_args(argv)
    input_path = Path(args.input).resolve()
    case_path = Path(args.case).resolve() if args.case else None
    task_path = Path(args.task).resolve() if args.task else None
    if input_path.name.lower() == "case.json":
        case_path = case_path or input_path
    base = case_path.parent if case_path else (input_path if input_path.is_dir() else input_path.parent)
    case = load_json(case_path) if case_path and case_path.is_file() else {}
    task_text = ""
    if task_path and task_path.is_file():
        task_text = task_path.read_text(encoding="utf-8-sig")
    elif (base / "task.md").is_file():
        task_path = base / "task.md"
        task_text = task_path.read_text(encoding="utf-8-sig")
    case_id = str(
        (case.get("case_id") or case.get("id")) if isinstance(case, dict) else None
        or base.name
    )
    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    if input_path.is_file() and input_path.suffix.lower() in TEXT_SUFFIXES and input_path.name.lower() != "case.json":
        paths = [input_path]
    elif input_path.is_dir():
        paths = sorted(
            path
            for path in input_path.iterdir()
            if path.is_file()
            and path.suffix.lower() in TEXT_SUFFIXES
            and path.name.lower() not in {"case.json", "task.md"}
        )
    if not paths:
        paths = sorted(
            path
            for path in base.iterdir()
            if path.is_file()
            and path.suffix.lower() in TEXT_SUFFIXES
            and path.name.lower() not in {"case.json", "task.md"}
        )
    if not paths and isinstance(case, (dict, list)):
        embedded_blocks = json_text_blocks(case)
        if embedded_blocks:
            embedded_path = output_dir / "work" / "case-material.txt"
            embedded_path.parent.mkdir(parents=True, exist_ok=True)
            embedded_path.write_text(
                "\n\n".join(block["text"] for block in embedded_blocks),
                encoding="utf-8",
            )
            paths = [embedded_path]
    units: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []
    for path in paths:
        file_units, file_sources = prepare_units(path)
        units.extend(file_units)
        sources.extend(file_sources)
    if not units:
        draft = {
            "schema": "academic-language-polisher/v1",
            "case_id": case_id,
            "status": "cannot_parse",
            "output_contract": case.get("output_contract", {}) if isinstance(case, dict) else {},
            "errors": [
                {
                    "stage": "draft_read",
                    "detail": "No editable text was found; no polish was invented.",
                }
            ],
        }
        write_json(output_dir / "result.json", draft)
        print(json.dumps({"status": "cannot_parse"}))
        return 2
    combined = "\n\n".join(unit["source_text"] for unit in units)
    style = detect_style(task_text, combined)
    if args.target_language:
        style["target_language"] = args.target_language
    glossary = candidate_glossary(units)
    work = work_draft(case_id, style, glossary, units)
    write_json(output_dir / "polish_units.json", units)
    write_json(output_dir / "polish_work.json", work)
    write_json(output_dir / "sources.json", sources)
    write_json(
        output_dir / "result.json",
        result_draft(case, case_id, task_text, style, units, sources),
    )
    (output_dir / "polish.md").write_text(markdown_template(case_id, units), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": "needs_polish",
                "case_id": case_id,
                "units": len(units),
                "glossary_candidates": len(glossary),
                "style": style,
                "work_file": str(output_dir / "polish_work.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
