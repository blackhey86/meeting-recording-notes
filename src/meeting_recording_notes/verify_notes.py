"""Deterministic evidence and final-Markdown checks for meeting notes.

The verifier checks only structure, explicit state fields, and textual evidence.
It does not infer whether a suggestion became a decision from wording alone.
"""

import copy
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re
import unicodedata


_EVIDENCE_CATEGORIES = {
    "facts",
    "decisions",
    "leadership_requests",
    "leadership_requirements",
    "action_items",
    "actions",
    "proposals",
    "open_questions",
    "uncertainties",
}
_ACTION_CATEGORIES = {"action_items", "actions"}
_NOTE_CATEGORIES = _EVIDENCE_CATEGORIES | {
    "proposals",
    "open_questions",
    "uncertainties",
}
_STATUS_FORBIDDEN_CATEGORIES = {
    "facts",
    "proposals",
    "open_questions",
    "uncertainties",
}
_UNCONFIRMED_DECISION_STATUSES = {
    "suggested",
    "proposed",
    "draft",
    "tentative",
    "unconfirmed",
}
_UNCONFIRMED_EVIDENCE_STATUSES = {"unverified", "unconfirmed"}
_ARABIC_NUMBER_RE = re.compile(
    r"(?<![0-9])[+-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?(?![0-9])"
)
_HEADING_RE = re.compile(r"^[ \t]{0,3}(#{1,6})[ \t]+(.+?)[ \t]*$")
_TABLE_SEPARATOR_CELL_RE = re.compile(r":?-{3,}:?")
_CODE_FENCE_RE = re.compile(r"^[ \t]{0,3}(?:```|~~~)", re.MULTILINE)
_TEMPLATE_PLACEHOLDER_RE = re.compile(r"{{[^{}]+}}")
_TEMPLATE_RESIDUE_RE = re.compile(
    r"<!--[\s\S]*?-->|YYYY-MM-DD|会议名称|按实际内容命名|具体行动事项"
)
_NAMED_PLACEHOLDER_RE = re.compile(
    r"待补充|待填写|待完善|(?<![A-Za-z])(?:TBD|TODO|FIXME)(?![A-Za-z])",
    re.IGNORECASE,
)
_LIST_ORDINAL_RE = re.compile(r"^[ \t]{0,12}\d+[.)](?=\s)")
_HEADING_ORDINAL_RE = re.compile(r"^([ \t]{0,3}#{1,6}[ \t]+)(\d+[.)])(?=\s)")
_DEEP_HEADING_RE = re.compile(r"^[ \t]{0,3}#{4,}[ \t]+", re.MULTILINE)
_EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u231A-\u231B\u23E9-\u23F3\u23F8-\u23FA\u2600-\u27BF\u2B50\u2B55]")
_SEGMENT_ID_RE = re.compile(
    r"segment[_ -]?id"
    r"|(?<![A-Za-z0-9_])seg-[A-Za-z0-9_-]+"
    r"|(?<![A-Za-z0-9_])(?:txt|md|srt|vtt|tencent_json)-[0-9]+\b",
    re.IGNORECASE,
)
_EVIDENCE_CARD_CATEGORIES = (
    "facts",
    "decisions",
    "proposals",
    "leadership_requirements",
    "actions",
    "open_questions",
    "uncertainties",
)
_FORMAL_ITEM_FIELDS = ("id", "text", "segment_ids", "quote", "evidence_status")


def _schema_issue(issue_type, path, **details):
    issue = {"type": issue_type, "path": path}
    issue.update(details)
    return issue


def validate_evidence_card(card, chunk_id=None):
    """Return structural issues that prevent a chunk entering ``succeeded``."""

    if not isinstance(card, dict):
        return [_schema_issue("invalid_card_schema", "$")]
    issues = []
    required_top_level = ("chunk_id", "topic", "unit_or_speaker") + _EVIDENCE_CARD_CATEGORIES
    for field in required_top_level:
        if field not in card:
            issues.append(_schema_issue("missing_required_field", field))

    if "chunk_id" in card:
        if not isinstance(card["chunk_id"], str) or not card["chunk_id"].strip():
            issues.append(_schema_issue("invalid_field_type", "chunk_id"))
        elif chunk_id is not None and card["chunk_id"] != chunk_id:
            issues.append(_schema_issue("chunk_id_mismatch", "chunk_id"))
    for field in ("topic", "unit_or_speaker"):
        if field in card and not isinstance(card[field], str):
            issues.append(_schema_issue("invalid_field_type", field))

    seen_item_ids = set()
    for category in _EVIDENCE_CARD_CATEGORIES:
        if category not in card:
            continue
        entries = card[category]
        if not isinstance(entries, list):
            issues.append(_schema_issue("invalid_category_container", category))
            continue
        for index, item in enumerate(entries):
            path = f"{category}[{index}]"
            if not isinstance(item, dict):
                issues.append(_schema_issue("invalid_item_schema", path))
                continue
            for field in _FORMAL_ITEM_FIELDS:
                if field not in item:
                    issues.append(_schema_issue("missing_item_field", f"{path}.{field}"))
            if category in _STATUS_FORBIDDEN_CATEGORIES and "status" in item:
                issues.append(_schema_issue("unexpected_status", f"{path}.status"))
            if "id" in item and (not isinstance(item["id"], str) or not item["id"].strip()):
                issues.append(_schema_issue("invalid_field_type", f"{path}.id"))
            elif isinstance(item.get("id"), str):
                if item["id"] in seen_item_ids:
                    issues.append(_schema_issue("duplicate_item_id", f"{path}.id"))
                seen_item_ids.add(item["id"])
            if "text" in item and (
                not isinstance(item["text"], str) or not item["text"].strip()
            ):
                issues.append(_schema_issue("invalid_field_type", f"{path}.text"))
            if "segment_ids" in item and (
                not isinstance(item["segment_ids"], list)
                or not item["segment_ids"]
                or any(not isinstance(value, str) or not value.strip() for value in item["segment_ids"])
            ):
                issues.append(_schema_issue("invalid_field_type", f"{path}.segment_ids"))
            if "quote" in item and (
                not isinstance(item["quote"], str) or not item["quote"].strip()
            ):
                issues.append(_schema_issue("invalid_field_type", f"{path}.quote"))
            if "evidence_status" in item and (
                not isinstance(item["evidence_status"], str)
                or item["evidence_status"] not in {"pending", "verified"}
            ):
                issues.append(
                    _schema_issue("invalid_evidence_status", f"{path}.evidence_status")
                )

            if category in {"decisions", "leadership_requirements", "actions"}:
                if "status" not in item:
                    issues.append(_schema_issue("missing_item_field", f"{path}.status"))
                else:
                    allowed = {"decided", "superseded"} if category == "decisions" else {"active"}
                    if not isinstance(item["status"], str) or item["status"] not in allowed:
                        issues.append(_schema_issue("invalid_status", f"{path}.status"))
            if category == "decisions" and item.get("status") == "superseded":
                if not isinstance(item.get("superseded_by"), str) or not item.get(
                    "superseded_by"
                ).strip():
                    issues.append(
                        _schema_issue("invalid_superseded_by", f"{path}.superseded_by")
                    )
            if category == "actions":
                for field in ("owner", "due", "dependency"):
                    if field not in item:
                        issues.append(_schema_issue("missing_item_field", f"{path}.{field}"))
                    elif not isinstance(item[field], str):
                        issues.append(_schema_issue("invalid_field_type", f"{path}.{field}"))
    return issues


def _is_empty_evidence_card(card):
    return isinstance(card, dict) and all(
        isinstance(card.get(category), list) and not card[category]
        for category in _EVIDENCE_CARD_CATEGORIES
    )


def validate_independent_review(
    report,
    candidate_markdown,
    manifest,
    evidence_cards,
    all_anomalies,
    reviewer_id,
    forbidden_reviewer_ids=(),
    *,
    expected_source_sha256=None,
):
    """Validate independent-review identity, coverage, and artifact bindings."""

    if not isinstance(report, dict):
        return [_schema_issue("invalid_review_report", "$")]
    issues = []
    if expected_source_sha256 is not None:
        if (
            not isinstance(expected_source_sha256, str)
            or not expected_source_sha256.strip()
        ):
            issues.append(
                _schema_issue("invalid_expected_source_sha256", "expected_source_sha256")
            )
        elif report.get("source_sha256") != expected_source_sha256:
            issues.append(_schema_issue("source_hash_mismatch", "source_sha256"))
    required = (
        "pass",
        "findings",
        "missing_topics",
        "checked_program_anomalies",
        "summary",
        "reviewer_id",
        "candidate_sha256",
        "chunk_reviews",
        "anomaly_dispositions",
    )
    for field in required:
        if field not in report:
            issues.append(_schema_issue("missing_review_field", field))

    actual_reviewer = report.get("reviewer_id")
    if (
        not isinstance(actual_reviewer, str)
        or not actual_reviewer.strip()
        or not isinstance(reviewer_id, str)
        or not reviewer_id.strip()
    ):
        issues.append(_schema_issue("invalid_reviewer_id", "reviewer_id"))
    if actual_reviewer is not None and actual_reviewer != reviewer_id:
        issues.append(_schema_issue("reviewer_id_mismatch", "reviewer_id"))
    if (
        not isinstance(forbidden_reviewer_ids, (list, tuple, set, frozenset))
        or any(not isinstance(x, str) for x in forbidden_reviewer_ids)
    ):
        issues.append(
            _schema_issue("invalid_forbidden_reviewer_ids", "forbidden_reviewer_ids")
        )
        forbidden = set()
    else:
        forbidden = set(forbidden_reviewer_ids)
    if (
        isinstance(actual_reviewer, str) and actual_reviewer in forbidden
    ) or (isinstance(reviewer_id, str) and reviewer_id in forbidden):
        issues.append(_schema_issue("forbidden_reviewer", "reviewer_id"))

    if "candidate_sha256" in report:
        if not isinstance(candidate_markdown, str):
            issues.append(_schema_issue("invalid_candidate", "candidate_markdown"))
        else:
            expected_hash = hashlib.sha256(candidate_markdown.encode("utf-8")).hexdigest()
            if report["candidate_sha256"] != expected_hash:
                issues.append(
                    _schema_issue("candidate_hash_mismatch", "candidate_sha256")
                )
    if "checked_program_anomalies" in report and report[
        "checked_program_anomalies"
    ] is not True:
        issues.append(
            _schema_issue("program_anomalies_unchecked", "checked_program_anomalies")
        )
    if "pass" in report and not isinstance(report["pass"], bool):
        issues.append(_schema_issue("invalid_review_field", "pass"))
    if "summary" in report and (
        not isinstance(report["summary"], str) or not report["summary"].strip()
    ):
        issues.append(_schema_issue("invalid_review_field", "summary"))

    missing_topics = report.get("missing_topics", [])
    if not isinstance(missing_topics, list) or any(
        not isinstance(topic, str) or not topic.strip() for topic in missing_topics
    ):
        issues.append(_schema_issue("invalid_review_field", "missing_topics"))
        missing_topics = []
    if report.get("pass") is True and missing_topics:
        issues.append(_schema_issue("missing_topics_present", "missing_topics"))

    findings = report.get("findings", [])
    if not isinstance(findings, list):
        issues.append(_schema_issue("invalid_review_field", "findings"))
        findings = []
    finding_fields = ("severity", "segment_id", "final_text", "problem", "fix")
    for index, finding in enumerate(findings):
        if not isinstance(finding, dict) or any(
            not isinstance(finding.get(field), str) for field in finding_fields
        ) or finding.get("severity") not in {"blocking", "nonblocking"}:
            issues.append(
                _schema_issue("invalid_review_finding", f"findings[{index}]")
            )
    if report.get("pass") is True and any(
        isinstance(finding, dict) and finding.get("severity") == "blocking"
        for finding in findings
    ):
        issues.append(_schema_issue("blocking_findings_present", "findings"))

    chunks = manifest.get("chunks") if isinstance(manifest, dict) else None
    if not isinstance(chunks, list) or not chunks:
        issues.append(_schema_issue("manifest_incomplete", "manifest.chunks"))
        chunks = []
    chunk_ids = []
    seen_chunk_ids = set()
    for index, chunk in enumerate(chunks):
        if not isinstance(chunk, dict) or not isinstance(chunk.get("chunk_id"), str):
            issues.append(_schema_issue("invalid_manifest_chunk", f"chunks[{index}]"))
            continue
        chunk_id = chunk["chunk_id"]
        chunk_ids.append(chunk_id)
        if chunk_id in seen_chunk_ids:
            issues.append(
                _schema_issue(
                    "duplicate_manifest_chunk_id", f"chunks[{index}].chunk_id"
                )
            )
        seen_chunk_ids.add(chunk_id)
        if chunk.get("status") != "succeeded":
            issues.append(_schema_issue("manifest_incomplete", f"chunks[{index}].status"))

    cards_by_id = {}
    if isinstance(evidence_cards, list):
        for index, card in enumerate(evidence_cards):
            if not isinstance(card, dict):
                issues.append(_schema_issue("invalid_evidence_card", f"evidence_cards[{index}]"))
                continue
            card_issues = validate_evidence_card(card)
            if card_issues:
                issues.append(_schema_issue("invalid_evidence_card", f"evidence_cards[{index}]"))
            card_id = card.get("chunk_id")
            if isinstance(card_id, str):
                cards_by_id[card_id] = card
    else:
        issues.append(_schema_issue("invalid_evidence_cards", "evidence_cards"))

    reviews = report.get("chunk_reviews", [])
    if not isinstance(reviews, list):
        issues.append(_schema_issue("invalid_review_field", "chunk_reviews"))
        reviews = []
    reviews_by_id = {}
    for index, review in enumerate(reviews):
        if not isinstance(review, dict) or not isinstance(review.get("chunk_id"), str):
            issues.append(_schema_issue("invalid_chunk_review", f"chunk_reviews[{index}]"))
            continue
        chunk_id = review["chunk_id"]
        if chunk_id in reviews_by_id:
            issues.append(_schema_issue("duplicate_chunk_review", chunk_id))
        reviews_by_id[chunk_id] = review
    for chunk_id in chunk_ids:
        review = reviews_by_id.get(chunk_id)
        if review is None:
            issues.append(_schema_issue("missing_chunk_review", chunk_id))
            continue
        if review.get("reviewed") is not True:
            issues.append(_schema_issue("unreviewed_chunk", chunk_id))
        if review.get("status") != "reviewed":
            issues.append(_schema_issue("invalid_chunk_review_status", chunk_id))
        card = cards_by_id.get(chunk_id)
        if card is None:
            issues.append(_schema_issue("missing_evidence_card", chunk_id))
        elif _is_empty_evidence_card(card) and review.get("empty_evidence_confirmed") is not True:
            issues.append(_schema_issue("empty_evidence_not_confirmed", chunk_id))
    for reviewed_id in reviews_by_id:
        if reviewed_id not in chunk_ids:
            issues.append(_schema_issue("unexpected_chunk_review", reviewed_id))

    if not isinstance(all_anomalies, list):
        issues.append(_schema_issue("invalid_program_anomalies", "all_anomalies"))
        anomalies = []
    else:
        anomalies = all_anomalies
    anomaly_ids = []
    for index, anomaly in enumerate(anomalies):
        if not isinstance(anomaly, dict) or not isinstance(anomaly.get("anomaly_id"), str):
            issues.append(_schema_issue("invalid_program_anomaly", f"all_anomalies[{index}]"))
            continue
        anomaly_ids.append(anomaly["anomaly_id"])

    raw_dispositions = report.get("anomaly_dispositions", [])
    disposition_items = []
    if isinstance(raw_dispositions, dict):
        for anomaly_id, value in raw_dispositions.items():
            if isinstance(value, dict):
                disposition = value.get("disposition", value.get("status"))
            else:
                disposition = value
            reason = value.get("reason") if isinstance(value, dict) else None
            disposition_items.append((anomaly_id, disposition, reason))
    elif isinstance(raw_dispositions, list):
        for entry in raw_dispositions:
            if isinstance(entry, dict):
                disposition_items.append(
                    (
                        entry.get("anomaly_id"),
                        entry.get("disposition", entry.get("status")),
                        entry.get("reason"),
                    )
                )
    else:
        issues.append(_schema_issue("invalid_review_field", "anomaly_dispositions"))
    dispositions = {}
    for anomaly_id, disposition, reason in disposition_items:
        if isinstance(anomaly_id, str):
            dispositions[anomaly_id] = (disposition, reason)
    for anomaly_id in anomaly_ids:
        if anomaly_id not in dispositions:
            issues.append(_schema_issue("missing_anomaly_disposition", anomaly_id))
            continue
        disposition, reason = dispositions[anomaly_id]
        if not isinstance(disposition, str) or disposition not in {
            "resolved",
            "rejected",
            "accepted_deletion",
        }:
            issues.append(_schema_issue("invalid_anomaly_disposition", anomaly_id))
        if not isinstance(reason, str) or not reason.strip():
            issues.append(_schema_issue("invalid_anomaly_reason", anomaly_id))
    for anomaly_id in dispositions:
        if anomaly_id not in anomaly_ids:
            issues.append(_schema_issue("unexpected_anomaly_disposition", anomaly_id))
    return issues


def _normalize_evidence_text(value):
    """Normalize only discourse punctuation and context-dependent whitespace.

    Sentence punctuation in Chinese context is ignored so Chinese and English
    variants can match. Consecutive dot runs (from ``…``/``……`` after NFKC) are
    preserved verbatim so ellipsis length cannot silently appear or disappear.
    Punctuation adjacent to an ASCII letter or digit, plus semantic symbols
    such as ``#``, ``-``, ``+``, ``/`` and ``%``, remains significant. Whitespace
    between ASCII word characters is collapsed to one space; whitespace around
    Chinese text is removed.
    """

    if not isinstance(value, str):
        return ""
    normalized = unicodedata.normalize("NFKC", value).translate(
        str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})
    )
    discourse_punctuation = frozenset(".,，;；:：。、!?！？")
    characters = []
    for index, char in enumerate(normalized):
        if char in discourse_punctuation:
            previous = normalized[index - 1] if index else ""
            following = normalized[index + 1] if index + 1 < len(normalized) else ""
            if char == "." and (previous == "." or following == "."):
                characters.append(char)
                continue
            touches_ascii_word = any(
                neighbor and neighbor.isascii() and neighbor.isalnum()
                for neighbor in (previous, following)
            )
            if not touches_ascii_word:
                continue
        characters.append(char)

    result = []
    index = 0
    while index < len(characters):
        char = characters[index]
        if not char.isspace():
            result.append(char)
            index += 1
            continue
        following_index = index + 1
        while (
            following_index < len(characters)
            and characters[following_index].isspace()
        ):
            following_index += 1
        previous = result[-1] if result else ""
        following = characters[following_index] if following_index < len(characters) else ""
        if (
            previous
            and following
            and previous.isascii()
            and previous.isalnum()
            and following.isascii()
            and following.isalnum()
        ):
            result.append(" ")
        index = following_index
    return "".join(result)


def _match_quote_fragments(quote, ordered_items):
    """Match quote (single segment or single-…-joined fragments) in ordered segments.

    ``ordered_items`` is a list of ``(segment_id, normalized_text)`` in source order.
    Returns the list of segment IDs that actually contain the matched fragments
    (in source order, deduplicated), or ``None`` when not locatable. Same-segment
    adjacent fragments must skip at least one normalized character.
    """

    if not isinstance(quote, str):
        return None
    normalized_quote = _normalize_evidence_text(quote)
    if not normalized_quote or not any(char.isalnum() for char in normalized_quote):
        return None
    parts = re.split(r"(?<!…)…(?!…)", quote)
    if len(parts) < 2:
        for segment_id, norm_text in ordered_items:
            if normalized_quote in norm_text:
                return [segment_id]
        return None

    fragments_norm = []
    for part in parts:
        nf = _normalize_evidence_text(part)
        if not nf or not any(char.isalnum() for char in nf):
            return None
        fragments_norm.append(nf)

    seg_idx = 0
    prev_seg_idx = -1
    prev_end = 0
    hit_ids = set()
    for fn in fragments_norm:
        matched = False
        for j in range(seg_idx, len(ordered_items)):
            start_at = prev_end if j == seg_idx else 0
            pos = ordered_items[j][1].find(fn, start_at)
            while pos != -1 and j == prev_seg_idx and pos == prev_end:
                pos = ordered_items[j][1].find(fn, pos + 1)
            if pos != -1:
                seg_idx = j
                prev_seg_idx = j
                prev_end = pos + len(fn)
                hit_ids.add(ordered_items[j][0])
                matched = True
                break
        if not matched:
            return None
    return [sid for sid, _ in ordered_items if sid in hit_ids]


def locate_quote(quote, segments, *, allow_multi_fragment=False):
    """Return source segment IDs containing ``quote`` after normalization.

    By default matching is confined to individual segments so legacy callers
    keep single-segment semantics. Pass ``allow_multi_fragment=True`` to locate
    verbatim fragments joined by a single ``…`` across the supplied segments in
    source order without overlap (returning the matched segment IDs). Empty or
    punctuation-only quotes never match.
    """

    if not isinstance(segments, list):
        return []
    if allow_multi_fragment:
        ordered_items = []
        for segment in segments:
            if not isinstance(segment, dict):
                continue
            segment_id = segment.get("segment_id")
            text = segment.get("text")
            if isinstance(segment_id, str) and segment_id and isinstance(text, str):
                ordered_items.append((segment_id, _normalize_evidence_text(text)))
        matched = _match_quote_fragments(quote, ordered_items)
        if matched is None:
            return []
        result = []
        for sid in matched:
            if sid not in result:
                result.append(sid)
        return result

    normalized_quote = _normalize_evidence_text(quote)
    if not normalized_quote or not any(char.isalnum() for char in normalized_quote):
        return []
    matches = []
    seen = set()
    for segment in segments:
        if not isinstance(segment, dict):
            continue
        segment_id = segment.get("segment_id")
        if not isinstance(segment_id, str) or not segment_id or segment_id in seen:
            continue
        if normalized_quote in _normalize_evidence_text(segment.get("text")):
            matches.append(segment_id)
            seen.add(segment_id)
    return matches


def _segment_ids(item):
    """Read plural ``segment_ids`` (preferred) or singular fixture ``segment_id``."""

    values = []
    if "segment_ids" in item:
        raw = item.get("segment_ids")
        if isinstance(raw, (list, tuple)):
            values.extend(raw)
        elif raw is not None:
            values.append(raw)
    elif "segment_id" in item:
        values.append(item.get("segment_id"))
    result = []
    for value in values:
        if isinstance(value, str):
            value = value.strip()
        if value not in result:
            result.append(value)
    return result


def _safe_identifier(value):
    return value if isinstance(value, str) else None


def _anomaly(anomaly_type, category, item, **details):
    anomaly = {
        "type": anomaly_type,
        "category": category,
        "item_id": _safe_identifier(item.get("id")),
    }
    for key, value in details.items():
        if key in {"item_id", "segment_id"}:
            value = _safe_identifier(value)
        anomaly[key] = value
    return anomaly


def _supersession_states(decisions, anomalies):
    """Return normally superseded and invalid, fail-closed object identities."""

    if not isinstance(decisions, list):
        return set(), set()
    decisions_by_id = {
        item.get("id"): item
        for item in decisions
        if isinstance(item, dict)
        and isinstance(item.get("id"), str)
        and item.get("id").strip()
    }
    valid = set()
    invalid = set()
    for item in decisions:
        if not isinstance(item, dict):
            continue
        status = item.get("status")
        has_link = "superseded_by" in item
        if status != "superseded" and not has_link:
            continue
        chain_valid = has_link
        current = item
        visited = set()
        while chain_valid:
            identity = id(current)
            if identity in visited:
                chain_valid = False
                break
            visited.add(identity)
            if "superseded_by" not in current:
                break
            replacement = current.get("superseded_by")
            if not isinstance(replacement, str) or not replacement.strip():
                chain_valid = False
                break
            target = decisions_by_id.get(replacement.strip())
            if target is None or target is current:
                chain_valid = False
                break
            current = target
        if status == "superseded" and chain_valid:
            valid.add(id(item))
        else:
            invalid.add(id(item))
            anomalies.append(_anomaly("invalid_superseded_by", "decisions", item))
    return valid, invalid


def _is_unconfirmed_decision(item):
    status = item.get("status")
    evidence_status = item.get("evidence_status")
    return (
        isinstance(status, str)
        and status.strip().lower() in _UNCONFIRMED_DECISION_STATUSES
    ) or (
        isinstance(evidence_status, str)
        and evidence_status.strip().lower() in _UNCONFIRMED_EVIDENCE_STATUSES
    )


def _decimal_numbers(text):
    numbers = set()
    if not isinstance(text, str):
        return numbers
    normalized = unicodedata.normalize("NFKC", text)
    for token in _ARABIC_NUMBER_RE.findall(normalized):
        try:
            numbers.add(Decimal(token.replace(",", "")))
        except InvalidOperation:
            continue
    return numbers


def _unexpected_numbers(text, source_numbers):
    if not isinstance(text, str):
        return []
    normalized_text = unicodedata.normalize("NFKC", text)
    unexpected = []
    for token in _ARABIC_NUMBER_RE.findall(normalized_text):
        try:
            number = Decimal(token.replace(",", ""))
        except InvalidOperation:
            unexpected.append(token)
            continue
        if number not in source_numbers and token not in unexpected:
            unexpected.append(token)
    return sorted(unexpected)


def _validate_item_evidence(
    item, category, segments_by_id, source_metadata, anomalies
):
    """Return the cited segments for valid evidence, or ``None`` on failure."""

    cited_ids = _segment_ids(item)
    if not cited_ids:
        anomalies.append(_anomaly("missing_segment_id", category, item))
        return None
    unknown_ids = [
        segment_id
        for segment_id in cited_ids
        if not isinstance(segment_id, str) or segment_id not in segments_by_id
    ]
    if unknown_ids:
        for segment_id in unknown_ids:
            anomalies.append(
                _anomaly(
                    "unknown_segment_id",
                    category,
                    item,
                    segment_id=segment_id,
                )
            )
        return None

    quote = item.get("quote")
    normalized_quote = _normalize_evidence_text(quote)
    if not normalized_quote or not any(char.isalnum() for char in normalized_quote):
        anomalies.append(_anomaly("missing_quote", category, item))
        return None

    cited_id_set = set(cited_ids)
    ordered_items = [
        (segment_id, source_metadata[segment_id]["normalized_text"])
        for segment_id in segments_by_id
        if segment_id in cited_id_set
    ]
    matched_ids = _match_quote_fragments(quote, ordered_items)
    if matched_ids:
        return [segments_by_id[segment_id] for segment_id in matched_ids]

    anomalies.append(
        _anomaly("quote_not_found", category, item, segment_ids=list(cited_ids))
    )
    return None


def _clear_unsupported_action_fields(
    item, cited_segments, category, source_metadata, anomalies
):
    normalized_segments = [
        source_metadata[segment["segment_id"]]["normalized_text"]
        for segment in cited_segments
    ]
    for field, anomaly_type in (
        ("owner", "unsupported_owner"),
        ("due", "unsupported_due"),
        ("dependency", "unsupported_dependency"),
    ):
        value = item.get(field)
        if value is None:
            item[field] = ""
            continue
        if isinstance(value, str):
            normalized_value = _normalize_evidence_text(value)
            if not normalized_value or all(
                unicodedata.category(char).startswith("P")
                for char in normalized_value
            ):
                item[field] = ""
                continue
        else:
            normalized_value = ""
        supported = bool(normalized_value) and any(
            normalized_value in segment_text for segment_text in normalized_segments
        )
        if not supported:
            item[field] = ""
            anomalies.append(_anomaly(anomaly_type, category, item, field=field))


def _index_source_segments(segments, anomalies):
    """Index only structurally valid, uniquely identified source segments."""

    segments_by_id = {}
    invalid_ids = set()
    for position, segment in enumerate(segments):
        segment_id = segment.get("segment_id") if isinstance(segment, dict) else None
        safe_segment_id = segment_id if isinstance(segment_id, str) else None
        valid = (
            isinstance(segment, dict)
            and isinstance(segment_id, str)
            and bool(segment_id.strip())
            and isinstance(segment.get("speaker"), str)
            and isinstance(segment.get("text"), str)
            and bool(segment.get("text").strip())
        )
        duplicate = valid and segment_id.strip() in segments_by_id
        clean_id = segment_id.strip() if isinstance(segment_id, str) else None
        if valid and not duplicate and clean_id not in invalid_ids:
            segments_by_id[clean_id] = dict(segment, segment_id=clean_id)
            continue
        anomalies.append(
            {
                "type": "invalid_segment",
                "category": "source",
                "segment_id": safe_segment_id,
                "position": position,
            }
        )
        if clean_id is not None:
            invalid_ids.add(clean_id)
            segments_by_id.pop(clean_id, None)
    source_metadata = {
        segment_id: {
            "normalized_text": _normalize_evidence_text(segment["text"]),
            "numbers": _decimal_numbers(segment["text"]),
        }
        for segment_id, segment in segments_by_id.items()
    }
    return segments_by_id, source_metadata


def _item_schema_issues(item, category):
    """Return missing or structurally invalid fields for a formal note item."""

    fields = []
    for field in _FORMAL_ITEM_FIELDS:
        if field == "segment_ids":
            if "segment_ids" not in item and "segment_id" not in item:
                fields.append(field)
        elif field not in item:
            fields.append(field)
    if category in {"decisions", "leadership_requests", "leadership_requirements"} | _ACTION_CATEGORIES:
        if "status" not in item:
            fields.append("status")
    if category in _ACTION_CATEGORIES:
        for field in ("owner", "due", "dependency"):
            if field not in item:
                fields.append(field)

    if "id" in item and (not isinstance(item["id"], str) or not item["id"].strip()):
        fields.append("id")
    if "text" in item and (not isinstance(item["text"], str) or not item["text"].strip()):
        fields.append("text")
    if "segment_ids" in item and (
        not isinstance(item["segment_ids"], list)
        or not item["segment_ids"]
        or any(not isinstance(value, str) or not value.strip() for value in item["segment_ids"])
    ):
        fields.append("segment_ids")
    if "segment_id" in item and (
        not isinstance(item["segment_id"], str) or not item["segment_id"].strip()
    ):
        fields.append("segment_id")
    if "quote" in item and not isinstance(item["quote"], str):
        fields.append("quote")
    if "evidence_status" in item and not isinstance(item["evidence_status"], str):
        fields.append("evidence_status")
    if "status" in item and not isinstance(item["status"], str):
        fields.append("status")
    if category in _ACTION_CATEGORIES:
        for field in ("owner", "due", "dependency"):
            if field in item and not isinstance(item[field], str):
                fields.append(field)
    return sorted(set(fields))


def _duplicate_note_item_ids(notes):
    counts = {}
    for category in _NOTE_CATEGORIES:
        entries = notes.get(category)
        if not isinstance(entries, list):
            continue
        for item in entries:
            if not isinstance(item, dict):
                continue
            item_id = item.get("id")
            if isinstance(item_id, str) and item_id.strip():
                counts[item_id] = counts.get(item_id, 0) + 1
    return {item_id for item_id, count in counts.items() if count > 1}


def verify_notes(notes, segments):
    """Return sanitized notes and structured, deterministic anomalies.

    Decisions, leadership requirements/requests, and action items require a
    quote locatable in their cited source segments. Facts are checked by the
    same evidence rule when supplied. Explicitly superseded decisions are
    omitted before evidence validation. Unsupported action owners and dates
    are cleared without discarding an otherwise evidenced action.
    """

    if not isinstance(notes, dict):
        raise TypeError("notes must be an object")
    if not isinstance(segments, list):
        raise TypeError("segments must be a list")

    sanitized = {
        key: copy.deepcopy(value)
        for key, value in notes.items()
        if key in _NOTE_CATEGORIES
    }
    anomalies = [
        {
            "type": "invalid_notes_schema",
            "category": key,
            "item_id": None,
            "path": key,
        }
        for key in notes
        if key not in _NOTE_CATEGORIES
    ]
    duplicate_item_ids = _duplicate_note_item_ids(sanitized)
    valid_superseded, invalid_superseded = _supersession_states(
        sanitized.get("decisions"), anomalies
    )
    segments_by_id, source_metadata = _index_source_segments(segments, anomalies)

    for category, candidate_items in list(sanitized.items()):
        if not isinstance(candidate_items, list):
            anomalies.append(
                {
                    "type": "invalid_notes_schema",
                    "category": category,
                    "item_id": None,
                    "path": category,
                }
            )
            sanitized[category] = []
            continue
        retained = []
        for item in candidate_items:
            if not isinstance(item, dict):
                anomalies.append(
                    {
                        "type": "invalid_item_schema",
                        "category": category,
                        "item_id": None,
                    }
                )
                continue
            schema_fields = _item_schema_issues(item, category)
            if schema_fields:
                anomalies.append(
                    _anomaly(
                        "invalid_item_schema",
                        category,
                        item,
                        fields=schema_fields,
                    )
                )
                if {"segment_id", "segment_ids"} & set(schema_fields):
                    for segment_id in _segment_ids(item):
                        if not isinstance(segment_id, str) or segment_id not in segments_by_id:
                            anomalies.append(
                                _anomaly(
                                    "unknown_segment_id",
                                    category,
                                    item,
                                    segment_id=segment_id,
                                )
                            )
                continue

            if category in _STATUS_FORBIDDEN_CATEGORIES and "status" in item:
                anomalies.append(_anomaly("unexpected_status", category, item))
                continue
            if item.get("id") in duplicate_item_ids:
                anomalies.append(_anomaly("duplicate_item_id", category, item))
                continue

            if category == "decisions" and (
                id(item) in valid_superseded or id(item) in invalid_superseded
            ):
                continue

            cited_segments = None
            if category in _EVIDENCE_CATEGORIES:
                cited_segments = _validate_item_evidence(
                    item, category, segments_by_id, source_metadata, anomalies
                )
                if cited_segments is None:
                    continue
                evidence_numbers = set()
                for segment in cited_segments:
                    evidence_numbers.update(
                        source_metadata[segment["segment_id"]]["numbers"]
                    )
                unexpected_numbers = _unexpected_numbers(
                    item.get("text"), evidence_numbers
                )
                if unexpected_numbers:
                    anomalies.append(
                        _anomaly(
                            "unexpected_arabic_number",
                            category,
                            item,
                            numbers=unexpected_numbers,
                        )
                    )
                    continue

            invalid_state = False
            if category in _NOTE_CATEGORIES and item.get("evidence_status") not in {
                "pending",
                "verified",
            }:
                anomalies.append(_anomaly("invalid_evidence_status", category, item))
                invalid_state = True
            if category == "decisions" and item.get("status") not in {
                "decided",
                "superseded",
            }:
                anomalies.append(_anomaly("invalid_status", category, item))
                invalid_state = True
            if category in {
                "leadership_requests",
                "leadership_requirements",
            } | _ACTION_CATEGORIES and item.get("status") != "active":
                anomalies.append(_anomaly("invalid_status", category, item))
                invalid_state = True
            if (
                category == "decisions"
                and invalid_state
                and _is_unconfirmed_decision(item)
            ):
                anomalies.append(_anomaly("unconfirmed_decision", category, item))
            if invalid_state:
                continue

            if category in _ACTION_CATEGORIES:
                _clear_unsupported_action_fields(
                    item, cited_segments, category, source_metadata, anomalies
                )
            if category in _NOTE_CATEGORIES:
                item["evidence_status"] = "verified"
            retained.append(item)
        sanitized[category] = retained

    for anomaly in anomalies:
        canonical = json.dumps(
            anomaly, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        anomaly["anomaly_id"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {"notes": sanitized, "anomalies": anomalies}


def _table_cells(line):
    """Split a Markdown table row, ignoring pipes escaped by a backslash."""

    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]
    return re.split(r"(?<!\\)\|", stripped)


def _is_table_separator(line):
    return "|" in line and all(
        _TABLE_SEPARATOR_CELL_RE.fullmatch(cell.strip())
        for cell in _table_cells(line)
    )


def _split_frontmatter(markdown):
    """Return fields, body, presence, duplicate keys, and malformed structure."""

    lines = markdown.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, markdown, False, set(), False
    closing = next((index for index in range(1, len(lines)) if lines[index].strip() == "---"), None)
    if closing is None:
        return {}, markdown, False, set(), False
    fields = {}
    list_values = {}
    duplicate_fields = set()
    malformed = False
    current_key = None
    for line in lines[1:closing]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("-") and current_key:
            list_values.setdefault(current_key, []).append(
                stripped[1:].strip().strip("\"'")
            )
            continue
        if ":" not in line:
            malformed = True
            continue
        key, value = line.split(":", 1)
        current_key = key.strip()
        if current_key not in {"title", "date", "tags", "source", "source_url"}:
            malformed = True
        if current_key in fields or current_key in list_values:
            duplicate_fields.add(current_key)
        fields[current_key] = value.strip().strip("\"'")
    for key, values in list_values.items():
        fields[key] = values
    return fields, "\n".join(lines[closing + 1 :]), True, duplicate_fields, malformed


def _structured_final_values(text):
    """Extract canonical dates/document numbers and their source spans."""

    if not isinstance(text, str):
        return set(), set(), [], []
    text = unicodedata.normalize("NFKC", text)
    dates = set()
    documents = set()
    spans = []
    invalid_dates = []
    patterns = (
        re.compile(r"(?<![0-9])([0-9]{4})年([0-9]{1,2})月([0-9]{1,2})日"),
        re.compile(r"(?<![0-9])([0-9]{4})-([0-9]{1,2})-([0-9]{1,2})(?![0-9])"),
    )
    for pattern in patterns:
        for match in pattern.finditer(text):
            spans.append(match.span())
            try:
                dates.add(date(*(int(value) for value in match.groups())))
            except ValueError:
                invalid_dates.append(match.group(0))
    for match in re.finditer(r"〔([0-9]{1,4})〕([0-9]+)号", text):
        documents.add((int(match.group(1)), int(match.group(2))))
        spans.append(match.span())
    return dates, documents, spans, invalid_dates


def _metadata_text_values(value):
    if isinstance(value, dict):
        for nested in value.values():
            yield from _metadata_text_values(nested)
    elif isinstance(value, (list, tuple)):
        for nested in value:
            yield from _metadata_text_values(nested)
    elif isinstance(value, str):
        yield value
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        yield str(value)


def _metadata_source_texts(metadata):
    """Collect only authoritative metadata strings for number/date verification.

    Free-form explanation fields (e.g. ``user_raw``, ``unanswered``, URL query
    strings, unknown metadata keys) are excluded so negated or unconfirmed
    numbers cannot leak into the allowlist.
    """

    if not isinstance(metadata, dict):
        return []
    values = []
    for key in ("meeting_name", "title", "date", "source"):
        if isinstance(metadata.get(key), str):
            values.append(metadata[key])
    date_resolution = metadata.get("date_resolution")
    if isinstance(date_resolution, dict):
        for value in date_resolution.values():
            if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
                values.append(value.strip())

    def collect_confirmed(node):
        if isinstance(node, dict):
            confirmed = node.get("confirmed_value")
            if isinstance(confirmed, str) and confirmed.strip():
                values.append(confirmed)
            elif isinstance(confirmed, list):
                values.extend(v for v in confirmed if isinstance(v, str) and v.strip())
            for child in node.values():
                collect_confirmed(child)
        elif isinstance(node, list):
            for child in node:
                collect_confirmed(child)

    collect_confirmed(metadata.get("user_adjudication"))
    return values


def _chinese_ordinals(count):
    digits = "零一二三四五六七八九"
    result = []
    for n in range(1, count + 1):
        if n < 10:
            text = digits[n]
        elif n == 10:
            text = "十"
        elif n < 20:
            text = "十" + digits[n % 10]
        else:
            text = digits[n // 10] + "十" + (digits[n % 10] if n % 10 else "")
        result.append(text)
    return result


def _frontmatter_tags(value):
    if isinstance(value, list):
        return {str(item).strip() for item in value}
    if not isinstance(value, str):
        return set()
    stripped = value.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        return {
            item.strip().strip("\"'")
            for item in stripped[1:-1].split(",")
            if item.strip()
        }
    return {stripped.strip("\"'")} if stripped else set()


def validate_markdown(
    markdown,
    segments=None,
    metadata=None,
    require_frontmatter=False,
    required_tags=("学习笔记", "综合"),
    allowed_sources=("腾讯会议云录制", "本地音频", "录音逐字稿"),
    file_name=None,
    *,
    strict_style=False,
    allow_dash=False,
):
    """Return stable issue-type strings for unsafe final Markdown.

    ``required_tags`` and ``allowed_sources`` configure the optional
    frontmatter profile. Pass ``required_tags=()`` or ``allowed_sources=None``
    to disable the corresponding fixed vocabulary check. ``file_name`` enables
    the ``YYYY-MM-DD meeting_name.md`` filename consistency check under
    ``require_frontmatter``. ``strict_style`` is opt-in and checks prose style;
    ``allow_dash=True`` exempts dashes when ``strict_style`` is enabled.
    """

    if not isinstance(markdown, str) or not markdown.strip():
        return ["empty_final"]

    issues = []

    def add(issue_type):
        if issue_type not in issues:
            issues.append(issue_type)

    if require_frontmatter and any(
        unicodedata.category(character) == "Cc" and character not in "\n\r\t"
        for character in markdown
    ):
        add("meeting_name_mismatch")

    (
        frontmatter,
        body,
        has_frontmatter,
        duplicate_frontmatter_fields,
        malformed_frontmatter,
    ) = _split_frontmatter(markdown)
    if malformed_frontmatter:
        add("meeting_name_mismatch")
    if require_frontmatter:
        if duplicate_frontmatter_fields:
            add("duplicate_frontmatter_field")
        if not has_frontmatter:
            add("missing_frontmatter")
        else:
            for field in ("title", "date", "tags", "source", "source_url"):
                if field not in frontmatter:
                    add("missing_frontmatter_field")
            if "title" in frontmatter and not str(frontmatter["title"]).strip():
                add("missing_frontmatter_field")
            raw_date = frontmatter.get("date")
            if raw_date is not None:
                try:
                    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(raw_date)):
                        raise ValueError
                    date.fromisoformat(str(raw_date))
                except ValueError:
                    add("invalid_date")
            if "tags" in frontmatter and not set(required_tags).issubset(
                _frontmatter_tags(frontmatter["tags"])
            ):
                add("invalid_tags")
            if (
                allowed_sources is not None
                and "source" in frontmatter
                and frontmatter["source"] not in allowed_sources
            ):
                add("invalid_source")
            if isinstance(metadata, dict):
                for field in ("title", "date", "source", "source_url"):
                    if field not in metadata or field not in frontmatter:
                        continue
                    expected_value = metadata[field]
                    if isinstance(expected_value, date):
                        expected_value = expected_value.isoformat()
                    if frontmatter[field] != expected_value:
                        add("frontmatter_metadata_mismatch")
                if "meeting_name" in metadata and "title" in frontmatter:
                    if frontmatter["title"] != metadata["meeting_name"]:
                        add("frontmatter_metadata_mismatch")

    if require_frontmatter and has_frontmatter:
        meeting_title = str(frontmatter.get("title", ""))
        heading_titles = []
        agenda_titles = []
        meeting_info_sections = 0
        in_meeting_info = False
        for line in body.splitlines():
            heading = _HEADING_RE.match(line)
            if heading is not None:
                level = len(heading.group(1))
                heading_title = re.sub(
                    r"[ \t]+#+[ \t]*$", "", heading.group(2)
                ).strip()
                if level == 1:
                    heading_titles.append(heading_title)
                if level <= 2:
                    in_meeting_info = level == 2 and heading_title == "会议信息"
                    if in_meeting_info:
                        meeting_info_sections += 1
            agenda = re.match(r"^\s*[-*]\s*议题\s*[：:]\s*(.*?)\s*$", line)
            if agenda is not None and in_meeting_info:
                agenda_titles.append(agenda.group(1).strip())
        if (
            not meeting_title
            or meeting_title != meeting_title.strip()
            or any(
                unicodedata.category(character) == "Cc" for character in meeting_title
            )
            or meeting_info_sections != 1
            or len(heading_titles) != 1
            or len(agenda_titles) != 1
            or heading_titles[0] != meeting_title
            or agenda_titles[0] != meeting_title
        ):
            add("meeting_name_mismatch")
        if file_name is not None:
            if (
                not isinstance(file_name, str)
                or not file_name.strip()
                or any(
                    unicodedata.category(character) == "Cc" for character in file_name
                )
            ):
                add("meeting_name_mismatch")
            else:
                basename = re.split(r"[/\\]", file_name)[-1]
                safe_title = "".join(
                    "_" if unicodedata.category(character) == "Cc" else character
                    for character in meeting_title
                )
                safe_title = re.sub(r'[/\\:*?"<>|]', "_", safe_title)
                safe_title = re.sub(
                    r"[ .]+$", lambda match: "_" * len(match.group(0)), safe_title
                )
                expected_name = f"{frontmatter.get('date', '')} {safe_title}.md"
                if basename != expected_name:
                    add("meeting_name_mismatch")

    if _CODE_FENCE_RE.search(markdown):
        add("code_fence")
    if _NAMED_PLACEHOLDER_RE.search(markdown) or _TEMPLATE_PLACEHOLDER_RE.search(
        markdown
    ):
        add("placeholder")
    if _TEMPLATE_RESIDUE_RE.search(markdown):
        add("template_residue")
    if _SEGMENT_ID_RE.search(markdown):
        add("segment_id_leak")
    if segments is not None and not isinstance(segments, list):
        add("invalid_segments")
        segments = None
    if segments is not None:
        source_numbers = set()
        source_dates = set()
        source_documents = set()
        source_values = []
        for segment in segments:
            if isinstance(segment, dict):
                source_values.append(segment.get("text"))
        source_values.extend(_metadata_source_texts(metadata))
        for value in source_values:
            source_numbers.update(_decimal_numbers(value))
            dates, documents, _, _ = _structured_final_values(value)
            source_dates.update(dates)
            source_documents.update(documents)
        body_dates, body_documents, structured_spans, invalid_body_dates = (
            _structured_final_values(body)
        )
        if invalid_body_dates:
            add("invalid_final_date")
        if not body_dates.issubset(source_dates):
            add("unexpected_final_date")
        if not body_documents.issubset(source_documents):
            add("unexpected_final_document_number")
        numeric_text = unicodedata.normalize("NFKC", body)
        num_lines = numeric_text.split("\n")
        masked_lines = []
        ordinal_table = False
        for idx, line in enumerate(num_lines):
            is_table_line = line.lstrip().startswith("|")
            is_new_header = (
                is_table_line
                and idx + 1 < len(num_lines)
                and _is_table_separator(num_lines[idx + 1])
            )
            if is_new_header:
                cells = _table_cells(line)
                ordinal_table = bool(cells and cells[0].strip() in {"#", "序号"})
            elif not is_table_line:
                ordinal_table = False
            if ordinal_table and not is_new_header and is_table_line:
                m_cell = re.match(r"^[ \t]*\|[ \t]*(\d+)[ \t]*\|", line)
                if m_cell and not (1900 <= int(m_cell.group(1)) <= 2099):
                    line = (
                        line[: m_cell.start(1)]
                        + " " * len(m_cell.group(1))
                        + line[m_cell.end(1):]
                    )
            line = _LIST_ORDINAL_RE.sub(lambda m: " " * len(m.group(0)), line)
            line = _HEADING_ORDINAL_RE.sub(
                lambda m: m.group(1) + " " * len(m.group(2)), line
            )
            masked_lines.append(line)
        numeric_body = list("\n".join(masked_lines))
        for start, end in structured_spans:
            numeric_body[start:end] = " " * (end - start)
        if _unexpected_numbers("".join(numeric_body), source_numbers):
            add("unexpected_final_number")

    if strict_style:
        if not allow_dash and ("—" in body or "–" in body):
            add("prohibited_dash")
        if any(marker in body for marker in ("转写名称待确认", "转写名称待核实")):
            add("transcript_doubt_marker")
        if _EMOJI_RE.search(markdown):
            add("prohibited_emoji")
        cn_sequence = []
        for line in body.splitlines():
            heading = _HEADING_RE.match(line)
            if heading is not None and len(heading.group(1)) == 2:
                raw_title = re.sub(r"[ \t]+#+[ \t]*$", "", heading.group(2)).strip()
                title = unicodedata.normalize("NFKC", raw_title)
                m_cn = re.match(r"^([一二三四五六七八九十]+)、", title)
                if m_cn:
                    cn_sequence.append(m_cn.group(1))
                stripped_title = re.sub(
                    r"^(?:[0-9]+[.、)]|[一二三四五六七八九十百〇零]+[.、)]|[（(][一二三四五六七八九十百〇零]+[)）])[ \t]*",
                    "",
                    title,
                )
                if stripped_title == "待确认事项":
                    add("forbidden_section")
        if cn_sequence and cn_sequence != _chinese_ordinals(len(cn_sequence)):
            add("section_ordinal_gap")
        if _DEEP_HEADING_RE.search(body):
            add("excessive_heading_depth")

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

    lines = markdown.splitlines()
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
