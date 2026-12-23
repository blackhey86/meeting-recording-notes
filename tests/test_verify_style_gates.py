"""Contracts for structural ordinal masking and strict style gates in validate_markdown."""

import unittest

from meeting_recording_notes.verify_notes import validate_markdown


def fictional_segments():
    return [
        {
            "segment_id": "seg-1",
            "speaker": "Lin",
            "text": "推进联调核对测试环境与演示清单。",
        }
    ]


def fictional_frontmatter_markdown():
    return (
        "---\n"
        "title: 虚构星舟联调会\n"
        "date: 2026-12-21\n"
        "tags: [meeting, notes]\n"
        "source: local transcript\n"
        "source_url: \"\"\n"
        "---\n"
        "# 虚构星舟联调会\n\n"
        "## 会议信息\n\n"
        "- 日期：2026-12-21\n"
        "- 议题：虚构星舟联调会\n\n"
        "## 核心结论\n\n"
        "推进联调核对。\n"
    )


class StructuralOrdinalMaskingTests(unittest.TestCase):
    def test_ordered_list_markers_are_not_treated_as_body_numbers(self):
        markdown = "1. 推进联调核对\n\n  12) 核对测试环境\n\n1. 演示清单确认\n"
        self.assertEqual(
            [], validate_markdown(markdown, segments=fictional_segments())
        )

    def test_atx_heading_ordinals_are_masked_with_preserved_length(self):
        markdown = "## 1. 推进联调\n\n### 27) 核对清单\n\n#### 3. 演示安排\n"
        self.assertEqual(
            [], validate_markdown(markdown, segments=fictional_segments())
        )

    def test_numbers_inside_list_and_heading_body_still_checked(self):
        markdown = "1. 推进 42 项核对\n\n## 2. 完成 99 项联调\n"
        issues = validate_markdown(markdown, segments=fictional_segments())
        self.assertIn("unexpected_final_number", issues)

    def test_non_structural_numbers_still_checked(self):
        markdown = "第 3 阶段继续推进联调。\n"
        self.assertIn(
            "unexpected_final_number",
            validate_markdown(markdown, segments=fictional_segments()),
        )
        mid_line = "清单 2. 推进联调\n"
        self.assertIn(
            "unexpected_final_number",
            validate_markdown(mid_line, segments=fictional_segments()),
        )

    def test_numbered_meeting_info_heading_still_mismatches_exact_rule(self):
        markdown = fictional_frontmatter_markdown().replace(
            "## 会议信息", "## 1. 会议信息"
        )
        issues = validate_markdown(
            markdown,
            segments=fictional_segments(),
            metadata={"meeting_name": "虚构星舟联调会"},
            require_frontmatter=True,
            required_tags=(),
            allowed_sources=None,
        )
        self.assertIn("meeting_name_mismatch", issues)
        self.assertNotIn("unexpected_final_number", issues)

    def test_strict_kwargs_are_keyword_only(self):
        with self.assertRaises(TypeError):
            validate_markdown("正文", None, None, False, (), None, None, True)


class StrictStyleGateTests(unittest.TestCase):
    def test_default_mode_ignores_style_issues(self):
        markdown = (
            "# 标题 📌\n\n"
            "正文含破折号—与连接号–以及🧠。\n\n"
            "## 待确认事项\n\n"
            "#### 四级标题\n"
        )
        issues = validate_markdown(markdown)
        for code in (
            "prohibited_dash",
            "prohibited_emoji",
            "forbidden_section",
            "excessive_heading_depth",
        ):
            self.assertNotIn(code, issues)

    def test_prohibited_dash_checks_body_and_respects_allow_dash(self):
        self.assertIn(
            "prohibited_dash",
            validate_markdown("正文含—破折号。\n", strict_style=True),
        )
        self.assertIn(
            "prohibited_dash",
            validate_markdown("正文含–连接号。\n", strict_style=True),
        )
        self.assertNotIn(
            "prohibited_dash",
            validate_markdown(
                "正文含—破折号。\n", strict_style=True, allow_dash=True
            ),
        )
        frontmatter_only = "---\ntitle: 标题—副题\n---\n正文无破折号。\n"
        self.assertNotIn(
            "prohibited_dash",
            validate_markdown(frontmatter_only, strict_style=True),
        )

    def test_prohibited_emoji_ranges(self):
        for emoji in ("📌", "🧠", "✅"):
            self.assertIn(
                "prohibited_emoji",
                validate_markdown(f"正文 {emoji}\n", strict_style=True),
            )
        self.assertNotIn(
            "prohibited_emoji",
            validate_markdown("普通中文正文。\n", strict_style=True),
        )

    def test_forbidden_section_exact_level_two_heading(self):
        self.assertIn(
            "forbidden_section",
            validate_markdown("## 待确认事项\n", strict_style=True),
        )
        self.assertIn(
            "forbidden_section",
            validate_markdown("## 2. 待确认事项\n", strict_style=True),
        )
        self.assertIn(
            "forbidden_section",
            validate_markdown("## 3、待确认事项\n", strict_style=True),
        )
        self.assertNotIn(
            "forbidden_section",
            validate_markdown(
                "### 待确认事项\n\n## 待确认事项汇总\n", strict_style=True
            ),
        )

    def test_excessive_heading_depth_level_four_and_above(self):
        for prefix in ("####", "#####", "######"):
            self.assertIn(
                "excessive_heading_depth",
                validate_markdown(f"{prefix} 标题\n", strict_style=True),
            )
        self.assertNotIn(
            "excessive_heading_depth",
            validate_markdown("### 三级标题\n", strict_style=True),
        )


if __name__ == "__main__":
    unittest.main()
