# Evidence and Alignment Policy

## Section Alignment

Do not replace the paper's structure with a generic introduction-methods-results template. Keep the original heading hierarchy and section order. If headings are implicit, say so and retain page order. A section note should capture its argumentative role, not merely list sentences.

The abstract may summarize a finding, but use the detailed results or methods block when the note states a condition, population, parameter, uncertainty, or comparison.

## Evidence Anchors

Every key claim should resolve to:

- `block_id`;
- one-based physical page;
- paragraph/table bbox;
- exact quote when the claim depends on wording, a qualifier, or a number.

An exact quote is checked as a normalized substring of the cited block. Do not silently repair OCR text in the quote. If OCR affects meaning, include the uncertainty.

## Numeric Support

Numeric tokens in paper-card values, section summaries/claims, and knowledge-point statements must occur in at least one cited block. If a number is calculated or converted from source values, label it as derived and cite all source values. The validator does not infer derivations; put the calculation in the uncertainty or an explicit note.

## Missing and Conflicting Evidence

For an absent requested field:

- set `status: not_reported`;
- give a boundary such as `["Abstract", "Methods", "Discussion"]`;
- say what was inspected but not reported.

For conflicting values, set `status: conflicting_evidence` and cite both blocks. Do not choose one value merely because it is more recent, rounded, or convenient.

## Reusable Knowledge Points

One point should express one concept, variable, method, finding, limitation, or conclusion. Avoid duplicating the same claim in card, section, and point layers. If reuse requires merging two source claims, mark the point `partial` and explain the synthesis.
