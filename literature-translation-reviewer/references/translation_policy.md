# Scientific Translation Policy

## Fidelity Before Fluency

A readable sentence that changes scope, causality, or evidential strength is a translation error. Preserve the paper's claim strength. Words such as may, suggest, indicate, only, under the assumption, and in this study must remain visible in the target text.

Resolve pronouns from the source paragraph and immediate context. If the referent remains ambiguous, translate the ambiguity and add an uncertainty note rather than choosing the more convenient noun.

## Terminology

Build terminology in this order:

1. explicit term required by the task;
2. a definition supplied by the paper;
3. a conventional field-specific term;
4. a descriptive provisional translation, explicitly marked uncertain.

An acronym and its expansion should be connected in the glossary. Keep the acronym unchanged unless the task requests a localized acronym. Do not translate code identifiers, gene/protein names, software names, mathematical symbols, or model names merely because they contain English words.

The same source term must map to the same target term across headings, abstract, body, table headers, captions, and conclusions. Inflectional differences in the source can share one glossary entry; synonyms in the target cannot.

## Structure

Translate complete sentences and complete table cells. Preserve:

- paragraph and section order;
- sentence boundaries where they affect scope;
- table row/column structure;
- caption bindings to figures and tables;
- equation numbering;
- punctuation that changes negation or qualification.

Do not translate headers, footers, bibliographic strings, or references unless the task asks for them. A reference-list entry can be retained in source form.

## Protected Content

Keep values and identifiers exact:

- Arabic numerals and decimal/range notation;
- scientific units and prefixes;
- percentages and tolerances;
- equations and subscripts/superscripts;
- figure, table, section, and equation labels;
- author-year and bracketed citations;
- DOIs, URLs, accession numbers, and sample IDs.

Chinese prose may add explanatory connectives, but it must not change the source number or unit. If a converted unit is requested, show both source and converted values.

## Relations

For every detected relation cue, record which source relation was preserved:

- **negation:** what is negated and whether the negation applies to the whole clause or one element;
- **hedging:** preserve may/might/could/suggest/indicate strength;
- **causality:** preserve which event is cause and which is consequence;
- **limitation:** preserve only/unless/under the assumption/in this study;
- **comparison:** preserve whether A is higher, lower, comparable, or merely different from B.

Do not turn correlation into causation, possibility into certainty, or a constrained result into a universal claim.

## Uncertainty

Mark uncertainty when OCR obscures a digit, a symbol, a negation, a citation number, or a table boundary. A translation marked `cannot_translate` must identify the affected unit/page and why a faithful target rendering is not possible.
