"""Contracts for speaker_heading_levels in parse_transcript and prepare CLI."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from meeting_recording_notes.cli import main
from meeting_recording_notes.prepare_transcript import parse_transcript


class SpeakerHeadingLevelsTests(unittest.TestCase):
    def test_default_none_behavior_unchanged(self):
        raw = "主持人甲：你觉得呢？\n嘉宾乙：我觉得可以。\n"
        self.assertEqual(
            parse_transcript(raw, "md"), parse_transcript(raw, "md", None)
        )
        plain_md = "# 标题\n\n## 林澈\n\n你好。\n"
        result = parse_transcript(plain_md, "md")
        self.assertEqual(
            [{"segment_id": "md-0001", "speaker": "", "text": "你好。"}],
            result["segments"],
        )

    def test_named_example_two_speakers(self):
        raw = "## 主持人\n\n你觉得呢？\n\n## 嘉宾\n\n我觉得可以。"
        result = parse_transcript(raw, "md", speaker_heading_levels={2})
        self.assertEqual(raw, result["source_text"])
        self.assertEqual([], result["no_permission_ranges"])
        self.assertEqual(
            [
                {"segment_id": "md-0001", "speaker": "主持人", "text": "你觉得呢？"},
                {"segment_id": "md-0002", "speaker": "嘉宾", "text": "我觉得可以。"},
            ],
            result["segments"],
        )

    def test_other_levels_skipped_and_paragraphs_keep_inner_newlines(self):
        raw = (
            "# 虚构访谈记录\n\n"
            "开场白无归属。\n\n"
            "## 林澈\n\n"
            "第一段第一行\n"
            "第一段第二行\n\n"
            "### 场景小标题\n\n"
            "仍在林澈名下的下一段\n\n"
            "## 苏遥   \n\n"
            "苏遥回应。\n"
        )
        for levels in ([2], (2,), {2}):
            with self.subTest(levels=levels):
                result = parse_transcript(raw, "markdown", speaker_heading_levels=levels)
                self.assertEqual(raw, result["source_text"])
                texts_and_speakers = [
                    (item["speaker"], item["text"]) for item in result["segments"]
                ]
                self.assertEqual(
                    [
                        ("", "开场白无归属。"),
                        ("林澈", "第一段第一行\n第一段第二行"),
                        ("林澈", "仍在林澈名下的下一段"),
                        ("苏遥", "苏遥回应。"),
                    ],
                    texts_and_speakers,
                )

    def test_non_speaker_heading_interrupts_paragraph_buffer(self):
        raw = "## 林澈\n\n前半句\n# 插曲标题\n后半句\n"
        result = parse_transcript(raw, "md", speaker_heading_levels=[2])
        self.assertEqual(
            [("林澈", "前半句"), ("林澈", "后半句")],
            [(s["speaker"], s["text"]) for s in result["segments"]],
        )

    def test_non_speaker_chapter_heading_keeps_previous_speaker(self):
        raw = (
            "## 第一章\n"
            "### 张三\n"
            "第一段发言。\n"
            "## 第二章\n"
            "本章导语按既定契约归上一说话人。\n"
            "### 李四\n"
            "第二段发言。\n"
        )
        parsed = parse_transcript(raw, source_format="md", speaker_heading_levels={3})
        by_text = {seg["text"]: seg["speaker"] for seg in parsed["segments"]}
        self.assertEqual("张三", by_text["第一段发言。"])
        self.assertEqual("张三", by_text["本章导语按既定契约归上一说话人。"])
        self.assertEqual("李四", by_text["第二段发言。"])

    def test_level_one_to_six_supported(self):
        raw = "##### 五级发言人\n\n正文内容。\n###### 六级发言人\n\n结尾。\n"
        result = parse_transcript(raw, "md", speaker_heading_levels=[5, 6])
        self.assertEqual(
            [("五级发言人", "正文内容。"), ("六级发言人", "结尾。")],
            [(s["speaker"], s["text"]) for s in result["segments"]],
        )

    def test_invalid_levels_raise_value_error(self):
        raw = "## 林澈\n\n你好。\n"
        bad_values = [
            [], (), set(), "2", {0}, {7}, {-1}, {True}, {"2"}, {2.5}, [2, "3"], 2,
        ]
        for value in bad_values:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_transcript(raw, "md", speaker_heading_levels=value)

    def test_non_md_format_with_levels_raises_value_error(self):
        cases = [
            ("林澈：你好。\n", "txt"),
            ("1\n00:00:00,000 --> 00:00:01,000\n你好。\n", "srt"),
            ("WEBVTT\n\n00:00.000 --> 00:01.000\n你好。\n", "vtt"),
        ]
        for raw, fmt in cases:
            with self.subTest(fmt=fmt):
                with self.assertRaises(ValueError):
                    parse_transcript(raw, fmt, speaker_heading_levels=[2])


class SpeakerHeadingLevelsCliTests(unittest.TestCase):
    def run_cli(self, *arguments):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main([str(arg) for arg in arguments])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_prepare_accepts_comma_separated_heading_levels(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "interview.md"
            source.write_text("## 嘉宾\n\n你好。\n\n## 主持人\n\n再问。\n", encoding="utf-8")
            out = Path(tmp) / "run"
            code, _, err = self.run_cli(
                "prepare", source, "--format", "md", "--output-dir", out,
                "--speaker-heading-levels", "2",
            )
            self.assertEqual(0, code, err)
            parsed = json.loads((out / "transcript.normalized.json").read_text(encoding="utf-8"))["parsed"]
            self.assertEqual(["嘉宾", "主持人"], [s["speaker"] for s in parsed["segments"]])

    def test_prepare_invalid_heading_levels_are_concise_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "interview.md"
            source.write_text("## 嘉宾\n\n你好。\n", encoding="utf-8")
            for value in ("", "0", "abc", "2,", "2.5"):
                out = Path(tmp) / f"run-{value.replace(',', '_')}"
                code, out_text, err = self.run_cli(
                    "prepare", source, "--format", "md", "--output-dir", out,
                    "--speaker-heading-levels", value,
                )
                self.assertEqual(2, code)
                self.assertEqual("", out_text)
                self.assertTrue(err.startswith("error: "), err)
                self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
