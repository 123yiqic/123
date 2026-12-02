#!/usr/bin/env python3
"""Build a two-paper JATS/JSON corpus index and knowledge-graph work draft."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


VERSION = "1.0.2"
SENTENCE_RE = re.compile(r"(?<=[.!?。！？])\s+(?=[A-Z0-9(\u4e00-\u9fff])")
DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b")
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9-]{1,12}\b")
DEFINITION_RE = re.compile(
    r"(?P<expansion>[A-Za-z][A-Za-z0-9 ,'\-]{2,100}?)\s*\(\s*(?P<acronym>[A-Z][A-Z0-9-]{1,12})\s*\)"
)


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


def plain_text(value: Any) -> str:
    if isinstance(value, str):
        return re.sub(r"\s+", " ", value).strip()
    if isinstance(value, list):
        return " ".join(plain_text(item) for item in value if item)
    if isinstance(value, dict):
        for key in ("text", "content", "value", "body", "p"):
            if key in value:
                return plain_text(value[key])
    return ""


def string_value(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return "; ".join(string_value(item) for item in value if string_value(item))
    if isinstance(value, dict):
        for key in ("label", "name", "value", "text", "title"):
            if key in value:
                return string_value(value[key])
    return ""


def manifest_entries(value: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        if any(key in value for key in ("doi", "title", "source_id", "paper_id")):
            if not any(key in value for key in ("paragraph_id", "paragraphs")):
                found.append(value)
        for item in value.values():
            found.extend(manifest_entries(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(manifest_entries(item))
    # Keep the most specific entries and remove nested duplicates.
    unique: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in found:
        key = json.dumps(item, ensure_ascii=False, sort_keys=True)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def source_from_manifest(
    entry: dict[str, Any], fallback_index: int, file_path: Path | None = None
) -> dict[str, Any]:
    source_id = str(
        entry.get("source_id")
        or entry.get("paper_id")
        or entry.get("id")
        or f"source-{fallback_index}"
    )
    authors = entry.get("authors") or entry.get("author") or []
    if isinstance(authors, str):
        authors = [part.strip() for part in re.split(r";|,|\band\b", authors) if part.strip()]
    return {
        "source_id": source_id,
        "title": string_value(entry.get("title") or entry.get("name")),
        "doi": string_value(entry.get("doi")),
        "authors": authors,
        "year": string_value(entry.get("year") or entry.get("publication_year")),
        "license": string_value(entry.get("license") or entry.get("rights")),
        "source_sha256": string_value(
            entry.get("source_sha256") or entry.get("sha256") or entry.get("checksum")
        ),
        "material_path": str(file_path or entry.get("path") or entry.get("file") or ""),
        "format": file_path.suffix.lower().lstrip(".") if file_path else "",
    }


def match_source(
    entries: list[dict[str, Any]],
    filename: str,
    ordinal: int,
    path: Path,
) -> dict[str, Any]:
    lowered = filename.lower()
    for entry in entries:
        labels = " ".join(
            str(entry.get(key, ""))
            for key in ("material", "path", "file", "filename", "source_path")
        ).lower()
        if labels and any(part and part in lowered for part in [Path(labels).name, labels]):
            return source_from_manifest(entry, ordinal, path)
    if entries:
        index = 1 if "secondary" in lowered and len(entries) > 1 else 0
        return source_from_manifest(entries[min(index, len(entries) - 1)], ordinal, path)
    return source_from_manifest({}, ordinal, path)


def json_paragraphs(
    value: Any,
    source_id: str,
    source_path: Path,
    inherited: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    inherited = dict(inherited or {})
    records: list[dict[str, Any]] = []
    if isinstance(value, dict):
        context = dict(inherited)
        if value.get("source_id"):
            source_id = str(value["source_id"])
        for key in ("section", "section_title", "heading"):
            if value.get(key):
                context["section"] = string_value(value[key])
        paragraph_id = value.get("paragraph_id") or value.get("pid")
        text = ""
        for key in ("text", "content", "paragraph", "body", "p"):
            if key in value:
                text = plain_text(value[key])
                if text:
                    break
        if paragraph_id and text:
            records.append(
                {
                    "source_id": source_id,
                    "paragraph_id": str(paragraph_id),
                    "section": context.get("section", ""),
                    "text": text,
                    "material_path": str(source_path),
                    "derived_paragraph_id": False,
                }
            )
        for key, item in value.items():
            child_context = dict(context)
            if key.lower() in {"section", "sections", "body"} and isinstance(item, list):
                child_context.setdefault("section", string_value(value.get("title", "")))
            records.extend(json_paragraphs(item, source_id, source_path, child_context))
    elif isinstance(value, list):
        for item in value:
            records.extend(json_paragraphs(item, source_id, source_path, inherited))
    return records


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def xml_text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return re.sub(r"\s+", " ", "".join(element.itertext())).strip()


def parse_jats(path: Path, source: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    root = ET.parse(path).getroot()
    source = dict(source)
    title_element = next(
        (element for element in root.iter() if local_name(element.tag) == "article-title"),
        None,
    )
    title = xml_text(title_element)
    if title and not source.get("title"):
        source["title"] = title
    doi = ""
    for element in root.iter():
        if local_name(element.tag) == "article-id" and element.attrib.get("pub-id-type") == "doi":
            doi = xml_text(element)
            break
    if doi and not source.get("doi"):
        source["doi"] = doi
    authors: list[str] = []
    for contrib in root.iter():
        if local_name(contrib.tag) != "contrib":
            continue
        surname = next(
            (xml_text(child) for child in contrib.iter() if local_name(child.tag) == "surname"),
            "",
        )
        given = next(
            (xml_text(child) for child in contrib.iter() if local_name(child.tag) == "given-names"),
            "",
        )
        name = " ".join(part for part in (given, surname) if part)
        if name:
            authors.append(name)
    if authors and not source.get("authors"):
        source["authors"] = authors
    year_element = next(
        (element for element in root.iter() if local_name(element.tag) == "year"),
        None,
    )
    if year_element is not None and not source.get("year"):
        source["year"] = xml_text(year_element)
    paragraphs: list[dict[str, Any]] = []
    paragraph_index = 0

    def walk(element: ET.Element, section: str = "") -> None:
        nonlocal paragraph_index
        tag = local_name(element.tag)
        next_section = section
        if tag == "sec":
            title_el = next(
                (child for child in element if local_name(child.tag) == "title"),
                None,
            )
            next_section = xml_text(title_el) or section
        if tag == "p":
            text = xml_text(element)
            if text:
                paragraph_index += 1
                paragraph_id = element.attrib.get("id") or f"{source['source_id']}-p{paragraph_index:04d}"
                paragraphs.append(
                    {
                        "source_id": source["source_id"],
                        "paragraph_id": paragraph_id,
                        "section": next_section,
                        "text": text,
                        "material_path": str(path),
                        "jats_path": f"article-body//p[{paragraph_id}]",
                        "derived_paragraph_id": not bool(element.attrib.get("id")),
                    }
                )
        for child in element:
            walk(child, next_section)

    walk(root)
    source["material_path"] = str(path)
    source["format"] = "jats"
    source.setdefault("source_sha256", sha256_file(path))
    return source, paragraphs


def dedupe_paragraphs(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for record in records:
        key = (
            str(record.get("source_id")),
            str(record.get("paragraph_id")),
            normalize_text(record.get("text", "")),
        )
        if key not in seen:
            seen.add(key)
            result.append(record)
    return result


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def candidate_entities(paragraphs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for paragraph in paragraphs:
        text = paragraph.get("text", "")
        for sentence_index, sentence in enumerate(
            [
                piece.strip()
                for piece in SENTENCE_RE.split(text)
                if piece.strip()
            ]
            or [text],
            start=1,
        ):
            labels: list[tuple[str, str]] = []
            for match in DEFINITION_RE.finditer(sentence):
                labels.append((match.group("expansion").strip(), "concept"))
                labels.append((match.group("acronym"), "concept"))
            for acronym in ACRONYM_RE.findall(sentence):
                if len(acronym) >= 2:
                    labels.append((acronym, "concept"))
            for phrase in re.findall(
                r"\b(?:[A-Z][A-Za-z0-9-]*|[a-z][A-Za-z0-9-]{3,})"
                r"(?:\s+(?:of|for|with|in|on)?\s*(?:[A-Z][A-Za-z0-9-]*|[a-z][A-Za-z0-9-]{3,})){0,3}\b",
                sentence,
            ):
                words = phrase.split()
                if 1 <= len(words) <= 5 and len(phrase) <= 90:
                    labels.append((phrase, "concept"))
            for label, guessed_type in labels:
                lower = label.lower()
                if len(label) < 3 or lower in {
                    "the", "this", "these", "study", "paper", "results", "method",
                }:
                    continue
                if any(cue in lower for cue in ("dataset", "database")):
                    guessed_type = "dataset"
                elif any(cue in lower for cue in ("sample", "material", "specimen")):
                    guessed_type = "sample"
                elif any(cue in lower for cue in ("method", "model", "algorithm")):
                    guessed_type = "method"
                elif any(cue in lower for cue in ("accuracy", "error", "rmse", "coefficient", "score")):
                    guessed_type = "metric"
                key = (paragraph["source_id"], paragraph["paragraph_id"], lower)
                if key in seen:
                    continue
                seen.add(key)
                candidates.append(
                    {
                        "candidate_id": (
                            f"ent-{paragraph['source_id']}-{paragraph['paragraph_id']}-"
                            f"{len(candidates)+1:04d}"
                        ),
                        "source_id": paragraph["source_id"],
                        "paragraph_id": paragraph["paragraph_id"],
                        "section": paragraph.get("section", ""),
                        "label": label,
                        "suggested_type": guessed_type,
                        "quote": sentence,
                        "status": "candidate",
                    }
                )
    return candidates[:150]


def work_draft(case_id: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "schema": "literature-knowledge-graph-work/v1",
        "case_id": case_id,
        "sources": sources,
        "nodes": [],
        "edges": [],
        "alias_resolutions": [],
        "conflicts": [],
        "queries": [
            {"query_id": "q-neighbors", "type": "neighbors", "entity": ""},
            {"query_id": "q-shared", "type": "shared_concepts"},
            {"query_id": "q-conflicts", "type": "conflicts"},
        ],
        "uncertainties": [],
        "contract_values": {},
        "revision_notes": [],
    }


def notes_markdown(candidates: list[dict[str, Any]], sources: list[dict[str, Any]]) -> str:
    lines = ["# 知识图谱工作稿 / Knowledge Graph Work", "", "## 论文来源", ""]
    for source in sources:
        lines.append(
            f"- `{source['source_id']}` · {source.get('title', '')} · DOI {source.get('doi', '') or '未报告'}"
        )
    lines.extend(
        [
            "",
            "> 每个实体和关系都必须使用独立论文的 `source_id`、JATS `paragraph_id` 和原文短引。",
            "> 不得把用户自建页码当作 PDF 页码；不得把两篇论文的样本、条件或数值合并。",
            "",
            "## 候选实体（仅供检索）",
            "",
        ]
    )
    for candidate in candidates[:100]:
        lines.append(
            f"- `{candidate['candidate_id']}` · **{candidate['label']}** · {candidate['suggested_type']} · {candidate['source_id']}:{candidate['paragraph_id']}"
        )
    return "\n".join(lines)


def result_draft(case: Any, case_id: str, task: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    fields = list(contract) if isinstance(contract, dict) else []
    return {
        "schema": "literature-knowledge-graph/v1",
        "case_id": case_id,
        "status": "needs_graph",
        "task": task,
        "identity": {
            "created_at": utc_now(),
            "skill_version": VERSION,
        },
        "output_contract": contract,
        "contract_values": {field: None for field in fields},
        "sources": sources,
        "summary": {"nodes": 0, "edges": 0, "queries": 0},
        "graph": {"nodes": [], "edges": []},
        "query_results": [],
        "uncertainties": [],
        "changes": [
            {
                "change": "indexed_corpus_materials",
                "detail": "Read the actual JATS/JSON material and preserved source_id and paragraph_id locations.",
            }
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Case JSON or directory")
    parser.add_argument("--case")
    parser.add_argument("--task")
    parser.add_argument("--output", default="/app/output")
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

    manifest_path = base / "corpus-manifest.json"
    manifest = load_json(manifest_path) if manifest_path.is_file() else {}
    entries = manifest_entries(manifest)
    candidates_files = sorted(
        [
            path
            for path in base.glob("*")
            if path.is_file()
            and path.name.lower()
            not in {"case.json", "task.md", "corpus-manifest.json", "material.json"}
            and path.suffix.lower() in {".json", ".xml"}
        ]
    )
    material_path = base / "material.json"
    sources: dict[str, dict[str, Any]] = {}
    paragraphs: list[dict[str, Any]] = []
    ordinal = 0
    for file_path in candidates_files:
        ordinal += 1
        source = match_source(entries, file_path.name, ordinal, file_path)
        if file_path.suffix.lower() == ".xml":
            source, parsed_paragraphs = parse_jats(file_path, source)
            paragraphs.extend(parsed_paragraphs)
        else:
            data = load_json(file_path)
            records = json_paragraphs(data, source["source_id"], file_path)
            paragraphs.extend(records)
            if not source.get("title"):
                source["title"] = file_path.stem
            if not source.get("source_sha256"):
                source["source_sha256"] = sha256_file(file_path)
            source["format"] = "json"
        sources[source["source_id"]] = source

    if material_path.is_file():
        material = load_json(material_path)
        material_source = (
            source_from_manifest(entries[0], 1, material_path)
            if entries
            else source_from_manifest({"source_id": "material"}, 1, material_path)
        )
        material_records = json_paragraphs(material, material_source["source_id"], material_path)
        paragraphs.extend(material_records)
        if material_records:
            for record in material_records:
                source_id = record["source_id"]
                if source_id not in sources:
                    matched = next(
                        (
                            source_from_manifest(entry, len(sources) + 1, material_path)
                            for entry in entries
                            if str(entry.get("source_id") or entry.get("id")) == source_id
                        ),
                        material_source,
                    )
                    sources[source_id] = matched

    paragraphs = dedupe_paragraphs(paragraphs)
    if not sources and paragraphs:
        for record in paragraphs:
            sources.setdefault(
                record["source_id"],
                source_from_manifest({"source_id": record["source_id"]}, len(sources) + 1),
            )
    for source in sources.values():
        if not source.get("source_sha256"):
            path = Path(source.get("material_path", ""))
            if path.is_file():
                source["source_sha256"] = sha256_file(path)
    if not paragraphs:
        draft = {
            "schema": "literature-knowledge-graph/v1",
            "case_id": case_id,
            "status": "cannot_parse",
            "output_contract": case.get("output_contract", {}) if isinstance(case, dict) else {},
            "errors": [
                {
                    "stage": "corpus_read",
                    "detail": "No paragraph records were found; no graph was invented.",
                }
            ],
        }
        write_json(output_dir / "result.json", draft)
        print(json.dumps({"status": "cannot_parse"}))
        return 2
    source_list = list(sources.values())
    candidates = candidate_entities(paragraphs)
    work = work_draft(case_id, source_list)
    write_json(output_dir / "sources.json", source_list)
    write_json(output_dir / "paragraphs.json", paragraphs)
    write_json(output_dir / "entity_candidates.json", candidates)
    write_json(output_dir / "graph_work.json", work)
    write_json(
        output_dir / "result.json",
        result_draft(case, case_id, task_text, source_list),
    )
    (output_dir / "graph_notes.md").write_text(
        notes_markdown(candidates, source_list), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": "needs_graph",
                "case_id": case_id,
                "sources": len(sources),
                "paragraphs": len(paragraphs),
                "entity_candidates": len(candidates),
                "work_file": str(output_dir / "graph_work.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
