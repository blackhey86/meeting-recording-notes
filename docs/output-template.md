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

The current `require_frontmatter` validation profile checks the presence of `title`, `date`, `tags`, `source`, and `source_url`, validates the ISO date, and can compare values with supplied metadata. An integration may choose the actual title, tags, source vocabulary, URL, language, and destination convention.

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
)
```

For a generic profile, `required_tags=()` imposes no required tag and `allowed_sources=None` permits any source string. These are the CLI defaults. Omitting both Python arguments retains the backward-compatible legacy profile; open-source integrations should pass their profile explicitly.

## Dynamic body

1. Start with meeting information and a concise evidence-supported overview.
2. Organize sections by actual topics, presenters, or workstreams. Add, rename, merge, or remove sections as needed.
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

A zero issue list is only the deterministic gate. The candidate still requires independent semantic review.
