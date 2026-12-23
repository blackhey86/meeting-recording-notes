"""Normalize, chunk and track supported transcripts without changing source text.

Chunks contain ``chunk_id``, ``text``, ``segment_ids`` and source ``segments``.
Fragments of overlong turns retain their speaker and carry source-relative
``start_offset``/``end_offset`` values. Overlap reuses those same fragments so
callers can deduplicate by identity and offsets and reconstruct the source.
Manifest chunks start as ``pending``; only an entirely ``succeeded`` manifest is
complete, and resume work consists of exactly the ``pending`` and ``failed`` IDs.
"""

import json
import math
import re


DEFAULT_MIN_CHARS = 8000
DEFAULT_MAX_CHARS = 12000

_SPEAKER_RE = re.compile(r"^\s*([^：:\n]+?)[：:](.*)$", re.DOTALL)
_SRT_TIME_RE = re.compile(
    r"(?P<hours>\d{2,}):(?P<minutes>\d{2}):(?P<seconds>\d{2}),(?P<millis>\d{3})"
)
_VTT_TIME_RE = re.compile(
    r"(?:(?P<hours>\d{2,}):)?(?P<minutes>\d{2}):(?P<seconds>\d{2})\.(?P<millis>\d{3})"
)


def _segment(segment_id, speaker, text, **extra):
    item = {"segment_id": segment_id, "speaker": speaker, "text": text}
    item.update(extra)
    return item


def _split_speaker(text):
    match = _SPEAKER_RE.fullmatch(text)
    if match is None:
        return "", text
    speaker = match.group(1).strip()
    body = match.group(2).strip()
    if not speaker or not body:
        raise ValueError("Speaker labels must contain both a speaker and text")
    return speaker, body


def _parse_plain(raw, source_format, expect_speaker_labels=None):
    content_lines = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or (source_format == "md" and stripped.startswith("#")):
            continue
        content_lines.append(line)

    matches = [_SPEAKER_RE.fullmatch(line) for line in content_lines]
    if expect_speaker_labels is True and not all(matches):
        raise ValueError("Speaker-labelled transcript contains unlabelled lines")
    if expect_speaker_labels is not False and any(matches):
        segments = []
        for match in matches:
            if match is None:
                raise ValueError(
                    "Speaker-labelled transcripts cannot contain unlabelled body lines"
                )
            speaker = match.group(1).strip()
            text = match.group(2).strip()
            if not speaker or not text:
                raise ValueError("Transcript lines must contain both a speaker and text")
            segments.append(
                _segment(f"{source_format}-{len(segments) + 1:04d}", speaker, text)
            )
        return segments

    body_lines = [
        line
        for line in raw.splitlines()
        if not (source_format == "md" and line.strip().startswith("#"))
    ]
    paragraphs = re.split(r"\n[ \t]*\n", "\n".join(body_lines))
    segments = []
    for paragraph in paragraphs:
        text = paragraph.strip()
        if not text:
            continue
        segments.append(
            _segment(f"{source_format}-{len(segments) + 1:04d}", "", text)
        )
    if not segments:
        raise ValueError("Transcript contains no text")
    return segments


def _timestamp_milliseconds(value, source_format):
    pattern = _SRT_TIME_RE if source_format == "srt" else _VTT_TIME_RE
    match = pattern.fullmatch(value)
    if match is None:
        raise ValueError(f"Invalid {source_format.upper()} timestamp: {value!r}")
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes"))
    seconds = int(match.group("seconds"))
    millis = int(match.group("millis"))
    if minutes > 59 or seconds > 59:
        raise ValueError(f"Invalid {source_format.upper()} timestamp: {value!r}")
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + millis


def _parse_timeline(line, source_format):
    if "-->" not in line:
        raise ValueError("Subtitle cue is missing its timeline arrow")
    start, end_and_settings = line.split("-->", 1)
    start = start.strip()
    end_and_settings = end_and_settings.strip()
    if source_format == "vtt":
        end_parts = end_and_settings.split(None, 1)
        end = end_parts[0] if end_parts else ""
    else:
        end = end_and_settings
        if len(end.split()) != 1:
            raise ValueError(f"Invalid SRT timeline: {line.strip()!r}")
    start_ms = _timestamp_milliseconds(start, source_format)
    end_ms = _timestamp_milliseconds(end, source_format)
    if end_ms < start_ms:
        raise ValueError(f"Subtitle cue ends before it starts: {line.strip()!r}")
    return start, end


def _parse_subtitles(raw, source_format):
    normalized = raw.replace("\r\n", "\n").replace("\r", "\n")
    if normalized.startswith("\ufeff"):
        normalized = normalized[1:]
    blocks = re.split(r"\n[ \t]*\n", normalized)
    segments = []
    for block in blocks:
        lines = block.split("\n")
        while lines and not lines[0].strip():
            lines.pop(0)
        if not lines:
            continue
        first = lines[0].strip()
        if source_format == "vtt":
            if first == "WEBVTT" or first.startswith(("WEBVTT ", "WEBVTT\t")):
                continue
            if (
                first == "NOTE"
                or first.startswith(("NOTE ", "NOTE\t"))
                or first in {"STYLE", "REGION"}
            ):
                continue

        timeline_index = next(
            (index for index, line in enumerate(lines) if "-->" in line), None
        )
        if timeline_index is None:
            raise ValueError(
                f"{source_format.upper()} content block is missing a timeline"
            )
        if source_format == "srt":
            if timeline_index > 1 or (timeline_index == 1 and not first.isdigit()):
                raise ValueError(
                    "SRT cue may have only one numeric sequence line before its timeline"
                )
        elif timeline_index > 1:
            raise ValueError("VTT cue may have at most one ID line before its timeline")
        start, end = _parse_timeline(lines[timeline_index], source_format)
        text = "\n".join(lines[timeline_index + 1 :]).strip()
        if not text:
            raise ValueError("Subtitle cue contains no transcript text")
        speaker, text = _split_speaker(text)
        segments.append(
            _segment(
                f"{source_format}-{len(segments) + 1:04d}",
                speaker,
                text,
                start=start,
                end=end,
            )
        )

    if not segments:
        raise ValueError(f"No valid {source_format.upper()} subtitle cues found")
    return segments


def _paragraph_text(paragraph):
    direct_text = paragraph.get("text")
    if isinstance(direct_text, str):
        if not direct_text.strip():
            raise ValueError("Tencent paragraph contains no transcript text")
        return direct_text
    if direct_text is not None:
        raise ValueError("Tencent paragraph text must be a string")
    sentences = paragraph.get("sentences")
    if not isinstance(sentences, list) or not sentences:
        raise ValueError("Tencent paragraph is missing sentence content")
    pieces = []
    for sentence in sentences:
        if not isinstance(sentence, dict) or not isinstance(sentence.get("words"), list):
            raise ValueError("Tencent sentence must contain a words array")
        for word in sentence["words"]:
            if not isinstance(word, dict) or not isinstance(word.get("text"), str):
                raise ValueError("Tencent word must contain string text")
            pieces.append(word["text"])
    text = "".join(pieces)
    if not text.strip():
        raise ValueError("Tencent paragraph contains no transcript text")
    return text


_TENCENT_CLI_TIME_RE = re.compile(
    r"^(?P<hours>\d+):(?P<minutes>\d{2}):(?P<seconds>\d{2})(?:\.(?P<fraction>\d{1,3}))?$"
)


def _tencent_time_milliseconds(value, pid):
    if isinstance(value, bool):
        raise ValueError(f"Tencent paragraph {pid!r} has invalid start/end times")
    if isinstance(value, int):
        if value < 0:
            raise ValueError(f"Tencent paragraph {pid!r} has invalid start/end times")
        return value
    if isinstance(value, float):
        if (
            not math.isfinite(value)
            or value < 0
            or math.copysign(1.0, value) < 0
        ):
            raise ValueError(f"Tencent paragraph {pid!r} has invalid start/end times")
        return value
    if not isinstance(value, str):
        raise ValueError(f"Tencent paragraph {pid!r} has invalid start/end times")
    match = _TENCENT_CLI_TIME_RE.fullmatch(value)
    if match is None:
        raise ValueError(f"Tencent paragraph {pid!r} has invalid start/end times")
    hours = int(match.group("hours"))
    minutes = int(match.group("minutes"))
    seconds = int(match.group("seconds"))
    if minutes > 59 or seconds > 59:
        raise ValueError(f"Tencent paragraph {pid!r} has invalid start/end times")
    fraction = (match.group("fraction") or "0").ljust(3, "0")
    return (((hours * 60 + minutes) * 60) + seconds) * 1000 + int(fraction)


def _reject_tencent_json_constant(constant):
    raise ValueError(f"Invalid Tencent transcript JSON constant: {constant}")


def _parse_tencent(raw):
    try:
        payload = json.loads(raw, parse_constant=_reject_tencent_json_constant)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError(f"Invalid Tencent transcript JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("Tencent transcript JSON must be an object")

    if "ok" in payload:
        if payload.get("ok") is not True:
            raise ValueError("tmeet CLI response is not ok")
        data = payload.get("data")
        if not isinstance(data, dict):
            raise ValueError("tmeet CLI response has no data object")
        if data.get("more") is not False:
            raise ValueError("tmeet CLI response has additional transcript pages")
        minutes = data.get("minutes")
        if (
            not isinstance(minutes, dict)
            or minutes.get("is_transcripts_complete") is not True
        ):
            raise ValueError("tmeet CLI response transcript is incomplete")
        payload = data

    minutes = payload.get("minutes") if isinstance(payload.get("minutes"), dict) else {}
    for container in (payload, minutes):
        if container.get("more") is True:
            raise ValueError("Tencent transcript JSON has additional transcript pages")
        if (
            "is_transcripts_complete" in container
            and container["is_transcripts_complete"] is not True
        ):
            raise ValueError("Tencent transcript JSON is incomplete")
    paragraphs = None
    for container, key in (
        (payload, "raw_paragraphs"),
        (minutes, "raw_paragraphs"),
        (payload, "paragraphs"),
        (minutes, "paragraphs"),
    ):
        if key in container:
            paragraphs = container[key]
            break
    if paragraphs is None:
        raise ValueError("Tencent transcript JSON has no paragraphs container")
    if not isinstance(paragraphs, list) or not paragraphs:
        raise ValueError("Tencent transcript paragraphs must be a non-empty array")

    missing_ranges = object()
    ranges = missing_ranges
    for container, key in (
        (payload, "no_permission_ranges"),
        (minutes, "no_permission_ranges"),
        (payload, "denied"),
        (minutes, "denied"),
    ):
        if key in container:
            ranges = container[key]
            break
    if ranges is missing_ranges:
        ranges = []
    elif not isinstance(ranges, list):
        raise ValueError("Tencent no_permission_ranges must be an array")

    unique = {}
    for position, paragraph in enumerate(paragraphs):
        if not isinstance(paragraph, dict):
            raise ValueError("Each Tencent paragraph must be an object")
        pid = paragraph.get("pid")
        if not isinstance(pid, str) or not pid.strip():
            raise ValueError("Each Tencent paragraph must have a non-empty string pid")
        start = paragraph.get("start_time")
        end = paragraph.get("end_time")
        try:
            start = _tencent_time_milliseconds(start, pid)
            end = _tencent_time_milliseconds(end, pid)
        except ValueError:
            raise
        if end < start:
            raise ValueError(f"Tencent paragraph {pid!r} ends before it starts")
        speaker_data = paragraph.get("speaker")
        if isinstance(speaker_data, str):
            speaker = speaker_data.strip()
        elif isinstance(speaker_data, dict):
            speaker = speaker_data.get("user_name")
            if isinstance(speaker, str):
                speaker = speaker.strip()
        else:
            speaker = None
        if not isinstance(speaker, str) or not speaker:
            raise ValueError(f"Tencent paragraph {pid!r} has no speaker user_name")
        speaker = speaker.strip()
        text = _paragraph_text(paragraph)
        if pid in unique:
            if (start, end, speaker, text) != unique[pid][2:]:
                raise ValueError(f"Conflicting duplicate Tencent paragraph pid {pid!r}")
            continue
        unique[pid] = (position, paragraph, start, end, speaker, text)

    if not unique:
        raise ValueError("Tencent transcript contains no usable paragraphs")
    ordered = sorted(unique.items(), key=lambda item: (item[1][2], item[1][0]))
    segments = []
    for pid, (_, _, start, end, speaker, text) in ordered:
        segments.append(
            _segment(
                f"tencent_json-{len(segments) + 1:04d}",
                speaker,
                text,
                paragraph_pid=pid,
                start=start,
                end=end,
            )
        )
    return segments, ranges


def _validate_speaker_heading_levels(levels):
    if not isinstance(levels, (list, tuple, set)) or not levels:
        raise ValueError("speaker_heading_levels must be a non-empty list/tuple/set of ints")
    for level in levels:
        if isinstance(level, bool) or not isinstance(level, int) or not 1 <= level <= 6:
            raise ValueError("speaker_heading_levels entries must be integers in 1..6")
    return set(levels)


def _parse_md_by_speaker_headings(raw, levels):
    heading_re = re.compile(r"^[ \t]{0,3}(#{1,6})[ \t]+(.+?)[ \t]*$")
    normalized = raw.replace("\r\n", "\n").replace("\r", "\n")
    segments = []
    current_speaker = ""
    buffer = []

    def flush():
        if not buffer:
            return
        text = "\n".join(buffer).strip()
        buffer.clear()
        if text:
            segments.append(
                _segment(f"md-{len(segments) + 1:04d}", current_speaker, text)
            )

    for line in normalized.split("\n"):
        match = heading_re.match(line)
        if match is not None:
            flush()
            level = len(match.group(1))
            if level in levels:
                title = re.sub(r"[ \t]+#+[ \t]*$", "", match.group(2)).strip()
                if title:
                    current_speaker = title
            continue
        if not line.strip():
            flush()
        else:
            buffer.append(line)
    flush()
    return segments


def parse_transcript(raw, source_format, speaker_heading_levels=None, *, expect_speaker_labels=None):
    """Return ``source_text``, normalized ``segments`` and permission ranges.

    ``source_text`` is always the exact input string. Invalid, empty, or
    unparseable input raises :class:`ValueError` rather than returning no work.
    ``expect_speaker_labels=False`` (plain txt/md only) forces unlabelled
    paragraph parsing so non-dialogue notes containing ``：`` are not misread.
    """

    if not isinstance(raw, str):
        raise ValueError("Transcript input must be a string")
    if not raw.strip():
        raise ValueError("Transcript input is empty")
    if expect_speaker_labels is not None and not isinstance(expect_speaker_labels, bool):
        raise ValueError("expect_speaker_labels must be a boolean or None")
    if not isinstance(source_format, str):
        raise ValueError("source_format must be a string")
    normalized_format = source_format.strip().lower()
    aliases = {"text": "txt", "markdown": "md"}
    normalized_format = aliases.get(normalized_format, normalized_format)
    if normalized_format not in {"txt", "md", "srt", "vtt", "tencent_json"}:
        raise ValueError(f"Unsupported transcript format: {source_format!r}")

    if speaker_heading_levels is not None:
        if normalized_format != "md":
            raise ValueError("speaker_heading_levels is only valid for md format")
        levels = _validate_speaker_heading_levels(speaker_heading_levels)
    else:
        levels = None
    if expect_speaker_labels is not None and (
        normalized_format not in {"txt", "md"} or levels is not None
    ):
        raise ValueError(
            "expect_speaker_labels is only valid for plain txt/md without speaker_heading_levels"
        )

    if normalized_format in {"txt", "md"}:
        if normalized_format == "md" and levels is not None:
            segments = _parse_md_by_speaker_headings(raw, levels)
        else:
            segments = _parse_plain(
                raw, normalized_format, expect_speaker_labels=expect_speaker_labels
            )
        ranges = []
    elif normalized_format in {"srt", "vtt"}:
        segments = _parse_subtitles(raw, normalized_format)
        ranges = []
    else:
        segments, ranges = _parse_tencent(raw)
    if not segments:
        raise ValueError("Transcript parsing produced no segments")
    return {
        "source_text": raw,
        "segments": segments,
        "no_permission_ranges": ranges,
    }


def _validate_chunk_options(min_chars, max_chars, overlap_segments):
    for name, value in (("min_chars", min_chars), ("max_chars", max_chars)):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{name} must be a positive integer")
    if min_chars > max_chars:
        raise ValueError("min_chars must not exceed max_chars")
    if (
        isinstance(overlap_segments, bool)
        or not isinstance(overlap_segments, int)
        or overlap_segments < 0
    ):
        raise ValueError("overlap_segments must be a non-negative integer")


def _sentence_ends(text):
    """Return offsets just after Chinese or English sentence punctuation."""

    endings = "。！？!?"
    closers = "\"'”’』」）)]}"
    offsets = []
    index = 0
    while index < len(text):
        char = text[index]
        is_period = char == "."
        if is_period and 0 < index < len(text) - 1:
            # A decimal point is not an English sentence boundary.
            if text[index - 1].isdigit() and text[index + 1].isdigit():
                index += 1
                continue
        if char not in endings and not is_period:
            index += 1
            continue
        end = index + 1
        while end < len(text) and (text[end] in endings + "." or text[end] in closers):
            end += 1
        offsets.append(end)
        index = end
    return offsets


def _split_overlong_segment(segment, min_chars, max_chars):
    text = segment["text"]
    ends = _sentence_ends(text)
    fragments = []
    start = 0
    while len(text) - start > max_chars:
        limit = start + max_chars
        preferred = [
            end for end in ends if start + min_chars <= end <= limit
        ]
        if preferred:
            stop = preferred[-1]
        else:
            available = [end for end in ends if start < end <= limit]
            # Respect a usable sentence ending even when min_chars is only a
            # soft target. Hard splitting is the fallback, not the preference.
            stop = available[-1] if available else limit
        fragment = dict(segment)
        fragment.update(
            text=text[start:stop], start_offset=start, end_offset=stop
        )
        fragments.append(fragment)
        start = stop
    fragment = dict(segment)
    fragment.update(text=text[start:], start_offset=start, end_offset=len(text))
    fragments.append(fragment)
    return fragments


def chunk_segments(
    segments,
    min_chars=DEFAULT_MIN_CHARS,
    max_chars=DEFAULT_MAX_CHARS,
    overlap_segments=1,
):
    """Split transcript segments into bounded, losslessly reconstructable chunks.

    Complete turns are kept intact whenever their text fits ``max_chars``.
    Longer turns are split at the latest usable sentence ending, falling back to
    a hard character boundary only when no ending fits. ``min_chars`` is a
    target for long-turn splits; the final chunk and indivisible turn boundaries
    may be smaller. By default, one segment of overlap is taken from the
    preceding core chunk; pass ``overlap_segments=0`` to disable overlap.
    Overlap is included only while the resulting chunk remains within
    ``max_chars``.
    """

    _validate_chunk_options(min_chars, max_chars, overlap_segments)
    if not isinstance(segments, list) or not segments:
        raise ValueError("segments must be a non-empty list")

    parts = []
    seen_ids = set()
    for position, segment in enumerate(segments):
        if not isinstance(segment, dict):
            raise ValueError(f"Segment {position} must be an object")
        missing = {"segment_id", "speaker", "text"} - set(segment)
        if missing:
            raise ValueError(
                f"Segment {position} is missing fields: {', '.join(sorted(missing))}"
            )
        segment_id = segment["segment_id"]
        speaker = segment["speaker"]
        text = segment["text"]
        if not isinstance(segment_id, str) or not segment_id.strip():
            raise ValueError(f"Segment {position} has an invalid segment_id")
        if segment_id in seen_ids:
            raise ValueError(f"Duplicate segment_id: {segment_id!r}")
        if not isinstance(speaker, str):
            raise ValueError(f"Segment {segment_id!r} speaker must be a string")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Segment {segment_id!r} text must be a non-empty string")
        seen_ids.add(segment_id)
        if len(text) > max_chars:
            parts.extend(_split_overlong_segment(segment, min_chars, max_chars))
        else:
            parts.append(dict(segment))

    core_chunks = []
    current = []
    current_chars = 0
    for part in parts:
        part_chars = len(part["text"])
        if current and current_chars + part_chars > max_chars:
            core_chunks.append(current)
            current = []
            current_chars = 0
        current.append(part)
        current_chars += part_chars
    if current:
        core_chunks.append(current)
    if not core_chunks:
        raise ValueError("Chunking produced no chunks")

    chunks = []
    for index, core in enumerate(core_chunks):
        overlap = []
        if index and overlap_segments:
            remaining = max_chars - sum(len(item["text"]) for item in core)
            candidates = core_chunks[index - 1][-overlap_segments:]
            # Select the latest contiguous suffix that fits; never reorder or
            # manufacture identities for context repeated from an earlier chunk.
            for part in reversed(candidates):
                size = len(part["text"])
                if size > remaining:
                    break
                overlap.insert(0, part)
                remaining -= size
        included = [dict(part) for part in overlap + core]
        chunks.append(
            {
                "chunk_id": f"chunk-{index + 1:04d}",
                "text": "".join(part["text"] for part in included),
                "segment_ids": [part["segment_id"] for part in included],
                "segments": included,
            }
        )
    return chunks


def create_manifest(chunks):
    """Create a manifest whose every source chunk starts in ``pending`` state."""

    if not isinstance(chunks, list) or not chunks:
        raise ValueError("chunks must be a non-empty list")
    entries = []
    seen_ids = set()
    for position, chunk in enumerate(chunks):
        if not isinstance(chunk, dict):
            raise ValueError(f"Chunk {position} must be an object")
        missing = {"chunk_id", "text"} - set(chunk)
        if missing:
            raise ValueError(
                f"Chunk {position} is missing fields: {', '.join(sorted(missing))}"
            )
        chunk_id = chunk["chunk_id"]
        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise ValueError(f"Chunk {position} has an invalid chunk_id")
        if chunk_id in seen_ids:
            raise ValueError(f"Duplicate chunk_id: {chunk_id!r}")
        if not isinstance(chunk["text"], str) or not chunk["text"]:
            raise ValueError(f"Chunk {chunk_id!r} text must be a non-empty string")
        entry = dict(chunk)
        entry["status"] = "pending"
        entries.append(entry)
        seen_ids.add(chunk_id)
    return {"chunks": entries}


def _validated_manifest_chunks(manifest):
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    chunks = manifest.get("chunks")
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("manifest chunks must be a non-empty list")
    seen_ids = set()
    for position, chunk in enumerate(chunks):
        if not isinstance(chunk, dict):
            raise ValueError(f"Manifest chunk {position} must be an object")
        missing = {"chunk_id", "status"} - set(chunk)
        if missing:
            raise ValueError(
                "Manifest chunk "
                f"{position} is missing fields: {', '.join(sorted(missing))}"
            )
        chunk_id = chunk["chunk_id"]
        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise ValueError(f"Manifest chunk {position} has an invalid chunk_id")
        if chunk_id in seen_ids:
            raise ValueError(f"Duplicate manifest chunk_id: {chunk_id!r}")
        status = chunk["status"]
        if not isinstance(status, str):
            raise ValueError(f"Manifest chunk {chunk_id!r} status must be a string")
        if status not in {"pending", "failed", "succeeded"}:
            raise ValueError(f"Manifest chunk {chunk_id!r} has an invalid status")
        seen_ids.add(chunk_id)
    return chunks


def is_manifest_complete(manifest):
    """Return true only when every manifest chunk has succeeded."""

    chunks = _validated_manifest_chunks(manifest)
    return all(chunk["status"] == "succeeded" for chunk in chunks)


def chunks_to_resume(manifest):
    """Return IDs for exactly the pending and failed chunks, in source order."""

    chunks = _validated_manifest_chunks(manifest)
    return [
        chunk["chunk_id"]
        for chunk in chunks
        if chunk["status"] in {"pending", "failed"}
    ]
