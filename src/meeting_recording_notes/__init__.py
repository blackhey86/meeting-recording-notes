"""Public Python API for evidence-grounded meeting, interview, and class notes."""

from .prepare_transcript import (
    DEFAULT_MAX_CHARS,
    DEFAULT_MIN_CHARS,
    chunk_segments,
    chunks_to_resume,
    create_manifest,
    is_manifest_complete,
    parse_transcript,
)
from .light_notes import (
    create_light_run_dir,
    validate_light_markdown,
    validate_light_review,
    verify_quote_ledger,
    write_text_no_overwrite,
)
from .verify_notes import (
    locate_quote,
    validate_evidence_card,
    validate_independent_review,
    validate_markdown,
    verify_notes,
)

__version__ = "1.2.0"

__all__ = [
    "DEFAULT_MAX_CHARS",
    "DEFAULT_MIN_CHARS",
    "chunk_segments",
    "chunks_to_resume",
    "create_light_run_dir",
    "create_manifest",
    "is_manifest_complete",
    "locate_quote",
    "parse_transcript",
    "validate_evidence_card",
    "validate_independent_review",
    "validate_light_markdown",
    "validate_light_review",
    "validate_markdown",
    "verify_notes",
    "verify_quote_ledger",
    "write_text_no_overwrite",
]
