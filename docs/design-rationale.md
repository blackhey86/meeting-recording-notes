# Design rationale

## Goal

Turn a complete meeting transcript into readable notes without treating model fluency as evidence. The package separates deterministic local processing from optional acquisition and language-model services.

## Pipeline

1. Preserve the exact input and calculate its SHA-256.
2. Normalize segments and fail closed on malformed or incomplete supported input.
3. Split long transcripts into bounded chunks with source-preserving overlap and a resumable manifest.
4. Extract one schema-constrained evidence card per chunk.
5. Merge exact source identities and run deterministic quote, number, state, and action-field checks.
6. Synthesize only from sanitized verified evidence and explicit metadata.
7. Validate the candidate Markdown and independent semantic-review report.
8. Deliver only the candidate note to an operator-selected destination; retain transcripts, evidence, anomalies, and reviews as process artifacts.

Each stage has a distinct failure mode. Acquisition, transcription, extraction, synthesis, and review failures must not be collapsed into a generic success message.

## Why two different gates are required

Substring matching can show that a quote occurs in a cited segment. It cannot show that an item faithfully summarizes that quote, that a suggestion was later approved, that an action owner is correct, or that the candidate covers the meeting. Consequently, deterministic verification is necessary but insufficient.

Independent semantic review must compare the complete transcript, all cards, sanitized notes, candidate, manifest, and historical anomalies. The reviewer must not have extracted or written the material under review. A report is bound to the candidate SHA-256 so edits invalidate prior approval.

## Chunking and resume

The default 8,000–12,000 character range, turn/sentence boundaries, and one-segment overlap are local design choices, not claims about another project's algorithm. Evidence-card overlap deduplication uses `(category, text, segment_ids, quote)`, while chunk-fragment offsets only locate overlong-turn splits. A manifest prevents failed or pending chunks from silently entering synthesis.

## Version 1.3.0 capability batch

Public version 1.3.0 adds generalizable synthesis, review, and attribution rules proven in end-to-end blind runs, without changing the public default profile (`strict_style=False`, em dash action placeholders, configurable tags and sources). New writing and review rules: choose section organization by the meeting's content shape (topic-direction / viewpoint aggregation for discussion or research meetings to avoid duplicating a theme across separate needs and solutions sections; topic/workstream aggregation rather than speaker or unit roll-calls for multi-report status meetings; disagreement, plan/criteria, and impact depth for rollout meetings); viewpoint-first paragraphs with consolidated same-direction proposals and no minimum word-count quota; and retaining epistemic qualifiers while dropping provenance labels, repetitive status tails, and parenthetical self-disclaimers (no stacked hedging). Review prompts must not treat merged proposal examples as omissions and must block cross-section repetition, speaker roll-calls, and stacked hedging without asking writers to restore hedging labels. Extraction guidance now aligns `unit_or_speaker` and `text` role labels when raw speaker labels collapse to one shared label, and opt-in `strict_style=True` adds `transcript_doubt_marker` against transcription-doubt placeholders in body prose.

## Version 1.1.0 capability batch

Public version 1.1.0 syncs the generalizable capability batch: Markdown speaker-heading parsing (`speaker_heading_levels`), structural list/heading ordinal masking plus opt-in `strict_style`/`allow_dash` Markdown checks (with `strict_style=False` by default), and the programmatic lightweight interview/class workflow (`verify_quote_ledger`, `validate_light_markdown`, `validate_light_review`, `create_light_run_dir`, `write_text_no_overwrite`, English mode guides, and the light-review prompt). The meeting default profile remains pipe action tables with em dash unknown placeholders.

## Version 1.4.0 capability batch

- **Information-usability threshold (body and action list):** every sentence must give the reader a complete, usable meaning. Unconverged figure swings, unit-less number listings, minor procedural discrepancies (such as push counts), unresolvable fragments, leftover mistranscribed words, and isolated context-free sentences stay in run-local evidence instead of the note. Paragraphs keep their main point and drop only the debris. Substantive disagreements, decisive value or date conflicts, complete meaningful open questions, explicit requirements, decisions, and risk premises are protected from over-deletion.
- **Three-question action intake:** a row requires an explicit assignment, a verifiable deliverable, and an identifiable responsible side. Procedural errands, verbal pledges or slogans, discussed practices, and conditional follow-up steps stay out; quantity targets live inside their parent task row. The keep/delete criterion is whether a task was explicitly assigned, not its size, so formally assigned small or off-agenda tasks are still listed.
- Review guidance checks both directions: no-information debris in the note or action list is blocking, demanding its restoration is forbidden, and wrongly deleted substance remains missing/blocking. Public defaults (five-key generic frontmatter, em dash missing action fields, `strict_style=False`, configurable tag/source vocabularies) are unchanged; all examples use fictional data.

## Generic and private by default

The runtime uses only the Python standard library and performs no network calls. No credentials, login sessions, recording identifiers, fixed note-vault layout, or local model configuration are bundled. External systems are optional adapters with explicit operator authorization.

The CLI's generic frontmatter mode does not prescribe a fixed tag or source vocabulary. Integrations may impose their own validation profile through options or Python arguments. Under `require_frontmatter`, the structural contract still applies to every profile: only the five documented keys are allowed, duplicates or malformed/unknown fields fail closed, and the meeting name must match across frontmatter, the single level-1 heading, the meeting-information `议题` line, and the filename. Output is written only to paths explicitly selected by the caller.

## Public design references

The following public projects informed workflow ideas. This package does not copy their code, claim their endorsement, or assert that they implement the same gates:

- AudioNotes — separation of transcription and note generation: <https://github.com/harry0703/AudioNotes>
- ScribeWizard — scaffolded generation rather than one-pass summarization: <https://github.com/Bklieger/ScribeWizard>
- Yogurt — local long-meeting workflows and retained transcripts: <https://github.com/FrigadeHQ/yogurt>
- OpenOats — transcript/note separation and staged processing: <https://github.com/yazinsai/OpenOats> and <https://github.com/yazinsai/OpenOats/blob/main/docs/meeting-format-spec.md>
- local-meeting-ai — evidence cards, verbatim quotes, programmatic checks, and secondary review: <https://github.com/ssaillant/local-meeting-ai>
- Meetily — staged local meeting-processing ideas: <https://github.com/Zackriya-Solutions/meetily>
- anarlog — separation of transcription, editable notes, and export: <https://github.com/fastrepl/anarlog>

These links are design references only; no upstream source code is vendored here.
