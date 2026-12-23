# Interview notes mode (lightweight workflow)

Turn an authorized interview, podcast, panel conversation, or Q&A transcript into reader-facing interview content. Preserve the guest's viewpoint, voice, personality, and quotable lines. Do **not** apply meeting minutes sections, decision/requirement/action tables, or the meeting seven-category evidence-card schema. Notes are written in the language requested by the operator.

## Triggers and boundaries

- Use this mode for requests such as "full interview article", "interview summary", "Q&A cleanup", "golden quotes", or "podcast show notes". Choose by the requested deliverable, not merely by speaker count.
- Internal research meetings, workshops, or review meetings that ask for minutes, decisions, owners, or follow-up actions belong to meeting mode. If both deliverables are genuinely wanted and the primary one is unclear, ask once to clarify; otherwise proceed with the closest stated deliverable.
- Upstream adapters (audio ASR, video subtitle fetch, meeting-service export) only retrieve complete source text. They must not auto-archive into a note library, inject private tags, or generate an intermediate summary/blog draft. Return full transcript text (and source metadata) and continue here.
- Do not invent scene descriptions, gestures, expressions, or biography. Only source-supported details may appear in narrative text.

## Shared input and completeness

Parse text with `parse_transcript`. For Markdown transcripts whose speakers appear as headings, pass `speaker_heading_levels` (for example `speaker_heading_levels=[2]`). Preserve `source_text` (exact parser input) and `no_permission_ranges` (denied/unavailable ranges, or `[]` when not applicable). ASR uncertainty markers such as `[?]` are signals to check or delete, never content to carry into a deliverable.

## Step 0: Deliverable, format, and speakers

Map clear wording directly; if unspecified, default to B (content summary) rather than stalling:

- **A. Full interview**: headline plus a 2–4 paragraph source-grounded lead, thematic or timeline sections, and polished Q&A (`**Host:**` / `**Guest:**` or actual display names).
- **B. Content summary**: one-sentence overview, guest and topic context, key viewpoints, topic flow, and optional mentioned people/works section (omit when none).
- **C. Golden quotes**: a `## 金句` (or localized "Golden quotes") section of verbatim lines, optionally with non-quote context outside the quotation marks.
- **Full package**: summary, then interview, then golden quotes, plus an optional chapter overview table.

A chapter overview table may use timestamps only when reliable timing metadata exists; otherwise use a two-column topic/summary table or omit it.

Output is a Markdown file by default. If the operator asks for direct chat output, still complete workspace verification before replying. When speaker labels remain generic (`Speaker 1`), ask for display names if needed; if unanswered, keep original labels rather than guessing. Record confirmed display-name mappings in `speaker-map.json` and pass them as `speaker_aliases` (keys may be raw speaker labels or specific `segment_id` values; a `segment_id` key takes priority).

## Step 1: Read and edit for fidelity

Identify guest(s), structure, strong Q&A pairs, and candidate quotes. Remove verbal filler and repetition and smooth syntax without changing stance, meaning, or qualifications. Working drafts may temporarily track questions in run-local notes, but before saving a formal `candidate-vN.md` every uncertain word, number, or quote must be verified or removed. Final candidates contain zero uncertainty markers (`【?】`, `[?]`, fullwidth/spaced variants, or `待核实`/`待确认`). In formal candidates, Chinese double quotes `“…”` and corner quotes `「…」` are reserved strictly for verbatim direct quotes: use bold for term emphasis and `《》` for book/work titles.

## Step 2: Quote ledger and lightweight programmatic gates

Direct quotes (and any heading quoted verbatim from a guest) must be recorded in `quote-ledger.json` with this exact schema:

```json
{
  "quotes": [
    {
      "quote": "Continuous verbatim text, or fragments joined by one …",
      "speaker": "Guest display name or original label",
      "fragments": [
        {"text": "First continuous verbatim passage", "segment_ids": ["txt-0001"]},
        {"text": "Second continuous verbatim passage", "segment_ids": ["txt-0002"]}
      ]
    }
  ]
}
```

Golden-quote rules:

- Never rewrite text and put quotation marks around it. Only redundant filler may be omitted, marked by a single `…` (not `……` or `...`); each fragment's text inside an omission is unchanged and non-empty.
- `quote` must equal the exact join of fragment texts using a single `…` between fragments (display strings are never collapsed; any `……` *inside* a fragment stays verbatim and is verified against the source). Omissions use one `…` only at fragment boundaries. A ledger quote's speaker must be non-empty; unlabelled segments require an explicit `speaker_aliases` mapping.
- Fragments cite declared contiguous `segment_ids`, stay in source order without overlap, and cannot cross speakers. A single fragment can span adjacent turns from the same mapped speaker. Empty `segments` fails closed.
- When there are no direct quotes, write `{"quotes": []}`. Passing `candidate_markdown` verifies `quote` appears in non-code body text and flags unlisted `“…”`, `「…」` (including multiline spans), and ASCII double-quoted bullet lines under a `金句` heading (`unlisted_quote`); verbatim substrings of a ledger quote are allowed. Code fences and frontmatter are ignored.

Create an isolated run directory and keep versioned candidates and reports without overwriting earlier versions:

```python
from pathlib import Path
from meeting_recording_notes import (
    create_light_run_dir,
    validate_light_markdown,
    validate_light_review,
    verify_quote_ledger,
    write_text_no_overwrite,
)

run_dir = create_light_run_dir("note-runs", "interview", date_str, short_name)
# Write source/, transcript.normalized.json, speaker-map.json, quote-ledger.json,
# and review-participants.json into run_dir (keep these as run-local artifacts).

write_text_no_overwrite(run_dir / "candidate-v1.md", candidate)
md_issues = validate_light_markdown(candidate, mode="interview")
quote_issues = verify_quote_ledger(
    quote_ledger,
    segments,
    speaker_aliases=speaker_aliases,
    candidate_markdown=candidate,
    source_text=source_text,
)
assert not md_issues, md_issues
assert not quote_issues, quote_issues
```

`review-participants.json` records `writers`, `organizers` (source organizers and ledger builders), `reviewers`, and `forbidden_reviewer_ids = writers + organizers`. `create_light_run_dir` creates a unique date/short-name/run-id directory and raises `FileExistsError` rather than reusing an existing run path. `write_text_no_overwrite` creates parent directories and writes exclusively, raising `FileExistsError` if the file exists.

## Step 3: Independent review and canonical promotion

Dispatch a fresh reviewer whose ID is not in `forbidden_reviewer_ids`, supplying every item in the packaged `light-review.md` prompt (full `segments`, `source_text`, `no_permission_ranges`, candidate, quote ledger, the three hash baselines, `reviewer_id`, `forbidden_reviewer_ids`, `expected_mode="interview"`, `source_kind="transcript"`, and `review-participants.json`).

Save the raw JSON report verbatim with `write_text_no_overwrite` to `reviews/light-review-v1.json` (increase `N` for each revision: `candidate-v2.md`, `reviews/light-review-v2.json`, …), then gate it:

```python
review_issues = validate_light_review(
    report=report,
    candidate_markdown=candidate,
    reviewer_id=reviewer_id,
    forbidden_reviewer_ids=forbidden_ids,
    expected_mode="interview",
    quote_ledger=quote_ledger,
    source_text=source_text,
)
review_passed = not review_issues and report.get("pass") is True
assert review_passed, review_issues
```

Only after `review_passed` is True, copy that version's candidate and report verbatim to canonical `candidate.md` and `light-review.json` in `run_dir` (if an older unversioned canonical exists, archive it first under its version number). Any later edit to candidate, ledger, or source requires a new versioned file and renewed review.

## Delivery and self-check

- Deliver with `write_text_no_overwrite` to an operator-selected path (suggested filename `YYYY-MM-DD <interview title>.md` with filesystem-reserved characters replaced by `_`). On `FileExistsError`, choose a new versioned filename or obtain explicit operator confirmation; never silently overwrite an existing or hand-edited note.
- Put only the final deliverable at the user-facing destination; process artifacts stay in `run_dir`. No note-library or vault write is implicit; adding results to a knowledge base is a separate explicitly confirmed task with operator-chosen directory and metadata.
- Self-check: complete source and `no_permission_ranges` given to reviewer; both Markdown and quote-ledger gates returned `[]`; zero uncertainty markers; no invented biography/quotes and no meeting action tables; independent reviewer passed both `validate_light_review` and `pass=True`; versioned history retained and destination never overwritten.
