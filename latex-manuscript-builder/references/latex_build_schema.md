# LaTeX Build Schema

## Work Record

- `project_root`: copied project directory;
- `main_file`: relative main `.tex`;
- `engine`: requested or detected engine;
- `passes`: planned compile passes;
- `inventory`: packages, files, labels, refs, citations, inputs, sections, and counts;
- `preflight`: static source errors/warnings;
- `edits`: audited source changes.

## Result

- `compiler`: requested/actual engine, exit code, runs, and shell-escape state;
- `source`: path to editable main source under `source/`;
- `pdf`, `pdf_sha256`, and `page_count`;
- `previews`: rendered page images;
- `inventory`: final source structure;
- `verification`: static checks, compiler exit, PDF validity, errors, and warnings;
- `changes`: exact-file edit records.

The output contract from `case.json` must be preserved exactly.
