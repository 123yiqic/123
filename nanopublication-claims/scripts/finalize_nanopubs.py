#!/usr/bin/env python3
"""Validate atomic claims and export JSON, JSON-LD, and Turtle nanopublications."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import urllib.parse
from pathlib import Path
from typing import Any


VERSION = "1.0.0"
ALLOWED_RELATIONS = {
    "increase",
    "decrease",
    "association",
    "causality",
    "comparison",
    "reports_value",
    "predicts",
    "inhibits",
    "enables",
    "has_limitation",
    "other",
}
NUMBER_RE = re.compile(r"(?<![A-Za-z])\d+(?:[.,]\d+)?(?:\s*[×x]\s*10\^?[-+]?\d+)?")
PRONOUN_SUBJECT_RE = re.compile(r"^(?:this|these|it|they|that|such|the former|the latter)\b", re.I)
NEGATION_RE = re.compile(
    r"\b(?:not|no|never|none|without|cannot|failed to|neither|nor|rather than)\b",
    re.I,
)
QUALIFIER_RE = re.compile(
    r"\b(?:in this study|in these samples|under [^,.;]{1,80}|among [^,.;]{1,80}|"
    r"for [^,.;]{1,60}|only|may|might|could|suggest(?:s|ed)?|limited to)\b",
    re.I,
)
RELATION_PATTERNS = {
    "increase": re.compile(r"\b(?:increase|increased|higher|rise|rose|promot(?:e|ed|es))\b", re.I),
    "decrease": re.compile(r"\b(?:decrease|decreased|lower|reduce|reduced|inhibit(?:s|ed)?)\b", re.I),
    "association": re.compile(r"\b(?:associated|correlat(?:e|ed|ion)|relationship)\b", re.I),
    "causality": re.compile(r"\b(?:cause|led to|leads to|result(?:ed|s)? in|due to)\b", re.I),
    "comparison": re.compile(r"\b(?:compared (?:with|to)|higher|lower|greater|less|than)\b", re.I),
    "reports_value": re.compile(r"\b(?:measured?|observed?|reached?|was|were|equals?)\b", re.I),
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


def block_text(block: dict[str, Any]) -> str:
    if block.get("text"):
        return str(block["text"])
    rows = block.get("rows", [])
    return "\n".join("\t".join("" if cell is None else str(cell) for cell in row) for row in rows)


def numbers(text: str) -> set[str]:
    return set(NUMBER_RE.findall(text))


def escape_turtle(value: Any) -> str:
    text = str(value)
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def urn_for(value: str, prefix: str = "entity") -> str:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]
    return f"urn:{prefix}:sha256:{digest}"


def resolve_object_fields(obj: dict[str, Any]) -> str:
    if obj.get("label"):
        return str(obj["label"])
    if obj.get("value") not in (None, ""):
        return str(obj["value"])
    return ""


def statement_signature(claim: dict[str, Any]) -> str:
    assertion = claim["assertion"]
    qualifiers = assertion.get("qualifiers", [])
    qualifier_text = "|".join(
        sorted(
            json.dumps(item, ensure_ascii=False, sort_keys=True)
            if not isinstance(item, str)
            else item
            for item in qualifiers
        )
    )
    material = "|".join(
        [
            normalize_text(str(assertion.get("statement", ""))),
            normalize_text(str(assertion.get("subject", {}).get("label", ""))),
            str(assertion.get("predicate", {}).get("relation", "")),
            normalize_text(resolve_object_fields(assertion.get("object", {}))),
            str(assertion.get("polarity", "positive")),
            normalize_text(qualifier_text),
        ]
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def jsonld_document(publication: dict[str, Any], nanopubs: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "@context": {
            "np": "http://www.nanopub.org/nschema#",
            "prov": "http://www.w3.org/ns/prov#",
            "dcterms": "http://purl.org/dc/terms/",
            "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
            "xsd": "http://www.w3.org/2001/XMLSchema#",
            "pg": "https://w3id.org/playground/ns#",
            "hasAssertion": {"@id": "np:hasAssertion", "@type": "@id"},
            "hasProvenance": {"@id": "np:hasProvenance", "@type": "@id"},
            "hasPublicationInfo": {"@id": "np:hasPublicationInfo", "@type": "@id"},
            "wasDerivedFrom": {"@id": "prov:wasDerivedFrom", "@type": "@id"},
            "page": {"@id": "pg:page", "@type": "xsd:integer"},
            "sourceBlock": "pg:sourceBlock",
            "evidenceQuote": "pg:evidenceQuote",
            "relation": "pg:relation",
            "polarity": "pg:polarity",
            "qualifier": "pg:qualifier",
            "confidence": "pg:confidence",
            "statement": "pg:statement",
            "subject": "pg:subject",
            "predicate": "pg:predicate",
            "object": "pg:object",
            "status": "pg:status",
            "label": "rdfs:label",
            "value": "pg:value",
            "unit": "pg:unit",
            "id": "@id"
        },
        "@graph": [
            {
                "@id": nanopub["nanopub_id"],
                "@type": "np:Nanopublication",
                "hasAssertion": {
                    "@id": nanopub["nanopub_id"] + "#assertion",
                    "@type": "np:Assertion",
                    "statement": nanopub["assertion"]["statement"],
                    "subject": nanopub["assertion"]["subject"],
                    "relation": nanopub["assertion"]["predicate"]["relation"],
                    "predicate": nanopub["assertion"]["predicate"],
                    "object": nanopub["assertion"]["object"],
                    "polarity": nanopub["assertion"]["polarity"],
                    "qualifier": nanopub["assertion"]["qualifiers"],
                },
                "hasProvenance": {
                    "@id": nanopub["nanopub_id"] + "#provenance",
                    "@type": "prov:Entity",
                    "wasDerivedFrom": publication["paper_id"],
                    "page": nanopub["evidence"]["page"],
                    "sourceBlock": nanopub["evidence"]["block_id"],
                    "evidenceQuote": nanopub["evidence"]["quote"],
                    "evidenceType": nanopub["evidence"]["evidence_type"],
                },
                "hasPublicationInfo": {
                    "@id": nanopub["nanopub_id"] + "#publication",
                    "@type": "prov:Activity",
                    "dcterms:title": publication["title"],
                    "dcterms:creator": publication["authors"],
                    "dcterms:issued": publication["year"],
                    "dcterms:identifier": publication.get("doi") or publication["paper_id"],
                    "pg:sourceSha256": publication["source_sha256"],
                    "pg:version": publication["version"],
                },
                "confidence": nanopub["confidence"],
                "status": nanopub["status"],
            }
            for nanopub in nanopubs
        ],
    }


def turtle_document(publication: dict[str, Any], nanopubs: list[dict[str, Any]]) -> str:
    lines = [
        "@prefix np: <http://www.nanopub.org/nschema#> .",
        "@prefix prov: <http://www.w3.org/ns/prov#> .",
        "@prefix dcterms: <http://purl.org/dc/terms/> .",
        "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "@prefix pg: <https://w3id.org/playground/ns#> .",
        "",
    ]
    for item in nanopubs:
        np_id = f"<{item['nanopub_id']}>"
        assertion_id = f"<{item['nanopub_id']}#assertion>"
        provenance_id = f"<{item['nanopub_id']}#provenance>"
        pubinfo_id = f"<{item['nanopub_id']}#publication>"
        subject_id = item["assertion"]["subject"].get("id") or urn_for(
            item["assertion"]["subject"].get("label", "")
        )
        predicate_id = item["assertion"]["predicate"].get("id") or (
            "https://w3id.org/playground/predicate/" + item["assertion"]["predicate"]["relation"]
        )
        object_label = resolve_object_fields(item["assertion"]["object"])
        qualifiers = item["assertion"].get("qualifiers", [])
        lines.extend(
            [
                f"{np_id} a np:Nanopublication ;",
                f"  np:hasAssertion {assertion_id} ;",
                f"  np:hasProvenance {provenance_id} ;",
                f"  np:hasPublicationInfo {pubinfo_id} .",
                f"{assertion_id} a np:Assertion ;",
                f"  rdf:subject <{subject_id}> ;",
                f"  rdf:predicate <{predicate_id}> ;",
                f'  rdf:object "{escape_turtle(object_label)}" ;',
                f'  pg:statement "{escape_turtle(item["assertion"]["statement"])}" ;',
                f'  pg:polarity "{escape_turtle(item["assertion"]["polarity"])}" .',
                f"{provenance_id} a prov:Entity ;",
                f"  prov:wasDerivedFrom <{publication['paper_id']}> ;",
                f'  pg:sourceBlock "{escape_turtle(item["evidence"]["block_id"])}" ;',
                f"  pg:page {int(item['evidence']['page'])} ;",
                f'  pg:evidenceQuote "{escape_turtle(item["evidence"]["quote"])}" ;',
                f'  pg:evidenceType "{escape_turtle(item["evidence"]["evidence_type"])}" .',
                f"{pubinfo_id} a prov:Activity ;",
                f'  dcterms:title "{escape_turtle(publication["title"])}" ;',
                f'  dcterms:issued "{escape_turtle(publication["year"])}" ;',
                f'  dcterms:identifier "{escape_turtle(publication.get("doi") or publication["paper_id"])}" ;',
                f'  pg:sourceSha256 "{escape_turtle(publication["source_sha256"])}" .',
            ]
        )
        for index, qualifier in enumerate(qualifiers, start=1):
            qualifier_text = qualifier if isinstance(qualifier, str) else json.dumps(qualifier, ensure_ascii=False)
            lines.append(
                f'{assertion_id} pg:qualifier "{escape_turtle(qualifier_text)}" .'
            )
        lines.append("")
    return "\n".join(lines)


def claims_markdown(result: dict[str, Any]) -> str:
    publication = result["publication"]
    lines = [
        f"# Nanopublications: {publication['title']}",
        "",
        f"- DOI: {publication.get('doi') or 'not reported'}",
        f"- Authors: {', '.join(publication.get('authors', [])) or 'not reported'}",
        f"- Year: {publication.get('year') or 'not reported'}",
        f"- Version: {publication.get('version')}",
        f"- Status: **{result['status']}**",
        f"- Claims: {len(result['nanopublications'])}",
        "",
    ]
    for item in result["nanopublications"]:
        lines.extend(
            [
                f"## `{item['nanopub_id']}`",
                "",
                item["assertion"]["statement"],
                "",
                f"- Subject: `{item['assertion']['subject']['label']}`",
                f"- Relation: `{item['assertion']['predicate']['relation']}`",
                f"- Object: `{resolve_object_fields(item['assertion']['object'])}`",
                f"- Polarity: `{item['assertion']['polarity']}`",
                f"- Qualifiers: {json.dumps(item['assertion']['qualifiers'], ensure_ascii=False)}",
                f"- Evidence: p.{item['evidence']['page']} · `{item['evidence']['block_id']}` · bbox `{item['evidence']['bbox']}`",
                f"- Quote: {item['evidence']['quote']}",
                f"- Confidence: {item['confidence']['level']} — {item['confidence']['basis']}",
                "",
            ]
        )
    return "\n".join(lines)


def infer_contract_values(
    contract: Any,
    supplied: Any,
    nanopubs: list[dict[str, Any]],
    publication: dict[str, Any],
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
        if "nanopub" in lower or "claim" in lower or "assertion" in lower:
            values[field] = nanopubs
        elif "publication" in lower or "source" in lower or "paper" in lower:
            values[field] = publication
        elif lower in {"case_id", "id"}:
            values[field] = case_id
        elif lower in {"status", "run_status"}:
            values[field] = status
    return values


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", default="/app/output/claim_work.json")
    parser.add_argument("--parse", default="/app/output/parse/result.json")
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--output", default="/app/output")
    args = parser.parse_args(argv)
    output_dir = Path(args.output).resolve()
    work = load_json(Path(args.work).resolve())
    parse_result = load_json(Path(args.parse).resolve())
    case_path = Path(args.case).resolve()
    case = load_json(case_path) if case_path.is_file() else {}
    publication = work.get("publication", {})
    blocks = {
        block["block_id"]: block
        for document in parse_result.get("documents", [])
        for block in document.get("blocks", [])
    }
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    checks = {
        "publication_metadata": True,
        "claim_count": True,
        "assertion_complete": True,
        "atomicity": True,
        "evidence_resolves": True,
        "quotes_exact": True,
        "numbers_supported": True,
        "qualifiers_preserved": True,
        "relation_direction": True,
        "subject_resolved": True,
        "identifiers_unique": True,
    }
    for field in ("paper_id", "title", "authors", "year", "version", "source_sha256"):
        value = publication.get(field)
        if value in (None, "", []):
            checks["publication_metadata"] = False
            errors.append({"code": "publication_field_missing", "field": field})

    authored: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_signatures: set[str] = set()
    claims = [
        claim
        for claim in work.get("claims", [])
        if claim.get("status") not in {"candidate", "skipped"}
    ]
    minimum_claims = max(
        3,
        int(
            work.get("requirements", {}).get("minimum_claim_count")
            or work.get("requirements", {}).get("target_claim_count")
            or 3
        ),
    )
    if len(claims) < minimum_claims:
        checks["claim_count"] = False
        errors.append(
            {
                "code": "too_few_claims",
                "count": len(claims),
                "required": minimum_claims,
            }
        )
    for index, claim in enumerate(claims, start=1):
        label = f"claim[{index}]"
        assertion = claim.get("assertion", {})
        subject = assertion.get("subject", {})
        predicate = assertion.get("predicate", {})
        obj = assertion.get("object", {})
        statement = str(assertion.get("statement") or "").strip()
        subject_label = str(subject.get("label") or "").strip()
        object_label = resolve_object_fields(obj).strip()
        relation = str(predicate.get("relation") or "").strip()
        polarity = str(assertion.get("polarity") or "positive")
        qualifiers = assertion.get("qualifiers", [])
        if not statement or not subject_label or not object_label or not relation:
            checks["assertion_complete"] = False
            errors.append({"code": "assertion_field_missing", "target": label})
            continue
        if relation not in ALLOWED_RELATIONS and not predicate.get("id"):
            checks["relation_direction"] = False
            errors.append(
                {"code": "unknown_relation", "target": label, "relation": relation}
            )
        if PRONOUN_SUBJECT_RE.search(subject_label):
            checks["subject_resolved"] = False
            errors.append(
                {"code": "unresolved_pronoun_subject", "target": label, "subject": subject_label}
            )
        if subject_label.lower() == object_label.lower():
            checks["subject_resolved"] = False
            errors.append({"code": "subject_object_same", "target": label})
        if "; " in statement or len(re.findall(r"\b(?:and|whereas|but|while)\b", statement, re.I)) > 1:
            checks["atomicity"] = False
            warnings.append({"code": "possible_compound_claim", "target": label})

        evidence = claim.get("evidence", {})
        block_id = evidence.get("block_id")
        quote = str(evidence.get("quote") or "").strip()
        if block_id not in blocks:
            checks["evidence_resolves"] = False
            errors.append(
                {"code": "unknown_evidence_block", "target": label, "block_id": block_id}
            )
            continue
        block = blocks[block_id]
        source_text = block_text(block)
        if normalize_text(quote) not in normalize_text(source_text):
            checks["quotes_exact"] = False
            errors.append({"code": "quote_not_in_source", "target": label})
        page = block.get("page")
        bbox = block.get("bbox")
        evidence_type = evidence.get("evidence_type", "direct")
        if evidence_type not in {"direct", "inferred"}:
            errors.append(
                {"code": "invalid_evidence_type", "target": label, "value": evidence_type}
            )
        if evidence_type == "inferred" and not str(evidence.get("minimality_rationale") or "").strip():
            checks["evidence_resolves"] = False
            errors.append({"code": "inferred_without_rationale", "target": label})
        evidence_status = evidence.get("status", "")
        if evidence_status not in {"supported", "partial", "unsupported"}:
            checks["evidence_resolves"] = False
            errors.append(
                {
                    "code": "invalid_evidence_status",
                    "target": label,
                    "value": evidence_status,
                }
            )
        claim_status = claim.get("status", "supported")
        if claim_status not in {"supported", "partial", "conflicting", "unsupported"}:
            errors.append(
                {"code": "invalid_claim_status", "target": label, "value": claim_status}
            )
        if claim_status == "supported" and evidence_status != "supported":
            checks["evidence_resolves"] = False
            errors.append(
                {
                    "code": "supported_claim_needs_supported_evidence",
                    "target": label,
                }
            )
        if claim_status in {"partial", "conflicting", "unsupported"}:
            warnings.append(
                {"code": "claim_requires_review", "target": label, "status": claim_status}
            )
        if len(quote) > 900:
            warnings.append({"code": "evidence_fragment_large", "target": label, "chars": len(quote)})

        claim_numbers = numbers(statement) | numbers(object_label)
        source_numbers = numbers(quote) | numbers(source_text)
        missing_numbers = claim_numbers - source_numbers
        if missing_numbers:
            checks["numbers_supported"] = False
            errors.append(
                {
                    "code": "unsupported_claim_number",
                    "target": label,
                    "numbers": sorted(missing_numbers),
                }
            )
        quote_qualifiers = [
            match.group(0) for match in QUALIFIER_RE.finditer(quote)
        ]
        if quote_qualifiers and not qualifiers:
            checks["qualifiers_preserved"] = False
            errors.append(
                {
                    "code": "source_qualifier_missing",
                    "target": label,
                    "qualifiers": quote_qualifiers,
                }
            )
        cue_relations = {
            name
            for name, pattern in RELATION_PATTERNS.items()
            if pattern.search(quote)
        }
        if cue_relations and relation not in cue_relations and relation != "other":
            checks["relation_direction"] = False
            errors.append(
                {
                    "code": "relation_mismatch",
                    "target": label,
                    "source_cues": sorted(cue_relations),
                    "claim_relation": relation,
                }
            )
        expected_polarity = "negative" if NEGATION_RE.search(quote) else "positive"
        if polarity != expected_polarity:
            checks["relation_direction"] = False
            errors.append(
                {
                    "code": "polarity_mismatch",
                    "target": label,
                    "expected": expected_polarity,
                    "actual": polarity,
                }
            )
        confidence = claim.get("confidence", {})
        if confidence.get("level") not in {"high", "moderate", "low"} or not str(
            confidence.get("basis") or ""
        ).strip():
            checks["assertion_complete"] = False
            errors.append({"code": "confidence_incomplete", "target": label})

        signature = statement_signature(claim)
        final_nanopub_id = f"urn:nanopub:sha256:{signature}"
        if final_nanopub_id in seen_ids:
            checks["identifiers_unique"] = False
            errors.append({"code": "duplicate_identifier", "target": label})
        if signature in seen_signatures:
            errors.append({"code": "duplicate_claim", "target": label})
        seen_ids.add(final_nanopub_id)
        seen_signatures.add(signature)
        authored.append(
            {
                "nanopub_id": final_nanopub_id,
                "status": claim.get("status", "supported"),
                "assertion": assertion,
                "evidence": {
                    **evidence,
                    "page": page,
                    "bbox": bbox,
                },
                "provenance": {
                    "paper_id": publication.get("paper_id"),
                    "source_sha256": publication.get("source_sha256"),
                    "version": publication.get("version"),
                    "source_path": publication.get("source_path"),
                },
                "confidence": confidence,
                "uncertainty": claim.get("uncertainty", []),
            }
        )

    status = "success" if not errors and not warnings else "partial"
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    prior_path = output_dir / "result.json"
    prior = load_json(prior_path) if prior_path.is_file() else {}
    contract_values = infer_contract_values(
        contract,
        work.get("contract_values", {}),
        authored,
        publication,
        str(work.get("case_id", "")),
        status,
    )
    result = {
        "schema": "nanopublication-claims/v1",
        "case_id": work.get("case_id"),
        "status": status,
        "task": prior.get("task", ""),
        "identity": {
            "created_at": utc_now(),
            "skill_version": VERSION,
        },
        "output_contract": contract,
        "contract_values": contract_values,
        "summary": {
            "final_claims": len(authored),
            "errors": len(errors),
            "warnings": len(warnings),
        },
        "publication": publication,
        "nanopublications": authored,
        "sources": prior.get("sources", []),
        "verification": {
            "checks": checks,
            "errors": errors,
            "warnings": warnings,
        },
        "uncertainties": work.get("global_uncertainties", []),
        "changes": [
            {
                "change": "finalized_nanopublications",
                "detail": "Validated atomic assertions, exact evidence fragments, relations, qualifiers, provenance, and source-supported numbers.",
            }
        ],
    }
    write_json(output_dir / "result.json", result)
    write_json(output_dir / "verification.json", result["verification"])
    write_json(output_dir / "nanopublications.json", authored)
    write_json(output_dir / "nanopublications.jsonld", jsonld_document(publication, authored))
    (output_dir / "nanopublications.ttl").write_text(
        turtle_document(publication, authored), encoding="utf-8"
    )
    (output_dir / "claims.md").write_text(claims_markdown(result), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": status,
                "case_id": result["case_id"],
                "claims": len(authored),
                "errors": len(errors),
                "warnings": len(warnings),
                "result": str(output_dir / "result.json"),
                "jsonld": str(output_dir / "nanopublications.jsonld"),
                "turtle": str(output_dir / "nanopublications.ttl"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
