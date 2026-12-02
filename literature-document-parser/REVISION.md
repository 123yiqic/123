# Revision 1.0.2

This revision strengthens the delivery gate after an infrastructure-only Harbor failure. The parser behavior and evidence model remain compatible with 1.0.1.

- Builds the draft `contract_values` skeleton recursively so nested objects and arrays retain the required output shape.
- Adds strict validation for unanswered questions, unresolved contract fields, unknown block IDs, and evidence without a page-level locator.
- Documents the final page-order, source-hash, protected-symbol, and uncertainty checks required before delivery.
- Retains the verified two-column, table, formula, image-only-page, encrypted-PDF, question-evidence, and contract-preservation tests.

The preceding Harbor attempt ended in an infrastructure trial error before a scientific verdict. This revision has a new bundle identity and includes the public GitHub link.
