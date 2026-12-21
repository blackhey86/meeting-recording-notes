---
name: meeting-recording-notes
description: "Use when turning an authorized complete meeting transcript into evidence-grounded notes with deterministic checks and independent semantic review."
version: 1.0.1
---

# Meeting Recording Notes

Normalize a complete transcript, extract evidence by chunk, verify it deterministically, synthesize a candidate, and require independent semantic review. Do not summarize an existing summary or treat fluent model output as evidence.

## Scope

- Core inputs are UTF-8 TXT, MD, SRT, VTT, and supported Tencent-compatible JSON.
- Audio/ASR, document extraction, meeting-service acquisition, LLM calls, browsers, and note repositories are optional external adapters. They are not bundled and have no inherited credentials or login state.
- The core package is standard-library only and performs no network calls.
- Keep complete transcripts, quotes, evidence, manifests, QA history, anomalies, and reviews in run-local process artifacts. Deliver only the reader-facing note unless the operator explicitly requests process files.
- The CLI writes only explicit output arguments. It does not select a personal vault, scan a note library, or overwrite unrelated files.

## Read first

Repository documentation:

1. `docs/input-contract.md`
2. `docs/evidence-schema.md`
3. `docs/output-template.md`
4. `docs/adapters.md`
5. `docs/design-rationale.md` when changing the workflow

Packaged prompts and template:

- `src/meeting_recording_notes/resources/prompts/evidence-extraction.md`
- `src/meeting_recording_notes/resources/prompts/synthesis.md`
- `src/meeting_recording_notes/resources/prompts/independent-review.md`
- `src/meeting_recording_notes/resources/templates/meeting-notes.md`

Use the same resources from the installed package when the repository layout is unavailable.

## Run artifacts

Use an operator-selected run directory, for example:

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

Keep source input read-only. Record source SHA-256, acquisition coverage, denied ranges, failed chunks, and adapter details without credentials.

## Required workflow

### 1. Acquire and prepare a complete transcript

Use an authorized optional adapter when input is not already a supported transcript. Do not treat AI minutes, participant lists, or action summaries as the full transcript.

```console
meeting-notes prepare <INPUT> --format <txt|md|srt|vtt|tencent_json> --output-dir <RUN_DIR>
```

Optional `--min-chars`, `--max-chars`, and `--overlap-segments` control chunking. The command overwrites only its three generated files in the explicit run directory. Empty, malformed, incomplete, or conflicting input fails closed.

### 2. Extract and audit every chunk

Give one chunk and the evidence-extraction prompt to an extractor. Record its ID. Require the exact seven-category card schema, direct source IDs, continuous single-segment quotes, explicit states, and empty owner/due/dependency when unknown.

Run `validate_evidence_card(card, chunk_id)`. Mark the chunk `succeeded` only when the card exists and returns `[]`; otherwise mark `failed`. Resume only pending/failed chunks and block synthesis until all succeed.

Audit every source segment for coverage, including empty-evidence chunks. Distinguish procedural speech from omitted substance. Overlap is deduplicated by exact source ID, quote, and fragment offsets, not fuzzy similarity.

### 3. Verify merged evidence programmatically

```console
meeting-notes verify <EVIDENCE_JSON> <RUN_DIR>/transcript.normalized.json --output <RUN_DIR>/programmatic-qa.json
```

Use unique normalized source segments. Synthesis may consume only returned sanitized items with `evidence_status="verified"`. Append each full result to verification history and preserve all historical anomalies in a ledger with reasoned dispositions. A clean rerun does not erase history.

### 4. Synthesize the candidate

Provide the synthesis prompt, template, explicit metadata, and sanitized verified evidence only. Use the requested language and dynamic sections. Do not expose internal IDs, quotes, QA, or uncertain process details in the note. Unknown action fields display an em dash.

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

The Python API also accepts `file_name`. Before saving, call `validate_markdown(candidate, segments=segments, metadata=metadata, require_frontmatter=True, file_name=<TARGET_FILENAME>)` with the selected profile and require `[]`. Under `require_frontmatter` the gate enforces the strict five-key frontmatter set (reporting `duplicate_frontmatter_field` for repeated keys), the single level-1 heading, the single `会议信息` section and its `议题` line, and `meeting_name_mismatch` for name or structure conflicts. Metadata conflicts report `frontmatter_metadata_mismatch`.

### 6. Require independent semantic review

Assign a reviewer ID different from every extractor and writer ID and record all participants. Supply the independent-review prompt, full transcript, all evidence cards, sanitized notes, candidate, manifest, deterministic results, and full anomaly history. The reviewer checks semantic fidelity, completeness, classification, attribution, style, and every chunk. A reference note is for style only, never facts.

The report must bind the current candidate SHA-256, cover exactly all chunks, confirm empty evidence where applicable, and dispose of every historical anomaly. Any candidate edit invalidates the review.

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
