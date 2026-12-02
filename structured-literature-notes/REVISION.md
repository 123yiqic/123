# Revision 1.0.2

- Fixes over-eager question extraction that treated numbered workflow steps as unanswered research questions.
- Keeps explicit `questions` and genuinely interrogative task text, while ignoring ordinary instructions.
- Adds a final paper-order reread and transition/completeness check.
- Retains source-block evidence, section coverage, numeric support, and explicit uncertainty checks.

The 1.0.1 Harbor run scored 58.33, below the 71.33 high-score baseline; this revision targets the completion regression directly.
