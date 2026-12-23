"""Deterministic helpers for lightweight interview/class note workflows.

Pure standard library; reuses evidence normalization and Markdown table helpers
from :mod:`meeting_recording_notes.verify_notes`.
"""

import hashlib
import json
import pathlib
import re
import unicodedata
import uuid
from datetime import date

from .verify_notes import (
    _CODE_FENCE_RE,
    _HEADING_RE,
    _NAMED_PLACEHOLDER_RE,
    _SEGMENT_ID_RE,
    _is_table_separator,
    _normalize_evidence_text,
    _split_frontmatter,
    _table_cells,
)


_MODES = {"interview", "class"}


def _non_empty_str(value):
    return isinstance(value, str) and bool(value.strip())


def _normalize_quote_fragment(value):
    """Use the shared evidence normalizer (preserves ellipsis run lengths)."""

    return _normalize_evidence_text(value)


def _fragment_text_valid(fragment):
    return (
        isinstance(fragment, dict)
        and _non_empty_str(fragment.get("text"))
        and isinstance(fragment.get("segment_ids"), list)
        and bool(fragment.get("segment_ids"))
        and all(_non_empty_str(sid) for sid in fragment["segment_ids"])
    )


def _quote_item_valid(item):
    return (
        isinstance(item, dict)
        and _non_empty_str(item.get("quote"))
        and _non_empty_str(item.get("speaker"))
        and isinstance(item.get("fragments"), list)
        and bool(item.get("fragments"))
        and all(_fragment_text_valid(frag) for frag in item["fragments"])
    )


def _all_occurrences(haystack, needle):
    positions = []
    start = 0
    while True:
        index = haystack.find(needle, start)
        if index == -1:
            return positions
        positions.append(index)
        start = index + 1


def _fragment_intervals(nftext, orders, norm_texts, same_speaker):
    candidates = []
    if not nftext or not orders:
        return candidates

    first_order = orders[0]
    last_order = orders[-1]
    for pos in range(first_order, last_order + 1):
        for local in _all_occurrences(norm_texts[pos], nftext):
            candidates.append((pos, local, pos, local + len(nftext)))

    if same_speaker and last_order > first_order:
        group_norms = [norm_texts[pos] for pos in range(first_order, last_order + 1)]
        joined = "".join(group_norms)
        bounds = [0]
        for text in group_norms:
            bounds.append(bounds[-1] + len(text))
        for start in _all_occurrences(joined, nftext):
            end = start + len(nftext)
            start_rel = next(
                i for i in range(len(group_norms)) if bounds[i] <= start < bounds[i + 1]
            )
            end_rel = next(
                i
                for i in range(len(group_norms))
                if bounds[i] <= end - 1 < bounds[i + 1]
            )
            candidates.append(
                (
                    first_order + start_rel,
                    start - bounds[start_rel],
                    first_order + end_rel,
                    end - bounds[end_rel],
                )
            )
    return candidates


def _has_ordered_chain(candidate_lists):
    memo = {}

    def dfs(index, prev_end):
        if index == len(candidate_lists):
            return True
        key = (index, prev_end)
        if key in memo:
            return memo[key]
        for interval in candidate_lists[index]:
            start_pos = (interval[0], interval[1])
            end_pos = (interval[2], interval[3])
            if prev_end is None or prev_end <= start_pos:
                if dfs(index + 1, end_pos):
                    memo[key] = True
                    return True
        memo[key] = False
        return False

    return dfs(0, None)


def verify_quote_ledger(
    ledger, segments, speaker_aliases=None, candidate_markdown=None, source_text=None
):
    """Verify a quote ledger against segments, candidate text, and speaker rules."""

    issues = []

    def add(code):
        if code not in issues:
            issues.append(code)

    if source_text is not None and not _non_empty_str(source_text):
        add("invalid_source_text")

    aliases = speaker_aliases if isinstance(speaker_aliases, dict) else {}

    def mapped_speaker(segment):
        raw = segment["speaker"]
        if segment["segment_id"] in aliases:
            return aliases[segment["segment_id"]]
        if raw in aliases:
            return aliases[raw]
        return raw

    segments_ok = isinstance(segments, list) and bool(segments)
    by_id = {}
    position_of = {}
    norm_texts = []
    if not segments_ok:
        add("invalid_segment_schema")
    else:
        for index, segment in enumerate(segments):
            valid = (
                isinstance(segment, dict)
                and _non_empty_str(segment.get("segment_id"))
                and isinstance(segment.get("speaker"), str)
                and _non_empty_str(segment.get("text"))
                and segment["segment_id"] not in by_id
            )
            if not valid:
                add("invalid_segment_schema")
                segments_ok = False
                norm_texts.append("")
                continue
            by_id[segment["segment_id"]] = segment
            position_of[segment["segment_id"]] = index
            norm_texts.append(_normalize_quote_fragment(segment["text"]))

    candidate_body_compact = None
    candidate_body_for_scan = ""
    if candidate_markdown is not None and not isinstance(candidate_markdown, str):
        add("invalid_candidate_markdown")
    if isinstance(candidate_markdown, str):
        non_code_md = "\n".join(_mask_code_fences(candidate_markdown))
        _, cand_body, _, _, _ = _split_frontmatter(non_code_md)
        candidate_body_for_scan = cand_body
        candidate_body_compact = re.sub(r"\s+", "", cand_body)

    if not isinstance(ledger, dict) or not isinstance(ledger.get("quotes"), list):
        add("invalid_ledger_schema")
        return issues

    for item in ledger["quotes"]:
        if not _quote_item_valid(item):
            add("invalid_ledger_schema")
            continue

        fragments = item["fragments"]
        expected_display = "…".join(frag["text"].strip() for frag in fragments)
        actual_display = item["quote"].strip()
        if actual_display != expected_display:
            add("display_quote_mismatch")

        if candidate_markdown is not None and (
            candidate_body_compact is None
            or re.sub(r"\s+", "", item["quote"]) not in candidate_body_compact
        ):
            add("quote_not_in_candidate")

        for frag in fragments:
            for sid in frag["segment_ids"]:
                if sid in by_id and mapped_speaker(by_id[sid]) != item["speaker"]:
                    add("speaker_mismatch")

        if not segments_ok:
            continue

        candidate_lists = []
        for frag in fragments:
            sids = frag["segment_ids"]
            if any(sid not in by_id for sid in sids):
                add("fragment_not_found_in_declared_segments")
                candidate_lists = None
                break

            orders = [position_of[sid] for sid in sids]
            contiguous = orders == list(range(orders[0], orders[0] + len(orders)))
            if not contiguous:
                add("segment_ids_not_contiguous")

            nftext = _normalize_quote_fragment(frag["text"])
            mapped_speakers = {mapped_speaker(by_id[sid]) for sid in sids}
            intervals = []
            if contiguous:
                intervals = _fragment_intervals(
                    nftext,
                    orders,
                    norm_texts,
                    len(mapped_speakers) == 1,
                )
            if not intervals:
                add("fragment_not_found_in_declared_segments")
                candidate_lists = None
                break
            candidate_lists.append(intervals)

        if candidate_lists is not None and not _has_ordered_chain(candidate_lists):
            add("fragment_order_or_overlap")

    if candidate_markdown is not None and isinstance(candidate_markdown, str):
        ledger_quotes = [
            re.sub(r"\s+", "", item["quote"])
            for item in ledger["quotes"]
            if _quote_item_valid(item)
        ]
        found_spans = []
        for match in _CJK_DOUBLE_QUOTE_RE.finditer(candidate_body_for_scan):
            found_spans.append(match.group(1))
        for match in _CJK_CORNER_QUOTE_RE.finditer(candidate_body_for_scan):
            found_spans.append(match.group(1))
        golden_level = None
        for line in candidate_body_for_scan.splitlines():
            heading = _HEADING_LINE_RE.match(line)
            if heading is not None:
                level = len(heading.group(1))
                title = re.sub(r"^[0-9]+[.、][ \t]*", "", heading.group(2).strip())
                if golden_level is not None and level <= golden_level:
                    golden_level = None
                if golden_level is None and title.startswith("金句"):
                    golden_level = level
                continue
            if golden_level is not None:
                golden = _GOLDEN_ASCII_LINE_RE.match(line)
                if golden is not None:
                    found_spans.append(golden.group(1))
        for span in found_spans:
            compact_span = re.sub(r"\s+", "", span)
            if compact_span and not any(
                compact_span in ledger_quote for ledger_quote in ledger_quotes
            ):
                add("unlisted_quote")
                break

    return issues


def _valid_light_finding(finding):
    if not isinstance(finding, dict):
        return False
    fields = ("severity", "segment_id", "final_text", "problem", "fix")
    if any(not isinstance(finding.get(field), str) for field in fields):
        return False
    return (
        finding["severity"] in {"blocking", "nonblocking"}
        and _non_empty_str(finding["problem"])
        and _non_empty_str(finding["fix"])
    )


def _valid_quote_issue(item):
    if not isinstance(item, dict):
        return False
    fields = ("quote", "problem", "source_segment_id")
    if any(not isinstance(item.get(field), str) for field in fields):
        return False
    return _non_empty_str(item["quote"]) and _non_empty_str(item["problem"])


def validate_light_review(
    report,
    candidate_markdown,
    reviewer_id,
    forbidden_reviewer_ids,
    expected_mode,
    quote_ledger,
    source_text,
):
    """Validate lightweight review report bindings, findings, and pass gates.

    ``forbidden_reviewer_ids`` must be a sequence/collection of strings (list,
    tuple, set, or frozenset); passing ``None``, a bare string, or non-string
    elements reports ``invalid_forbidden_reviewer_ids`` and fails closed.
    """

    issues = []

    def add(code):
        if code not in issues:
            issues.append(code)

    if not isinstance(report, dict):
        return ["invalid_review_report"]
    if not isinstance(candidate_markdown, str) or not candidate_markdown.strip():
        add("invalid_candidate_markdown")
    if not isinstance(source_text, str) or not source_text.strip():
        add("invalid_source_text")
    if not isinstance(quote_ledger, dict):
        add("invalid_ledger_schema")

    required_fields = (
        "pass",
        "mode",
        "reviewer_id",
        "candidate_sha256",
        "quote_ledger_sha256",
        "source_sha256",
        "findings",
        "quote_issues",
        "summary",
    )
    for field in required_fields:
        if field not in report:
            add("missing_review_field")

    pass_value = report.get("pass")
    if not isinstance(pass_value, bool):
        add("invalid_review_field")
        pass_value = False

    mode = report.get("mode")
    if not isinstance(mode, str) or mode not in _MODES:
        add("invalid_mode")
    elif mode != expected_mode:
        add("mode_mismatch")

    if not isinstance(report.get("summary"), str) or not _non_empty_str(report.get("summary")):
        add("invalid_review_field")

    actual_reviewer = report.get("reviewer_id")
    if isinstance(forbidden_reviewer_ids, (list, tuple, set, frozenset)) and all(
        isinstance(x, str) for x in forbidden_reviewer_ids
    ):
        forbidden = set(forbidden_reviewer_ids)
    else:
        add("invalid_forbidden_reviewer_ids")
        forbidden = set()

    if not _non_empty_str(actual_reviewer):
        add("invalid_reviewer_id")
    else:
        if actual_reviewer != reviewer_id:
            add("reviewer_id_mismatch")
        if actual_reviewer in forbidden:
            add("forbidden_reviewer")

    expected_candidate_hash = (
        hashlib.sha256(candidate_markdown.encode("utf-8")).hexdigest()
        if isinstance(candidate_markdown, str)
        else None
    )
    if report.get("candidate_sha256") != expected_candidate_hash:
        add("candidate_hash_mismatch")

    try:
        canonical_ledger = json.dumps(
            quote_ledger, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        expected_ledger_hash = hashlib.sha256(
            canonical_ledger.encode("utf-8")
        ).hexdigest()
    except (TypeError, ValueError):
        expected_ledger_hash = None
    if report.get("quote_ledger_sha256") != expected_ledger_hash:
        add("quote_ledger_hash_mismatch")

    expected_source_hash = (
        hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        if isinstance(source_text, str)
        else None
    )
    if report.get("source_sha256") != expected_source_hash:
        add("source_hash_mismatch")

    findings = report.get("findings")
    if not isinstance(findings, list):
        add("invalid_review_field")
        findings = []
    for finding in findings:
        if not _valid_light_finding(finding):
            add("invalid_review_finding")
    if pass_value and any(
        isinstance(finding, dict) and finding.get("severity") == "blocking"
        for finding in findings
    ):
        add("blocking_findings_present")

    quote_issues = report.get("quote_issues")
    if not isinstance(quote_issues, list):
        add("invalid_review_field")
        quote_issues = []
    for item in quote_issues:
        if not _valid_quote_issue(item):
            add("invalid_quote_issue")
    if pass_value and quote_issues:
        add("pass_with_quote_issues")

    return issues


_CURLY_PLACEHOLDER_RE = re.compile(r"\{\{.*?\}\}")
_BRACKET_PLACEHOLDER_RE = re.compile(
    r"\[(?:\.\.\.|主题|核心概念|受访者|主标题(?:\.\.\.)?|章节(?:\.\.\.)?)\]"
)
_STANDALONE_ELLIPSIS_RE = re.compile(r"^\s*(?:……|\.\.\.)\s*$")
_CJK_DOUBLE_QUOTE_RE = re.compile(r"“([^”]+)”")
_CJK_CORNER_QUOTE_RE = re.compile(r"「([^」]+)」")
_GOLDEN_ASCII_LINE_RE = re.compile(r'^\s*[-*]\s*"([^"\n]+)"')
_HEADING_LINE_RE = re.compile(r"^\s{0,3}(#{1,6})[ \t]+(.+?)\s*$")
_UNCERTAINTY_RE = re.compile(r"【\s*[?？]\s*】|\[\s*[?？]\s*\]|［\s*[?？]\s*］|待核实|待确认|〔\s*转写存疑\s*〕")


def _mask_code_fences(markdown):
    """Replace fenced lines with empty strings, preserving line indices."""

    effective_lines = []
    fence_token = None
    for line in markdown.splitlines():
        match = _CODE_FENCE_RE.match(line)
        if fence_token is None:
            if match is not None:
                token = match.group(0).strip()
                fence_token = token[:3]
                effective_lines.append("")
            else:
                effective_lines.append(line)
        else:
            effective_lines.append("")
            if line.strip().startswith(fence_token):
                fence_token = None
    return effective_lines


def validate_light_markdown(markdown, mode, source_kind="transcript"):
    """Check lightweight interview/class Markdown for deterministic issues."""

    if not isinstance(mode, str) or mode not in _MODES:
        raise ValueError(f"Unsupported light note mode: {mode!r}")
    if source_kind not in {"transcript", "provided_notes"}:
        raise ValueError(f"Unsupported source_kind: {source_kind!r}")

    issues = []

    def add(code):
        if code not in issues:
            issues.append(code)

    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    lines = _mask_code_fences(markdown)
    non_code_text = "\n".join(lines)
    _, body, _, _, _ = _split_frontmatter(non_code_text)

    if _UNCERTAINTY_RE.search(non_code_text):
        add("uncertainty_marker")
    if "<!--" in non_code_text:
        add("html_comment")
    if (
        _CURLY_PLACEHOLDER_RE.search(non_code_text)
        or _BRACKET_PLACEHOLDER_RE.search(non_code_text)
        or "YYYY-MM-DD" in non_code_text
        or _NAMED_PLACEHOLDER_RE.search(non_code_text)
        or any(_STANDALONE_ELLIPSIS_RE.match(line) for line in non_code_text.splitlines())
    ):
        add("template_placeholder")
    if _SEGMENT_ID_RE.search(non_code_text):
        add("segment_id_leak")

    seen_sections = set()
    heading_stack = []
    for line in body.splitlines():
        match = _HEADING_RE.match(line)
        if match is None:
            continue
        level = len(match.group(1))
        title = re.sub(r"[ \t]+#+[ \t]*$", "", match.group(2)).strip()
        section = re.sub(r"\s+", " ", title).casefold()
        while heading_stack and heading_stack[-1][0] >= level:
            heading_stack.pop()
        path = tuple(parent for _, parent in heading_stack) + (section,)
        section_key = (level, path)
        if section_key in seen_sections:
            add("duplicate_section")
        seen_sections.add(section_key)
        heading_stack.append((level, section))

    index = 0
    while index + 1 < len(lines):
        header = lines[index]
        separator = lines[index + 1]
        if "|" not in header or not _is_table_separator(separator):
            index += 1
            continue
        expected_columns = len(_table_cells(header))
        if len(_table_cells(separator)) != expected_columns:
            add("table_column_mismatch")
        index += 2
        while index < len(lines) and "|" in lines[index] and lines[index].strip():
            if len(_table_cells(lines[index])) != expected_columns:
                add("table_column_mismatch")
            index += 1

    return issues


_RUN_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,32}")
_FORBIDDEN_FILENAME_CHARS_RE = re.compile(r'[/\\:*?"<>|]')
_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def create_light_run_dir(base_dir, mode, date_str, short_name, run_id=None):
    """Create a fresh run directory, refusing to overwrite existing paths."""

    if not isinstance(mode, str) or mode not in _MODES:
        raise ValueError(f"Unsupported light note mode: {mode!r}")
    if (
        not isinstance(date_str, str)
        or _ISO_DATE_RE.fullmatch(date_str) is None
        or date.fromisoformat(date_str).isoformat() != date_str
    ):
        raise ValueError(f"date_str must be a real YYYY-MM-DD date: {date_str!r}")

    if run_id is None:
        run_id = uuid.uuid4().hex[:8]
    elif not isinstance(run_id, str) or _RUN_ID_RE.fullmatch(run_id) is None:
        raise ValueError(f"Invalid run_id: {run_id!r}")

    if (
        not isinstance(short_name, str)
        or any(unicodedata.category(char) == "Cc" for char in short_name)
        or not short_name.strip()
    ):
        raise ValueError(f"Invalid short_name: {short_name!r}")

    safe_short = short_name.strip()
    safe_short = _FORBIDDEN_FILENAME_CHARS_RE.sub("_", safe_short)
    safe_short = re.sub(r"[ .]+$", lambda m: "_" * len(m.group(0)), safe_short)
    if safe_short in {"", ".", ".."}:
        raise ValueError(f"short_name is empty after cleaning: {short_name!r}")

    target = pathlib.Path(base_dir) / mode / f"{date_str}-{safe_short}-{run_id}"
    target.mkdir(parents=True, exist_ok=False)
    return target


def write_text_no_overwrite(path, content):
    """Write text with exclusive creation so an existing file is never replaced."""

    target = pathlib.Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "x", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
    return target
