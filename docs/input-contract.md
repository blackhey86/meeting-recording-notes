# Input, normalization, and resume contract

The core package accepts UTF-8 transcript text. It does not acquire recordings, perform speech recognition, extract office documents, or call a meeting service. Optional adapters must perform those steps separately and supply a supported transcript.

## Supported inputs

| Format | Parser value | Expected content |
| --- | --- | --- |
| Plain text | `txt` | Paragraphs, or one `Speaker: text` turn per line |
| Markdown | `md` | Plain-text rules; heading lines are excluded from transcript body |
| SRT | `srt` | Valid subtitle cues and timelines |
| WebVTT | `vtt` | Valid cues; `WEBVTT`, `NOTE`, `STYLE`, and `REGION` blocks are handled |
| Tencent-compatible JSON | `tencent_json` | Supported paragraph containers, speaker labels, times, and optional permission ranges |

Audio, video, DOCX, remote recording pages, and AI-generated minutes are not direct core inputs. Convert or extract them with an authorized external adapter. A summary or list of action items cannot substitute for the complete transcript.

Prepare an input with the CLI:

```console
meeting-notes prepare examples/fictional.txt --format txt --output-dir run
```

Or use Python:

```python
from meeting_recording_notes import parse_transcript

parsed = parse_transcript(raw_text, source_format="txt")
```

`parsed` contains:

- `source_text`: the exact input string supplied to the parser.
- `segments`: a nonempty list with stable `segment_id`, string `speaker`, and nonempty `text`; source timing is retained when present.
- `no_permission_ranges`: supplied access-denied ranges, or `[]` for formats without that concept.

`prepare` writes only these three files beneath the explicitly selected output directory:

```text
transcript.normalized.json
chunks.json
manifest.json
```

The normalized file has this envelope:

```json
{
  "parsed": {
    "source_text": "Speaker A: Approve the fictional pilot.",
    "segments": [
      {
        "segment_id": "txt-0001",
        "speaker": "Speaker A",
        "text": "Approve the fictional pilot."
      }
    ],
    "no_permission_ranges": []
  },
  "source_sha256": "<SHA-256 OF THE EXACT UTF-8 INPUT>"
}
```

The three generated files may be overwritten on a later `prepare` run. Other files are not modified. Invalid input fails before the output directory is created.

## Fail-closed rules

Do not continue with a partial or empty work set when input is empty, malformed, unsupported, or mixes valid and damaged records. Subtitle timeline errors, orphan SRT sequence numbers, missing cue text, conflicting duplicate paragraph IDs, invalid timestamps, incomplete supported JSON envelopes, and unexpected JSON numeric constants (including non-finite float overflow in CLI JSON files) are errors. UTF-8 BOM prefixes are accepted on SRT and VTT input (and preserved verbatim in `source_text`), while blank lines between subtitle cues may be arbitrarily repeated. Explicit Tencent JSON `more: true` raises `ValueError` because additional pages remain unfetched (when `more` is omitted or `false` in a native `raw_paragraphs` payload, existing single-payload parsing behavior is unchanged). Blank whitespace-only `segment_id` and `chunk_id` values are rejected with `ValueError`.

For `tencent_json`, identical duplicate paragraph IDs may be deduplicated; conflicting duplicates fail. Paragraphs are sorted by start time. Explicit permission-range fields must be arrays: an explicit `null` does not silently erase a denied range. A successful service-style envelope must have `ok=true`, no additional pages, and a complete-transcript marker. These structural checks concern only the supplied JSON; the package does not verify remote account state or recording coverage.

Missing audio segments, unavailable pages, denied ranges, and uncertain source coverage must be reported by the acquisition adapter and the operator. Never fill missing speech with model-generated content.

## Speaker-labelled text

A speaker-labelled transcript cannot mix labelled turns and unlabelled body lines. Fully unlabelled text is split into nonempty paragraphs with an empty speaker. Labels are preserved literally. A single repeated label does not prove a single-person meeting, and labels must not be reassigned from conversational guesses.

For non-dialogue plain text or Markdown (such as lecture notes containing `Definition: …` lines that are not speakers), pass `expect_speaker_labels=False` to `parse_transcript` (keyword-only; Python API for `txt`/`md` without `speaker_heading_levels` only) to force paragraph parsing with empty `speaker` values. Passing `expect_speaker_labels=True` requires every nonempty plain-text line to carry a speaker label; the default `None` preserves legacy auto-detection.

### Speaker headings in Markdown (`speaker_heading_levels`)

By default (`speaker_heading_levels=None`), Markdown headings are excluded from body text and speaker attribution comes only from inline labels such as `Name: text`. When a Markdown transcript uses headings to identify speakers (common for interviews or lectures), pass `speaker_heading_levels` to `parse_transcript`:

```python
parsed = parse_transcript(markdown_text, source_format="md", speaker_heading_levels=[2])
```

CLI equivalent (`--format md` only):

```console
meeting-notes prepare interview.md --format md --output-dir run --speaker-heading-levels 2,3
```

Rules:

- Only `md` (or alias `markdown`) accepts `speaker_heading_levels`; supplying it for any other format raises `ValueError`.
- It must be a non-empty list, tuple, or set of integers `1..6` (`bool` and string values are rejected with `ValueError`). The CLI flag takes comma-separated integers and fails with exit `2` before creating the output directory when invalid.
- An ATX heading at a selected level sets `current_speaker` to its heading text (closing `#` markers and surrounding whitespace stripped).
- Any other heading (different level, such as a chapter title) flushes the current paragraph buffer and is excluded from body text, but does **not** change `current_speaker`; subsequent unlabelled lines stay attributed to the previous speaker until a new selected speaker heading appears.
- Unlabelled text before the first selected speaker heading has `speaker=""`, and paragraph breaks flush segments as usual.

## Chunks and overlap

```python
from meeting_recording_notes import chunk_segments

chunks = chunk_segments(
    parsed["segments"],
    min_chars=8000,
    max_chars=12000,
    overlap_segments=1,
)
```

- `min_chars` is a soft target; `max_chars` is a hard per-chunk limit.
- Complete turns remain intact when they fit. Overlong turns split at a usable sentence ending before falling back to a character boundary.
- Each chunk contains `chunk_id`, `text`, `segment_ids`, and `segments`.
- Overlap reuses source identities and is included only when it fits the limit. Long-turn fragments retain `start_offset` and `end_offset`.
- Deduplicate evidence items across overlapping chunks by `(category, text, segment_ids, quote)`. The `start_offset` and `end_offset` fields belong only to long-turn chunk fragments in `chunks.json`, not to evidence-card items. Do not merge different facts merely because they sound similar.

## Manifest and resume

```python
from meeting_recording_notes import (
    chunks_to_resume,
    create_manifest,
    is_manifest_complete,
    validate_evidence_card,
)

manifest = create_manifest(chunks)
resume_ids = chunks_to_resume(manifest)
card_issues = validate_evidence_card(card, chunk_id)
complete = is_manifest_complete(manifest)
```

Every new chunk is `pending`. Mark it `succeeded` only after its evidence card exists and `validate_evidence_card` returns `[]`; otherwise record `failed` and the reason. Resume exactly the `pending` and `failed` IDs. Synthesis is blocked until every chunk is `succeeded`.

A structurally complete card with seven empty evidence arrays is different from `{}`. The former means “no extracted items” and requires explicit independent-review confirmation; the latter fails schema validation.
