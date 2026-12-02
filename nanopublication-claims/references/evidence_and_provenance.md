# Evidence and Provenance Policy

## Compound Sentences

Compound sentences need special care:

- A before/after sentence can produce two claims only if both changes remain independently interpretable.
- `A increased B and decreased C` is normally two claims.
- `A was higher than B at 298 K` is one comparison claim with the temperature qualifier.
- `A may predict B` is a predictive claim with a hedging qualifier; it is not causality.
- `No association was found` is a negative association claim, not an increase/decrease claim.

The smallest sufficient quote should contain the subject, relation, object/value, and any condition that changes truth value.

## Direct and Inferred

Use `direct` when the quote itself states the assertion. Use `inferred` only for a conclusion that is entailed by a calculation or combination of cited facts. State the inference in `minimality_rationale`; do not present it as an exact quotation from the paper.

## Provenance Chain

Every exported nanopublication must resolve:

1. Assertion → evidence block and quote;
2. Evidence block → page, bbox, parser checksum;
3. Source block → PDF SHA-256 and path;
4. PDF → title, authors, year, version, DOI/identifier.

If any link is missing, export the claim as partial or unsupported and record the missing link. A provenance chain with a made-up DOI, author, or version is invalid.

## Quality Checks

The validator detects:

- unresolved pronoun subjects;
- duplicate assertion identifiers;
- exact-quote failures;
- unsupported numbers;
- missing qualifiers when the source contains conditions;
- relation direction conflicts;
- negation/polarity conflicts;
- weak or missing confidence rationale.
