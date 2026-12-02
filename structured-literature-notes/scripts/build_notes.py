#!/usr/bin/env python3
"""Build section-aligned evidence candidates for structured literature notes."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


VERSION = "1.0.2"
CARD_FIELDS = [
    "title",
    "research_question",
    "data",
    "methods",
    "main_findings",
    "limitations",
    "conclusions",
]
SECTION_WORDS = {
    "abstract": "abstract",
    "摘要": "abstract",
    "introduction": "introduction",
    "引言": "introduction",
    "background": "introduction",
    "related work": "background",
    "method": "methods",
    "methods": "methods",
    "methodology": "methods",
    "方法": "methods",
    "materials and methods": "methods",
    "results": "results",
    "结果": "results",
    "discussion": "discussion",
    "讨论": "discussion",
    "limitations": "limitations",
    "局限": "limitations",
    "conclusion": "conclusions",
    "conclusions": "conclusions",
    "结论": "conclusions",
    "references": "references",
    "参考文献": "references",
    "acknowledgments": "acknowledgments",
    "致谢": "acknowledgments",
    "supplementary": "supplementary",
}
CUE_PATTERNS = {
    "research_question": re.compile(
        r"\b(?:we|this (?:paper|study|work)|here)\s+"
        r"(?:investigate|examine|ask|test|aim|address|hypothesi[sz]e|"
        r"seek to|set out to|evaluate|propose)\b",
        re.I,
    ),
    "data": re.compile(
        r"\b(?:dataset|data set|database|cohort|samples?|participants?|subjects?|"
        r"observations?|measurements?|records?|surveys?|images?|simulations?)\b",
        re.I,
    ),
    "methods": re.compile(
        r"\b(?:method|methods|methodology|model|framework|algorithm|experiment|"
        r"procedure|protocol|simulation|we (?:use|used|apply|applied|develop|developed)|"
        r"materials?)\b",
        re.I,
    ),
    "main_findings": re.compile(
        r"\b(?:we (?:find|found|show|shown|observe|observed|demonstrate|demonstrated|"
        r"report|reported)|results? (?:show|showed|indicate|indicated|reveal|revealed)|"
        r"these (?:results|findings)|our (?:results|analysis|data))\b",
        re.I,
    ),
    "limitations": re.compile(
        r"\b(?:limitation|limitations|caveat|only|restricted to|under the assumption|"
        r"small sample|future work|not (?:measured|captured|evaluated)|"
        r"cannot|may not)\b",
        re.I,
    ),
    "conclusions": re.compile(
        r"\b(?:in conclusion|we conclude|overall|taken together|these findings|"
        r"this (?:work|study) (?:suggests|demonstrates|shows)|implications?)\b",
        re.I,
    ),
}
SENTENCE_RE = re.compile(r"(?<=[.!?。！？])\s+(?=[A-Z0-9(\u4e00-\u9fff])")
NUMBER_RE = re.compile(r"(?<![A-Za-z])\d+(?:[.,]\d+)?")


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


QUESTION_CUE_RE = re.compile(
    r"\b(?:what|which|how|why|when|where|who|list|identify|extract|"
    r"summari[sz]e|compare|state|report)\b|"
    r"(?:什么|哪些|如何|为何|为什么|是否|总结|概述|提取|列出|比较|说明)",
    re.IGNORECASE,
)


def collect_questions(value: Any, task_text: str) -> list[str]:
    questions: list[str] = []

    def looks_like_question(text: str) -> bool:
        stripped = text.strip()
        return stripped.endswith(("?", "？")) or bool(QUESTION_CUE_RE.search(stripped))

    def add_text(text: str, require_cue: bool) -> None:
        stripped = text.strip(" -*\t")
        if stripped and (not require_cue or looks_like_question(stripped)):
            questions.append(stripped)

    def walk(item: Any) -> None:
        if isinstance(item, dict):
            for key, child in item.items():
                lower = key.lower()
                if lower in {"question", "questions", "query"}:
                    if isinstance(child, str) and child.strip():
                        add_text(child, require_cue=False)
                    elif isinstance(child, list):
                        for entry in child:
                            if isinstance(entry, str) and entry.strip():
                                add_text(entry, require_cue=False)
                            else:
                                walk(entry)
                elif lower in {"task", "tasks", "prompt"}:
                    if isinstance(child, str):
                        add_text(child, require_cue=True)
                    elif isinstance(child, list):
                        for entry in child:
                            if isinstance(entry, str):
                                add_text(entry, require_cue=True)
                            else:
                                walk(entry)
                else:
                    walk(child)
        elif isinstance(item, list):
            for child in item:
                walk(child)

    walk(value)
    for line in task_text.splitlines():
        add_text(line, require_cue=True)
    return list(dict.fromkeys(questions))


def sentence_spans(text: str) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    cursor = 0
    for match in SENTENCE_RE.finditer(text):
        raw = text[cursor:match.start()]
        value = raw.strip()
        if value:
            start = cursor + len(raw) - len(raw.lstrip())
            result.append({"start": start, "end": start + len(value), "text": value})
        cursor = match.end()
    raw = text[cursor:]
    value = raw.strip()
    if value:
        start = cursor + len(raw) - len(raw.lstrip())
        result.append({"start": start, "end": start + len(value), "text": value})
    return result or [{"start": 0, "end": len(text), "text": text}] if text.strip() else []


def heading_role(text: str) -> str:
    normalized = re.sub(r"^\s*\d+(?:\.\d+)*[.)]?\s*", "", text).strip().lower()
    for key, role in SECTION_WORDS.items():
        if normalized == key or normalized.startswith(key + " "):
            return role
    return "other"


def heading_level(text: str) -> int:
    match = re.match(r"^\s*(\d+(?:\.\d+)*)\b", text)
    return match.group(1).count(".") + 1 if match else 1


def looks_like_heading(block: dict[str, Any]) -> bool:
    if block.get("type") == "heading":
        return True
    text = str(block.get("text", "")).strip()
    if not text or len(text) > 160:
        return False
    if re.match(r"^\s*\d+(?:\.\d+){0,4}\s+\S", text):
        return True
    return heading_role(text) != "other" and len(text.split()) <= 12


def sectionize(parse_result: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sections: list[dict[str, Any]] = []
    all_blocks: list[dict[str, Any]] = []
    for doc_index, document in enumerate(parse_result.get("documents", []), start=1):
        blocks = [
            block
            for block in document.get("blocks", [])
            if block.get("type") != "figure" and (block.get("text") or block.get("rows"))
        ]
        for block in blocks:
            block["_document_index"] = doc_index
            block["_source_path"] = document.get("source_path")
            all_blocks.append(block)
        current: dict[str, Any] | None = None
        for block in blocks:
            if looks_like_heading(block):
                section_id = f"d{doc_index}-s{len(sections)+1:03d}"
                current = {
                    "section_id": section_id,
                    "document_index": doc_index,
                    "ordinal": len(sections) + 1,
                    "heading": str(block.get("text", "")).strip(),
                    "role": heading_role(str(block.get("text", ""))),
                    "level": heading_level(str(block.get("text", ""))),
                    "page_start": block.get("page"),
                    "page_end": block.get("page"),
                    "block_ids": [block.get("block_id")],
                    "heading_block_id": block.get("block_id"),
                }
                sections.append(current)
            else:
                if current is None:
                    current = {
                        "section_id": f"d{doc_index}-s{len(sections)+1:03d}",
                        "document_index": doc_index,
                        "ordinal": len(sections) + 1,
                        "heading": "Front matter",
                        "role": "front_matter",
                        "level": 1,
                        "page_start": block.get("page"),
                        "page_end": block.get("page"),
                        "block_ids": [],
                        "heading_block_id": None,
                    }
                    sections.append(current)
                current["block_ids"].append(block.get("block_id"))
                current["page_end"] = block.get("page")
    if not sections:
        sections.append(
            {
                "section_id": "d1-s001",
                "document_index": 1,
                "ordinal": 1,
                "heading": "Document",
                "role": "other",
                "level": 1,
                "page_start": None,
                "page_end": None,
                "block_ids": [],
                "heading_block_id": None,
            }
        )
    return sections, all_blocks


def section_for_block(block_id: str, sections: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next((section for section in sections if block_id in section["block_ids"]), None)


def extract_candidates(
    sections: list[dict[str, Any]], blocks: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    block_map = {block["block_id"]: block for block in blocks}
    candidates: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for section in sections:
        for block_id in section["block_ids"]:
            block = block_map.get(block_id)
            if not block:
                continue
            text = str(block.get("text", ""))
            if block.get("type") in {"caption", "table"}:
                categories = ["main_findings"]
                if block.get("type") == "table":
                    categories.insert(0, "data")
            else:
                categories = list(CUE_PATTERNS)
            for category in categories:
                pattern = CUE_PATTERNS.get(category)
                for span_index, sentence in enumerate(sentence_spans(text), start=1):
                    value = sentence["text"]
                    matched = (
                        block.get("type") in {"caption", "table"}
                        or (pattern is not None and bool(pattern.search(value)))
                    )
                    if not matched:
                        continue
                    key = (category, re.sub(r"\s+", " ", value.lower()))
                    if key in seen:
                        continue
                    seen.add(key)
                    candidate_id = f"cand-{section['section_id']}-{block_id}-{category}-{span_index}"
                    candidates.append(
                        {
                            "candidate_id": candidate_id,
                            "suggested_type": category,
                            "section_id": section["section_id"],
                            "section_heading": section["heading"],
                            "block_id": block_id,
                            "page": block.get("page"),
                            "bbox": block.get("bbox"),
                            "source_excerpt": value,
                            "source_sha256": sha256_text(value),
                            "cue_terms": sorted(
                                {
                                    match.group(0).lower()
                                    for match in pattern.finditer(value)
                                }
                                if pattern
                                else set()
                            ),
                            "status": "candidate",
                        }
                    )
    return candidates


def card_entry(value: Any = "") -> dict[str, Any]:
    return {
        "value": value,
        "status": "pending",
        "evidence": [],
        "boundary": [],
        "uncertainty": [],
    }


def work_draft(
    case_id: str,
    sections: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    parse_result: dict[str, Any],
    questions: list[str],
) -> dict[str, Any]:
    block_map = {
        block["block_id"]: block
        for document in parse_result.get("documents", [])
        for block in document.get("blocks", [])
    }
    title_block = next(
        (
            block
            for block in block_map.values()
            if block.get("page") == 1 and block.get("type") == "heading"
        ),
        None,
    )
    title_value = ""
    if parse_result.get("documents"):
        title_value = parse_result["documents"][0].get("title", "")
    title_entry = card_entry(title_value)
    if title_block:
        title_entry["evidence"] = [title_block.get("block_id")]
    return {
        "schema": "structured-literature-note-work/v1",
        "case_id": case_id,
        "paper_card": {field: card_entry([] if field in {"main_findings"} else "") for field in CARD_FIELDS}
        | {"title": title_entry},
        "section_notes": [
            {
                "section_id": section["section_id"],
                "heading": section["heading"],
                "role": section["role"],
                "summary": "",
                "key_claims": [],
                "evidence_block_ids": [],
                "status": "pending",
                "uncertainty": [],
            }
            for section in sections
        ],
        "knowledge_points": [
            {
                "point_id": f"kp-{index:03d}",
                "type": candidate["suggested_type"],
                "statement": "",
                "evidence": [
                    {
                        "block_id": candidate["block_id"],
                        "quote": candidate["source_excerpt"],
                    }
                ],
                "section_id": candidate["section_id"],
                "terms": [],
                "status": "candidate",
                "uncertainty": [],
            }
            for index, candidate in enumerate(candidates[:80], start=1)
        ],
        "questions": [
            {
                "question_id": f"q{index:03d}",
                "question": question,
                "answer": "",
                "status": "pending",
                "evidence": [],
                "uncertainty": [],
            }
            for index, question in enumerate(questions, start=1)
        ],
        "uncertainties": list(parse_result.get("uncertainties", [])),
        "contract_values": {},
        "revision_notes": [],
    }


def notes_markdown(work: dict[str, Any], candidates: list[dict[str, Any]]) -> str:
    lines = [
        f"# 论文结构化笔记工作稿 / Structured Note Work: {work['case_id']}",
        "",
        "> 状态：待整理。所有字段必须引用正文块；本文件是工作稿，不是最终答案。",
        "",
        "## 论文卡片字段",
        "",
    ]
    for field in CARD_FIELDS:
        lines.append(f"- **{field}**: [待填写]")
    lines.extend(["", "## 章节", ""])
    for section in work["section_notes"]:
        lines.extend(
            [
                f"### {section['section_id']} · {section['heading']}",
                "",
                "- 章节摘要：[待填写]",
                "- 证据块：[待选择]",
                "",
            ]
        )
    lines.extend(["## 候选证据（仅供检索，不是结论）", ""])
    for candidate in candidates[:40]:
        lines.extend(
            [
                f"- `{candidate['candidate_id']}` · **{candidate['suggested_type']}** · "
                f"{candidate['section_heading']} · p.{candidate['page']} · "
                f"`{candidate['block_id']}`",
                f"  - {candidate['source_excerpt']}",
            ]
        )
    return "\n".join(lines) + "\n"


def result_draft(
    case: Any,
    case_id: str,
    task: str,
    sections: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    parse_result: dict[str, Any],
) -> dict[str, Any]:
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    fields = list(contract) if isinstance(contract, dict) else []
    return {
        "schema": "structured-literature-notes/v1",
        "case_id": case_id,
        "status": "needs_notes",
        "task": task,
        "identity": {
            "created_at": utc_now(),
            "skill_version": VERSION,
        },
        "output_contract": contract,
        "contract_values": {field: None for field in fields},
        "summary": {
            "sections": len(sections),
            "evidence_candidates": len(candidates),
            "knowledge_points": 0,
        },
        "paper_card": {},
        "section_notes": [],
        "knowledge_points": [],
        "source_sections": sections,
        "sources": [
            {
                "path": source.get("path"),
                "sha256": source.get("sha256"),
                "page_count": source.get("page_count"),
                "status": source.get("status"),
            }
            for source in parse_result.get("sources", [])
        ],
        "uncertainties": list(parse_result.get("uncertainties", [])),
        "changes": [
            {
                "change": "built_section_evidence_index",
                "detail": "Parsed the actual PDF, aligned blocks to paper sections, and extracted candidate evidence.",
            }
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="PDF, directory, or case.json")
    parser.add_argument("--case")
    parser.add_argument("--task")
    parser.add_argument("--parsed", help="Existing parser result.json")
    parser.add_argument("--output", default="/app/output")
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
    elif Path(args.input).name.lower() == "case.json":
        case_path = Path(args.input).resolve()
        case = load_json(case_path)
        if isinstance(case, dict):
            case_id = str(case.get("case_id") or case.get("id") or case_id)
    if task_path:
        task_text = task_path.read_text(encoding="utf-8-sig")
    elif case_path and (case_path.parent / "task.md").is_file():
        task_text = (case_path.parent / "task.md").read_text(encoding="utf-8-sig")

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
        parse_path = parse_dir / "result.json"
        if completed.returncode != 0 or not parse_path.is_file():
            draft = {
                "schema": "structured-literature-notes/v1",
                "case_id": case_id,
                "status": "cannot_parse",
                "output_contract": case.get("output_contract", {}) if isinstance(case, dict) else {},
                "errors": [
                    {
                        "stage": "pdf_parse",
                        "detail": "The paper could not be parsed; no notes were fabricated.",
                    }
                ],
            }
            write_json(output_dir / "result.json", draft)
            print(json.dumps({"status": "cannot_parse", "result": str(output_dir / "result.json")}))
            return 2
        parse_result = load_json(parse_path)

    sections, blocks = sectionize(parse_result)
    candidates = extract_candidates(sections, blocks)
    questions = collect_questions(case, task_text)
    work = work_draft(case_id, sections, candidates, parse_result, questions)
    write_json(output_dir / "paper_structure.json", sections)
    write_json(output_dir / "note_candidates.json", candidates)
    write_json(output_dir / "note_work.json", work)
    write_json(
        output_dir / "result.json",
        result_draft(case, case_id, task_text, sections, candidates, parse_result),
    )
    (output_dir / "notes.md").write_text(notes_markdown(work, candidates), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": "needs_notes",
                "case_id": case_id,
                "sections": len(sections),
                "candidates": len(candidates),
                "work_file": str(output_dir / "note_work.json"),
                "notes_template": str(output_dir / "notes.md"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
