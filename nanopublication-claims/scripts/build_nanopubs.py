#!/usr/bin/env python3
"""Prepare atomic scientific-claim candidates and provenance from a real PDF."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


VERSION = "1.0.0"
CLAIM_CUE = re.compile(
    r"\b(?:we (?:find|found|show|shown|observe|observed|demonstrate|demonstrated|"
    r"report|reported|conclude)|results? (?:show|showed|indicate|indicated|reveal|revealed)|"
    r"increased?|decreased?|higher|lower|associated|correlat(?:e|ed|ion)|"
    r"caus(?:e|ed|es|al)|predict(?:s|ed)?|inhibit(?:s|ed)?|"
    r"significant(?:ly)?|measured?|estimated?)\b",
    re.I,
)
SENTENCE_RE = re.compile(r"(?<=[.!?。！？])\s+(?=[A-Z0-9(\u4e00-\u9fff])")
DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b")
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
PRONOUN_SUBJECT_RE = re.compile(
    r"^\s*(?:this|these|it|they|that|such|the former|the latter)\b", re.I
)
RELATION_CUES = {
    "increase": re.compile(r"\b(?:increase|increased|higher|rise|rose|promot(?:e|ed|es))\b", re.I),
    "decrease": re.compile(r"\b(?:decrease|decreased|lower|reduce|reduced|inhibit(?:s|ed)?)\b", re.I),
    "association": re.compile(r"\b(?:associated|correlat(?:e|ed|ion)|relationship)\b", re.I),
    "causality": re.compile(r"\b(?:cause|led to|leads to|result(?:ed|s)? in|due to)\b", re.I),
    "comparison": re.compile(r"\b(?:compared (?:with|to)|higher|lower|greater|less|than)\b", re.I),
    "reports_value": re.compile(r"\b(?:measured?|observed?|reached?|was|were|equals?)\b", re.I),
}
QUALIFIER_CUES = re.compile(
    r"\b(?:in this study|in these samples|under [^,.;]{1,80}|among [^,.;]{1,80}|"
    r"for [^,.;]{1,60}|only|may|might|could|suggest(?:s|ed)?|"
    r"associated(?: with)?|limited to|at \d+(?:\.\d+)?\s*(?:K|°C|h|min|s))\b",
    re.I,
)
NUMBER_RE = re.compile(r"(?<![A-Za-z])\d+(?:[.,]\d+)?(?:\s*[×x]\s*10\^?[-+]?\d+)?")


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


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
    return result or ([{"start": 0, "end": len(text), "text": text}] if text.strip() else [])


def split_atomic_candidates(sentence: str) -> list[str]:
    pieces = [
        piece.strip(" ,;")
        for piece in re.split(r"\s*;\s*(?=[A-Z])|\s*,\s+(?:and|whereas|but|while)\s+", sentence)
        if piece.strip(" ,;")
    ]
    if len(pieces) > 1:
        return pieces
    return [sentence.strip()]


def first_page_text(parse_result: dict[str, Any]) -> str:
    blocks = [
        block.get("text", "")
        for document in parse_result.get("documents", [])
        for block in document.get("blocks", [])
        if block.get("page") == 1
    ]
    return "\n".join(blocks)


def publication_metadata(case: Any, task: str, parse_result: dict[str, Any]) -> dict[str, Any]:
    document = parse_result.get("documents", [{}])[0] if parse_result.get("documents") else {}
    metadata = {str(k).lower(): str(v) for k, v in document.get("metadata", {}).items()}
    page_text = first_page_text(parse_result)
    all_text = page_text + "\n" + task
    doi_match = DOI_RE.search(all_text)
    doi = (
        (case.get("doi") if isinstance(case, dict) else None)
        or metadata.get("doi")
        or (doi_match.group(0).rstrip(".,;") if doi_match else "")
    )
    year = ""
    if isinstance(case, dict):
        year = str(case.get("year") or case.get("publication_year") or "")
    if not year:
        year = metadata.get("creationdate", "")[:4] or metadata.get("date", "")[:4]
    if not year:
        year_match = YEAR_RE.search(all_text)
        year = year_match.group(0) if year_match else ""
    authors = document.get("authors") or []
    if not authors and metadata.get("author"):
        authors = [value.strip() for value in metadata["author"].split(";") if value.strip()]
    source_sha = str(document.get("source_sha256") or "")
    title = (
        (case.get("title") if isinstance(case, dict) else None)
        or document.get("title")
        or metadata.get("title")
        or "Untitled source"
    )
    version = ""
    if isinstance(case, dict):
        version = str(case.get("version") or case.get("source_version") or "")
    version = version or metadata.get("version") or f"sha256:{source_sha[:16]}"
    paper_id = f"https://doi.org/{doi}" if doi else f"urn:sha256:{source_sha}"
    return {
        "paper_id": paper_id,
        "title": title,
        "authors": authors,
        "year": year,
        "doi": doi,
        "version": version,
        "source_path": document.get("source_path"),
        "source_sha256": source_sha,
        "page_count": document.get("page_count"),
        "license": (case.get("license") if isinstance(case, dict) else "") or "",
    }


def claim_candidates(parse_result: dict[str, Any]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for doc_index, document in enumerate(parse_result.get("documents", []), start=1):
        for block in document.get("blocks", []):
            if block.get("type") not in {"text", "heading", "caption", "table"}:
                continue
            text = block.get("text", "")
            if not text:
                continue
            for sentence_index, sentence in enumerate(sentence_spans(text), start=1):
                if not CLAIM_CUE.search(sentence["text"]) and not NUMBER_RE.search(sentence["text"]):
                    continue
                for atom_index, atom in enumerate(split_atomic_candidates(sentence["text"]), start=1):
                    normalized = re.sub(r"\s+", " ", atom.lower()).strip()
                    if not normalized or normalized in seen:
                        continue
                    seen.add(normalized)
                    relations = [
                        label
                        for label, pattern in RELATION_CUES.items()
                        if pattern.search(atom)
                    ]
                    qualifiers = list(
                        dict.fromkeys(
                            match.group(0)
                            for match in QUALIFIER_CUES.finditer(atom)
                        )
                    )
                    candidate_id = (
                        f"cand-d{doc_index}-{block.get('block_id')}-"
                        f"s{sentence_index}-a{atom_index}"
                    )
                    candidates.append(
                        {
                            "candidate_id": candidate_id,
                            "block_id": block.get("block_id"),
                            "page": block.get("page"),
                            "bbox": block.get("bbox"),
                            "source_excerpt": atom,
                            "source_sentence": sentence["text"],
                            "source_sha256": sha256_text(atom),
                            "relation_cues": relations,
                            "qualifier_cues": qualifiers,
                            "number_cues": NUMBER_RE.findall(atom),
                            "pronoun_subject": bool(PRONOUN_SUBJECT_RE.search(atom)),
                            "status": "candidate",
                        }
                    )
    return candidates[:120]


def claim_template(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "claim_id": f"np-{candidate['candidate_id']}",
        "status": "candidate",
        "assertion": {
            "statement": "",
            "subject": {"label": "", "id": ""},
            "predicate": {"label": "", "relation": "", "id": ""},
            "object": {"label": "", "value": "", "unit": "", "id": ""},
            "qualifiers": [],
            "polarity": "positive",
        },
        "evidence": {
            "block_id": candidate["block_id"],
            "page": candidate["page"],
            "bbox": candidate["bbox"],
            "quote": candidate["source_excerpt"],
            "evidence_type": "direct",
            "minimality_rationale": "",
            "status": "pending",
        },
        "confidence": {
            "level": "",
            "basis": "",
        },
        "uncertainty": [],
    }


def work_draft(
    case_id: str,
    publication: dict[str, Any],
    candidates: list[dict[str, Any]],
    target_claim_count: int | None,
) -> dict[str, Any]:
    return {
        "schema": "nanopublication-claim-work/v1",
        "case_id": case_id,
        "publication": publication,
        "claims": [claim_template(candidate) for candidate in candidates],
        "requirements": {
            "target_claim_count": target_claim_count,
            "minimum_claim_count": target_claim_count or 3,
        },
        "global_uncertainties": [],
        "contract_values": {},
        "revision_notes": [],
    }


def result_draft(
    case: Any,
    case_id: str,
    task: str,
    publication: dict[str, Any],
    candidates: list[dict[str, Any]],
    parse_result: dict[str, Any],
) -> dict[str, Any]:
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    fields = list(contract) if isinstance(contract, dict) else []
    return {
        "schema": "nanopublication-claims/v1",
        "case_id": case_id,
        "status": "needs_claims",
        "task": task,
        "identity": {
            "created_at": utc_now(),
            "skill_version": VERSION,
        },
        "output_contract": contract,
        "contract_values": {field: None for field in fields},
        "publication": publication,
        "summary": {
            "claim_candidates": len(candidates),
            "final_claims": 0,
        },
        "nanopublications": [],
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
                "change": "prepared_claim_candidates",
                "detail": "Parsed the actual source, extracted candidate atomic sentences, qualifiers, relations, and provenance.",
            }
        ],
    }


def markdown_template(
    case_id: str, publication: dict[str, Any], candidates: list[dict[str, Any]]
) -> str:
    lines = [
        f"# Nanopublication 工作稿 / Claim Work: {case_id}",
        "",
        f"- Paper: {publication.get('title', '')}",
        f"- DOI: {publication.get('doi', '') or 'not reported'}",
        f"- Authors: {', '.join(publication.get('authors', [])) or 'not reported'}",
        f"- Year: {publication.get('year', '') or 'not reported'}",
        f"- Version: {publication.get('version', '')}",
        "- 状态 / Status: **待拆分成原子断言**",
        "",
        "## 候选证据（仅为检索起点）",
        "",
    ]
    for candidate in candidates[:80]:
        lines.extend(
            [
                f"### `{candidate['candidate_id']}` · p.{candidate['page']} · `{candidate['block_id']}`",
                "",
                candidate["source_excerpt"],
                "",
                f"- Relations: {', '.join(candidate['relation_cues']) or 'none'}",
                f"- Qualifiers: {', '.join(candidate['qualifier_cues']) or 'none'}",
                f"- Numbers: {', '.join(candidate['number_cues']) or 'none'}",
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
                "schema": "nanopublication-claims/v1",
                "case_id": case_id,
                "status": "cannot_parse",
                "output_contract": case.get("output_contract", {}) if isinstance(case, dict) else {},
                "errors": [
                    {
                        "stage": "pdf_parse",
                        "detail": "The paper could not be parsed; no claims were invented.",
                    }
                ],
            }
            write_json(output_dir / "result.json", draft)
            print(json.dumps({"status": "cannot_parse", "result": str(output_dir / "result.json")}))
            return 2
        parse_result = load_json(parse_path)

    publication = publication_metadata(case, task_text, parse_result)
    candidates = claim_candidates(parse_result)
    count_match = re.search(
        r"(?:至少|不少于|at\s+least|no\s+fewer\s+than)\s*(\d+)\s*(?:条|个)?\s*(?:断言|claims?)",
        task_text,
        re.I,
    )
    target_claim_count = int(count_match.group(1)) if count_match else None
    work = work_draft(case_id, publication, candidates, target_claim_count)
    write_json(output_dir / "publication.json", publication)
    write_json(output_dir / "claim_candidates.json", candidates)
    write_json(output_dir / "claim_work.json", work)
    write_json(
        output_dir / "result.json",
        result_draft(case, case_id, task_text, publication, candidates, parse_result),
    )
    (output_dir / "claims.md").write_text(
        markdown_template(case_id, publication, candidates), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": "needs_claims",
                "case_id": case_id,
                "claim_candidates": len(candidates),
                "publication_doi": publication.get("doi"),
                "work_file": str(output_dir / "claim_work.json"),
                "review_file": str(output_dir / "claims.md"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
