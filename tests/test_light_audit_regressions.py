"""Regression contracts for light-note edge cases and package exports."""

import unittest

from meeting_recording_notes import (
    create_light_run_dir,
    validate_light_markdown,
    validate_light_review,
    verify_quote_ledger,
    write_text_no_overwrite,
)


class PublicLightExportTests(unittest.TestCase):
    def test_light_functions_exported_from_package_root(self):
        for func in (
            verify_quote_ledger,
            validate_light_review,
            validate_light_markdown,
            create_light_run_dir,
            write_text_no_overwrite,
        ):
            self.assertTrue(callable(func))


class ProvidedNotesMarkdownGateTests(unittest.TestCase):
    def test_provided_notes_still_runs_structural_checks(self):
        bad_cases = (
            ("笔记里有【?】存疑标记", "uncertainty_marker"),
            ("正文 <!-- 未删注释 --> 结尾", "html_comment"),
            ("这里留着 {{待填主题}}", "template_placeholder"),
            ("| 甲 | 乙 |\n| --- | --- |\n| 只有一格 |", "table_column_mismatch"),
            ("这里出现 segment_id 字样", "segment_id_leak"),
        )
        for text, expected in bad_cases:
            with self.subTest(expected=expected):
                issues = validate_light_markdown(
                    text, mode="class", source_kind="provided_notes"
                )
                self.assertIn(expected, issues)


class UnlistedQuoteCoverageTests(unittest.TestCase):
    SEGMENTS = [
        {"segment_id": "txt-0001", "speaker": "嘉宾", "text": "世界蠢得不可思议，我也是。"},
    ]

    def test_quote_in_candidate_missing_from_ledger_is_rejected(self):
        candidate = "# 访谈\n\n嘉宾说过：“世界蠢得不可思议，我也是。”\n"
        issues = verify_quote_ledger(
            {"quotes": []},
            self.SEGMENTS,
            candidate_markdown=candidate,
            source_text="嘉宾：世界蠢得不可思议，我也是。",
        )
        self.assertIn("unlisted_quote", issues)

    def test_corner_and_golden_heading_quotes_missing_from_ledger_rejected(self):
        for candidate in (
            "# 访谈\n\n他说：「世界蠢得不可思议，我也是。」\n",
            "## 金句\n\n- \"世界蠢得不可思议，我也是。\"\n",
        ):
            issues = verify_quote_ledger(
                {"quotes": []},
                self.SEGMENTS,
                candidate_markdown=candidate,
            )
            self.assertIn("unlisted_quote", issues)

    def test_verbatim_substring_of_ledger_quote_passes(self):
        ledger = {
            "quotes": [
                {
                    "quote": "世界蠢得不可思议，我也是。",
                    "speaker": "嘉宾",
                    "fragments": [
                        {
                            "text": "世界蠢得不可思议，我也是。",
                            "segment_ids": ["txt-0001"],
                        }
                    ],
                }
            ]
        }
        candidate = "## “世界蠢得不可思议，我也是。”\n\n他自称“世界蠢得不可思议”。\n"
        issues = verify_quote_ledger(
            ledger,
            self.SEGMENTS,
            candidate_markdown=candidate,
            source_text="嘉宾：世界蠢得不可思议，我也是。",
        )
        self.assertEqual([], issues)

    def test_unlisted_quote_inside_code_fence_ignored(self):
        candidate = "# 访谈\n\n```text\n“示例非引语”\n```\n"
        issues = verify_quote_ledger(
            {"quotes": []},
            self.SEGMENTS,
            candidate_markdown=candidate,
            source_text="嘉宾：世界蠢得不可思议，我也是。",
        )
        self.assertNotIn("unlisted_quote", issues)


if __name__ == "__main__":
    unittest.main()
