#!/usr/bin/env python3
"""Validate DOI syntax and optionally compare metadata with Crossref."""

from __future__ import annotations

import argparse
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from citation_core import load_json, normalize_doi, normalize_title, write_json


DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")


def title_overlap(left: str, right: str) -> float:
    a = set(re.findall(r"[a-z0-9]{3,}", normalize_title(left)))
    b = set(re.findall(r"[a-z0-9]{3,}", normalize_title(right)))
    return len(a & b) / max(1, len(a | b))


def check_crossref(ref: dict) -> tuple[str, str]:
    doi = normalize_doi(ref.get("doi", ""))
    url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="")
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "academic-citation-manager/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            payload = json.load(response).get("message", {})
    except urllib.error.HTTPError as exc:
        return "doi_not_found", f"Crossref returned HTTP {exc.code}."
    except Exception as exc:
        return "unavailable", f"Crossref unavailable: {exc}"
    remote_title = " ".join(payload.get("title", []))
    overlap = title_overlap(ref.get("title", ""), remote_title)
    if overlap >= 0.70:
        return "verified", f"Crossref title similarity {overlap:.2f}."
    return "mismatch", f"Crossref title differs (similarity {overlap:.2f})."


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/citation_work.json")
    parser.add_argument("--output", default="/app/output/reference_verification.json")
    parser.add_argument("--online", action="store_true")
    args = parser.parse_args()
    work_path = Path(args.work).resolve()
    work = load_json(work_path)
    results = []
    for ref in work.get("references", []):
        doi = normalize_doi(ref.get("doi", ""))
        if not doi:
            ref["metadata_status"] = "source_supplied"
            ref["verification_note"] = "No DOI; retained the supplied library record."
            results.append(
                {"reference_id": ref["reference_id"], "status": ref["metadata_status"]}
            )
            continue
        if not DOI_RE.match(doi):
            ref["metadata_status"] = "invalid_doi"
            ref["verification_note"] = "DOI syntax is invalid."
        elif args.online:
            status, note = check_crossref(ref)
            ref["metadata_status"] = status
            ref["verification_note"] = note
        else:
            ref["metadata_status"] = "doi_syntax_valid"
            ref["verification_note"] = "DOI syntax valid; external lookup was not requested."
        results.append(
            {
                "reference_id": ref["reference_id"],
                "doi": doi,
                "status": ref["metadata_status"],
                "note": ref["verification_note"],
            }
        )
    write_json(work_path, work)
    write_json(Path(args.output).resolve(), results)
    print(json.dumps({"references": len(results), "online": args.online}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
