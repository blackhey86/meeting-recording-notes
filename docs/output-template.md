# Candidate-note output contract

The editable skeleton is packaged at `src/meeting_recording_notes/resources/templates/meeting-notes.md` in the source tree and under `meeting_recording_notes/resources/templates/` after installation. Use it with `resources/prompts/synthesis.md`.

The template is a dynamic outline, not a form to fill mechanically. Its placeholders and instructional comments intentionally make the raw template unsuitable for final validation.

## Frontmatter profile

A generic example is:

```yaml
---
title: Fictional Pilot Review
date: 2026-04-15
tags: [meeting, notes]
source: local transcript
source_url: ""
---
```

The `require_frontmatter` validation profile accepts only these five keys: `title`, `date`, `tags`, `source`, and `source_url`. Each key must appear once; duplicate keys, incomplete lines, and unknown keys fail closed. It checks that every key is present, validates the ISO date, and can compare values with supplied metadata. An integration may choose the actual name, tags, source vocabulary, URL, language, and destination convention.

Tag and source vocabularies are configurable independently:

```python
from meeting_recording_notes import validate_markdown

issues = validate_markdown(
    candidate,
    segments=segments,
    metadata=metadata,
    require_frontmatter=True,
    required_tags=("meeting", "notes"),
    allowed_sources=("local transcript", "audio upload"),
    file_name="2026-04-15 Fictional Pilot Review.md",
)
```

For a generic profile, `required_tags=()` imposes no required tag and `allowed_sources=None` permits any source string. These are the CLI defaults. Omitting both Python arguments retains the backward-compatible legacy profile; open-source integrations should pass their profile explicitly.

## Meeting name and filename consistency

Determine the meeting name once and record it as metadata `meeting_name`. If a compatibility `title` metadata field is present, the two must be identical. Choose the name in this order: a name explicitly provided by the user; otherwise a concrete formal recording subject that matches the content; otherwise a concise summary of the complete transcript. An empty subject, a bare date, or a generic label such as "recording file" must not be adopted directly. Judge the meeting's nature from its actual content rather than a generic subject label.

Under `require_frontmatter`, these four positions must contain the same meeting name verbatim:

1. Frontmatter `title`.
2. The single level-1 heading in the body.
3. The `议题` line inside the single `## 会议信息` section.
4. The filename with `YYYY-MM-DD ` removed from the start and `.md` removed from the end.

Save the file as `YYYY-MM-DD meeting_name.md`. The date is added only to the filename; do not repeat it in the three name positions. If the name needs shortening, update `meeting_name` once and propagate it everywhere. Multi-topic meetings use one overall name and expand subtopics in body sections rather than inventing a second extended name in the `议题` field.

A meeting name with leading or trailing whitespace or any Unicode control character fails closed; it is never silently trimmed. In the filename, replace each filesystem-reserved character (`/\:*?"<>|`) and each trailing dot with `_` character by character; do not delete characters or escape them by rewriting the meeting name. Any Unicode control character anywhere in the full path fails closed. Pass the target filename to `validate_markdown(..., require_frontmatter=True, file_name=...)` before saving.

The deterministic gate reports `duplicate_frontmatter_field` for repeated frontmatter keys; name and structure consistency failures report `meeting_name_mismatch`; conflicts with supplied metadata report `frontmatter_metadata_mismatch`.

## Dynamic body

1. Start with a single level-1 meeting-name heading, the single `会议信息` section containing the `议题` line, and a concise evidence-supported overview.
2. Organize sections by the meeting's content shape: aggregate discussion or research meetings by topic direction or viewpoint (covering problem, approach, and conditions once per direction rather than separate needs and solutions sections), multi-report meetings by business topic or workstream rather than a speaker or unit roll-call, and rollout or coordination meetings around disagreements, plan and criteria, and impact. Open paragraphs with a synthesized viewpoint, consolidate same-direction proposals without promoting them to consensus, state each point once, and let information density set length (no minimum word count). Add, rename, merge, or remove sections as needed.
3. Include decisions, requirements, and actions only when corresponding verified evidence exists. Use neutral requirement headings when authority or role is unclear.
4. Preserve material facts, numbers, dates, disagreements, conditions, negation, and later corrections without reproducing the transcript.
5. Use valid Markdown pipe tables with consistent columns. Display an em dash for unknown action owner, due date, or dependency; never guess.
6. Write in the language and style requested by the operator. Do not import facts or fixed section names from a reference note.

## Delivery boundaries

- Do not expose segment IDs, quotes, evidence JSON, internal timestamps, QA reports, processing comments, or review findings in the reader-facing note.
- Do not include placeholders, code fences, duplicate section paths, malformed tables, or unsupported numbers and dates.
- Keep uncertain names, values, units, and attribution in run-local process artifacts. Omit them from the final note unless a short qualification is essential to avoid changing meaning.
- Do not append the full transcript or evidence cards to the note.
- Treat existing user edits as authoritative. The core CLI never chooses or writes a note-vault destination.

Validate the current candidate with the generic CLI profile:

```console
meeting-notes validate-markdown run/candidate.md \
  --transcript run/transcript.normalized.json \
  --metadata run/metadata.json \
  --require-frontmatter
```

Add repeated `--required-tag` and `--allowed-source` options only when a restricted vocabulary is desired. The command prints a JSON issue list and exits `0` for an empty list, `1` for validation issues, and `2` for input errors.

## Strict style and ordinal handling (opt-in)

The public default meeting profile is unchanged: actions render as a pipe table with em dash (`—`) placeholders for unknown owner, due, or dependency, and `strict_style` defaults to `False` (both in Python and on the CLI). Existing profiles and default checks are therefore unaffected.

The packaged writing guidance additionally applies an **information-usability threshold** to body text and action rows (complete, usable meaning in every sentence; unconverged figure swings, unit-less listings, minor procedural discrepancies, and unresolvable fragments are omitted while main points and substantive disagreements, decisive conflicts, meaningful open questions, requirements, and decisions are preserved), and a **three-question action intake** (explicitly assigned task, verifiable deliverable, identifiable responsible side; procedural errands and verbal pledges stay out). These are prompt-level conventions and do not change the deterministic gates or the public default profile.

`validate_markdown` always masks only line-leading Markdown structural ordinals (ordered-list markers like `1. ` or `12) ` and ATX heading ordinals like `## 1. ` or `### 2) `) before checking unsupported body numbers. Numbers inside sentences or after a heading's ordinal are still verified against `segments` and `metadata`. Structural ordinal masking never exempts an invalid `会议信息` heading name.

In addition, for a well-formed pipe table whose header first cell is `#` or `序号` and is immediately followed by a separator row (`| --- |`), only the leading numeric cell of each data row (excluding 1900–2099 year-like values) is masked as an ordinal. Masking resets at non-table lines and new headers; rows without a valid separator header are not masked.

Number and full-date back-checking draws source values from source segments plus a narrow metadata allowlist: `meeting_name`, `title`, `date`, `source`, pure ISO `YYYY-MM-DD` values inside `date_resolution`, and `confirmed_value` strings or lists of strings found anywhere under `user_adjudication` (including nested `user_confirmed_items` list entries). Free-form explanation fields (such as `user_raw` or `unanswered`) and unknown metadata keys never exempt numbers or dates.

Passing `strict_style=True` (or CLI `--strict-style`) enables an additional optional profile gate:

- `prohibited_dash`: body text contains `—` or `–` (frontmatter excluded). Pass `allow_dash=True` (CLI `--allow-dash`) to exempt dashes when an operator's style requires them; note this conflicts with the default em dash table placeholders, so use it only with an explicit operator profile.
- `prohibited_emoji`: emoji characters in the note.
- `transcript_doubt_marker`: body text contains transcription-doubt placeholder markers (`转写名称待确认` or `转写名称待核实`). Keep unresolved transcription doubts in run-local process artifacts rather than patching them into the note.
- `forbidden_section`: an exact level-2 heading `待确认事项` after NFKC normalization and stripping one leading ordinal prefix (`1.`/`1、`/`1)`/`1．`, Chinese `一、`, or parenthesized `（一）`). Level-3 headings and non-exact titles like `待确认事项汇总` do not trigger it.
- `section_ordinal_gap`: when level-2 headings use Chinese ordinals (`一、`, `二、`…), the sequence must be consecutive starting from `一` without gaps or duplicates. Unnumbered level-2 headings are not forced to carry ordinals.
- `excessive_heading_depth`: ATX headings level 4 or deeper (`####` and above) in the body.

`validate_markdown` also reports `invalid_segments` when `segments` is supplied but is not a list.

## Delivery boundaries

- Do not expose segment IDs, quotes, evidence JSON, internal timestamps, QA reports, processing comments, or review findings in the reader-facing note.
- Do not include placeholders, code fences, duplicate section paths, malformed tables, or unsupported numbers and dates.
- Keep uncertain names, values, units, and attribution in run-local process artifacts. Omit them from the final note unless a short qualification is essential to avoid changing meaning.
- Do not append the full transcript or evidence cards to the note.
- Treat existing user edits as authoritative. The core CLI never chooses or writes a note-vault destination.

A zero issue list is only the deterministic gate. The candidate still requires independent semantic review.
