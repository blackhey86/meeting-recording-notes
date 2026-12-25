# meeting-recording-notes

English | [简体中文](README.zh-CN.md)

A standard-library Python package, CLI, and Hermes skill prompt for turning complete meeting transcripts into evidence-grounded notes, with optional lightweight interview and class-note modes. Meeting mode combines source-preserving chunking, evidence-card validation, deterministic quote/number/state checks, Markdown gates, and independent semantic-review validation. Interview and class modes use quote-ledger, Markdown, and independent-review gates instead of meeting evidence cards.

## Scope

Included:

- TXT, Markdown, SRT, WebVTT, and supported Tencent-compatible JSON parsing, plus optional `speaker_heading_levels` for Markdown speaker headings.
- Lossless transcript normalization, configurable chunks, overlap identities, and resumable manifests.
- Evidence-card, sanitized-note, final-Markdown, and independent-review validators.
- Optional interview (`interview`) and class (`class`, with `transcript` or `provided_notes` input) modes using programmatic quote-ledger, Markdown, and review-report gates (`verify_quote_ledger`, `validate_light_markdown`, `validate_light_review`).
- Strict final-note naming and frontmatter gates: allowed-key-only frontmatter, duplicate/malformed key rejection, meeting-name consistency across frontmatter, heading, meeting-information agenda, and filename, plus control-character and filesystem-safe filename checks.
- Generic prompts and an editable note template.
- information-usability writing guidance (complete-meaning sentences, debris removal with over-deletion guardrails) and three-question action-item intake in the packaged prompts.
- Local CLI and Python API with no runtime dependencies outside the Python standard library.

Not included: recording acquisition, ASR, LLM inference, browser automation, office-document extraction, note-vault writes, credentials, or login sessions. Those are optional operator-managed adapters; see [docs/adapters.md](docs/adapters.md).

## Requirements and installation

Python **3.10 or newer** is required.

```console
python -m pip install .
```

For development without installation, prefix commands with `PYTHONPATH=src` on POSIX or configure the equivalent `src` import path on your platform.

## CLI

The installed command is `meeting-notes`. All examples use fictional data and relative paths.

### Prepare a transcript

```console
meeting-notes prepare examples/fictional.txt \
  --format txt --output-dir run \
  --min-chars 8000 --max-chars 12000 --overlap-segments 1
```

Formats are `txt`, `md`, `srt`, `vtt`, and `tencent_json`. The command reads UTF-8 and writes `transcript.normalized.json`, `chunks.json`, and `manifest.json` under `run/`. It may overwrite those three generated files on rerun but does not modify other files. For Markdown files that use headings as speaker names, pass `--speaker-heading-levels 2` (or `2,3`) or call `parse_transcript(raw, "md", speaker_heading_levels=[2])`; default behavior without it is unchanged.

The normalized JSON contains the parser result under `parsed` and the exact UTF-8 input hash under `source_sha256`.

### Verify evidence

```console
meeting-notes verify run/evidence.json run/transcript.normalized.json \
  --output run/programmatic-qa.json
```

Omit `--output` to write the JSON result to stdout. The result contains `notes` and `anomalies`; retained evidence is marked `verified`, while unsupported items or action fields are removed or cleared with anomalies.

### Validate candidate Markdown

```console
meeting-notes validate-markdown run/candidate.md \
  --transcript run/transcript.normalized.json \
  --metadata run/metadata.json --require-frontmatter
```

Success prints `[]` and exits `0`; validation issues print a JSON list and exit `1`; input errors print a concise message to stderr and exit `2`.

The CLI defaults to a generic profile with no fixed required-tag or allowed-source vocabulary. Add restrictions explicitly and repeat options as needed:

```console
meeting-notes validate-markdown run/candidate.md --require-frontmatter \
  --required-tag meeting --required-tag project \
  --allowed-source "local transcript" --allowed-source "audio upload"
```

Optional strict style checks are off by default (`strict_style=False`); the default meeting action table with em dash unknowns is unchanged. Enable them only for a profile that wants them:

```console
meeting-notes validate-markdown run/candidate.md --strict-style
meeting-notes validate-markdown run/candidate.md --strict-style --allow-dash
```

`--strict-style` checks body dashes (`—`/`–`, waived by `--allow-dash`), emoji, transcription-doubt placeholder markers (`transcript_doubt_marker` for `转写名称待确认`/`转写名称待核实`), an exact level-2 `待确认事项` section, and headings level 4 or deeper. Number back-checking masks only line-leading list and heading ordinals, so ordinary list numbering is not flagged as an unsupported number.

### Validate an independent review

```console
meeting-notes validate-review run/independent-review.json \
  --candidate run/candidate.md --manifest run/manifest.json \
  --evidence-card run/evidence/chunk-0001.json \
  --evidence-card run/evidence/chunk-0002.json \
  --anomalies run/anomaly-ledger.json --reviewer-id reviewer-c \
  --forbidden-reviewer extractor-a --forbidden-reviewer writer-b
```

The command prints a JSON issue list. It exits `1` when issues exist **or** the report has `pass=false`, even if that report is structurally valid. Success requires no issues and `pass=true`.

## Python API

```python
from meeting_recording_notes import (
    chunk_segments,
    create_manifest,
    parse_transcript,
    validate_markdown,
    verify_notes,
)

raw = "Speaker A: Approve the fictional pilot."
parsed = parse_transcript(raw, source_format="txt")
chunks = chunk_segments(parsed["segments"], min_chars=20, max_chars=100)
manifest = create_manifest(chunks)

result = verify_notes(evidence, parsed["segments"])
issues = validate_markdown(
    candidate,
    segments=parsed["segments"],
    metadata={"title": "Fictional Pilot Review"},
    require_frontmatter=True,
    required_tags=(),
    allowed_sources=None,
    file_name="2026-04-15 Fictional Pilot Review.md",
)
```

Public exports also include chunk-resume helpers, quote location, evidence-card validation, and independent-review validation. For backward compatibility, omitting `required_tags` and `allowed_sources` retains the legacy Python validation profile. Generic integrations should pass their profile explicitly: `required_tags=()` disables required-tag restrictions and `allowed_sources=None` disables source restrictions.

Lightweight interview and class workflows export `verify_quote_ledger`, `validate_light_markdown`, `validate_light_review`, `create_light_run_dir`, and `write_text_no_overwrite` (all standard-library, with exclusive no-overwrite file creation). They pair a quote ledger with candidate Markdown checks, an independent reviewer report bound to candidate/ledger/source SHA-256 hashes, and versioned `candidate-vN.md` files. See the packaged mode rules under `src/meeting_recording_notes/resources/modes/` and `light-review.md` under `resources/prompts/`.

## Hermes skill entry point

Use the repository-root [SKILL.md](SKILL.md) as the Hermes skill prompt. It routes by deliverable to meeting (default), interview, or class mode and references `docs/` and the prompts/template/modes under `src/meeting_recording_notes/resources/`, which are also included as installed package data. The meeting workflow is evidence cards → programmatic verification → synthesis → independent semantic review; interview and class use the lightweight quote-ledger and review gates above.

## Semantic review is mandatory

Deterministic verification checks structure, explicit states, textual quotes, numbers, and selected metadata relationships. It cannot prove faithful summarization, complete coverage, correct attribution, or good writing. Independent semantic review must compare the full transcript, all evidence, sanitized notes, candidate, manifest, and anomaly history. A zero-issue programmatic result is not a substitute for that review.

## Privacy and output boundaries

The core performs local parsing and validation and makes no network requests. Meeting content, speaker labels, quotes, and review artifacts may be sensitive. Use operator-selected storage, apply appropriate retention controls, and never publish real transcripts or credentials in tests or issue reports.

The CLI writes only explicit output paths. It does not transmit content, access an account, choose a personal note vault, or claim any local authorization. Optional ASR, meeting-service, LLM, browser, and note-repository adapters define their own security and privacy behavior. See [PRIVACY.md](PRIVACY.md) and [SECURITY.md](SECURITY.md).

## Tests

```console
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m py_compile src/meeting_recording_notes/*.py
```

After installation, `python -m unittest discover -s tests -v` runs the same suite without the import-path prefix. Tests and fixtures use fictional material only.

## What is new in 1.3.0

- Content-shaped organization and viewpoint aggregation: discussion/research notes organize by topic direction or viewpoint (pain point, approach, and conditions covered together once rather than repeated across separate needs and solutions sections); multi-report meetings aggregate by business topic or workstream rather than speaker/unit roll-call; rollout notes keep depth on disagreements, plan/criteria, and impact.
- Viewpoint-first paragraphs and consolidated proposals: open paragraphs with the synthesized judgment, merge same-direction proposals into clean direction statements without turning proposals into consensus, state each point once, and set length by information density with no minimum word-count quota.
- Clean tone without stacked hedges: preserve epistemic qualifiers (may/possible/proposed/可能/拟) while dropping provenance labels, repetitive status tails, and parenthetical self-disclaimers such as "（仅代表个人意见）". Review prompts must not treat merged proposal examples as omissions or ask writers to add hedging labels back, and flag cross-section repetition and speaker roll-calls as blocking.
- Role labels and opt-in strict gate: `unit_or_speaker` and `text` may use functional role labels when raw speaker labels collapse to one shared label (raw speaker fields stay literal, no unconfirmed surnames); opt-in `strict_style=True` also flags `transcript_doubt_marker` for transcription-doubt placeholders in body text. The public default profile (`strict_style=False`, em dash action placeholders, configurable tags/sources) is unchanged.

## What is new in 1.2.0

- Multi-fragment `quote` support: several verbatim fragments joined by one `…` are located in source order within declared `segment_ids`, while number and action owner/due/dependency checks look only at the segments actually matched by the quote.
- Review and metadata hardening: optional `expected_source_sha256` source-hash binding, fail-closed `forbidden_reviewer_ids` type checks (no bare-string set collapse), `date_resolution`/`confirmed_value`-scoped metadata number exemptions, and unhashable-input schema checks instead of exceptions.
- Input and CLI parsing fixes: SRT BOM and multi-blank-line handling, opt-in `expect_speaker_labels=False` for non-dialogue plain text, explicit rejection of unfetched Tencent `more: true` and whitespace-only IDs, and CLI entry-point rejection of non-finite float overflow.
- Readability and synthesis/review prompt rules: complete sentences over aggressive compression, no provenance meta-commentary parentheticals in final notes, and opt-in strict-style ordinal-gap/prefix checks. The public default profile (`strict_style=False`, pipe action table with em dash placeholders, configurable tags/sources) is unchanged.

## Design references

Public workflow references and the rationale for separating deterministic and semantic gates are listed in [docs/design-rationale.md](docs/design-rationale.md). No upstream project code is copied.

## License

MIT; see [LICENSE](LICENSE).
