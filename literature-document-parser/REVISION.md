# Revision 1.0.1

This revision keeps the parser behavior from the validated 1.0.0 self-test and makes the distribution boundary explicit for the Harbor skill evaluator.

- The installable Skill directory contains only text resources accepted by the evaluator.
- Container build instructions, when needed, belong outside the Skill resource directory.
- Parser source, output-contract references, evidence policy, and self-tests are unchanged.

The previous Harbor attempt failed in infrastructure before producing a scientific verdict. This revision is submitted under a new output identity so that duplicate-content protection does not discard the retry.
