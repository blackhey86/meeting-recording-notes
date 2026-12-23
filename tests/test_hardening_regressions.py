"""Regression tests for post-release review hardening fixes."""

import unittest

from meeting_recording_notes.light_notes import (
    validate_light_markdown,
    verify_quote_ledger,
)
from meeting_recording_notes.verify_notes import validate_markdown


class PublicHardeningRegressionTests(unittest.TestCase):
    def test_fragment_internal_double_ellipsis_kept_verbatim(self):
        segments = [
            {"segment_id": "txt-0001", "speaker": "嘉宾", "text": "我觉得……这个问题很难"},
        ]
        good = {
            "quotes": [
                {
                    "quote": "我觉得……这个问题很难",
                    "speaker": "嘉宾",
                    "fragments": [{"text": "我觉得……这个问题很难", "segment_ids": ["txt-0001"]}],
                }
            ]
        }
        self.assertEqual([], verify_quote_ledger(good, segments, source_text="嘉宾：我觉得……这个问题很难"))
        tampered = {
            "quotes": [
                {
                    "quote": "我觉得…这个问题很难",
                    "speaker": "嘉宾",
                    "fragments": [{"text": "我觉得…这个问题很难", "segment_ids": ["txt-0001"]}],
                }
            ]
        }
        self.assertIn(
            "fragment_not_found_in_declared_segments",
            verify_quote_ledger(tampered, segments, source_text="嘉宾：我觉得……这个问题很难"),
        )

    def test_quote_presence_ignores_code_fence_and_unlisted_multiline(self):
        segments = [{"segment_id": "txt-0001", "speaker": "嘉宾", "text": "原话在这里"}]
        ledger = {
            "quotes": [
                {"quote": "原话在这里", "speaker": "嘉宾", "fragments": [{"text": "原话在这里", "segment_ids": ["txt-0001"]}]}
            ]
        }
        self.assertIn(
            "quote_not_in_candidate",
            verify_quote_ledger(ledger, segments, candidate_markdown="# T\n\n```text\n原话在这里\n```\n"),
        )
        self.assertIn(
            "unlisted_quote",
            verify_quote_ledger(
                {"quotes": []}, segments, candidate_markdown="# T\n\n嘉宾说：“第一行\n第二行”\n"
            ),
        )

    def test_uncertainty_variants_empty_segments_and_code_masked_ids(self):
        for text in ("【？】", "【 ? 】", "［？］", "待核实", "待确认"):
            self.assertIn("uncertainty_marker", validate_light_markdown(f"正文 {text}", mode="interview"))
        self.assertNotEqual([], verify_quote_ledger({"quotes": []}, [], source_text="非空"))
        mermaid = "# 课堂\n\n```mermaid\nflowchart LR\n  txt-0001([\"节点\"]) --> n2([\"节点二\"])\n```\n"
        self.assertNotIn("segment_id_leak", validate_light_markdown(mermaid, mode="class"))

    def test_indented_ordinals_and_extended_emoji(self):
        segments = [{"segment_id": "seg-1", "speaker": "甲", "text": "推进联调核对测试环境。"}]
        md = "  ## 1. 推进联调核对\n\n10. 推进联调核对\n    1. 核对测试环境\n"
        self.assertNotIn("unexpected_final_number", validate_markdown(md, segments=segments))
        for ch in ("⏰", "⏳", "⌚", "🇨🇳", "🀄"):
            self.assertIn("prohibited_emoji", validate_markdown(f"正文 {ch}", strict_style=True))


if __name__ == "__main__":
    unittest.main()
