"""Command-line interface for deterministic meeting-note preparation and checks."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

from .prepare_transcript import (
    DEFAULT_MAX_CHARS,
    DEFAULT_MIN_CHARS,
    _validate_speaker_heading_levels,
    chunk_segments,
    create_manifest,
    parse_transcript,
)
from .verify_notes import (
    validate_independent_review,
    validate_markdown,
    verify_notes,
)


def _reject_json_constant(constant):
    raise ValueError(f"Invalid JSON constant: {constant}")


def _parse_finite_float(value):
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError(f"Non-finite JSON number: {value}")
    return parsed


def _json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def _write_json(path, value):
    path.write_text(_json_text(value), encoding="utf-8")


def _parse_speaker_heading_levels(value):
    if value is None:
        return None
    parts = value.split(",")
    if not parts or any(not part.strip() for part in parts):
        raise ValueError("speaker-heading-levels must be comma-separated integers in 1..6")
    try:
        levels = [int(part.strip()) for part in parts]
    except ValueError as exc:
        raise ValueError("speaker-heading-levels must be comma-separated integers in 1..6") from exc
    _validate_speaker_heading_levels(levels)
    return levels


def _prepare(args):
    raw_bytes = args.input.read_bytes()
    raw = raw_bytes.decode("utf-8")
    levels = _parse_speaker_heading_levels(args.speaker_heading_levels)
    parsed = parse_transcript(
        raw, source_format=args.format, speaker_heading_levels=levels
    )
    normalized = {
        "parsed": parsed,
        "source_sha256": hashlib.sha256(raw_bytes).hexdigest(),
    }
    chunks = chunk_segments(
        parsed["segments"],
        min_chars=args.min_chars,
        max_chars=args.max_chars,
        overlap_segments=args.overlap_segments,
    )
    manifest = create_manifest(chunks)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    _write_json(args.output_dir / "transcript.normalized.json", normalized)
    _write_json(args.output_dir / "chunks.json", chunks)
    _write_json(args.output_dir / "manifest.json", manifest)
    return 0


def _read_json(path):
    return json.loads(
        path.read_text(encoding="utf-8"),
        parse_constant=_reject_json_constant,
        parse_float=_parse_finite_float,
    )


def _normalized_segments(path):
    normalized = _read_json(path)
    if not isinstance(normalized, dict) or not isinstance(normalized.get("parsed"), dict):
        raise ValueError("normalized transcript must contain a parsed object")
    segments = normalized["parsed"].get("segments")
    if not isinstance(segments, list):
        raise ValueError("normalized transcript parsed.segments must be an array")
    return segments


def _verify(args):
    evidence = _read_json(args.evidence)
    segments = _normalized_segments(args.transcript)
    result = verify_notes(evidence, segments)
    if args.output is None:
        sys.stdout.write(_json_text(result))
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        _write_json(args.output, result)
    return 0


def _validate_markdown(args):
    markdown = args.candidate.read_bytes().decode("utf-8")
    segments = _normalized_segments(args.transcript) if args.transcript else None
    metadata = _read_json(args.metadata) if args.metadata else None
    if metadata is not None and not isinstance(metadata, dict):
        raise ValueError("metadata JSON must be an object")
    issues = validate_markdown(
        markdown,
        segments=segments,
        metadata=metadata,
        require_frontmatter=args.require_frontmatter,
        required_tags=tuple(args.required_tag),
        allowed_sources=tuple(args.allowed_source) if args.allowed_source else None,
        strict_style=args.strict_style,
        allow_dash=args.allow_dash,
    )
    sys.stdout.write(_json_text(issues))
    return 1 if issues else 0


def _validate_review(args):
    report = _read_json(args.report)
    issues = validate_independent_review(
        report=report,
        candidate_markdown=args.candidate.read_bytes().decode("utf-8"),
        manifest=_read_json(args.manifest),
        evidence_cards=[_read_json(path) for path in args.evidence_card],
        all_anomalies=_read_json(args.anomalies),
        reviewer_id=args.reviewer_id,
        forbidden_reviewer_ids=args.forbidden_reviewer,
    )
    sys.stdout.write(_json_text(issues))
    failed_report = not isinstance(report, dict) or report.get("pass") is not True
    return 1 if issues or failed_report else 0


def _build_parser():
    parser = argparse.ArgumentParser(prog="meeting-notes")
    commands = parser.add_subparsers(dest="command", required=True)

    prepare = commands.add_parser("prepare", help="normalize and chunk a transcript")
    prepare.add_argument("input", type=Path)
    prepare.add_argument(
        "--format",
        required=True,
        choices=("txt", "md", "srt", "vtt", "tencent_json"),
    )
    prepare.add_argument("--output-dir", required=True, type=Path)
    prepare.add_argument("--min-chars", type=int, default=DEFAULT_MIN_CHARS)
    prepare.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS)
    prepare.add_argument("--overlap-segments", type=int, default=1)
    prepare.add_argument(
        "--speaker-heading-levels",
        default=None,
        help="comma-separated Markdown heading levels (1..6) that name speakers (md only)",
    )
    prepare.set_defaults(handler=_prepare)

    verify = commands.add_parser("verify", help="verify evidence against a transcript")
    verify.add_argument("evidence", type=Path)
    verify.add_argument("transcript", type=Path)
    verify.add_argument("--output", type=Path)
    verify.set_defaults(handler=_verify)

    markdown = commands.add_parser(
        "validate-markdown", help="validate a candidate Markdown note"
    )
    markdown.add_argument("candidate", type=Path)
    markdown.add_argument("--transcript", type=Path)
    markdown.add_argument("--metadata", type=Path)
    markdown.add_argument("--require-frontmatter", action="store_true")
    markdown.add_argument("--required-tag", action="append", default=[])
    markdown.add_argument("--allowed-source", action="append", default=[])
    markdown.add_argument(
        "--strict-style",
        action="store_true",
        help="enable opt-in style checks (off by default): dashes, emoji, transcript doubt markers, 待确认事项 H2, deep headings",
    )
    markdown.add_argument(
        "--allow-dash",
        action="store_true",
        help="allow em/en dashes in body text when --strict-style is enabled",
    )
    markdown.set_defaults(handler=_validate_markdown)

    review = commands.add_parser(
        "validate-review", help="validate an independent semantic-review report"
    )
    review.add_argument("report", type=Path)
    review.add_argument("--candidate", required=True, type=Path)
    review.add_argument("--manifest", required=True, type=Path)
    review.add_argument("--evidence-card", required=True, action="append", type=Path)
    review.add_argument("--anomalies", required=True, type=Path)
    review.add_argument("--reviewer-id", required=True)
    review.add_argument("--forbidden-reviewer", action="append", default=[])
    review.set_defaults(handler=_validate_review)
    return parser


def main(argv=None):
    """Run the CLI and return a process exit code."""

    args = _build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except (OSError, UnicodeError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
