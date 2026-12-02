# Revision 1.0.2

Adds an explicit dependency manifest for the standalone evaluator and keeps the
standard-library-only runtime contract visible. The graph extraction, alias,
query, and RDF self-tests are unchanged.

This retry revision also adds a final export-presence check for `result.json`,
normalized graph files, and executed queries. It is submitted under a new bundle
identity after two Harbor `RuntimeError` failures.
