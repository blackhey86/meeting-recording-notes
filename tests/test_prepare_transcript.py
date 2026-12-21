"""Regression contracts for ``meeting_recording_notes.prepare_transcript``.

The wished-for API uses plain dictionaries. ``parse_transcript`` returns
``source_text``, ``segments`` and ``no_permission_ranges``. Each chunk returned
by ``chunk_segments`` contains ``chunk_id``, ``text``, ``segment_ids`` and the
source ``segments`` (or fragments) included in that chunk. Long-turn fragments
carry source-relative ``start_offset`` and ``end_offset`` for lossless overlap
deduplication. ``chunks_to_resume`` returns chunk IDs, not chunk dictionaries.
"""

import json
import unittest
from pathlib import Path

from meeting_recording_notes.prepare_transcript import (
    DEFAULT_MAX_CHARS,
    DEFAULT_MIN_CHARS,
    _tencent_time_milliseconds,
    chunk_segments,
    chunks_to_resume,
    create_manifest,
    is_manifest_complete,
    parse_transcript,
)


FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def tencent_paragraphs():
    return parse_transcript(
        fixture("fictional_tencent_paragraphs.json"),
        source_format="tencent_json",
    )


def source_segment(segment_id, speaker, text):
    return {"segment_id": segment_id, "speaker": speaker, "text": text}


class PlainTextAndMarkdownTests(unittest.TestCase):
    def test_plain_text_preserves_source_text_exactly(self):
        raw = fixture("fictional_plain.txt")
        result = parse_transcript(raw, source_format="txt")
        self.assertEqual(raw, result["source_text"])

    def test_markdown_preserves_source_text_exactly(self):
        raw = fixture("fictional_markdown.md")
        result = parse_transcript(raw, source_format="md")
        self.assertEqual(raw, result["source_text"])

    def test_plain_text_preserves_speaker_and_text_sequence(self):
        result = parse_transcript(
            fixture("fictional_plain.txt"), source_format="txt"
        )
        self.assertEqual(
            [
                ("林晓", "今天我们确认云杉项目的联调安排。"),
                ("周宁", "数据接口已经准备好，等待测试环境开放。"),
                ("林晓", "可以研究是否增加一次演练。"),
            ],
            [(item["speaker"], item["text"]) for item in result["segments"]],
        )

    def test_markdown_preserves_speaker_and_text_sequence(self):
        result = parse_transcript(
            fixture("fictional_markdown.md"), source_format="md"
        )
        self.assertEqual(
            [
                ("林晓", "本次讨论仅用于测试。"),
                ("周宁", "请保留 **Markdown** 原文。"),
            ],
            [(item["speaker"], item["text"]) for item in result["segments"]],
        )

    def test_plain_text_rejects_unlabelled_line_mixed_with_labels(self):
        raw = "林晓：合法发言。\n这行没有说话人分隔符。\n周宁：另一条合法发言。"
        with self.assertRaises(ValueError):
            parse_transcript(raw, source_format="txt")

    def test_fully_unlabelled_text_uses_nonempty_paragraphs_without_speakers(self):
        raw = "第一段虚构发言。\n同段第二行。\n\n第二段虚构发言。"
        result = parse_transcript(raw, source_format="txt")
        self.assertEqual(
            [
                ("", "第一段虚构发言。\n同段第二行。"),
                ("", "第二段虚构发言。"),
            ],
            [(item["speaker"], item["text"]) for item in result["segments"]],
        )

    def assert_stable_unique_nonempty_ids(self, raw, source_format):
        first = parse_transcript(raw, source_format=source_format)
        second = parse_transcript(raw, source_format=source_format)
        self.assertTrue(first["segments"])
        first_ids = [item["segment_id"] for item in first["segments"]]
        second_ids = [item["segment_id"] for item in second["segments"]]
        for segment_id in first_ids:
            self.assertIsInstance(segment_id, str)
            self.assertNotEqual("", segment_id)
        self.assertEqual(first_ids, second_ids)
        self.assertEqual(len(first_ids), len(set(first_ids)))

    def test_plain_text_segment_ids_are_stable_unique_and_nonempty(self):
        self.assert_stable_unique_nonempty_ids(
            fixture("fictional_plain.txt"), source_format="txt"
        )

    def test_markdown_segment_ids_are_stable_unique_and_nonempty(self):
        self.assert_stable_unique_nonempty_ids(
            fixture("fictional_markdown.md"), source_format="md"
        )

    def test_empty_input_fails_closed(self):
        for raw in ("", "   ", "\n\t"):
            with self.subTest(raw=repr(raw)):
                with self.assertRaises(ValueError):
                    parse_transcript(raw, source_format="txt")

    def test_empty_markdown_fails_closed(self):
        with self.assertRaises(ValueError):
            parse_transcript("\n\t", source_format="md")

    def test_empty_srt_fails_closed(self):
        with self.assertRaises(ValueError):
            parse_transcript("   ", source_format="srt")

    def test_empty_vtt_fails_closed(self):
        with self.assertRaises(ValueError):
            parse_transcript("", source_format="vtt")

    def test_malformed_json_fails_closed(self):
        with self.assertRaises(ValueError):
            parse_transcript('{"paragraphs": [', source_format="tencent_json")

    def test_json_without_transcript_body_fails_closed(self):
        for raw in ('{"minutes": {}}', '{"no_permission_ranges": []}'):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    parse_transcript(raw, source_format="tencent_json")

    def test_empty_paragraph_arrays_fail_closed(self):
        for raw in (
            '{"paragraphs": []}',
            '{"minutes": {"paragraphs": []}}',
        ):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    parse_transcript(raw, source_format="tencent_json")


class SubtitleTests(unittest.TestCase):
    def test_srt_preserves_cue_timing(self):
        result = parse_transcript(
            fixture("fictional_subtitles.srt"), source_format="srt"
        )
        first = result["segments"][0]
        self.assertEqual("00:00:01,000", first["start"])
        self.assertEqual("00:00:04,000", first["end"])

    def test_srt_preserves_speaker(self):
        result = parse_transcript(
            fixture("fictional_subtitles.srt"), source_format="srt"
        )
        self.assertEqual("林晓", result["segments"][0]["speaker"])
        self.assertEqual("周宁", result["segments"][-1]["speaker"])

    def test_srt_does_not_merge_different_speakers(self):
        result = parse_transcript(
            fixture("fictional_subtitles.srt"), source_format="srt"
        )
        speaker_texts = {
            (item["speaker"], item["text"]) for item in result["segments"]
        }
        self.assertIn(("林晓", "我们先确认云杉项目的测试安排。"), speaker_texts)
        self.assertIn(("周宁", "我会准备虚构测试数据。"), speaker_texts)

    def test_vtt_preserves_cue_timing(self):
        result = parse_transcript(
            fixture("fictional_webvtt.vtt"), source_format="vtt"
        )
        first = result["segments"][0]
        self.assertEqual("00:00:01.000", first["start"])
        self.assertEqual("00:00:03.000", first["end"])

    def test_vtt_initial_bom_is_removed_only_for_parsing(self):
        raw = "\ufeff" + fixture("fictional_webvtt.vtt")
        result = parse_transcript(raw, source_format="vtt")
        self.assertEqual(raw, result["source_text"])
        self.assertEqual("林晓", result["segments"][0]["speaker"])

    def test_vtt_preserves_speaker(self):
        result = parse_transcript(
            fixture("fictional_webvtt.vtt"), source_format="vtt"
        )
        self.assertEqual(
            ["林晓", "周宁"],
            [item["speaker"] for item in result["segments"]],
        )

    def test_vtt_does_not_merge_different_speakers(self):
        result = parse_transcript(
            fixture("fictional_webvtt.vtt"), source_format="vtt"
        )
        speaker_texts = {
            (item["speaker"], item["text"]) for item in result["segments"]
        }
        self.assertIn(("林晓", "欢迎来到云杉项目虚构会议。"), speaker_texts)
        self.assertIn(("周宁", "测试环境已经准备好。"), speaker_texts)

    def test_srt_without_valid_cue_fails_closed(self):
        raw = "这不是合法字幕\n只有虚构发言文本。\n"
        with self.assertRaises(ValueError):
            parse_transcript(raw, source_format="srt")

    def test_srt_with_damaged_timeline_fails_closed(self):
        raw = "1\n00:00:99,000 --> 无效\n林晓：损坏时间轴。\n"
        with self.assertRaises(ValueError):
            parse_transcript(raw, source_format="srt")

    def test_srt_with_malformed_cue_after_valid_cue_fails_closed(self):
        raw = (
            "1\n00:00:01,000 --> 00:00:02,000\n林晓：合法内容。\n\n"
            "2\n周宁：缺少时间轴。\n"
        )
        with self.assertRaises(ValueError):
            parse_transcript(raw, source_format="srt")

    def test_vtt_without_valid_cue_fails_closed(self):
        raw = "WEBVTT\n\n林晓：没有时间轴。\n"
        with self.assertRaises(ValueError):
            parse_transcript(raw, source_format="vtt")

    def test_vtt_with_damaged_timeline_fails_closed(self):
        raw = "WEBVTT\n\n00:00:01.000 --> 稍后\n林晓：损坏时间轴。\n"
        with self.assertRaises(ValueError):
            parse_transcript(raw, source_format="vtt")

    def test_vtt_with_malformed_cue_after_valid_cue_fails_closed(self):
        raw = (
            "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n林晓：合法内容。\n\n"
            "周宁：缺少时间轴。\n"
        )
        with self.assertRaises(ValueError):
            parse_transcript(raw, source_format="vtt")

    def test_srt_rejects_malformed_prefix_before_timeline(self):
        raw = (
            "1\n畸形前缀\n00:00:01,000 --> 00:00:02,000\n"
            "林晓：不能静默接受畸形块。\n"
        )
        with self.assertRaises(ValueError):
            parse_transcript(raw, source_format="srt")

    def test_vtt_rejects_more_than_one_cue_id_line(self):
        raw = (
            "WEBVTT\n\ncue-id\n畸形前缀\n"
            "00:00:01.000 --> 00:00:02.000\n林晓：不能静默接受畸形块。\n"
        )
        with self.assertRaises(ValueError):
            parse_transcript(raw, source_format="vtt")

    def test_srt_rejects_orphan_sequence_number_after_valid_cue(self):
        valid_cue = "1\n00:00:01,000 --> 00:00:02,000\n林晓：合法内容。"
        for orphan in ("2", "2\n\n"):
            with self.subTest(orphan=repr(orphan)):
                with self.assertRaises(ValueError):
                    parse_transcript(
                        valid_cue + "\n\n" + orphan, source_format="srt"
                    )

    def test_vtt_metadata_blocks_and_similar_cue_ids_are_accepted(self):
        raw = (
            "WEBVTT\n\n"
            "NOTE 合法注释\n注释正文。\n\n"
            "STYLE\n::cue { color: white; }\n\n"
            "REGION\nwidth: 40%\n\n"
            "NOTE-1\n00:00:01.000 --> 00:00:02.000\n林晓：第一条合法内容。\n\n"
            "WEBVTT-cue\n00:00:03.000 --> 00:00:04.000\n周宁：第二条合法内容。\n"
        )
        result = parse_transcript(raw, source_format="vtt")
        self.assertEqual(
            ["林晓", "周宁"], [item["speaker"] for item in result["segments"]]
        )


class TencentJsonTests(unittest.TestCase):
    def test_direct_paragraphs_container_is_supported(self):
        result = tencent_paragraphs()
        self.assertEqual(2, len(result["segments"]))

    def test_minutes_paragraphs_container_is_supported(self):
        result = parse_transcript(
            fixture("fictional_tencent_minutes.json"),
            source_format="tencent_json",
        )
        self.assertEqual("请记录虚构演练安排。", result["segments"][0]["text"])

    def raw_payload_at(self, location):
        payload = json.loads(fixture("fictional_tencent_paragraphs.json"))
        if location == "minutes":
            payload = {"minutes": payload}
        target = payload if location == "payload" else payload["minutes"]
        return payload, target

    def test_raw_json_explicit_false_completion_fails_closed(self):
        for location in ("payload", "minutes"):
            with self.subTest(location=location):
                payload, target = self.raw_payload_at(location)
                target["is_transcripts_complete"] = False
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    parse_transcript(
                        json.dumps(payload, ensure_ascii=False), "tencent_json"
                    )

    def test_raw_json_completion_rejects_nonboolean_values(self):
        for location in ("payload", "minutes"):
            for value in (None, 0, 1, "true", [], {}):
                with self.subTest(location=location, value=value):
                    payload, target = self.raw_payload_at(location)
                    target["is_transcripts_complete"] = value
                    with self.assertRaisesRegex(ValueError, "incomplete"):
                        parse_transcript(
                            json.dumps(payload, ensure_ascii=False), "tencent_json"
                        )

    def test_raw_json_explicit_true_completion_is_supported(self):
        for location in ("payload", "minutes"):
            with self.subTest(location=location):
                payload, target = self.raw_payload_at(location)
                target["is_transcripts_complete"] = True
                result = parse_transcript(
                    json.dumps(payload, ensure_ascii=False), "tencent_json"
                )
                self.assertEqual(2, len(result["segments"]))

    def test_raw_json_without_completion_field_remains_compatible(self):
        for location in ("payload", "minutes"):
            with self.subTest(location=location):
                payload, target = self.raw_payload_at(location)
                self.assertNotIn("is_transcripts_complete", target)
                result = parse_transcript(
                    json.dumps(payload, ensure_ascii=False), "tencent_json"
                )
                self.assertEqual(2, len(result["segments"]))

    def test_paragraphs_are_deduplicated_by_pid(self):
        result = tencent_paragraphs()
        paragraph_ids = [item["paragraph_pid"] for item in result["segments"]]
        self.assertEqual(1, paragraph_ids.count("p-2"))
        self.assertEqual(2, len(paragraph_ids))

    def test_conflicting_duplicate_pid_fields_fail_closed(self):
        for field in ("start", "end", "speaker", "text"):
            with self.subTest(field=field):
                payload = json.loads(fixture("fictional_tencent_paragraphs.json"))
                duplicate = payload["paragraphs"][2]
                if field == "start":
                    duplicate["start_time"] = 6500
                elif field == "end":
                    duplicate["end_time"] = 9500
                elif field == "speaker":
                    duplicate["speaker"]["user_name"] = "冲突说话人"
                else:
                    duplicate["sentences"][0]["words"][0]["text"] = "冲突正文"
                with self.assertRaisesRegex(ValueError, "p-2"):
                    parse_transcript(
                        json.dumps(payload, ensure_ascii=False),
                        source_format="tencent_json",
                    )

    def test_duplicate_pid_must_also_pass_structural_validation(self):
        payload = json.loads(fixture("fictional_tencent_paragraphs.json"))
        payload["paragraphs"][2]["sentences"] = []
        with self.assertRaises(ValueError):
            parse_transcript(
                json.dumps(payload, ensure_ascii=False),
                source_format="tencent_json",
            )

    def test_paragraphs_are_sorted_by_start_time(self):
        result = tencent_paragraphs()
        self.assertEqual(
            ["p-1", "p-2"],
            [item["paragraph_pid"] for item in result["segments"]],
        )

    def test_sentence_word_text_is_concatenated_without_added_spaces(self):
        result = tencent_paragraphs()
        self.assertEqual("我们先确认联调安排。", result["segments"][0]["text"])

    def test_speaker_user_name_is_preserved(self):
        result = tencent_paragraphs()
        self.assertEqual(
            ["林晓", "周宁"],
            [item["speaker"] for item in result["segments"]],
        )

    def test_paragraph_start_and_end_are_preserved(self):
        result = tencent_paragraphs()
        first = result["segments"][0]
        self.assertEqual(1000, first["start"])
        self.assertEqual(5000, first["end"])

    def test_numeric_times_must_be_finite_and_nonnegative(self):
        values = (float("nan"), float("inf"), float("-inf"), -1, -0.001)
        for value in values:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    _tencent_time_milliseconds(value, "p-invalid-time")

    def test_negative_zero_numeric_time_fails_closed(self):
        with self.assertRaises(ValueError):
            _tencent_time_milliseconds(-0.0, "p-negative-zero")

    def test_json_negative_underflow_to_negative_zero_fails_closed(self):
        raw = (
            '{"paragraphs":[{"pid":"p-negative-zero","start_time":-1e-400,'
            '"end_time":1000,"speaker":{"user_name":"林晓"},'
            '"text":"虚构内容。"}]}'
        )
        with self.assertRaises(ValueError):
            parse_transcript(raw, source_format="tencent_json")

    def test_large_integer_numeric_time_is_accepted(self):
        value = 10**400
        self.assertEqual(value, _tencent_time_milliseconds(value, "p-large-int"))

    def test_zero_float_numeric_time_is_allowed(self):
        self.assertEqual(0.0, _tencent_time_milliseconds(0.0, "p-zero-float"))

    def test_nonstandard_json_numeric_constants_fail_closed(self):
        for constant in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(constant=constant):
                raw = (
                    '{"paragraphs":[{"pid":"p-constant","start_time":'
                    + constant
                    + ',"end_time":1000,"speaker":{"user_name":"林晓"},'
                    '"text":"虚构内容。"}]}'
                )
                with self.assertRaises(ValueError):
                    parse_transcript(raw, source_format="tencent_json")

    def test_json_numbers_overflowing_to_infinity_fail_closed(self):
        for number in ("1e400", "-1e400"):
            with self.subTest(number=number):
                raw = (
                    '{"paragraphs":[{"pid":"p-overflow","start_time":'
                    + number
                    + ',"end_time":1000,"speaker":{"user_name":"林晓"},'
                    '"text":"虚构内容。"}]}'
                )
                with self.assertRaises(ValueError):
                    parse_transcript(raw, source_format="tencent_json")

    def test_negative_numeric_time_fails_closed(self):
        payload = {
            "paragraphs": [
                {
                    "pid": "p-negative",
                    "start_time": -1,
                    "end_time": 1000,
                    "speaker": {"user_name": "林晓"},
                    "text": "虚构内容。",
                }
            ]
        }
        with self.assertRaises(ValueError):
            parse_transcript(json.dumps(payload, ensure_ascii=False), "tencent_json")

    def test_zero_length_paragraph_is_allowed(self):
        payload = {
            "paragraphs": [
                {
                    "pid": "p-zero-length",
                    "start_time": 1000,
                    "end_time": 1000,
                    "speaker": {"user_name": "林晓"},
                    "text": "虚构内容。",
                }
            ]
        }
        result = parse_transcript(
            json.dumps(payload, ensure_ascii=False), source_format="tencent_json"
        )
        self.assertEqual(1000, result["segments"][0]["start"])
        self.assertEqual(1000, result["segments"][0]["end"])

    def test_no_permission_ranges_are_preserved(self):
        result = tencent_paragraphs()
        self.assertEqual(
            [
                {
                    "start_time": 9000,
                    "end_time": 10000,
                    "reason": "虚构无权限片段",
                }
            ],
            result["no_permission_ranges"],
        )


class TmeetCliJsonTests(unittest.TestCase):
    def test_cli_envelope_clock_times_and_string_speaker_are_supported(self):
        result = parse_transcript(
            fixture("fictional_tmeet_cli.json"), source_format="tencent_json"
        )
        self.assertEqual(2, len(result["segments"]))
        self.assertEqual(
            ["0", "1"],
            [item["paragraph_pid"] for item in result["segments"]],
        )
        self.assertEqual(
            ["林晓", "周宁"],
            [item["speaker"] for item in result["segments"]],
        )
        self.assertEqual(0, result["segments"][0]["start"])
        self.assertEqual(4000, result["segments"][0]["end"])
        self.assertEqual("我们先确认虚构演练安排。", result["segments"][0]["text"])

    def test_failed_cli_envelope_fails_closed(self):
        payload = json.loads(fixture("fictional_tmeet_cli.json"))
        payload["ok"] = False
        payload["code"] = 1004
        with self.assertRaisesRegex(ValueError, "not ok"):
            parse_transcript(
                json.dumps(payload, ensure_ascii=False),
                source_format="tencent_json",
            )

    def test_cli_envelope_requires_pagination_and_completion_fields(self):
        for field in ("more", "is_transcripts_complete"):
            with self.subTest(missing_field=field):
                payload = json.loads(fixture("fictional_tmeet_cli.json"))
                if field == "more":
                    del payload["data"]["more"]
                else:
                    del payload["data"]["minutes"][field]
                with self.assertRaises(ValueError):
                    parse_transcript(
                        json.dumps(payload, ensure_ascii=False),
                        source_format="tencent_json",
                    )

    def test_cli_envelope_rejects_nonboolean_pagination_and_completion_fields(self):
        for field, value in (("more", "false"), ("is_transcripts_complete", "true")):
            with self.subTest(field=field, value=value):
                payload = json.loads(fixture("fictional_tmeet_cli.json"))
                if field == "more":
                    payload["data"][field] = value
                else:
                    payload["data"]["minutes"][field] = value
                with self.assertRaises(ValueError):
                    parse_transcript(
                        json.dumps(payload, ensure_ascii=False),
                        source_format="tencent_json",
                    )

    def test_cli_envelope_rejects_additional_pages(self):
        payload = json.loads(fixture("fictional_tmeet_cli.json"))
        payload["data"]["more"] = True
        with self.assertRaises(ValueError):
            parse_transcript(
                json.dumps(payload, ensure_ascii=False), source_format="tencent_json"
            )

    def test_cli_envelope_rejects_incomplete_transcripts(self):
        payload = json.loads(fixture("fictional_tmeet_cli.json"))
        payload["data"]["minutes"]["is_transcripts_complete"] = False
        with self.assertRaises(ValueError):
            parse_transcript(
                json.dumps(payload, ensure_ascii=False), source_format="tencent_json"
            )

    def test_invalid_cli_clock_time_fails_closed(self):
        payload = json.loads(fixture("fictional_tmeet_cli.json"))
        payload["data"]["minutes"]["paragraphs"][0]["start_time"] = "00:99:00"
        with self.assertRaisesRegex(ValueError, "invalid start/end times"):
            parse_transcript(
                json.dumps(payload, ensure_ascii=False),
                source_format="tencent_json",
            )


class ChunkingTests(unittest.TestCase):
    def long_turn_segments(self):
        text = fixture("fictional_long_turn.txt").strip().split("：", 1)[1]
        return [source_segment("turn-long", "王岚", text)]

    def test_default_target_range_is_eight_to_twelve_thousand_characters(self):
        self.assertEqual(8000, DEFAULT_MIN_CHARS)
        self.assertEqual(12000, DEFAULT_MAX_CHARS)

    def test_default_chunking_uses_default_min_and_max_constants(self):
        sentence = "这是用于验证默认切块边界的虚构会议句子。"
        repetitions = (DEFAULT_MAX_CHARS * 2 // len(sentence)) + 1
        text = sentence * repetitions
        segments = [source_segment("default-long", "王岚", text)]
        chunks = chunk_segments(segments)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(
            all(len(chunk["text"]) <= DEFAULT_MAX_CHARS for chunk in chunks)
        )
        self.assertTrue(
            all(
                len(chunk["text"]) >= DEFAULT_MIN_CHARS
                for chunk in chunks[:-1]
            )
        )

    def test_chunk_size_is_configurable(self):
        chunks = chunk_segments(
            self.long_turn_segments(), min_chars=40, max_chars=80
        )
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(item["text"]) <= 80 for item in chunks))
        self.assertTrue(all(len(item["text"]) >= 40 for item in chunks[:-1]))

    def test_short_turns_are_not_split_mid_sentence(self):
        segments = [
            source_segment("turn-a", "林晓", "我们先确认虚构测试安排。"),
            source_segment("turn-b", "周宁", "测试数据已经准备好。"),
            source_segment("turn-c", "林晓", "下一步检查联调环境。"),
        ]
        chunks = chunk_segments(segments, min_chars=20, max_chars=40)
        for segment in segments:
            occurrences = sum(
                segment["text"] in chunk["text"] for chunk in chunks
            )
            self.assertEqual(1, occurrences)

    def test_overlong_turn_is_split_at_sentence_endings(self):
        chunks = chunk_segments(
            self.long_turn_segments(), min_chars=25, max_chars=45
        )
        self.assertGreater(len(chunks), 1)
        self.assertTrue(
            all(chunk["text"].rstrip().endswith("。") for chunk in chunks)
        )

    def test_continuation_chunks_keep_original_speaker(self):
        chunks = chunk_segments(
            self.long_turn_segments(), min_chars=25, max_chars=45
        )
        speakers = [
            fragment["speaker"]
            for chunk in chunks
            for fragment in chunk["segments"]
        ]
        self.assertTrue(speakers)
        self.assertEqual({"王岚"}, set(speakers))

    def test_overlong_turn_chunks_reconstruct_source_after_deduplication(self):
        segments = self.long_turn_segments()
        chunks = chunk_segments(
            segments, min_chars=25, max_chars=45, overlap_segments=1
        )
        unique_fragments = {}
        for chunk in chunks:
            for fragment in chunk["segments"]:
                key = (
                    fragment["segment_id"],
                    fragment["start_offset"],
                    fragment["end_offset"],
                )
                unique_fragments.setdefault(key, fragment)
        ordered_fragments = sorted(
            unique_fragments.values(), key=lambda item: item["start_offset"]
        )
        reconstructed = "".join(
            fragment["text"] for fragment in ordered_fragments
        )
        self.assertEqual(segments[0]["text"], reconstructed)

    def test_overlap_reuses_original_segment_ids(self):
        segments = [
            source_segment("turn-a", "林晓", "我们先确认虚构测试安排。"),
            source_segment("turn-b", "周宁", "测试数据已经准备好。"),
            source_segment("turn-c", "林晓", "下一步检查联调环境。"),
            source_segment("turn-d", "周宁", "最后复核测试记录。"),
        ]
        chunks = chunk_segments(
            segments, min_chars=20, max_chars=40, overlap_segments=1
        )
        self.assertGreater(len(chunks), 1)
        self.assertEqual(
            chunks[0]["segment_ids"][-1], chunks[1]["segment_ids"][0]
        )
        original_ids = {item["segment_id"] for item in segments}
        self.assertTrue(set(chunks[1]["segment_ids"]).issubset(original_ids))

    def test_default_overlap_reuses_one_turn_and_reconstructs_losslessly(self):
        segments = [
            source_segment("turn-a", "林晓", "我们先确认虚构测试安排。"),
            source_segment("turn-b", "周宁", "测试数据已经准备好。"),
            source_segment("turn-c", "林晓", "下一步检查联调环境。"),
            source_segment("turn-d", "周宁", "最后复核测试记录。"),
        ]
        chunks = chunk_segments(segments, min_chars=20, max_chars=40)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(
            chunks[0]["segment_ids"][-1], chunks[1]["segment_ids"][0]
        )
        self.assertEqual(
            len(segments) + 1,
            sum(len(chunk["segments"]) for chunk in chunks),
        )
        self.assertTrue(all(len(chunk["text"]) <= 40 for chunk in chunks))
        unique_segments = {}
        for chunk in chunks:
            for fragment in chunk["segments"]:
                unique_segments.setdefault(fragment["segment_id"], fragment)
        reconstructed = "".join(
            unique_segments[item["segment_id"]]["text"] for item in segments
        )
        self.assertEqual("".join(item["text"] for item in segments), reconstructed)

    def test_overlap_chunks_reconstruct_source_in_original_order(self):
        segments = [
            source_segment("turn-a", "林晓", "我们先确认虚构测试安排。"),
            source_segment("turn-b", "周宁", "测试数据已经准备好。"),
            source_segment("turn-c", "林晓", "下一步检查联调环境。"),
            source_segment("turn-d", "周宁", "最后复核测试记录。"),
        ]
        chunks = chunk_segments(
            segments, min_chars=20, max_chars=40, overlap_segments=1
        )
        unique_segments = {}
        for chunk in chunks:
            for fragment in chunk["segments"]:
                unique_segments.setdefault(fragment["segment_id"], fragment)
        reconstructed = "".join(
            unique_segments[item["segment_id"]]["text"] for item in segments
        )
        self.assertEqual(
            "".join(item["text"] for item in segments), reconstructed
        )


class ManifestTests(unittest.TestCase):
    def new_manifest(self):
        chunks = [
            {"chunk_id": "chunk-a", "text": "甲"},
            {"chunk_id": "chunk-b", "text": "乙"},
            {"chunk_id": "chunk-c", "text": "丙"},
        ]
        return create_manifest(chunks)

    def manifest_with_statuses(self, statuses):
        manifest = self.new_manifest()
        for item, status in zip(manifest["chunks"], statuses):
            item["status"] = status
        return manifest

    def test_manifest_initializes_every_chunk_as_pending(self):
        manifest = self.new_manifest()
        self.assertEqual(
            ["pending", "pending", "pending"],
            [item["status"] for item in manifest["chunks"]],
        )

    def test_all_succeeded_chunks_allow_manifest_completion(self):
        manifest = self.manifest_with_statuses(
            ["succeeded", "succeeded", "succeeded"]
        )
        self.assertTrue(is_manifest_complete(manifest))

    def test_pending_chunk_prevents_manifest_completion(self):
        manifest = self.manifest_with_statuses(
            ["succeeded", "pending", "succeeded"]
        )
        self.assertFalse(is_manifest_complete(manifest))

    def test_failed_chunk_prevents_manifest_completion(self):
        manifest = self.manifest_with_statuses(
            ["succeeded", "failed", "succeeded"]
        )
        self.assertFalse(is_manifest_complete(manifest))

    def test_resume_includes_pending_and_failed_chunks(self):
        manifest = self.manifest_with_statuses(
            ["pending", "failed", "succeeded"]
        )
        self.assertEqual(
            {"chunk-a", "chunk-b"}, set(chunks_to_resume(manifest))
        )

    def test_resume_with_all_succeeded_chunks_returns_empty(self):
        manifest = self.manifest_with_statuses(
            ["succeeded", "succeeded", "succeeded"]
        )
        self.assertEqual([], chunks_to_resume(manifest))

    def test_complete_rejects_non_string_status_values(self):
        for status in ([], {}):
            manifest = self.manifest_with_statuses(
                ["succeeded", status, "succeeded"]
            )
            with self.subTest(status=status):
                with self.assertRaises(ValueError):
                    is_manifest_complete(manifest)

    def test_resume_rejects_non_string_status_values(self):
        for status in ([], {}):
            manifest = self.manifest_with_statuses(
                ["succeeded", status, "succeeded"]
            )
            with self.subTest(status=status):
                with self.assertRaises(ValueError):
                    chunks_to_resume(manifest)


if __name__ == "__main__":
    unittest.main()
