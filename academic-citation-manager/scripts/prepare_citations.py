#!/usr/bin/env python3
"""Prepare citation placeholders, canonical reference records, and style work."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from citation_core import (
    deduplicate_references,
    format_reference,
    load_json,
    load_references,
    normalize_title,
    sha_short,
    write_json,
    citation_marker_regex,
    citation_refs_from_match,
)


VERSION = "1.0.0"
MANUSCRIPT_SUFFIXES = {".md", ".markdown", ".txt", ".tex", ".json", ".docx"}
REFERENCE_SUFFIXES = {".bib", ".ris", ".enw", ".endnote", ".json", ".txt"}
SENTENCE_RE = re.compile(r"(?<=[.!?。！？])\s+(?=[A-Z0-9(\[\u4e00-\u9fff])")


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def file_sha(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def docx_text(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paragraphs = []
    for paragraph in root.iter(namespace + "p"):
        value = "".join(node.text or "" for node in paragraph.iter(namespace + "t")).strip()
        if value:
            paragraphs.append(value)
    return "\n\n".join(paragraphs)


def manuscript_text(path: Path) -> str:
    if path.suffix.lower() == ".docx":
        return docx_text(path)
    if path.suffix.lower() == ".json":
        value = load_json(path)
        pieces: list[str] = []

        def walk(item: Any) -> None:
            if isinstance(item, dict):
                for key, child in item.items():
                    if isinstance(child, str) and key.lower() in {
                        "text", "content", "manuscript", "draft", "body",
                    }:
                        pieces.append(child)
                    else:
                        walk(child)
            elif isinstance(item, list):
                for child in item:
                    walk(child)

        walk(value)
        return "\n\n".join(pieces)
    return path.read_text(encoding="utf-8-sig")


def split_reference_section(text: str) -> tuple[str, str]:
    match = re.search(
        r"\n(?:\s*#+\s*)?(?:References|Bibliography|参考文献)\s*\n",
        text,
        re.I,
    )
    if not match:
        return text, ""
    return text[: match.start()].rstrip(), text[match.end() :].strip()


def parse_manual_references(section: str, source_path: str) -> list[dict[str, Any]]:
    records = []
    for line in section.splitlines():
        value = re.sub(r"^\s*(?:\[\d+\]|\d+[.)])\s*", "", line).strip()
        if not value:
            continue
        year_match = re.search(r"\b(19|20)\d{2}\b", value)
        doi_match = re.search(r"\b10\.\d{4,9}/\S+", value)
        title_match = re.search(r"[.!?]\s*([^.!?]{5,180})[.!?]", value)
        records.append(
            {
                "source_key": f"manual-{len(records)+1}",
                "source_path": source_path,
                "source_format": "manual",
                "entry_type": "other",
                "title": title_match.group(1).strip() if title_match else value,
                "authors": [],
                "year": year_match.group(0) if year_match else "",
                "journal": "",
                "volume": "",
                "issue": "",
                "pages": "",
                "publisher": "",
                "doi": doi_match.group(0).rstrip(".") if doi_match else "",
                "url": "",
                "raw": line,
            }
        )
    return records


def extract_paragraphs(text: str) -> list[str]:
    return [
        re.sub(r"\s+", " ", paragraph).strip()
        for paragraph in re.split(r"\n\s*\n", text)
        if paragraph.strip()
    ]


def detect_style(task: str) -> dict[str, Any]:
    lower = task.lower()
    if "apa" in lower:
        style = "apa7"
    elif "vancouver" in lower:
        style = "vancouver"
    elif "ieee" in lower:
        style = "ieee"
    elif "gb/t" in lower or "7714" in task:
        style = "gbt7714"
    else:
        style = "gbt7714"
    numeric = style in {"gbt7714", "ieee", "vancouver"}
    return {
        "citation_style": style,
        "bibliography_style": style,
        "numeric": numeric,
        "renumber_by_first_appearance": numeric,
        "include_uncited": False,
        "target_format": "bibtex" if "bibtex" in lower else "text",
        "language": "zh-CN" if style == "gbt7714" and "中文" in task else "en",
    }


def style_token(
    token: str, ids: list[str], refs: list[dict[str, Any]], style: dict[str, Any], numbers: dict[str, int]
) -> str:
    from citation_core import render_citation

    selected = [next(item for item in refs if item["reference_id"] == ref_id) for ref_id in ids]
    return render_citation(selected, style["citation_style"], numbers)


def result_draft(case: Any, case_id: str, task: str, style: dict[str, Any], sources: dict[str, Any]) -> dict[str, Any]:
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    fields = list(contract) if isinstance(contract, dict) else []
    return {
        "schema": "academic-citation-manager/v1",
        "case_id": case_id,
        "status": "needs_citation_review",
        "task": task,
        "identity": {"created_at": utc_now(), "skill_version": VERSION},
        "output_contract": contract,
        "contract_values": {field: None for field in fields},
        "style": style,
        "summary": {"sentences": 0, "references": 0, "citation_groups": 0},
        "manuscript": "",
        "references": [],
        "verification": {},
        "sources": sources,
        "uncertainties": [],
        "changes": [],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Manuscript, directory, or case.json")
    parser.add_argument("--case")
    parser.add_argument("--task")
    parser.add_argument("--manuscript")
    parser.add_argument("--references")
    parser.add_argument("--output", default="/app/output")
    args = parser.parse_args(argv)
    input_path = Path(args.input).resolve()
    case_path = Path(args.case).resolve() if args.case else None
    task_path = Path(args.task).resolve() if args.task else None
    if input_path.name.lower() == "case.json":
        case_path = case_path or input_path
    base = case_path.parent if case_path else (input_path if input_path.is_dir() else input_path.parent)
    case = load_json(case_path) if case_path and case_path.is_file() else {}
    task_text = task_path.read_text(encoding="utf-8-sig") if task_path and task_path.is_file() else ""
    if not task_text and (base / "task.md").is_file():
        task_path = base / "task.md"
        task_text = task_path.read_text(encoding="utf-8-sig")
    case_id = str((case.get("case_id") or case.get("id")) if isinstance(case, dict) else None or base.name)
    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    manuscript_path = Path(args.manuscript).resolve() if args.manuscript else None
    reference_paths: list[Path] = []
    if args.references:
        reference_paths = [Path(args.references).resolve()]
    all_files = [
        path for path in base.iterdir()
        if path.is_file() and path.name.lower() not in {"case.json", "task.md"}
    ]
    if manuscript_path is None:
        manuscript_candidates = [
            path for path in all_files
            if path.suffix.lower() in MANUSCRIPT_SUFFIXES
            and not any(cue in path.name.lower() for cue in ("reference", "bibliograph", "library"))
        ]
        manuscript_path = manuscript_candidates[0] if manuscript_candidates else None
    if not reference_paths:
        reference_paths = [
            path for path in all_files
            if any(cue in path.name.lower() for cue in ("reference", "bibliograph", "library"))
            and path.suffix.lower() in REFERENCE_SUFFIXES
        ]
    if manuscript_path is None or not manuscript_path.is_file():
        draft = {
            "schema": "academic-citation-manager/v1",
            "case_id": case_id,
            "status": "cannot_parse",
            "output_contract": case.get("output_contract", {}) if isinstance(case, dict) else {},
            "errors": [{"stage": "manuscript", "detail": "No manuscript input found."}],
        }
        write_json(output_dir / "result.json", draft)
        return 2
    raw_manuscript = manuscript_text(manuscript_path)
    body_text, embedded_references = split_reference_section(raw_manuscript)
    raw_records: list[dict[str, Any]] = []
    for path in reference_paths:
        raw_records.extend(load_references(path))
    if not raw_records and embedded_references:
        raw_records = parse_manual_references(embedded_references, str(manuscript_path))
    if not raw_records:
        draft = {
            "schema": "academic-citation-manager/v1",
            "case_id": case_id,
            "status": "cannot_parse",
            "output_contract": case.get("output_contract", {}) if isinstance(case, dict) else {},
            "errors": [{"stage": "references", "detail": "No reference records found."}],
        }
        write_json(output_dir / "result.json", draft)
        return 2
    # Stable original ordering is required to resolve numeric citations.
    original_records = sorted(
        raw_records,
        key=lambda item: (
            str(item.get("source_path")),
            str(item.get("source_key")),
        ),
    )
    references, merge_decisions = deduplicate_references(original_records)
    text_paragraphs = extract_paragraphs(body_text)
    units: list[dict[str, Any]] = []
    unit_counter = 0
    group_counter = 0
    marker_re = citation_marker_regex()
    for paragraph_index, paragraph in enumerate(text_paragraphs, start=1):
        block_kind = (
            "heading"
            if paragraph.lstrip().startswith("#")
            or re.match(r"^\s*\\(?:section|subsection|chapter)\*?\{", paragraph)
            else "paragraph"
        )
        sentences = [
            part.strip()
            for part in SENTENCE_RE.split(paragraph)
            if part.strip()
        ] or [paragraph]
        for sentence_index, sentence in enumerate(sentences, start=1):
            unit_counter += 1
            unit_id = f"u{unit_counter:04d}"
            groups: dict[str, Any] = {}
            matches = list(marker_re.finditer(sentence))
            template_parts: list[str] = []
            cursor = 0
            for match in matches:
                template_parts.append(sentence[cursor:match.start()])
                group_counter += 1
                group_id = f"c{group_counter:04d}"
                token = f"[[CITE:{group_id}]]"
                mapped_ids = citation_refs_from_match(match, original_records, references)
                groups[group_id] = {
                    "original_marker": match.group(0),
                    "reference_ids": mapped_ids,
                    "status": "existing" if mapped_ids else "unresolved",
                    "rationale": "",
                }
                template_parts.append(token)
                cursor = match.end()
            template_parts.append(sentence[cursor:])
            text_template = "".join(template_parts)
            units.append(
                {
                    "unit_id": unit_id,
                    "kind": block_kind,
                    "paragraph_index": paragraph_index,
                    "sentence_index": sentence_index,
                    "source_text": sentence,
                    "text_template": text_template,
                    "annotated_text": text_template,
                    "citation_groups": groups,
                    "status": "needs_review" if groups else "no_citation",
                    "claim_note": "",
                    "changes": [],
                    "uncertainty": [],
                }
            )
    style = detect_style(task_text)
    work = {
        "schema": "academic-citation-work/v1",
        "case_id": case_id,
        "style": style,
        "references": references,
        "merge_decisions": merge_decisions,
        "units": units,
        "uncertainties": [],
        "contract_values": {},
        "revision_notes": [],
    }
    sources = {
        "manuscript": {
            "path": str(manuscript_path),
            "sha256": file_sha(manuscript_path),
            "format": manuscript_path.suffix.lower().lstrip("."),
        },
        "libraries": [
            {"path": str(path), "sha256": file_sha(path)} for path in reference_paths
        ],
    }
    work["source_snapshot"] = sources
    work["original_records_count"] = len(original_records)
    write_json(output_dir / "references.json", references)
    write_json(output_dir / "citation_units.json", units)
    write_json(output_dir / "citation_work.json", work)
    write_json(output_dir / "sources.json", sources)
    write_json(
        output_dir / "result.json",
        result_draft(case, case_id, task_text, style, sources),
    )
    (output_dir / "citation_review.md").write_text(
        "\n".join(
            [
                f"# Citation Review: {case_id}",
                "",
                f"Style: `{style['citation_style']}`",
                "",
                "## Sentences",
                "",
                *[
                    f"- `{unit['unit_id']}` {unit['text_template']}"
                    for unit in units
                ],
                "",
                "## References",
                "",
                *[
                    f"- `{ref['reference_id']}` {ref.get('title', '')}"
                    for ref in references
                ],
            ]
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": "needs_citation_review",
                "case_id": case_id,
                "references": len(references),
                "units": len(units),
                "style": style["citation_style"],
                "work_file": str(output_dir / "citation_work.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
