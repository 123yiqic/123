#!/usr/bin/env python3
"""Prepare evidence and a structured outline for introduction/related work."""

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
    load_json,
    load_references,
    normalize_title,
    write_json,
)


VERSION = "1.0.0"
TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".tex", ".json", ".docx"}
REFERENCE_NAMES = ("reference", "bibliograph", "library")
LIMITATION_CUE = re.compile(
    r"\b(?:limitation|limited|only|restricted|assumes?|assumption|cannot|does not|"
    r"did not|fails? to|remains? unclear|future work)\b",
    re.I,
)
FINDING_CUE = re.compile(
    r"\b(?:we|this (?:study|paper|work)|our (?:study|work|method|model))\s+"
    r"(?:propose|introduce|develop|present|show|demonstrate|find|achieve|report|"
    r"evaluate|investigate)\b",
    re.I,
)
GROUP_CUES = {
    "method_route": re.compile(r"\b(?:method|model|algorithm|framework|approach|simulation)\b", re.I),
    "data_evaluation": re.compile(r"\b(?:dataset|benchmark|sample|metric|evaluation|measure)\b", re.I),
    "theory_concept": re.compile(r"\b(?:theory|mechanism|concept|principle|hypothesis)\b", re.I),
    "application_scope": re.compile(r"\b(?:application|setting|population|domain|material)\b", re.I),
}


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def file_sha(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def docx_text(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    return "\n\n".join(
        "".join(node.text or "" for node in paragraph.iter(namespace + "t")).strip()
        for paragraph in root.iter(namespace + "p")
        if "".join(node.text or "" for node in paragraph.iter(namespace + "t")).strip()
    )


def text_content(path: Path) -> str:
    if path.suffix.lower() == ".docx":
        return docx_text(path)
    if path.suffix.lower() == ".json":
        value = load_json(path)
        pieces: list[str] = []

        def walk(item: Any) -> None:
            if isinstance(item, dict):
                for key, child in item.items():
                    if isinstance(child, str) and key.lower() in {
                        "text", "content", "manuscript", "draft", "abstract",
                        "summary", "notes", "full_text",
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


def paragraphs(text: str) -> list[str]:
    return [
        re.sub(r"\s+", " ", item).strip()
        for item in re.split(r"\n\s*\n", text)
        if item.strip()
    ]


def detect_style(task: str) -> dict[str, Any]:
    lower = task.lower()
    if "apa" in lower:
        citation_style = "apa7"
    elif "ieee" in lower:
        citation_style = "ieee"
    elif "vancouver" in lower:
        citation_style = "vancouver"
    else:
        citation_style = "gbt7714"
    return {
        "citation_style": citation_style,
        "language": "zh-CN" if any(term in task for term in ("中文", "汉语")) else "en",
        "related_work_grouping": "by_comparison_axis",
        "allow_chronological_listing": False,
    }


def ref_abstract(ref: dict[str, Any]) -> str:
    for field in ("abstract", "summary", "notes", "findings"):
        if ref.get(field):
            return str(ref[field])
    raw = ref.get("raw")
    if isinstance(raw, dict):
        for field in ("abstract", "summary", "notes"):
            value = raw.get(field)
            if isinstance(value, list):
                return " ".join(str(item) for item in value)
            if value:
                return str(value)
    return ""


def evidence_records(
    references: list[dict[str, Any]],
    literature_files: list[Path],
    own_path: Path,
    own_text: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    evidence: list[dict[str, Any]] = []
    own_evidence: list[dict[str, Any]] = []
    for index, value in enumerate(paragraphs(own_text), start=1):
        own_evidence.append(
            {
                "evidence_id": f"own-p{index:03d}",
                "source_type": "own",
                "path": str(own_path),
                "paragraph": index,
                "quote": value,
            }
        )
    title_lookup = {
        normalize_title(ref.get("title", "")): ref
        for ref in references
        if ref.get("title")
    }
    for file_path in literature_files:
        content = text_content(file_path)
        full_heading = next(
            (paragraphs(content)[0] if paragraphs(content) else file_path.stem),
            file_path.stem,
        )
        title_key = normalize_title(re.sub(r"^#+\s*", "", full_heading))
        ref = title_lookup.get(title_key)
        if not ref:
            candidates = [
                item
                for key, item in title_lookup.items()
                if key and key in normalize_title(content[:1000])
            ]
            ref = candidates[0] if len(candidates) == 1 else None
        if not ref:
            continue
        for index, quote in enumerate(paragraphs(content), start=1):
            evidence.append(
                {
                    "evidence_id": f"lit-{ref['reference_id']}-p{index:03d}",
                    "source_type": "reference",
                    "reference_id": ref["reference_id"],
                    "path": str(file_path),
                    "section": "text",
                    "quote": quote,
                    "limitation_cue": bool(LIMITATION_CUE.search(quote)),
                }
            )
    for ref in references:
        abstract = ref_abstract(ref)
        if abstract:
            evidence.append(
                {
                    "evidence_id": f"lit-{ref['reference_id']}-abstract",
                    "source_type": "reference",
                    "reference_id": ref["reference_id"],
                    "path": ref.get("source_path", ""),
                    "section": "abstract",
                    "quote": abstract,
                    "limitation_cue": bool(LIMITATION_CUE.search(abstract)),
                }
            )
    return evidence, own_evidence


def candidate_groups(
    references: list[dict[str, Any]], evidence: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    evidence_by_ref: dict[str, list[dict[str, Any]]] = {}
    for item in evidence:
        if item.get("reference_id"):
            evidence_by_ref.setdefault(item["reference_id"], []).append(item)
    groups: dict[str, list[dict[str, Any]]] = {}
    for ref in references:
        text = " ".join(
            [ref.get("title", ""), ref_abstract(ref)]
            + [item.get("quote", "") for item in evidence_by_ref.get(ref["reference_id"], [])]
        )
        tags = [
            label for label, pattern in GROUP_CUES.items() if pattern.search(text)
        ]
        label = tags[0] if tags else "other"
        groups.setdefault(label, []).append(
            {
                "reference_id": ref["reference_id"],
                "title": ref.get("title"),
                "year": ref.get("year"),
                "evidence_ids": [item["evidence_id"] for item in evidence_by_ref.get(ref["reference_id"], [])],
                "has_limitation_evidence": any(
                    item.get("limitation_cue")
                    for item in evidence_by_ref.get(ref["reference_id"], [])
                ),
            }
        )
    return [
        {"candidate_axis": axis, "works": works}
        for axis, works in groups.items()
    ]


def result_draft(case: Any, case_id: str, task: str, style: dict[str, Any], sources: list[dict[str, Any]]) -> dict[str, Any]:
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    fields = list(contract) if isinstance(contract, dict) else []
    return {
        "schema": "introduction-related-work-writer/v1",
        "case_id": case_id,
        "status": "needs_writing",
        "task": task,
        "identity": {"created_at": utc_now(), "skill_version": VERSION},
        "output_contract": contract,
        "contract_values": {field: None for field in fields},
        "style": style,
        "summary": {"background": 0, "related_groups": 0, "contributions": 0},
        "writing": {},
        "references": [],
        "verification": {},
        "sources": sources,
        "uncertainties": [],
        "changes": [],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("--case")
    parser.add_argument("--task")
    parser.add_argument("--manuscript")
    parser.add_argument("--references")
    parser.add_argument("--literature-dir")
    parser.add_argument("--output", default="/app/output")
    args = parser.parse_args(argv)
    input_path = Path(args.input).resolve()
    case_path = Path(args.case).resolve() if args.case else None
    if input_path.name.lower() == "case.json":
        case_path = case_path or input_path
    base = case_path.parent if case_path else (input_path if input_path.is_dir() else input_path.parent)
    case = load_json(case_path) if case_path and case_path.is_file() else {}
    task_path = Path(args.task).resolve() if args.task else base / "task.md"
    task_text = task_path.read_text(encoding="utf-8-sig") if task_path.is_file() else ""
    case_id = str((case.get("case_id") or case.get("id")) if isinstance(case, dict) else None or base.name)
    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    all_files = [path for path in base.iterdir() if path.is_file() and path.name.lower() not in {"case.json", "task.md"}]
    manuscript_path = Path(args.manuscript).resolve() if args.manuscript else None
    if manuscript_path is None:
        manuscript_path = next(
            (
                path for path in all_files
                if path.suffix.lower() in TEXT_SUFFIXES
                and not any(cue in path.name.lower() for cue in REFERENCE_NAMES)
            ),
            None,
        )
    reference_paths = [Path(args.references).resolve()] if args.references else [
        path for path in all_files
        if any(cue in path.name.lower() for cue in REFERENCE_NAMES)
        and path.suffix.lower() in {".bib", ".ris", ".enw", ".json", ".txt"}
    ]
    if manuscript_path is None or not manuscript_path.is_file():
        write_json(
            output_dir / "result.json",
            {
                "schema": "introduction-related-work-writer/v1",
                "case_id": case_id,
                "status": "cannot_parse",
                "output_contract": case.get("output_contract", {}) if isinstance(case, dict) else {},
                "errors": [{"stage": "manuscript", "detail": "No manuscript input found."}],
            },
        )
        return 2
    raw_records = []
    for path in reference_paths:
        raw_records.extend(load_references(path))
    references, _ = deduplicate_references(raw_records)
    own_text = text_content(manuscript_path)
    literature_dir = Path(args.literature_dir).resolve() if args.literature_dir else base / "literature"
    literature_files = (
        sorted(
            path for path in literature_dir.rglob("*")
            if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES
        )
        if literature_dir.is_dir()
        else []
    )
    evidence, own_evidence = evidence_records(
        references, literature_files, manuscript_path, own_text
    )
    groups = candidate_groups(references, evidence)
    style = detect_style(task_text)
    work = {
        "schema": "introduction-related-work-work/v1",
        "case_id": case_id,
        "style": style,
        "references": references,
        "evidence_catalog": evidence,
        "own_evidence": own_evidence,
        "writing": {
            "background": [],
            "related_work": {"groups": []},
            "research_gap": {
                "paragraph": "",
                "citation_groups": {},
                "prior_evidence_ids": [],
                "own_evidence_ids": [],
            },
            "contributions": [],
        },
        "uncertainties": [],
        "contract_values": {},
        "revision_notes": [],
    }
    sources = [
        {"kind": "manuscript", "path": str(manuscript_path), "sha256": file_sha(manuscript_path)},
        *[
            {"kind": "reference_library", "path": str(path), "sha256": file_sha(path)}
            for path in reference_paths
        ],
    ]
    write_json(output_dir / "references.json", references)
    write_json(output_dir / "evidence_catalog.json", evidence)
    write_json(output_dir / "own_evidence.json", own_evidence)
    write_json(output_dir / "candidate_groups.json", groups)
    write_json(output_dir / "writing_work.json", work)
    write_json(
        output_dir / "result.json",
        result_draft(case, case_id, task_text, style, sources),
    )
    (output_dir / "writing_plan.md").write_text(
        "\n".join(
            [
                f"# Writing Plan: {case_id}",
                "",
                "## Candidate comparison axes",
                "",
                *[
                    f"- **{group['candidate_axis']}**: "
                    + ", ".join(work["title"] for work in group["works"])
                    for group in groups
                ],
                "",
                "## Own-paper evidence",
                "",
                *[f"- `{item['evidence_id']}` {item['quote'][:240]}" for item in own_evidence],
            ]
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": "needs_writing",
                "case_id": case_id,
                "references": len(references),
                "reference_evidence": len(evidence),
                "own_evidence": len(own_evidence),
                "candidate_groups": len(groups),
                "work_file": str(output_dir / "writing_work.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
