"""Behavior contracts for ``meeting_recording_notes.verify_notes``.

``locate_quote`` returns matching source segment IDs. ``verify_notes`` returns
``{"notes": sanitized_notes, "anomalies": [{"type": ...}, ...]}`` and never
invents evidence. ``validate_markdown`` returns stable issue-type strings.
Supersession is represented only by structured status/link fields.
"""

import json
import unittest

from meeting_recording_notes.verify_notes import locate_quote, validate_markdown, verify_notes


def source_segments():
    return [
        {
            "segment_id": "seg-1",
            "speaker": "林晓",
            "text": "我们确定下周一完成联调。",
        },
        {
            "segment_id": "seg-2",
            "speaker": "周宁",
            "text": "可以研究是否增加一次演练。",
        },
        {
            "segment_id": "seg-3",
            "speaker": "林晓",
            "text": "请准备测试数据。",
        },
        {
            "segment_id": "seg-4",
            "speaker": "周宁",
            "text": "我们改定下周三完成联调。",
        },
        {
            "segment_id": "seg-5",
            "speaker": "林晓",
            "text": "这里提到作废只是解释流程。",
        },
    ]


def empty_notes():
    return {"decisions": [], "leadership_requests": [], "action_items": []}


def evidenced_item(item_id, text, segment_id="seg-1", quote=None):
    """Build evidence fields without imposing a category-specific state."""
    return {
        "id": item_id,
        "text": text,
        "segment_id": segment_id,
        "quote": "我们确定下周一完成联调。" if quote is None else quote,
        "evidence_status": "verified",
    }


def valid_decision(item_id, text, segment_id="seg-1", quote=None):
    item = evidenced_item(item_id, text, segment_id, quote)
    item["status"] = "decided"
    return item


def valid_leadership_request(item_id, text, segment_id="seg-3", quote=None):
    item = evidenced_item(
        item_id,
        text,
        segment_id,
        "请准备测试数据。" if quote is None else quote,
    )
    item["status"] = "active"
    return item


def valid_action_item(item_id, text, segment_id="seg-3", quote=None):
    item = evidenced_item(
        item_id,
        text,
        segment_id,
        "请准备测试数据。" if quote is None else quote,
    )
    item.update({"status": "active", "owner": "", "due": "", "dependency": ""})
    return item


def notes_with(category, item):
    notes = empty_notes()
    notes[category].append(item)
    return notes


def anomaly_types(result):
    return {item["type"] for item in result["anomalies"]}


class QuoteLocationTests(unittest.TestCase):
    def test_quote_location_ignores_whitespace_differences(self):
        segments = [
            {
                "segment_id": "space-1",
                "speaker": "林晓",
                "text": "我们 将在下周完成 联调。",
            }
        ]
        self.assertEqual(
            ["space-1"], locate_quote("我们将在下周完成联调", segments)
        )

    def test_quote_location_normalizes_chinese_and_english_punctuation(self):
        segments = [
            {
                "segment_id": "punctuation-1",
                "speaker": "林晓",
                "text": "我们确定：下周一，完成联调；",
            }
        ]
        self.assertEqual(
            ["punctuation-1"],
            locate_quote("我们确定,下周一;完成联调。", segments),
        )

    def test_quote_normalization_preserves_semantic_characters_and_word_spaces(self):
        cases = [
            ("1.5", "15"),
            ("not able", "notable"),
            ("C#", "C"),
            ("A-B", "AB"),
            ("A+B", "AB"),
            ("A/B", "AB"),
            ("50%", "50"),
        ]
        for quote, source_text in cases:
            with self.subTest(quote=quote, source_text=source_text):
                segments = [{"segment_id": "semantic", "text": source_text}]
                self.assertEqual([], locate_quote(quote, segments))

    def test_ascii_context_punctuation_cannot_disappear(self):
        cases = [
            (".5", "5"),
            ("1,5", "15"),
            ("not,able", "notable"),
            ("a;b", "ab"),
            ("a:b", "ab"),
            ("a!b", "ab"),
            ("a?b", "ab"),
        ]
        for quote, source_text in cases:
            with self.subTest(quote=quote, source_text=source_text):
                segments = [{"segment_id": "punctuation", "text": source_text}]
                self.assertEqual([], locate_quote(quote, segments))
                same_segments = [{"segment_id": "punctuation", "text": quote}]
                self.assertEqual(["punctuation"], locate_quote(quote, same_segments))

    def test_punctuation_only_quotes_never_match(self):
        segments = [
            {"segment_id": "symbols", "speaker": "林晓", "text": "标记 % # + … — 。"}
        ]
        for quote in ("%", "#", "+", "…", "—", "。#%+"):
            with self.subTest(quote=quote):
                self.assertEqual([], locate_quote(quote, segments))

    def test_unicode_letter_and_digit_quotes_still_match(self):
        cases = (("中文", "包含中文原话"), ("C#", "保留 C# 标记"), ("50%", "完成率50%"))
        for quote, text in cases:
            with self.subTest(quote=quote):
                segments = [{"segment_id": "valid", "speaker": "", "text": text}]
                self.assertEqual(["valid"], locate_quote(quote, segments))


class CategoryEvidenceTests(unittest.TestCase):
    def test_decision_with_valid_quote_is_retained(self):
        item = valid_decision("decision-valid-quote", "我们确定下周一完成联调。")
        result = verify_notes(notes_with("decisions", item), source_segments())
        self.assertEqual(
            ["decision-valid-quote"],
            [entry["id"] for entry in result["notes"]["decisions"]],
        )

    def test_decision_with_mismatched_quote_is_removed_with_anomaly(self):
        item = valid_decision(
            "decision-wrong-quote",
            "我们确定下周一完成联调。",
            quote="我们确定下周二完成联调。",
        )
        result = verify_notes(notes_with("decisions", item), source_segments())
        self.assertEqual([], result["notes"]["decisions"])
        self.assertIn("quote_not_found", anomaly_types(result))

    def test_punctuation_only_quote_is_removed_with_missing_quote(self):
        segments = source_segments() + [
            {"segment_id": "seg-symbols", "speaker": "林晓", "text": "标记 % # + … — 。"}
        ]
        for quote in ("%", "#", "+", "…", "—", "。#%+"):
            with self.subTest(quote=quote):
                item = evidenced_item(
                    "fact-punctuation",
                    "存在标记。",
                    segment_id="seg-symbols",
                    quote=quote,
                )
                result = verify_notes({"facts": [item]}, segments)
                self.assertEqual([], result["notes"]["facts"])
                self.assertIn("missing_quote", anomaly_types(result))

    def test_decision_with_unknown_segment_id_is_removed_with_anomaly(self):
        item = valid_decision(
            "decision-unknown-segment",
            "我们确定下周一完成联调。",
            segment_id="seg-not-in-source",
        )
        result = verify_notes(notes_with("decisions", item), source_segments())
        self.assertEqual([], result["notes"]["decisions"])
        self.assertIn("unknown_segment_id", anomaly_types(result))

    def test_leadership_request_with_valid_quote_is_retained(self):
        item = valid_leadership_request(
            "request-valid-quote", "请准备测试数据。"
        )
        result = verify_notes(
            notes_with("leadership_requests", item), source_segments()
        )
        self.assertEqual(
            ["request-valid-quote"],
            [entry["id"] for entry in result["notes"]["leadership_requests"]],
        )

    def test_leadership_request_with_mismatched_quote_is_removed_with_anomaly(self):
        item = valid_leadership_request(
            "request-wrong-quote", "请准备测试数据。", quote="请准备演练数据。"
        )
        result = verify_notes(
            notes_with("leadership_requests", item), source_segments()
        )
        self.assertEqual([], result["notes"]["leadership_requests"])
        self.assertIn("quote_not_found", anomaly_types(result))

    def test_leadership_request_with_unknown_segment_id_is_removed_with_anomaly(self):
        item = valid_leadership_request(
            "request-unknown-segment",
            "请准备测试数据。",
            segment_id="seg-not-in-source",
        )
        result = verify_notes(
            notes_with("leadership_requests", item), source_segments()
        )
        self.assertEqual([], result["notes"]["leadership_requests"])
        self.assertIn("unknown_segment_id", anomaly_types(result))

    def test_action_item_with_valid_quote_is_retained(self):
        item = valid_action_item("action-valid-quote", "请准备测试数据。")
        result = verify_notes(notes_with("action_items", item), source_segments())
        self.assertEqual(
            ["action-valid-quote"],
            [entry["id"] for entry in result["notes"]["action_items"]],
        )

    def test_action_item_with_mismatched_quote_is_removed_with_anomaly(self):
        item = valid_action_item(
            "action-wrong-quote", "请准备测试数据。", quote="请准备演练数据。"
        )
        result = verify_notes(notes_with("action_items", item), source_segments())
        self.assertEqual([], result["notes"]["action_items"])
        self.assertIn("quote_not_found", anomaly_types(result))

    def test_action_item_with_unknown_segment_id_is_removed_with_anomaly(self):
        item = valid_action_item(
            "action-unknown-segment",
            "请准备测试数据。",
            segment_id="seg-not-in-source",
        )
        result = verify_notes(notes_with("action_items", item), source_segments())
        self.assertEqual([], result["notes"]["action_items"])
        self.assertIn("unknown_segment_id", anomaly_types(result))


class EvidenceRequirementTests(unittest.TestCase):
    def test_decision_requires_a_valid_quote(self):
        item = valid_decision(
            "decision-no-quote", "我们确定下周一完成联调。", quote=""
        )
        result = verify_notes(notes_with("decisions", item), source_segments())
        self.assertEqual([], result["notes"]["decisions"])
        self.assertIn("missing_quote", anomaly_types(result))

    def test_leadership_request_requires_a_valid_quote(self):
        item = valid_leadership_request(
            "request-no-quote", "请准备测试数据。", quote=""
        )
        result = verify_notes(
            notes_with("leadership_requests", item), source_segments()
        )
        self.assertEqual([], result["notes"]["leadership_requests"])
        self.assertIn("missing_quote", anomaly_types(result))

    def test_action_item_requires_a_valid_quote(self):
        item = valid_action_item("action-no-quote", "请准备测试数据。", quote="")
        result = verify_notes(notes_with("action_items", item), source_segments())
        self.assertEqual([], result["notes"]["action_items"])
        self.assertIn("missing_quote", anomaly_types(result))

    def test_research_suggestion_is_not_accepted_as_a_decision(self):
        item = valid_decision(
            "suggestion-only",
            "可以研究是否增加一次演练。",
            segment_id="seg-2",
            quote="可以研究是否增加一次演练。",
        )
        item["status"] = "suggested"
        item["evidence_status"] = "unverified"
        result = verify_notes(notes_with("decisions", item), source_segments())
        self.assertEqual([], result["notes"]["decisions"])
        self.assertIn("unconfirmed_decision", anomaly_types(result))

    def test_unsupported_owner_and_due_are_cleared(self):
        item = valid_action_item(
            "action-forged-owner-and-due", "请准备测试数据。"
        )
        item.update({"owner": "周宁", "due": "下周一"})
        result = verify_notes(notes_with("action_items", item), source_segments())
        retained = result["notes"]["action_items"]
        self.assertEqual(1, len(retained))
        self.assertEqual("", retained[0]["owner"])
        self.assertEqual("", retained[0]["due"])
        self.assertIn("unsupported_owner", anomaly_types(result))
        self.assertIn("unsupported_due", anomaly_types(result))

    def test_action_fields_do_not_span_segments_and_punctuation_is_empty(self):
        item = valid_action_item(
            "action-split-owner",
            "请张。",
            segment_id="owner-1",
            quote="请张。",
        )
        item.pop("segment_id")
        item["segment_ids"] = ["owner-1", "owner-2"]
        item.update({"owner": "张三", "due": "—"})
        segments = [
            {"segment_id": "owner-1", "speaker": "林晓", "text": "请张。"},
            {"segment_id": "owner-2", "speaker": "周宁", "text": "三继续准备。"},
        ]
        result = verify_notes(notes_with("action_items", item), segments)
        retained = result["notes"]["action_items"]
        self.assertEqual(1, len(retained))
        self.assertEqual("", retained[0]["owner"])
        self.assertEqual("", retained[0]["due"])
        self.assertIn("unsupported_owner", anomaly_types(result))
        self.assertNotIn("unsupported_due", anomaly_types(result))

    def test_arabic_numeral_absent_from_source_removes_forged_decision(self):
        item = valid_decision(
            "decision-invented-number", "我们确定3个工作日内完成联调。"
        )
        result = verify_notes(notes_with("decisions", item), source_segments())
        self.assertIn("unexpected_arabic_number", anomaly_types(result))
        self.assertEqual([], result["notes"]["decisions"])

    def test_signed_numbers_require_matching_evidence(self):
        item = valid_decision(
            "decision-negative-number",
            "我们确定-3个工作日内完成联调。",
            segment_id="seg-signed",
            quote="我们确定3个工作日内完成联调。",
        )
        segments = [
            {
                "segment_id": "seg-signed",
                "speaker": "林晓",
                "text": "我们确定3个工作日内完成联调。",
            }
        ]
        result = verify_notes(notes_with("decisions", item), segments)
        self.assertEqual([], result["notes"]["decisions"])
        anomaly = next(
            entry
            for entry in result["anomalies"]
            if entry["type"] == "unexpected_arabic_number"
        )
        self.assertEqual(["-3"], anomaly["numbers"])

    def test_numbers_are_checked_against_cited_evidence_only(self):
        item = valid_decision(
            "decision-unrelated-number", "我们确定3个工作日内完成联调。"
        )
        segments = source_segments() + [
            {"segment_id": "seg-unrelated", "speaker": "周宁", "text": "另有3项演练。"}
        ]
        result = verify_notes(notes_with("decisions", item), segments)
        self.assertEqual([], result["notes"]["decisions"])
        self.assertIn("unexpected_arabic_number", anomaly_types(result))

    def test_decimal_and_thousands_equivalence_is_retained(self):
        decimal = valid_decision(
            "decision-decimal", "预算3.5万元，确定执行。", "seg-decimal", "预算3.50万元，确定执行。"
        )
        thousand = valid_decision(
            "decision-thousand", "预算1,000元，确定执行。", "seg-thousand", "预算1000元，确定执行。"
        )
        notes = empty_notes()
        notes["decisions"] = [decimal, thousand]
        segments = [
            {"segment_id": "seg-decimal", "speaker": "林晓", "text": "预算3.50万元，确定执行。"},
            {"segment_id": "seg-thousand", "speaker": "林晓", "text": "预算1000元，确定执行。"},
        ]
        result = verify_notes(notes, segments)
        self.assertEqual(
            ["decision-decimal", "decision-thousand"],
            [entry["id"] for entry in result["notes"]["decisions"]],
        )
        self.assertNotIn("unexpected_arabic_number", anomaly_types(result))

    def test_numbers_beyond_decimal_context_precision_keep_last_digit_significant(self):
        source_number = "123456789012345678901234567890"
        forged_number = source_number[:-1] + "1"
        source_text = f"预算{source_number}元，确定执行。"
        item = valid_decision(
            "decision-high-precision-forgery",
            f"预算{forged_number}元，确定执行。",
            "seg-high-precision",
            source_text,
        )
        segments = [
            {
                "segment_id": "seg-high-precision",
                "speaker": "林晓",
                "text": source_text,
            }
        ]
        result = verify_notes(notes_with("decisions", item), segments)
        self.assertEqual([], result["notes"]["decisions"])
        self.assertIn("unexpected_arabic_number", anomaly_types(result))

    def test_all_evidence_categories_remove_unexpected_numbers(self):
        builders = {
            "facts": evidenced_item,
            "decisions": valid_decision,
            "leadership_requests": valid_leadership_request,
            "action_items": valid_action_item,
        }
        for category, builder in builders.items():
            with self.subTest(category=category):
                item = builder(
                    f"{category}-invented-number", "我们确定3个工作日内完成联调。"
                )
                notes = empty_notes()
                notes[category] = [item]
                result = verify_notes(notes, source_segments())
                self.assertEqual([], result["notes"][category])
                self.assertIn("unexpected_arabic_number", anomaly_types(result))


class SupersessionTests(unittest.TestCase):
    def test_superseded_decision_is_excluded_from_final_notes(self):
        old = valid_decision("decision-old", "我们确定下周一完成联调。")
        old["status"] = "superseded"
        old["superseded_by"] = "decision-new"
        new = valid_decision(
            "decision-new",
            "我们改定下周三完成联调。",
            segment_id="seg-4",
            quote="我们改定下周三完成联调。",
        )
        notes = empty_notes()
        notes["decisions"] = [old, new]
        result = verify_notes(notes, source_segments())
        self.assertEqual(
            ["decision-new"],
            [item["id"] for item in result["notes"]["decisions"]],
        )

    def test_superseded_by_link_on_decided_decision_is_rejected(self):
        old = valid_decision("decision-linked-old", "我们确定下周一完成联调。")
        old["superseded_by"] = "decision-linked-new"
        new = valid_decision(
            "decision-linked-new",
            "我们改定下周三完成联调。",
            segment_id="seg-4",
            quote="我们改定下周三完成联调。",
        )
        notes = empty_notes()
        notes["decisions"] = [old, new]
        result = verify_notes(notes, source_segments())
        self.assertEqual(
            ["decision-linked-new"],
            [item["id"] for item in result["notes"]["decisions"]],
        )
        self.assertIn("invalid_superseded_by", anomaly_types(result))

    def test_invalid_superseded_by_fails_closed(self):
        for replacement in ("", "   ", None, 42, "decision-missing", "decision-old"):
            with self.subTest(replacement=replacement):
                old = valid_decision("decision-old", "我们确定下周一完成联调。")
                old["superseded_by"] = replacement
                result = verify_notes(notes_with("decisions", old), source_segments())
                self.assertEqual([], result["notes"]["decisions"])
                self.assertIn("invalid_superseded_by", anomaly_types(result))

    def test_supersession_cycle_fails_closed(self):
        first = valid_decision("decision-old", "我们确定下周一完成联调。")
        first["superseded_by"] = "decision-new"
        second = valid_decision(
            "decision-new",
            "我们改定下周三完成联调。",
            segment_id="seg-4",
            quote="我们改定下周三完成联调。",
        )
        second["superseded_by"] = "decision-old"
        notes = empty_notes()
        notes["decisions"] = [first, second]
        result = verify_notes(notes, source_segments())
        self.assertEqual([], result["notes"]["decisions"])
        self.assertIn("invalid_superseded_by", anomaly_types(result))

    def test_supersession_keyword_alone_does_not_change_decision_state(self):
        item = valid_decision(
            "decision-keyword-only",
            "这里提到作废只是解释流程。",
            segment_id="seg-5",
            quote="这里提到作废只是解释流程。",
        )
        result = verify_notes(notes_with("decisions", item), source_segments())
        self.assertEqual(
            ["decision-keyword-only"],
            [entry["id"] for entry in result["notes"]["decisions"]],
        )


class AnomalySchemaTests(unittest.TestCase):
    def test_anomalies_are_json_serializable_with_scalar_identifiers(self):
        item = valid_decision("decision-safe-id", "我们确定下周一完成联调。")
        item["id"] = {"not": "a scalar"}
        item["segment_id"] = ["not", "scalar"]
        result = verify_notes(notes_with("decisions", item), source_segments())
        json.dumps(result, ensure_ascii=False)
        self.assertTrue(result["anomalies"])
        for anomaly in result["anomalies"]:
            self.assertNotIsInstance(anomaly.get("item_id"), (list, dict))
            self.assertNotIsInstance(anomaly.get("segment_id"), (list, dict))
        unknown = next(
            anomaly
            for anomaly in result["anomalies"]
            if anomaly["type"] == "unknown_segment_id"
        )
        self.assertIsNone(unknown["item_id"])
        self.assertIsNone(unknown["segment_id"])


class SourceSchemaTests(unittest.TestCase):
    def test_invalid_segment_is_reported_and_cited_item_fails_closed(self):
        item = valid_decision(
            "decision-invalid-source",
            "我们确定下周一完成联调。",
            segment_id="seg-invalid",
        )
        segments = source_segments() + [
            {"segment_id": "seg-invalid", "speaker": "林晓", "text": None}
        ]
        result = verify_notes(notes_with("decisions", item), segments)
        self.assertEqual([], result["notes"]["decisions"])
        self.assertIn("invalid_segment", anomaly_types(result))
        self.assertIn("unknown_segment_id", anomaly_types(result))

    def test_malformed_segment_entries_return_anomalies_without_crashing(self):
        segments = [
            None,
            {"segment_id": ["not", "scalar"], "speaker": "林晓", "text": "内容。"},
            {"segment_id": "seg-missing-text", "speaker": "林晓"},
        ]
        result = verify_notes(empty_notes(), segments)
        self.assertEqual(3, len(result["anomalies"]))
        self.assertEqual({"invalid_segment"}, anomaly_types(result))


class MarkdownValidationTests(unittest.TestCase):
    def test_valid_markdown_has_no_issues(self):
        markdown = (
            "# 云杉项目虚构会议纪要\n\n"
            "## 决定\n\n"
            "我们确定下周一完成联调。\n\n"
            "## 行动项\n\n"
            "| 事项 | 负责人 | 期限 |\n"
            "| --- | --- | --- |\n"
            "| 准备测试数据 |  |  |\n"
        )
        self.assertEqual([], validate_markdown(markdown))

    def test_prose_pipes_are_not_treated_as_a_table(self):
        markdown = "可采用 A | B 方案。\n也可写成 C | D | E，仍不是表格。\n"
        self.assertNotIn("table_column_mismatch", validate_markdown(markdown))

    def test_markdown_table_column_count_is_checked(self):
        markdown = (
            "| 项目 | 负责人 |\n"
            "| --- | --- |\n"
            "| 虚构数据 | 周宁 | 多余列 |\n"
        )
        self.assertIn("table_column_mismatch", validate_markdown(markdown))

    def test_empty_final_markdown_is_rejected(self):
        for markdown in ("", "  \n\t"):
            with self.subTest(markdown=repr(markdown)):
                self.assertIn("empty_final", validate_markdown(markdown))

    def test_placeholders_are_rejected(self):
        for placeholder in ("待补充", "TBD", "{{负责人}}"):
            with self.subTest(placeholder=placeholder):
                markdown = f"## 行动项\n\n{placeholder}\n"
                self.assertIn("placeholder", validate_markdown(markdown))

    def test_code_fences_are_rejected(self):
        markdown = "## 决定\n\n```\n我们确定下周一完成联调。\n```\n"
        self.assertIn("code_fence", validate_markdown(markdown))

    def test_duplicate_sections_are_rejected(self):
        markdown = (
            "## 决定\n\n我们确定下周一完成联调。\n\n"
            "## 决定\n\n我们改定下周三完成联调。\n"
        )
        self.assertIn("duplicate_section", validate_markdown(markdown))

    def test_atx_trailing_hashes_require_preceding_whitespace(self):
        self.assertNotIn(
            "duplicate_section", validate_markdown("## C#\n\n## C\n")
        )
        self.assertIn(
            "duplicate_section", validate_markdown("## C #\n\n## C\n")
        )

    def test_duplicate_sections_require_the_same_heading_path(self):
        markdown = (
            "# 参考稿\n\n"
            "## 广东省\n\n### 交易进展\n\n内容。\n\n"
            "## 浙江省\n\n### 交易进展\n\n内容。\n"
        )
        self.assertNotIn("duplicate_section", validate_markdown(markdown))
        duplicate = markdown + "\n### 交易进展\n"
        self.assertIn("duplicate_section", validate_markdown(duplicate))

    def test_segment_id_leakage_is_rejected(self):
        markdown = "## 决定\n\n我们确定下周一完成联调。（seg-1）\n"
        self.assertIn("segment_id_leak", validate_markdown(markdown))


if __name__ == "__main__":
    unittest.main()
