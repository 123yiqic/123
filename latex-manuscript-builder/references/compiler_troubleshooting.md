# LaTeX Compiler Troubleshooting

## Error Triage

1. Read the first fatal `!` error and its nearest `l.<line>`.
2. Resolve missing file/package/font before downstream errors.
3. Fix unmatched braces or environments.
4. Recompile before judging cross-reference warnings.
5. Run bibliography pass after auxiliary files stabilize.

## Common Failures

- `Undefined control sequence`: missing package, typo, or command outside scope.
- `File ... not found`: missing class, package, figure, bibliography, or input path.
- `Undefined references` after final pass: missing/incorrect `\label` or stale aux files.
- `Citation ... undefined`: missing `.bib` key, wrong bib source, or insufficient passes.
- `Overfull \hbox`: wide table, code, URL, or unbreakable formula; adjust source layout.
- `Font ... not found`: missing engine/font package; do not silently substitute a different visual identity.

Tectonic can use an explicit writable cache. Prefer `TECTONIC_CACHE_DIR` inside the work area when the default cache is unavailable.
