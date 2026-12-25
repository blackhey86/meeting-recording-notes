---
name: meeting-recording-notes
description: "Use when turning complete meeting, interview, or class transcripts (or provided class notes) into source-grounded notes with deterministic checks and independent review."
version: 1.4.0
---

# Meeting Recording Notes

Support three deliverable-driven modes: evidence-grounded meeting notes (default full evidence-chain workflow), interview notes, and class notes. Interview and class modes use lightweight quote-ledger, Markdown, and independent-review gates instead of the meeting evidence-card schema. Never summarize an existing summary or treat fluent model output as evidence.

## Scope

- Core inputs are UTF-8 TXT, MD, SRT, VTT, and supported Tencent-compatible JSON, plus `provided_notes` text for class mode.
- Audio/ASR, subtitle or meeting-service acquisition, document extraction, LLM calls, browsers, and note repositories are optional external adapters. They are not bundled and have no inherited credentials or login state. Upstream acquisition/ASR adapters only retrieve complete source text and coverage metadata; they never auto-archive to a note library or pre-write a summary deliverable.
- The core package is standard-library only and performs no network calls.
- Keep complete transcripts, quotes, evidence, manifests, QA history, anomalies, and reviews in run-local process artifacts. Deliver only the reader-facing note unless the operator explicitly requests process files.
- The CLI writes only explicit output arguments. It does not select a personal vault, scan a note library, or overwrite unrelated files. Light-mode helpers create versioned files with exclusive no-overwrite writes.

## Mode routing

Route by the deliverable the operator asks for, not by speaker count alone:

| Mode | Deliverables / triggers | Workflow and rules | Default profile |
| --- | --- | --- | --- |
| Meeting (`meeting`) | Meeting minutes, decisions, requirements, follow-up actions, meeting archive notes | Required workflow below (evidence cards → `verify_notes` → synthesis → `validate_markdown` → independent review) | Pipe action table, em dash for unknown action fields, `strict_style=False`, operator-configured tags/sources |
| Interview (`interview`) | Interview article, guest Q&A, interview summary, golden quotes, podcast/conversation write-up | Packaged `interview-notes.md` + lightweight workflow below | No meeting action/decision tables; quote ledger and light review |
| Class (`class`) | Class or lecture notes, Cornell/outline/QEC notes, study or review notes | Packaged `class-notes.md` + lightweight workflow below (`source_kind` is `transcript` or `provided_notes`) | Primary method plus optional Feynman overlay; quote ledger and light review |

If a transcript could fit more than one mode and the requested deliverables are ambiguous, ask once to clarify. If the operator does not answer, proceed with the closest stated deliverable (for an unspecified interview deliverable, default to an interview summary).

## Read first

Repository documentation:

1. `docs/input-contract.md`
2. `docs/evidence-schema.md`
3. `docs/output-template.md`
4. `docs/adapters.md`
5. `docs/design-rationale.md` when changing the workflow

Packaged prompts, template, and mode rules:

- `src/meeting_recording_notes/resources/prompts/evidence-extraction.md`
- `src/meeting_recording_notes/resources/prompts/synthesis.md`
- `src/meeting_recording_notes/resources/prompts/independent-review.md`
- `src/meeting_recording_notes/resources/prompts/light-review.md`
- `src/meeting_recording_notes/resources/templates/meeting-notes.md`
- `src/meeting_recording_notes/resources/modes/interview-notes.md`
- `src/meeting_recording_notes/resources/modes/class-notes.md`

When working outside the repository checkout, read the same resources from the installed package with `importlib.resources`, using package-relative resource paths (for example the light-review prompt or mode files) rather than repository paths:

```python
from importlib import resources

prompt_text = (
    resources.files("meeting_recording_notes")
    .joinpath("resources/prompts/light-review.md")
    .read_text(encoding="utf-8")
)
```

## Run artifacts

Use an operator-selected run directory for meeting mode, for example:

```text
meeting-notes-runs/<date>-<short-name>/
├── source/
├── transcript.normalized.json
├── chunks.json
├── manifest.json
├── evidence/
├── programmatic-qa.json
├── programmatic-qa-history.jsonl
├── anomaly-ledger.json
├── review-participants.json
├── coverage-audit.json
├── candidate.md
├── independent-review.json
└── failures.md
```

Interview and class modes use an isolated directory from `create_light_run_dir` containing `source/`, `transcript.normalized.json`, `speaker-map.json` (when used), `quote-ledger.json`, `review-participants.json`, versioned `candidate-vN.md` and `reviews/light-review-vN.json`, and canonical `candidate.md` plus `light-review.json` only after review passes.

Keep source input read-only. Record source SHA-256, acquisition coverage, denied ranges, failed chunks, and adapter details without credentials.

## Shared input parsing and completeness (all three modes)

`parse_transcript` returns `source_text` (the exact input string), normalized `segments`, and `no_permission_ranges` (access-denied ranges for supported JSON, otherwise `[]`). Pass `source_text` and `no_permission_ranges` to reviewers and disclose coverage gaps; never fill missing speech with generated text.

For `md` input, optional `speaker_heading_levels` (a non-empty list/tuple/set of integers 1–6, or CLI `--speaker-heading-levels 2,3`) lets selected heading levels name speakers. Non-speaker headings flush the current paragraph buffer without changing the current speaker. Default `speaker_heading_levels=None` leaves Markdown behavior unchanged.

## Meeting required workflow

### 1. Acquire and prepare a complete transcript

Use an authorized optional adapter when input is not already a supported transcript. Do not treat AI minutes, participant lists, or action summaries as the full transcript.

```console
meeting-notes prepare <INPUT> --format <txt|md|srt|vtt|tencent_json> --output-dir <RUN_DIR>
```

Optional `--min-chars`, `--max-chars`, and `--overlap-segments` control chunking; `--speaker-heading-levels` is available for Markdown speaker headings. The command overwrites only its three generated files in the explicit run directory. Empty, malformed, incomplete, or conflicting input fails closed.

### 2. Extract and audit every chunk

Give one chunk and the evidence-extraction prompt to an extractor. Record its ID. Require the exact seven-category card schema, direct source IDs, verbatim quotes (continuous single-segment text or multiple verbatim fragments joined by one `…` located in order within declared `segment_ids`), explicit states, and empty owner/due/dependency when unknown (owner, due, dependency, and numbers are verified only against segments actually matched by the quote). When merging cards from parallel extractors, prefix item `id` values per chunk (and update `superseded_by` links) so `id` values are globally unique before merging. Fill `unit_or_speaker` with the explicit unit or speaker when stated; when raw speaker labels are missing, identical across multiple speakers, or inconsistent with the dialogue, a concise functional role label without unconfirmed surnames may be used for `unit_or_speaker` and `text` attribution while raw `speaker` fields remain literal.

Run `validate_evidence_card(card, chunk_id)`. Mark the chunk `succeeded` only when the card exists and returns `[]`; otherwise mark `failed`. Resume only pending/failed chunks and block synthesis until all succeed.

Audit every source segment for coverage, including empty-evidence chunks. Distinguish procedural speech from omitted substance. Overlap is deduplicated by `(category, text, segment_ids, quote)`, not fuzzy similarity. (`start_offset`/`end_offset` belong only to chunk fragments produced for overlong turns; they are not fields in the evidence-card schema.)

### 3. Verify merged evidence programmatically

```console
meeting-notes verify <EVIDENCE_JSON> <RUN_DIR>/transcript.normalized.json --output <RUN_DIR>/programmatic-qa.json
```

Use unique normalized source segments. Synthesis may consume only returned sanitized items with `evidence_status="verified"`. Append each full result to verification history and preserve all historical anomalies in a ledger with reasoned dispositions. A clean rerun does not erase history.

### 4. Synthesize the candidate

Provide the synthesis prompt, template, explicit metadata, and sanitized verified evidence only. Use the requested language and dynamic sections. Do not expose internal IDs, quotes, QA, or uncertain process details in the note.

Match body organization to the meeting's content shape: group discussion or research meetings by `topic direction` or `viewpoint` with problem, approach, and conditions covered once per direction (never split one theme into separate needs and solutions sections); group multi-report meetings by business topic or workstream rather than a department, region, or speaker `roll-call`; and give rollout or coordination notes depth on disagreements, plan and criteria, and impact. Write viewpoint-first paragraphs (open with the synthesized judgment, consolidate same-direction proposals without turning them into consensus, never start three or more consecutive paragraphs with speaker reporting verbs) and do not repeat the overview verbatim. Preserve epistemic qualifiers (`may`/`possible`/`proposed` or `可能`/`拟`) while dropping provenance labels, repetitive status tails, and parenthetical self-disclaimers so sentences do not carry stacked hedges; length follows density with no minimum word count. Apply the information-usability threshold (complete, usable meaning in every sentence; remove figure-swing/unit-less/procedural debris while keeping main points, substantive disagreements, decisive conflicts, meaningful open questions, requirements, and decisions) and the three-question action intake (explicitly assigned, verifiable deliverable, identifiable responsible side; procedural errands and verbal pledges stay out).

The public default meeting action profile is unchanged: pipe table with an em dash (`—`) for unknown owner, due, or dependency, and `strict_style=False` by default. An operator may opt into `strict_style=True` and optionally `allow_dash=True` when their profile forbids dashes (see section 5).

Frontmatter values and validation vocabulary follow the operator's profile. Under `require_frontmatter`, only `title`, `date`, `tags`, `source`, and `source_url` are allowed; each key must appear once, and duplicate keys, incomplete lines, or unknown keys fail closed. Required tags and allowed sources remain configurable.

Determine the meeting name once and treat metadata `meeting_name` as the single source. If a compatibility `title` metadata field is also supplied, it must equal `meeting_name`. Name precedence is: a name explicitly provided by the user; otherwise a concrete formal recording subject matching the content; otherwise a concise summary of the complete transcript. Never adopt an empty subject, a bare date, or a generic label such as “recording file”; judge the meeting's nature from its actual content.

Reuse the identical meeting name verbatim in the frontmatter `title`, the single level-1 heading, the `议题` line inside the single `## 会议信息` section, and the filename after the `YYYY-MM-DD ` date prefix and before `.md`. Save the file as `YYYY-MM-DD meeting_name.md`; the date belongs only in the filename. If the name needs shortening, update `meeting_name` once and propagate it to every position. Multi-topic meetings use one overall name and expand subtopics in body sections rather than adding a second extended name in the `议题` field. Meeting names with leading or trailing whitespace or any Unicode control character fail closed and are never silently trimmed. In filenames, replace each filesystem-reserved character (`/\:*?"<>|`) and each trailing dot with `_` character by character, without deleting characters or rewriting the name; any control character anywhere in the full path fails closed.

### 5. Run the deterministic Markdown gate

```console
meeting-notes validate-markdown <RUN_DIR>/candidate.md \
  --transcript <RUN_DIR>/transcript.normalized.json \
  --metadata <METADATA_JSON> --require-frontmatter
```

The generic CLI imposes no fixed tag/source vocabulary. Add repeated `--required-tag` or `--allowed-source` only when required by the integration. `[]` and exit `0` are required, but do not prove semantic quality.

Opt-in strict style checks are off by default (`strict_style=False`); enable them only for a profile that wants them:

```console
meeting-notes validate-markdown <RUN_DIR>/candidate.md --strict-style
meeting-notes validate-markdown <RUN_DIR>/candidate.md --strict-style --allow-dash
```

`--strict-style` reports `prohibited_dash` for body `—`/`–` (unless `--allow-dash` is set), `prohibited_emoji`, `transcript_doubt_marker` for placeholder notes such as `转写名称待确认` or `转写名称待核实` in body text, `forbidden_section` for an exact level-2 `待确认事项` heading after NFKC normalization and stripping a leading numeric or Chinese ordinal prefix (not level-3 or `待确认事项汇总`), `section_ordinal_gap` for non-consecutive Chinese-numbered level-2 headings (such as `一、` followed by `三、`), and `excessive_heading_depth` for headings level 4 and deeper. Number back-checking masks line-leading list/heading ordinals plus the first numeric column of pipe tables headed by `#` or `序号` with a separator row (never years 1900–2099 or unseparated pseudo-headers); metadata number/date exemptions come only from the narrow allowlist described in `docs/output-template.md`.

The Python API also accepts `file_name`. Before saving, call `validate_markdown(candidate, segments=segments, metadata=metadata, require_frontmatter=True, file_name=<TARGET_FILENAME>)` with the selected profile and require `[]`. Under `require_frontmatter` the gate enforces the strict five-key frontmatter set (reporting `duplicate_frontmatter_field` for repeated keys), the single level-1 heading, the single `会议信息` section and its `议题` line, and `meeting_name_mismatch` for name or structure conflicts. Metadata conflicts report `frontmatter_metadata_mismatch`.

### 6. Require independent semantic review

Assign a reviewer ID different from every extractor and writer ID and record all participants. Supply the independent-review prompt, full transcript, all evidence cards, sanitized notes, candidate, manifest, deterministic results, and full anomaly history. The reviewer checks semantic fidelity, completeness, classification, attribution, style, and every chunk. A reference note is for style only, never facts.

The report must bind the current candidate SHA-256, cover exactly all chunks, confirm empty evidence where applicable, and dispose of every historical anomaly. Any candidate edit invalidates the review. For source binding as well, include `source_sha256` in the report and pass `expected_source_sha256` to `validate_independent_review` in Python. Reviewers must also enforce readability: reject telegraphic fragments or shorthand labels as blocking findings with fluent replacement sentences, and never demand provenance parentheticals inside the note. Reviewers must not ask writers to restore provenance labels, repetitive status tails, or parenthetical self-disclaimers, must not treat omitted examples from consolidated proposals as omissions, and must flag cross-section theme repetition and three or more consecutive speaker-reporting-verb paragraphs (speaker `roll-call`) as blocking.

```console
meeting-notes validate-review <REPORT_JSON> \
  --candidate <RUN_DIR>/candidate.md --manifest <RUN_DIR>/manifest.json \
  --evidence-card <CARD_JSON> [--evidence-card <CARD_JSON> ...] \
  --anomalies <ANOMALY_LEDGER_JSON> --reviewer-id <ID> \
  [--forbidden-reviewer <EXTRACTOR_OR_WRITER_ID> ...]
```

Delivery requires both no validation issues and `report.pass=true`. Programmatic verification never substitutes for this independent semantic review.

### 7. Deliver conservatively

Report input completeness, failed or denied ranges, deterministic results, review status, and unresolved process-only uncertainties. Keep unclear names, numbers, units, and attribution out of the final note unless a short qualification is essential.

An optional repository adapter may implement duplicate detection and destination conventions. It must reread and preserve user edits and must not publish process artifacts by default. No delivery to a personal note library is implicit.

## Interview and class lightweight workflow

Follow packaged `interview-notes.md` or `class-notes.md` for templates and method rules. Both light modes share one programmatic sequence and do not run the meeting evidence-card pipeline:

1. **Input completeness:** Obtain full source text from an external acquisition/ASR adapter without auto-archiving. Parse with `parse_transcript` (using `speaker_heading_levels` when Markdown speaker headings need attribution) and keep `source_text`, `segments`, and `no_permission_ranges`. For class `source_kind="provided_notes"`, use the user-supplied notes/text as the sole source and judge coverage relative to it.
2. **Run directory and role ledger:** Call `create_light_run_dir(base_dir, mode, date_str, short_name)` (mode `"interview"` or `"class"`) for an exclusive fresh directory. Save `quote-ledger.json` (schema `{"quotes": [...]}` with non-empty `quote`, `speaker`, and `fragments` of `text` + `segment_ids`) and `review-participants.json` (`writers`, `organizers`, `reviewers`, `forbidden_reviewer_ids = writers + organizers`). Record `speaker_aliases` mappings when display names differ from raw labels.
3. **Candidate and quote/Markdown gates:** Save `candidate-v1.md` (increment `N` on each revision, never overwrite) with `write_text_no_overwrite`. Require `validate_light_markdown(candidate, mode=..., source_kind=...)` and `verify_quote_ledger(quote_ledger, segments, speaker_aliases=..., candidate_markdown=candidate, source_text=source_text)` both to return `[]`. Both `source_kind` values run full structural Markdown checks; code fences (such as Mermaid) are masked. Final candidates contain zero uncertainty markers (`【?】`, `[?]`, fullwidth/spaced variants, `待核实`/`待确认`), and Chinese `“…”`/`「…」` quotes are reserved for verbatim ledger quotes (join fragments with one `…` at boundaries only, preserving internal `……`).
4. **Independent reviewer and review gate:** Give a reviewer who is in none of the writer/organizer roles the packaged `light-review.md` prompt with full `source_text`, `segments`, `no_permission_ranges`, candidate, quote ledger, all three hash baselines, assigned `reviewer_id`, `forbidden_reviewer_ids`, `expected_mode`, `source_kind`, and `review-participants.json`. Store the raw JSON report with `write_text_no_overwrite` at `reviews/light-review-vN.json`, then call `validate_light_review(...)`. Delivery requires `[]` issues **and** `report.get("pass") is True`. Any edit to candidate, ledger, or source invalidates the review and requires a new version number.
5. **Canonical promotion and no-overwrite delivery:** Only after review passes, copy that version verbatim to canonical `candidate.md` and `light-review.json` in the run directory (archiving any earlier unversioned canonical under its version number first). Write the user-facing deliverable with `write_text_no_overwrite`; on `FileExistsError`, pick a new versioned filename or ask the operator. Process artifacts remain in the run directory, and no note-library or vault write happens implicitly.
