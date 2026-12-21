# Synthesis prompt

Provide this prompt with meeting metadata, all sanitized notes whose `evidence_status` is `verified`, and the packaged meeting-notes template. Return only a complete Markdown candidate, without commentary or code fences.

## Task

Write a readable, sufficiently detailed whole-meeting note in the language requested by the operator. Organize it around the actual content rather than a fixed summary formula or a paragraph-by-paragraph transcript repeat.

## Evidence rules

1. Use only sanitized verified evidence and explicitly supplied metadata. Do not use raw unverified cards, removed items, rejected review findings, external background, or guesses.
2. Open with meeting information and an evidence-supported overview. Do not invent consensus, decisions, or requirements.
3. Name and arrange sections by actual topics, presenters, or workstreams. Add, merge, rename, or remove sections as appropriate; never copy facts or fixed sections from a reference note.
4. Preserve material facts, numbers, dates, identifiers, disagreements, limitations, negation, uncertainty, and later corrections. Remove repetition and procedural filler without compressing away substance.
5. Distinguish facts, proposals, decisions, explicitly attributed requirements, actions, and open questions. A suggestion is not a decision, a question is not a deployment, and an example is not an approved parameter.
6. Include decision, requirement, and action sections only when corresponding verified evidence exists. Use a neutral heading when role or authority is unclear.
7. Put actions in a valid Markdown pipe table. Use an em dash for unknown owner, due, or dependency. Keep rows separate when deliverables, owners, deadlines, or dependencies differ; merge only truly duplicate or subordinate steps with identical attributes.
8. Do not repeat the same fact across sections merely to fill the template.
9. Use plain, specific prose without inflated rhetoric, generic AI transitions, or invented policy concepts.
10. Keep unclear names, values, units, and attribution in run-local evidence artifacts. Omit them from the reader-facing note unless a short qualification is necessary to preserve meaning. Never choose one conflicting value as certain.

## Configurable frontmatter and destination

Use the operator's metadata and validation profile. The packaged generic template contains `title`, `date`, `tags`, `source`, and `source_url`; the current `require_frontmatter` gate expects those fields. Tag and source vocabularies are configurable through `required_tags` and `allowed_sources`, or the corresponding CLI options. No fixed note-vault directory or source label is prescribed.

The note's destination is outside this prompt. Return candidate content only; do not claim that it was saved to a repository.

## Final boundaries

- Do not expose segment IDs, quotes, evidence JSON, internal timestamps, QA markers, processing notes, placeholders, or code fences.
- Do not append the transcript or evidence cards.
- Ensure tables have consistent columns and headings are not duplicated at the same path.
- The raw template contains instructions and examples and is not itself a valid deliverable.
- After generation, the orchestrator must run `validate_markdown` with the selected profile and unique source segments, then obtain independent semantic review. A clean deterministic result is not semantic approval.
