# Deduplication and Formatting

## Merge

Merge two records when:

- normalized DOIs match; or
- normalized titles match, the first-author surname matches, and years are compatible.

Preprint, conference, and journal versions can be grouped as versions, but preserve each source key and DOI. Prefer the published journal record for display.

Do not merge:

- different papers with the same generic title;
- different works by the same author;
- records with conflicting DOI and non-matching title/author metadata.

## Citation Forms

- `gbt7714`: numeric bracket citations and GB/T-style references.
- `ieee`: numeric bracket citations and IEEE-style references.
- `vancouver`: numbered parentheses and Vancouver-style references.
- `apa7`: author-year citations and APA 7 references.

Numeric citation numbers follow first appearance in the finalized manuscript. Multiple references in one group are compacted and sorted.

## Metadata

Keep DOI case normalized for matching but preserve accessible source fields. Missing author/year fields should be visible. External DOI verification is optional; never replace the supplied record with guessed metadata.
