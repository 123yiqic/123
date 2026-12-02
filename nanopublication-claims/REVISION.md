# Revision 1.0.2

- Enforces a claim count only when the task explicitly requires `at least N claims`.
- Removes the unsupported default requirement of three claims, avoiding padding or failure on a smaller complete claim set.
- Adds a final metadata and assertion-to-source reread.
- Keeps atomicity, provenance, qualifier, numeric-support, and RDF/JSON-LD validation.

The 1.0.1 Harbor run scored 59.00, below the 64.33 high-score baseline; this revision targets that completion regression.
