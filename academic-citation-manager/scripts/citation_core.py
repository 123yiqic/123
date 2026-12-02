#!/usr/bin/env python3
"""Reference parsing, deduplication, rendering, and validation utilities."""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any


REFERENCE_TYPES = {
    "journal_article",
    "book",
    "chapter",
    "conference_paper",
    "thesis",
    "preprint",
    "dataset",
    "report",
    "other",
}
STYLE_ALIASES = {
    "gbt": "gbt7714",
    "gb/t 7714": "gbt7714",
    "gb/t 7714-2015": "gbt7714",
    "apa": "apa7",
    "apa 7": "apa7",
    "ieee": "ieee",
    "vancouver": "vancouver",
    "author-year": "apa7",
    "numeric": "ieee",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def normalize_doi(doi: str) -> str:
    value = str(doi or "").strip()
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value, flags=re.I)
    value = re.sub(r"^doi:\s*", "", value, flags=re.I)
    return value.rstrip(".,; ").lower()


def normalize_title(title: str) -> str:
    value = str(title or "").lower()
    value = re.sub(r"\$[^$]+\$", " formula ", value)
    value = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def surname(author: str) -> str:
    value = author.strip()
    if "," in value:
        return value.split(",", 1)[0].strip()
    parts = value.split()
    return parts[-1] if parts else value


def first_surname(record: dict[str, Any]) -> str:
    authors = record.get("authors", [])
    if not authors:
        return ""
    return surname(str(authors[0])).lower()


def sha_short(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def parse_bibtex(text: str, source_path: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    entry_re = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", re.M)
    type_map = {
        "article": "journal_article",
        "book": "book",
        "inbook": "chapter",
        "incollection": "chapter",
        "inproceedings": "conference_paper",
        "conference": "conference_paper",
        "phdthesis": "thesis",
        "mastersthesis": "thesis",
        "techreport": "report",
        "misc": "other",
        "dataset": "dataset",
    }
    for match in entry_re.finditer(text):
        start = match.end()
        depth = 1
        index = start
        while index < len(text) and depth:
            if text[index] == "{":
                depth += 1
            elif text[index] == "}":
                depth -= 1
            index += 1
        body = text[start : index - 1]
        fields: dict[str, str] = {}
        position = 0
        field_re = re.compile(r"\s*([A-Za-z][A-Za-z0-9_-]*)\s*=\s*", re.M)
        while position < len(body):
            field_match = field_re.match(body, position)
            if not field_match:
                break
            name = field_match.group(1).lower()
            position = field_match.end()
            if position < len(body) and body[position] == "{":
                depth = 1
                end = position + 1
                while end < len(body) and depth:
                    if body[end] == "{":
                        depth += 1
                    elif body[end] == "}":
                        depth -= 1
                    end += 1
                value = body[position + 1 : end - 1]
                position = end
            elif position < len(body) and body[position] == '"':
                end = position + 1
                escaped = False
                while end < len(body):
                    char = body[end]
                    if char == '"' and not escaped:
                        break
                    escaped = char == "\\" and not escaped
                    if char != "\\":
                        escaped = False
                    end += 1
                value = body[position + 1 : end]
                position = end + 1
            else:
                comma = body.find(",", position)
                if comma < 0:
                    comma = len(body)
                value = body[position:comma].strip()
                position = comma
            fields[name] = re.sub(r"\s+", " ", value).strip()
            while position < len(body) and body[position] in ",\n\r\t ":
                position += 1
        authors = [
            value.strip()
            for value in re.split(r"\s+and\s+", fields.get("author", ""))
            if value.strip()
        ]
        title = fields.get("title", "")
        record = {
            "source_key": match.group(2),
            "source_path": source_path,
            "source_format": "bibtex",
            "entry_type": type_map.get(match.group(1).lower(), "other"),
            "title": title,
            "authors": authors,
            "year": fields.get("year", ""),
            "journal": fields.get("journal", "") or fields.get("booktitle", ""),
            "volume": fields.get("volume", ""),
            "issue": fields.get("number", ""),
            "pages": fields.get("pages", "").replace("--", "–"),
            "publisher": fields.get("publisher", ""),
            "doi": normalize_doi(fields.get("doi", "")),
            "url": fields.get("url", ""),
            "edition": fields.get("edition", ""),
            "raw": fields,
        }
        if title:
            records.append(record)
    return records


def parse_ris(text: str, source_path: str) -> list[dict[str, Any]]:
    type_map = {
        "JOUR": "journal_article",
        "BOOK": "book",
        "CHAP": "chapter",
        "CONF": "conference_paper",
        "CPAPER": "conference_paper",
        "THES": "thesis",
        "GEN": "other",
        "DATA": "dataset",
    }
    records: list[dict[str, Any]] = []
    current: dict[str, list[str]] = defaultdict(list)
    for line in text.splitlines() + ["ER  -"]:
        match = re.match(r"^([A-Z0-9]{2})\s*-\s*(.*)$", line)
        if not match:
            continue
        tag, value = match.group(1), match.group(2).strip()
        if tag == "ER":
            title = (current.get("TI") or current.get("T1") or [""])[0]
            if title:
                records.append(
                    {
                        "source_key": (current.get("ID") or [f"ris-{len(records)+1}"])[0],
                        "source_path": source_path,
                        "source_format": "ris",
                        "entry_type": type_map.get((current.get("TY") or ["GEN"])[0], "other"),
                        "title": title,
                        "authors": current.get("AU", []) + current.get("A1", []),
                        "year": (current.get("PY") or current.get("Y1") or [""])[0],
                        "journal": (current.get("JO") or current.get("JF") or current.get("T2") or [""])[0],
                        "volume": (current.get("VL") or [""])[0],
                        "issue": (current.get("IS") or [""])[0],
                        "pages": (current.get("SP") or [""])[0]
                        + ("–" + current["EP"][0] if current.get("EP") else ""),
                        "publisher": (current.get("PB") or [""])[0],
                        "doi": normalize_doi((current.get("DO") or [""])[0]),
                        "url": (current.get("UR") or [""])[0],
                        "raw": dict(current),
                    }
                )
            current = defaultdict(list)
        else:
            current[tag].append(value)
    return records


def parse_endnote(text: str, source_path: str) -> list[dict[str, Any]]:
    current: dict[str, list[str]] = defaultdict(list)
    records: list[dict[str, Any]] = []
    for line in text.splitlines() + ["%0 Other"]:
        match = re.match(r"^%([0-9A-Za-z@!])\s+(.*)$", line)
        if not match:
            continue
        tag, value = match.group(1), match.group(2).strip()
        if tag == "0" and current:
            title = (current.get("T") or [""])[0]
            if title:
                raw_type = (current.get("0") or ["Other"])[0]
                ref_type = "journal_article" if raw_type.lower() == "journal article" else "other"
                records.append(
                    {
                        "source_key": (current.get("F") or [f"enw-{len(records)+1}"])[0],
                        "source_path": source_path,
                        "source_format": "endnote",
                        "entry_type": ref_type,
                        "title": title,
                        "authors": current.get("A", []),
                        "year": (current.get("D") or [""])[0],
                        "journal": (current.get("J") or current.get("B") or [""])[0],
                        "volume": (current.get("V") or [""])[0],
                        "issue": (current.get("N") or [""])[0],
                        "pages": (current.get("P") or [""])[0],
                        "publisher": (current.get("I") or [""])[0],
                        "doi": normalize_doi((current.get("R") or [""])[0]),
                        "url": (current.get("U") or [""])[0],
                        "raw": dict(current),
                    }
                )
            current = defaultdict(list)
        else:
            current[tag].append(value)
    return records


def parse_cnki(text: str, source_path: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    current: dict[str, str] = {}

    def flush() -> None:
        title = current.get("title", "").strip()
        if not title:
            current.clear()
            return
        authors = [
            item.strip()
            for item in re.split(r"[;；]", current.get("authors", ""))
            if item.strip()
        ]
        records.append(
            {
                "source_key": f"cnki-{len(records)+1}",
                "source_path": source_path,
                "source_format": "cnki",
                "entry_type": "journal_article" if current.get("journal") else "other",
                "title": title,
                "authors": authors,
                "year": current.get("year", ""),
                "journal": current.get("journal", ""),
                "volume": current.get("volume", ""),
                "issue": current.get("issue", ""),
                "pages": current.get("pages", ""),
                "publisher": "",
                "doi": normalize_doi(current.get("doi", "")),
                "url": "",
                "raw": dict(current),
            }
        )
        current.clear()

    label_map = {
        "题名": "title",
        "title": "title",
        "作者": "authors",
        "author": "authors",
        "来源": "journal",
        "刊名": "journal",
        "source": "journal",
        "年": "year",
        "year": "year",
        "卷": "volume",
        "volume": "volume",
        "期": "issue",
        "issue": "issue",
        "页码": "pages",
        "page": "pages",
        "doi": "doi",
    }
    for line in text.splitlines():
        if not line.strip():
            continue
        match = re.match(r"^\s*([^:：]+?)\s*[-－]?\s*[:：]\s*(.+?)\s*$", line)
        if not match:
            continue
        label = match.group(1).strip().lower()
        value = match.group(2).strip()
        field = next(
            (target for key, target in label_map.items() if key in label),
            None,
        )
        if field == "title" and current.get("title"):
            flush()
        if field:
            current[field] = value
    flush()
    return records


def parse_json_references(value: Any, source_path: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    if isinstance(value, dict):
        title = value.get("title") or value.get("题名")
        if title and not any(key in value for key in ("paragraph", "paragraph_id")):
            authors = value.get("authors") or value.get("author") or value.get("作者") or []
            if isinstance(authors, str):
                authors = [part.strip() for part in re.split(r";|,", authors) if part.strip()]
            elif isinstance(authors, list):
                authors = [
                    (
                        " ".join(
                            part
                            for part in (
                                item.get("given", ""),
                                item.get("family", ""),
                            )
                            if part
                        )
                        if isinstance(item, dict)
                        else str(item)
                    )
                    for item in authors
                ]
            year = value.get("year") or value.get("date") or ""
            issued = value.get("issued")
            if not year and isinstance(issued, dict):
                date_parts = issued.get("date-parts", [])
                if date_parts and date_parts[0]:
                    year = str(date_parts[0][0])
            csl_type = str(value.get("type") or "").lower()
            entry_type = {
                "article-journal": "journal_article",
                "book": "book",
                "chapter": "chapter",
                "paper-conference": "conference_paper",
                "thesis": "thesis",
                "dataset": "dataset",
                "report": "report",
            }.get(csl_type, "journal_article" if value.get("journal") or value.get("container-title") else "other")
            records.append(
                {
                    "source_key": str(value.get("id") or value.get("key") or f"json-{len(records)+1}"),
                    "source_path": source_path,
                    "source_format": "json",
                    "entry_type": entry_type,
                    "title": str(title),
                    "authors": authors,
                    "year": str(year),
                    "journal": str(value.get("journal") or value.get("container-title") or ""),
                    "volume": str(value.get("volume") or ""),
                    "issue": str(value.get("issue") or ""),
                    "pages": str(value.get("pages") or value.get("page") or ""),
                    "publisher": str(value.get("publisher") or ""),
                    "doi": normalize_doi(value.get("DOI") or value.get("doi") or ""),
                    "url": str(value.get("URL") or value.get("url") or ""),
                    "raw": value,
                }
            )
        for item in value.values():
            records.extend(parse_json_references(item, source_path))
    elif isinstance(value, list):
        for item in value:
            records.extend(parse_json_references(item, source_path))
    return records


def load_references(path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    text = path.read_text(encoding="utf-8-sig")
    if suffix == ".bib":
        return parse_bibtex(text, str(path))
    if suffix == ".ris":
        return parse_ris(text, str(path))
    if suffix in {".enw", ".endnote"}:
        return parse_endnote(text, str(path))
    if suffix == ".json":
        return parse_json_references(load_json(path), str(path))
    if suffix in {".txt", ".csv"}:
        if re.search(r"^TY\s+-", text, re.M):
            return parse_ris(text, str(path))
        if re.search(r"^%0\s+", text, re.M):
            return parse_endnote(text, str(path))
        if re.search(r"@\w+\s*\{", text):
            return parse_bibtex(text, str(path))
        if re.search(r"(?:题名|作者|刊名|来源)\s*[-－]?\s*[:：]", text):
            return parse_cnki(text, str(path))
    return []


def deduplicate_references(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    groups: list[list[dict[str, Any]]] = []
    for record in records:
        matched_index = None
        title_key = normalize_title(record.get("title", ""))
        doi = normalize_doi(record.get("doi", ""))
        surname_key = first_surname(record)
        year = str(record.get("year", ""))[:4]
        for index, group in enumerate(groups):
            representative = group[0]
            if doi and doi == normalize_doi(representative.get("doi", "")):
                matched_index = index
                break
            if (
                title_key
                and title_key == normalize_title(representative.get("title", ""))
                and surname_key
                and surname_key == first_surname(representative)
                and (
                    not year
                    or not str(representative.get("year", ""))[:4]
                    or year == str(representative.get("year", ""))[:4]
                )
            ):
                matched_index = index
                break
        if matched_index is None:
            groups.append([record])
        else:
            groups[matched_index].append(record)
    references: list[dict[str, Any]] = []
    decisions: list[dict[str, Any]] = []
    for group in groups:
        published = sorted(
            group,
            key=lambda item: (
                bool(normalize_doi(item.get("doi", "")) and "arxiv" not in normalize_doi(item.get("doi", ""))),
                bool(item.get("journal")),
                len(item.get("authors", [])),
            ),
            reverse=True,
        )[0]
        canonical = dict(published)
        reference_id = "ref-" + sha_short(
            (normalize_doi(canonical.get("doi", "")) or normalize_title(canonical.get("title", "")))
            + str(canonical.get("year", ""))
        )
        canonical["reference_id"] = reference_id
        canonical["source_keys"] = [item.get("source_key") for item in group if item.get("source_key")]
        canonical["versions"] = [
            {
                "source_key": item.get("source_key"),
                "source_path": item.get("source_path"),
                "doi": item.get("doi", ""),
                "journal": item.get("journal", ""),
                "year": item.get("year", ""),
            }
            for item in group
        ]
        canonical["merge_basis"] = (
            "Matching DOI."
            if len({normalize_doi(item.get("doi", "")) for item in group if item.get("doi")}) == 1
            and any(item.get("doi") for item in group)
            else "Matching normalized title, first-author surname, and compatible year."
        )
        canonical["metadata_status"] = "source_supplied"
        canonical["verification_note"] = "Record supplied by the input library; not checked against an external index."
        references.append(canonical)
        if len(group) > 1:
            decisions.append(
                {
                    "reference_id": reference_id,
                    "title": canonical.get("title"),
                    "source_keys": canonical["source_keys"],
                    "basis": canonical["merge_basis"],
                    "status": "merged",
                }
            )
    return references, decisions


def ref_indexes(references: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for ref in references:
        result[ref["reference_id"]] = ref
        if ref.get("doi"):
            result["doi:" + normalize_doi(ref["doi"])] = ref
        if ref.get("title"):
            result["title:" + normalize_title(ref["title"])] = ref
        for key in ref.get("source_keys", []):
            if key:
                result["key:" + str(key)] = ref
    return result


def citation_marker_regex() -> re.Pattern[str]:
    return re.compile(
        r"(?P<numeric>\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\])|"
        r"(?P<latex>\\cite[a-zA-Z]*\*?\s*\{[^}]+\})|"
        r"(?P<authoryear>\([A-Z][A-Za-z' -]+(?:\s+et\s+al\.)?,\s*\d{4}[a-z]?"
        r"(?:\s*;\s*[A-Z][A-Za-z' -]+(?:\s+et\s+al\.)?,\s*\d{4}[a-z]?)*\))"
    )


def citation_refs_from_match(
    match: re.Match[str],
    original_records: list[dict[str, Any]],
    canonical_refs: list[dict[str, Any]],
) -> list[str]:
    value = match.group(0)
    lookup = ref_indexes(canonical_refs)
    ids: list[str] = []
    if match.group("numeric"):
        numbers = [int(item) for item in re.findall(r"\d+", value)]
        for number in numbers:
            if 1 <= number <= len(original_records):
                # Resolve the original record by identity after de-duplication.
                original = original_records[number - 1]
                doi = normalize_doi(original.get("doi", ""))
                title = normalize_title(original.get("title", ""))
                ref = lookup.get("doi:" + doi) if doi else lookup.get("title:" + title)
                if ref:
                    ids.append(ref["reference_id"])
    elif match.group("latex"):
        keys = re.findall(r"\{([^}]+)\}", value)
        for key in keys:
            for part in key.split(","):
                ref = lookup.get("key:" + part.strip())
                if ref:
                    ids.append(ref["reference_id"])
    else:
        for author, year in re.findall(
            r"([A-Z][A-Za-z' -]+)(?:\s+et\s+al\.)?,\s*(\d{4})", value
        ):
            surname_key = author.strip().split()[0].lower()
            candidates = [
                ref
                for ref in canonical_refs
                if str(ref.get("year", ""))[:4] == year
                and any(surname(author_name).lower() == surname_key for author_name in ref.get("authors", []))
            ]
            if len(candidates) == 1:
                ids.append(candidates[0]["reference_id"])
    return list(dict.fromkeys(ids))


def format_author_gbt(author: str) -> str:
    author = author.strip()
    if "," in author:
        parts = [part.strip() for part in author.split(",")]
        if len(parts) >= 2:
            return f"{parts[0]} {parts[1]}"
    pieces = author.split()
    if len(pieces) >= 2:
        return pieces[-1] + " " + " ".join(piece[0] + "." for piece in pieces[:-1])
    return author


def format_authors_gbt(authors: list[str]) -> str:
    if not authors:
        return "[Anon.]"
    formatted = [format_author_gbt(author) for author in authors[:3]]
    return ", ".join(formatted) + (", et al" if len(authors) > 3 else "")


def format_authors_apa(authors: list[str]) -> str:
    def one(author: str) -> str:
        if "," in author:
            return author
        parts = author.split()
        if len(parts) == 1:
            return parts[0]
        return parts[-1] + ", " + " ".join(part[0] + "." for part in parts[:-1])

    values = [one(author) for author in authors]
    if not values:
        return "Anonymous"
    if len(values) == 1:
        return values[0]
    if len(values) == 2:
        return values[0] + ", & " + values[1]
    return ", ".join(values[:-1]) + ", & " + values[-1]


def format_reference(ref: dict[str, Any], style: str, number: int | None = None) -> str:
    authors = ref.get("authors", [])
    title = str(ref.get("title", "")).rstrip(".")
    year = str(ref.get("year", ""))
    journal = str(ref.get("journal", ""))
    volume = str(ref.get("volume", ""))
    issue = str(ref.get("issue", ""))
    pages = str(ref.get("pages", ""))
    doi = normalize_doi(ref.get("doi", ""))
    if style == "apa7":
        text = f"{format_authors_apa(authors)} ({year or 'n.d.'}). {title}."
        if journal:
            text += f" *{journal}*"
            if volume:
                text += f", *{volume}*"
            if issue:
                text += f"({issue})"
            if pages:
                text += f", {pages}"
            text += "."
        if doi:
            text += f" https://doi.org/{doi}"
        return text
    if style == "ieee":
        prefix = f"[{number}] " if number else ""
        author_text = ", ".join(authors) if authors else "Anonymous"
        text = f'{prefix}{author_text}, "{title},"'
        if journal:
            text += f" *{journal}*"
        if volume:
            text += f", vol. {volume}"
        if issue:
            text += f", no. {issue}"
        if pages:
            text += f", pp. {pages}"
        if year:
            text += f", {year}"
        if doi:
            text += f", doi: {doi}"
        return text + "."
    if style == "vancouver":
        prefix = f"{number}. " if number else ""
        author_text = ", ".join(authors) if authors else "Anonymous"
        text = f"{prefix}{author_text}. {title}."
        if journal:
            text += f" {journal}."
        if year:
            text += f" {year}"
        if volume:
            text += f";{volume}"
        if issue:
            text += f"({issue})"
        if pages:
            text += f":{pages}"
        text += "."
        if doi:
            text += f" doi:{doi}."
        return text
    prefix = f"[{number}] " if number else ""
    type_tag = {
        "journal_article": "J",
        "book": "M",
        "chapter": "M",
        "conference_paper": "C",
        "thesis": "D",
        "report": "R",
        "dataset": "DS",
        "preprint": "EB/OL",
    }.get(ref.get("entry_type"), "Z")
    text = (
        f"{prefix}{format_authors_gbt(authors)}. {title}[{type_tag}]. "
    )
    if journal:
        text += f"{journal}, "
    if year:
        text += f"{year}"
    if volume:
        text += f", {volume}"
    if issue:
        text += f"({issue})"
    if pages:
        text += f": {pages}"
    text += "."
    if doi:
        text += f" DOI: {doi}."
    return text


def render_citation(refs: list[dict[str, Any]], style: str, numbers: dict[str, int]) -> str:
    if style in {"ieee", "vancouver", "gbt7714"}:
        ordered = sorted(
            {numbers[ref["reference_id"]]: ref for ref in refs}.items()
        )
        values = [str(number) for number, _ in ordered]
        if style == "vancouver":
            if len(values) == 1:
                return f"({values[0]})"
            return f"({values[0]}–{values[-1]})" if len(values) > 2 else f"({', '.join(values)})"
        compact: list[str] = []
        index = 0
        while index < len(values):
            start = int(values[index])
            end = start
            while index + 1 < len(values) and int(values[index + 1]) == end + 1:
                index += 1
                end = int(values[index])
            compact.append(str(start) if end == start else f"{start}–{end}")
            index += 1
        return "[" + ",".join(compact) + "]"
    author_year = []
    for ref in sorted(refs, key=lambda item: (first_surname(item), item.get("year", ""))):
        author_text = surname(ref.get("authors", ["Anon."])[0]) if ref.get("authors") else "Anon."
        if len(ref.get("authors", [])) == 2:
            author_text += " & " + surname(ref["authors"][1])
        elif len(ref.get("authors", [])) > 2:
            author_text += " et al."
        author_year.append(f"{author_text}, {ref.get('year', 'n.d.')}")
    return "(" + "; ".join(author_year) + ")"
