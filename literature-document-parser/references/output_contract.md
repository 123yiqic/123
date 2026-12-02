# Output Contract

The parser's `result.json` is intentionally conservative. It exposes evidence before interpretation.

Required top-level values:

| Field | Meaning |
|---|---|
| `case_id` | Exact identifier from the supplied case, or the input directory name when the case has no identifier. |
| `status` | `success`, `partial`, or `cannot_parse`. |
| `output_contract` | Exact JSON value from `case.json.output_contract`. Do not rewrite field names or nesting. |
| `contract_values` | One key per original contract field. Set values only after evidence review. |
| `questions` | Original task questions with `answer`, `status`, and `evidence`. |
| `documents` | Page, block, table, formula, figure, and coverage records. |
| `sources` | Input paths, SHA-256 checksums, page counts, and parse status. |
| `uncertainties` | Known OCR, parsing, or evidence limitations. |
| `changes` | Parsing actions that changed source presentation, such as OCR fallback. |

Every answer should use the original contract's value type. A numeric contract field must not become a prose sentence. An array field must stay an array. Questions that the paper does not answer should be resolved as `not_reported` or `cannot_determine`, with the relevant evidence boundary.

Block-level fields:

- `block_id`: stable within one parser run.
- `page`: one-based physical PDF page.
- `bbox`: `[x0, top, x1, bottom]` in PDF points.
- `type`: `text`, `heading`, `caption`, `footnote`, `formula`, `table`, or `figure`.
- `source`: `text_layer` or `ocr`; tables can additionally retain `embedded_raster` figure geometry.
- `confidence`: OCR confidence where supplied.

Use page images for visual checks, not as a substitute for exact extracted text. If an output must be edited in Office or another binary format, also render and inspect its final page images.
