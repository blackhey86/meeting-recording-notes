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
7. Put actions in a valid Markdown pipe table. Under the public default profile, use an em dash for unknown owner, due, or dependency (when the operator explicitly opts into another style profile such as `strict_style=True`, follow that profile's rules). Keep rows separate when deliverables, owners, deadlines, or dependencies differ; merge only truly duplicate or subordinate steps with identical attributes.
8. Do not repeat the same fact across sections merely to fill the template.
9. Use plain, specific prose without inflated rhetoric, generic AI transitions, or invented policy concepts.
10. Keep unclear names, values, units, and attribution in run-local evidence artifacts. Omit them from the reader-facing note unless a short qualification is necessary to preserve meaning. Never choose one conflicting value as certain.
11. **Complete sentences before brevity.** Every bullet and table cell must be readable on its own with a clear subject, action, and object. Never compress points into telegraphic fragments, drop subjects or objects, or invent abbreviated labels just to meet a length target or "sound concise." Control length by merging related points into themes and dropping minor detail, not by breaking sentences. Fluent paraphrasing of verified evidence is expected; do not concatenate fragments of evidence `text` strings.
12. **No provenance meta-commentary in the note.** Do not put audit or sourcing caveats into the candidate (for example, parenthetical notes about which other segment also said something, or reminders to cross-check wording against a later list). When accounts differ, state each side plainly in declarative sentences. Keep unresolved transcription doubts in run-local `uncertainties`.
13. **Suggestions stay readable and attributed.** Fold unadopted proposals into the relevant topic with a natural qualification such as "proposed" or "suggested" rather than stacking unrelated shorthand fragments under one label.

## Configurable frontmatter and destination

Use the operator's metadata and validation profile. The packaged generic template contains `title`, `date`, `tags`, `source`, and `source_url`; the current `require_frontmatter` gate expects those fields and allows only those five keys, each appearing once. Duplicate keys, incomplete lines, and unknown keys fail closed. Tag and source vocabularies are configurable through `required_tags` and `allowed_sources`, or the corresponding CLI options. No fixed note-vault directory or source label is prescribed.

Determine the meeting name once and record it as metadata `meeting_name`. If a compatibility `title` metadata field is also supplied, the two values must be identical. Precedence for choosing the name is: user-provided name, then a concrete formal recording subject that matches the content, then a concise summary of the complete transcript. Never use an empty subject, a bare date, or a generic label such as "recording file" as the name; decide the meeting's nature from its actual content rather than a generic subject label.

Reuse the identical meeting name verbatim in the frontmatter `title`, the single level-1 heading, the `议题` line inside the single `会议信息` section, and the filename after the date and before `.md`. Save the file as `YYYY-MM-DD meeting_name.md`; do not put the date into those three name positions. If the name needs shortening, update `meeting_name` once and propagate it everywhere. Multi-topic meetings use one overall name; expand subtopics in the body rather than writing a second extended name in the `议题` field. Meeting names with leading or trailing whitespace or any Unicode control character fail closed; do not silently trim them. Replace each filesystem-reserved character (`/\:*?"<>|`) and trailing dot in the filename with `_`, never by deletion or by rewriting the meeting name.

The note's destination is outside this prompt. Return candidate content only; do not claim that it was saved to a repository.

## Final boundaries

- Do not expose segment IDs, quotes, evidence JSON, internal timestamps, QA markers, processing notes, placeholders, or code fences.
- Do not append the transcript or evidence cards.
- Ensure tables have consistent columns and headings are not duplicated at the same path.
- The raw template contains instructions and examples and is not itself a valid deliverable.
- Before delivery, run `validate_markdown` with the selected profile, unique source segments, and metadata, then pass `file_name` with the target filename to recheck the date, meeting name, and filename consistency. After generation, obtain independent semantic review and validate the returned report with `validate_independent_review` (pass `expected_source_sha256` to bind the source hash as well). A clean deterministic result is not semantic approval.
