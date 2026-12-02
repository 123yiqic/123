# Nanopublication Claim Schema

## Assertion

| Field | Required | Meaning |
|---|---|---|
| `statement` | yes | One independently checkable scientific proposition. |
| `subject.label` | yes | Explicit entity, population, treatment, or study subject. |
| `subject.id` | recommended | Stable entity identifier when known. |
| `predicate.relation` | yes | Controlled relation such as `association` or `reports_value`. |
| `predicate.label` | yes | Human-readable predicate. |
| `predicate.id` | optional | Ontology/CURIE when available. |
| `object.label` | yes | Entity or concise value description. |
| `object.value` | optional | Numeric/string value. |
| `object.unit` | optional | Unit or normalized dimension. |
| `qualifiers` | as needed | Population, condition, time, baseline, model, and limitations. |
| `polarity` | yes | `positive` or `negative`. |

## Evidence

| Field | Required | Meaning |
|---|---|---|
| `block_id` | yes | Exact parser block supporting the claim. |
| `page` | yes | One-based physical PDF page. |
| `bbox` | yes | `[x0, top, x1, bottom]` source block location. |
| `quote` | yes | Exact normalized substring of the cited block. |
| `evidence_type` | yes | `direct` or `inferred`. |
| `minimality_rationale` | for inferred | Why a direct fragment is insufficient. |
| `status` | yes | `supported`, `partial`, or `unsupported`. |

## Confidence

`confidence.level` is `high`, `moderate`, or `low`; `confidence.basis` states the concrete reason. Confidence is not a substitute for evidence.

## Provenance

Publication metadata must include:

- paper title and identifier;
- authors;
- year;
- source version;
- source PDF SHA-256;
- DOI when available.

The exporter derives a stable `urn:nanopub:sha256:...` identifier from the assertion and evidence. Do not hand-author an identifier that omits evidence.
