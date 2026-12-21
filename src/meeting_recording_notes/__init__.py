"""Public Python API for evidence-grounded meeting recording notes."""

from .prepare_transcript import (
    DEFAULT_MAX_CHARS,
    DEFAULT_MIN_CHARS,
    chunk_segments,
    chunks_to_resume,
    create_manifest,
    is_manifest_complete,
    parse_transcript,
)
from .verify_notes import (
    locate_quote,
    validate_evidence_card,
    validate_independent_review,
    validate_markdown,
    verify_notes,
)

__version__ = "1.0.1"

__all__ = [
    "DEFAULT_MAX_CHARS",
    "DEFAULT_MIN_CHARS",
    "chunk_segments",
    "chunks_to_resume",
    "create_manifest",
    "is_manifest_complete",
    "locate_quote",
    "parse_transcript",
    "validate_evidence_card",
    "validate_independent_review",
    "validate_markdown",
    "verify_notes",
]
