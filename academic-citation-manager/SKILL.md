---
name: academic-citation-manager
description: Manage scientific manuscript citations and bibliographies by parsing real drafts and reference libraries, inserting or updating citation groups, deduplicating records, renumbering by first appearance, converting styles, and synchronizing the manuscript with its bibliography. Use for BibTeX, RIS, EndNote, JSON reference management, citation auditing, and reference-list repair.
metadata:
  version: "1.0.1"
  entrypoint: "scripts/prepare_citations.py"
---

# Academic Citation Manager

Keep the manuscript, citation markers, and bibliography synchronized. Use only records from the supplied library or source files.

## Workflow

1. Read `/input/case.json` and `/input/task.md`. Identify the manuscript, reference library, target style, and requested citation locations.
2. Prepare canonical references and sentence citation placeholders:

   ```bash
   python3 /skills/weekly-skill/scripts/prepare_citations.py /input/case.json \
     --case /input/case.json --task /input/task.md --output /app/output
   ```

   Supported library inputs include BibTeX, RIS, EndNote, JSON records, and common tagged text exports.
3. Inspect `/app/output/references.json`, `/app/output/citation_units.json`, `/app/output/citation_work.json`, and `/app/output/citation_review.md`.
4. Review duplicate decisions. A merge needs matching DOI, or matching normalized title plus compatible first author and year. Different papers by the same author must remain separate.
5. Optionally validate DOI syntax and Crossref metadata:

   ```bash
   python3 /skills/weekly-skill/scripts/verify_references.py \
     --work /app/output/citation_work.json --online
   ```

   If online access is unavailable, retain the supplied record and mark the verification limitation.
6. Map each sentence's `citation_groups` to `reference_id` values from the canonical library. Add new citations to `annotated_text` using:

   ```text
   [[CITE:group-id]]
   ```

   Place the token at the exact clause or sentence needing support. One group may contain multiple reference IDs.
7. Apply citation batches:

   ```bash
   python3 /skills/weekly-skill/scripts/apply_citations.py \
     --work /app/output/citation_work.json --patch citation-batch-01.json
   ```

8. Finalize and synchronize:

   ```bash
   python3 /skills/weekly-skill/scripts/finalize_citations.py \
     --case /input/case.json --output /app/output
   ```

9. Repair unresolved citations or metadata errors and rerun.

## Rules

- Cite the clause that needs support, not the nearest paragraph end.
- Do not invent a DOI, title, author, year, volume, or page.
- Keep one bibliography entry per real work while preserving source-version evidence.
- Renumber numeric citations continuously by first appearance unless the task specifies otherwise.
- Render every citation token with the selected style and remove all unresolved tokens.
- Do not cite a paper merely because it shares a broad topic; record the matching rationale in the citation group.
- Do not place citations in headings unless the task explicitly requires it.

Read [references/reference_schema.md](references/reference_schema.md) for the work format. Read [references/dedup_and_styles.md](references/dedup_and_styles.md) for merge and formatting rules.

## Outputs

- `result.json`: synchronized manuscript, bibliography, changes, verification, sources, and contract fields;
- `manuscript.md`: complete editable manuscript with final citations and references;
- `references.json`: canonical cited references;
- `references.bib` and `references.ris`: editable library exports;
- `citation_changes.json`: inserted, removed, reordered, merged, or reformatted citation records;
- `citation_audit.md` and `references.formatted.md`: sentence-to-record mapping and target-style bibliography;
- `verification.json`: unresolved targets, duplicates, metadata, numbering, and synchronization checks.

## Minimal Example

This is an interface example, not a fixed-case answer:

```bash
python3 scripts/prepare_citations.py case.json --case case.json \
  --task task.md --manuscript draft.md --references library.bib \
  --output citation-output
python3 scripts/apply_citations.py --work citation-output/citation_work.json \
  --patch citation-updates.json
python3 scripts/finalize_citations.py --case case.json --output citation-output
```

## Failure Handling

- Missing library record: mark the citation `unresolved`; never fabricate a reference.
- Ambiguous duplicate: keep separate entries and record why they were not merged.
- Invalid DOI: preserve the supplied metadata but mark the DOI invalid.
- Unsupported source format: report the file and field loss; do not silently drop entries.
- Existing citation markers with no matching record: retain the marker and expose the unresolved group.
