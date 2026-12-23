# Optional adapters

The core package has no network, ASR, LLM, browser, office-document, or note-vault dependency. Integrations may add adapters around the stable transcript and evidence contracts. No adapter, credential, cookie, account session, or model endpoint is included.

## Acquisition and speech recognition

An audio/video adapter may record or read media and invoke an operator-selected ASR service or local model. It should:

1. Confirm that the operator is authorized to process the media.
2. Record source and output hashes, command or service configuration, exit status, and known segment coverage without logging secrets.
3. Fail on missing, empty, or partially transcribed segments rather than inventing text.
4. Emit UTF-8 TXT, MD, SRT, VTT, or supported JSON for `meeting-notes prepare`.

The package does not prescribe an ASR engine or model.

### Upstream adapter interface for all three modes

Adapters serve meeting, interview, and class modes through the same boundary: return complete source text (or a supported transcript file) plus acquisition metadata so the core parser can derive `source_text`, `segments`, and `no_permission_ranges` (explicitly reported denied/unavailable ranges or `[]` when none). Adapters must:

- Retrieve full subtitles or full ASR text rather than AI minutes, show-note summaries, or clip excerpts; never pass a summary off as `source_text`.
- Avoid automatic note-vault archiving, fixed personal tags/frontmatter, or intermediate summary/blog/quote deliverables. Those choices belong to the selected mode workflow and operator profile.
- Preserve speaker labels, timing when available, and denied ranges; never fabricate missing pages or ranges.
- Leave speaker-heading interpretation (e.g. `speaker_heading_levels` for Markdown interviews) to the core parser.

For interview and class modes, the adapter output feeds `quote-ledger.json` and the light reviewer's `source_text`/`no_permission_ranges` inputs directly; there is no meeting evidence-card requirement in those modes.

## Meeting-service exports

A meeting-service adapter may export a transcript after operator authorization. For Tencent-compatible JSON, preserve paragraph IDs, speaker fields, start/end times, full text, pagination/completion indicators, and denied ranges. Save the original response separately and pass the JSON to the `tencent_json` parser.

Do not convert an AI summary into a substitute transcript. Do not claim completeness from a search result alone. The core parser validates supplied structures but cannot verify remote permissions or whether the exporter retrieved every page.

## Office documents

A DOCX or other document adapter should preserve the original file, extract readable text, record the extraction relationship, and then select `txt` or `md`. Empty or damaged extraction is an error. The core package intentionally has no office-document runtime dependency.

## LLM extraction and synthesis

An LLM adapter supplies one chunk and the packaged evidence-extraction prompt, parses the returned JSON without repairing it silently, and runs `validate_evidence_card`. It supplies only sanitized verified evidence, metadata, the synthesis prompt, and template to the writer.

Model output is untrusted candidate data. Empty output, malformed JSON, schema issues, and missing cards fail the corresponding chunk. The adapter must not manually mark evidence `verified` or restore programmatically removed items.

## Independent semantic review

Use a reviewer that did not perform extraction or synthesis. Supply the independent-review prompt, complete transcript, all cards, sanitized notes, candidate, manifest, Markdown issues, and full anomaly history. Record stable extractor, writer, and reviewer IDs.

`validate-review` checks report structure and bindings; it cannot manufacture the semantic review itself. Any candidate edit requires a new hash and renewed review.

## Note repositories and delivery

A repository adapter may implement duplicate detection, user-edit preservation, links, and a destination convention selected by the operator. The core CLI writes only explicit output arguments and never scans or updates a personal note library.

When selecting a filename, an adapter should derive the meeting name once, reuse it in frontmatter `title`, the single level-1 heading, and the `议题` line of the single `## 会议信息` section, and save as `YYYY-MM-DD meeting_name.md`. Validate the target filename with `validate_markdown(..., require_frontmatter=True, file_name=...)` before writing. Replace filesystem-reserved characters and trailing dots with `_` character by character, and reject control characters rather than trimming or rewriting names. Before overwriting an existing note, an adapter should reread the live file and preserve user changes. Do not publish transcripts, evidence, anomaly ledgers, or review history alongside the reader-facing note unless the operator explicitly requests those process artifacts.

## Privacy boundary

Adapters determine their own network, retention, and access-control behavior. Document that behavior separately, redact signed URLs and tokens from diagnostics, and use fictional data in public bug reports. Installing this package grants no account, model, media, or repository access.
