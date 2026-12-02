# Evidence Review Policy

## Reading Order

The parser detects repeated header/footer lines and excludes them from body blocks. It then uses vertical gutters, spanning lines, and block geometry to order multiple columns. Do not infer a conclusion from two adjacent block IDs unless both blocks are in the correct page order and column.

When a multi-column or cross-page transition is suspicious:

1. Open the cited page preview.
2. Check the bbox and nearby caption or section heading.
3. Prefer an answer that quotes a complete clause or sentence.
4. Record the ambiguity if a line crosses a column boundary or a table continues on the next page.

## Tables and Equations

Tables are retained as rows and as HTML in the parser records. Treat blank cells as unreadable unless the table geometry supports a genuinely blank cell. Preserve captions, units, superscripts, and multi-level headers.

For equations, retain the exact extracted symbols and equation number. A visual similarity or plausible relabeling of a Greek letter is not verification. If the text layer mangles a formula, cite the formula block and its page image and mark the transcription uncertain.

## OCR

OCR is used only when the text layer is insufficient or when explicitly forced. OCR output remains `partial` until high-impact digits, symbols, and citation boundaries are checked against the rendered page. Never replace an unreadable value with a plausible value.

## Answering

- Answer the question asked, not just the paper's broad topic.
- Use original units and clearly label conversions.
- Distinguish reported values from values computed by the agent.
- If the task asks for a translation or structured summary, retain citations to the source blocks.
- If evidence conflicts, report both values, their locators, and `status: conflicting_evidence`.
- If the parse failed before the relevant page, return `cannot_determine` and point to the failed page or input.
