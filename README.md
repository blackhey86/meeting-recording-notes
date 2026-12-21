# meeting-recording-notes

English | [简体中文](README.zh-CN.md)

A standard-library Python package, CLI, and Hermes skill prompt for turning complete meeting transcripts into evidence-grounded notes. It combines source-preserving chunking, evidence-card validation, deterministic quote/number/state checks, Markdown gates, and independent semantic-review validation.

## Scope

Included:

- TXT, Markdown, SRT, WebVTT, and supported Tencent-compatible JSON parsing.
- Lossless transcript normalization, configurable chunks, overlap identities, and resumable manifests.
- Evidence-card, sanitized-note, final-Markdown, and independent-review validators.
- Strict final-note naming and frontmatter gates: allowed-key-only frontmatter, duplicate/malformed key rejection, meeting-name consistency across frontmatter, heading, meeting-information agenda, and filename, plus control-character and filesystem-safe filename checks.
- Generic prompts and an editable note template.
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

Formats are `txt`, `md`, `srt`, `vtt`, and `tencent_json`. The command reads UTF-8 and writes `transcript.normalized.json`, `chunks.json`, and `manifest.json` under `run/`. It may overwrite those three generated files on rerun but does not modify other files.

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

## Hermes skill entry point

Use the repository-root [SKILL.md](SKILL.md) as the Hermes skill prompt. It references `docs/` and the prompts/template under `src/meeting_recording_notes/resources/`, which are also included as installed package data. The required workflow is evidence cards → programmatic verification → synthesis → independent semantic review.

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

## Design references

Public workflow references and the rationale for separating deterministic and semantic gates are listed in [docs/design-rationale.md](docs/design-rationale.md). No upstream project code is copied.

## License

MIT; see [LICENSE](LICENSE).
