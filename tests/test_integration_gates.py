"""Integration regression tests for deterministic meeting-note quality gates."""

import copy
import hashlib
import importlib
import json
import unittest

from meeting_recording_notes.prepare_transcript import parse_transcript

verify_module = importlib.import_module("meeting_recording_notes.verify_notes")


def tencent_paragraph(text="会议内容。", pid="pid-1"):
    return {
        "pid": pid,
        "start_time": 0,
        "end_time": 1000,
        "speaker": {"user_name": "林晓"},
        "sentences": [{"words": [{"text": text}]}],
    }


class TencentInputCompletenessTests(unittest.TestCase):
    def test_denied_is_an_alias_for_no_permission_ranges(self):
        denied = [{"start": 1000, "end": 2000, "reason": "无权限"}]
        raw = json.dumps(
            {"paragraphs": [tencent_paragraph()], "denied": denied},
            ensure_ascii=False,
        )
        result = parse_transcript(raw, source_format="tencent_json")
        self.assertEqual(denied, result["no_permission_ranges"])

    def test_explicit_no_permission_ranges_override_denied(self):
        explicit = [{"start": 3000, "end": 4000}]
        raw = json.dumps(
            {
                "paragraphs": [tencent_paragraph()],
                "no_permission_ranges": explicit,
                "denied": [{"start": 1000, "end": 2000}],
            }
        )
        result = parse_transcript(raw, "tencent_json")
        self.assertEqual(explicit, result["no_permission_ranges"])

    def test_explicit_null_no_permission_ranges_cannot_mask_denied(self):
        raw = json.dumps(
            {
                "paragraphs": [tencent_paragraph()],
                "no_permission_ranges": None,
                "denied": [{"start": 1000, "end": 2000}],
            }
        )
        with self.assertRaises(ValueError):
            parse_transcript(raw, "tencent_json")

    def test_non_array_permission_ranges_fail_closed(self):
        for value in (None, {"start": 1000}, "1000-2000", 42):
            with self.subTest(value=value):
                raw = json.dumps(
                    {
                        "paragraphs": [tencent_paragraph()],
                        "no_permission_ranges": value,
                    }
                )
                with self.assertRaises(ValueError):
                    parse_transcript(raw, "tencent_json")

    def test_absent_permission_fields_default_to_empty_array(self):
        raw = json.dumps({"paragraphs": [tencent_paragraph()]})
        result = parse_transcript(raw, "tencent_json")
        self.assertEqual([], result["no_permission_ranges"])

    def test_raw_paragraphs_take_priority_and_detect_conflicts(self):
        deduplicated = tencent_paragraph(text="已去重内容。")
        first = tencent_paragraph(text="第一版内容。")
        conflicting = tencent_paragraph(text="冲突内容。")
        payload = {
            "paragraphs": [deduplicated],
            "raw_paragraphs": [first, conflicting],
        }
        with self.assertRaises(ValueError):
            parse_transcript(json.dumps(payload, ensure_ascii=False), "tencent_json")

        payload["raw_paragraphs"] = [first]
        result = parse_transcript(json.dumps(payload, ensure_ascii=False), "tencent_json")
        self.assertEqual("第一版内容。", result["segments"][0]["text"])


def empty_evidence_card(chunk_id="chunk-0001"):
    return {
        "chunk_id": chunk_id,
        "topic": "",
        "unit_or_speaker": "",
        "facts": [],
        "decisions": [],
        "proposals": [],
        "leadership_requirements": [],
        "actions": [],
        "open_questions": [],
        "uncertainties": [],
    }


def formal_item(item_id="fact-1", text="会议内容。"):
    return {
        "id": item_id,
        "text": text,
        "segment_ids": ["seg-1"],
        "quote": "会议内容。",
        "evidence_status": "pending",
    }


class EvidenceCardSchemaTests(unittest.TestCase):
    def setUp(self):
        self.validate = getattr(verify_module, "validate_evidence_card", None)
        self.assertIsNotNone(self.validate, "validate_evidence_card API is required")

    def test_complete_empty_card_is_valid_and_chunk_id_is_bound(self):
        self.assertEqual([], self.validate(empty_evidence_card(), "chunk-0001"))
        issues = self.validate(empty_evidence_card(), "chunk-other")
        self.assertIn("chunk_id_mismatch", {issue["type"] for issue in issues})

    def test_empty_object_reports_required_fields(self):
        issues = self.validate({})
        missing = [issue for issue in issues if issue["type"] == "missing_required_field"]
        self.assertEqual(10, len(missing))
        self.assertIn("chunk_id", {issue["path"] for issue in missing})

    def test_category_containers_and_formal_item_fields_are_checked(self):
        card = empty_evidence_card()
        card["facts"] = {}
        card["decisions"] = [{}]
        issues = self.validate(card)
        types = {issue["type"] for issue in issues}
        self.assertIn("invalid_category_container", types)
        self.assertIn("missing_item_field", types)
        decision_paths = {issue["path"] for issue in issues}
        self.assertIn("decisions[0].status", decision_paths)
        self.assertIn("decisions[0].segment_ids", decision_paths)

    def test_forbidden_status_and_duplicate_ids_are_rejected(self):
        fact = formal_item("shared-id")
        fact["status"] = "active"
        proposal = formal_item("shared-id")
        card = empty_evidence_card()
        card["facts"] = [fact]
        card["proposals"] = [proposal]
        types = {issue["type"] for issue in self.validate(card)}
        self.assertIn("unexpected_status", types)
        self.assertIn("duplicate_item_id", types)

    def test_leadership_action_status_and_action_fields_are_required(self):
        leadership = formal_item("lead-1")
        leadership["status"] = "pending"
        action = formal_item("action-1")
        action["status"] = "active"
        card = empty_evidence_card()
        card["leadership_requirements"] = [leadership]
        card["actions"] = [action]
        issues = self.validate(card)
        paths = {issue["path"] for issue in issues}
        self.assertIn("leadership_requirements[0].status", paths)
        for field in ("owner", "due", "dependency"):
            self.assertIn(f"actions[0].{field}", paths)


def integration_segments():
    return [
        {"segment_id": "seg-1", "speaker": "林晓", "text": "会议内容。"},
        {"segment_id": "seg-2", "speaker": "周宁", "text": "其他议题。"},
    ]


class NotesSchemaTests(unittest.TestCase):
    def test_invalid_core_and_noncore_containers_fail_closed(self):
        for category in ("decisions", "proposals"):
            with self.subTest(category=category):
                result = verify_module.verify_notes(
                    {category: {"not": "a list"}}, integration_segments()
                )
                self.assertEqual([], result["notes"][category])
                self.assertIn(
                    "invalid_notes_schema",
                    {entry["type"] for entry in result["anomalies"]},
                )

    def test_missing_formal_item_fields_fail_closed(self):
        for category, field in (
            ("facts", "text"),
            ("decisions", "evidence_status"),
            ("proposals", "quote"),
        ):
            with self.subTest(category=category, field=field):
                item = formal_item()
                if category == "decisions":
                    item["status"] = "decided"
                del item[field]
                result = verify_module.verify_notes(
                    {category: [item]}, integration_segments()
                )
                self.assertEqual([], result["notes"][category])
                self.assertIn(
                    "invalid_item_schema",
                    {entry["type"] for entry in result["anomalies"]},
                )


class NotesIdentityAndStatusTests(unittest.TestCase):
    def test_nonstatus_categories_reject_status_fields(self):
        for category in ("facts", "proposals", "open_questions", "uncertainties"):
            with self.subTest(category=category):
                item = formal_item(f"{category}-status")
                item["status"] = "active"
                result = verify_module.verify_notes(
                    {category: [item]}, integration_segments()
                )
                self.assertEqual([], result["notes"][category])
                self.assertIn(
                    "unexpected_status",
                    {entry["type"] for entry in result["anomalies"]},
                )

    def test_duplicate_ids_across_categories_fail_closed(self):
        fact = formal_item("shared-id")
        proposal = formal_item("shared-id")
        result = verify_module.verify_notes(
            {"facts": [fact], "proposals": [proposal]}, integration_segments()
        )
        self.assertEqual([], result["notes"]["facts"])
        self.assertEqual([], result["notes"]["proposals"])
        self.assertIn(
            "duplicate_item_id",
            {entry["type"] for entry in result["anomalies"]},
        )


class EvidenceStatusMatrixTests(unittest.TestCase):
    def test_pending_is_promoted_and_invalid_evidence_status_is_removed(self):
        pending = formal_item("fact-pending")
        invalid = formal_item("fact-invalid")
        invalid["evidence_status"] = "unverified"
        result = verify_module.verify_notes(
            {"facts": [pending, invalid]}, integration_segments()
        )
        retained = result["notes"]["facts"]
        self.assertEqual(["fact-pending"], [item["id"] for item in retained])
        self.assertEqual("verified", retained[0]["evidence_status"])
        self.assertIn(
            "invalid_evidence_status",
            {entry["type"] for entry in result["anomalies"]},
        )

    def test_category_statuses_are_restricted(self):
        cases = (
            ("decisions", "suggested"),
            ("leadership_requirements", "pending"),
            ("actions", "pending"),
        )
        for category, status in cases:
            with self.subTest(category=category, status=status):
                item = formal_item(f"{category}-status")
                item["status"] = status
                if category == "actions":
                    item.update({"owner": "", "due": "", "dependency": ""})
                result = verify_module.verify_notes(
                    {category: [item]}, integration_segments()
                )
                self.assertEqual([], result["notes"][category])
                self.assertIn(
                    "invalid_status",
                    {entry["type"] for entry in result["anomalies"]},
                )

    def test_superseded_status_without_link_fails_closed(self):
        item = formal_item("decision-superseded")
        item["status"] = "superseded"
        result = verify_module.verify_notes(
            {"decisions": [item]}, integration_segments()
        )
        self.assertEqual([], result["notes"]["decisions"])
        self.assertIn(
            "invalid_superseded_by",
            {entry["type"] for entry in result["anomalies"]},
        )


class FullCategoryEvidenceTests(unittest.TestCase):
    def test_noncore_categories_require_quote_in_cited_segments(self):
        for category in ("proposals", "open_questions", "uncertainties"):
            with self.subTest(category=category):
                valid = formal_item(f"{category}-valid")
                wrong = formal_item(f"{category}-wrong", text="其他议题。")
                wrong["quote"] = "其他议题。"  # Exists only in uncited seg-2.
                result = verify_module.verify_notes(
                    {category: [valid, wrong]}, integration_segments()
                )
                self.assertEqual(
                    [f"{category}-valid"],
                    [item["id"] for item in result["notes"][category]],
                )
                self.assertIn(
                    "quote_not_found",
                    {entry["type"] for entry in result["anomalies"]},
                )

    def test_action_dependency_requires_literal_evidence(self):
        action = formal_item("action-dependency")
        action.update(
            {
                "status": "active",
                "owner": "周宁",
                "due": "下周一",
                "dependency": "测试环境",
            }
        )
        result = verify_module.verify_notes(
            {"actions": [action]}, integration_segments()
        )
        retained = result["notes"]["actions"]
        self.assertEqual(1, len(retained))
        for field in ("owner", "due", "dependency"):
            self.assertEqual("", retained[0][field])
        types = {entry["type"] for entry in result["anomalies"]}
        self.assertIn("unsupported_dependency", types)


def complete_final_markdown():
    return (
        "---\n"
        "title: 云杉项目联调会\n"
        "date: 2026-12-21\n"
        "tags: [学习笔记, 综合]\n"
        "source: 录音逐字稿\n"
        "source_url: \"\"\n"
        "---\n"
        "# 云杉项目联调会\n\n"
        "## 会议信息\n\n"
        "- 日期：2026-12-21\n"
        "- 来源：录音逐字稿\n"
        "- 议题：云杉项目联调会\n\n"
        "## 核心结论\n\n"
        "预算3.5万元、1,000元，完成率50%，依据发改〔2026〕3号，日期2026-12-21。\n"
    )


class FinalMarkdownGateTests(unittest.TestCase):
    def validate(self, markdown, **kwargs):
        try:
            return verify_module.validate_markdown(markdown, **kwargs)
        except TypeError as exc:
            self.fail(f"extended validate_markdown API is required: {exc}")

    def test_final_numbers_use_sources_and_metadata_with_decimal_equivalence(self):
        segments = [
            {
                "segment_id": "seg-1",
                "speaker": "林晓",
                "text": "预算3.50万元、1000元，完成率50%，依据发改〔2026〕3号，日期2026-12-21。",
            }
        ]
        self.assertEqual(
            [],
            self.validate(
                complete_final_markdown(),
                segments=segments,
                metadata={"title": "云杉项目联调会"},
                require_frontmatter=True,
            ),
        )
        forged = complete_final_markdown().replace("3.5万元", "3.6万元")
        self.assertIn(
            "unexpected_final_number",
            self.validate(forged, segments=segments, metadata={}),
        )

    def test_final_numbers_beyond_decimal_context_precision_are_not_rounded(self):
        source_number = "123456789012345678901234567890"
        forged_number = source_number[:-1] + "1"
        source_text = f"预算{source_number}元，另有7项安排。"
        segments = [
            {
                "segment_id": "seg-high-precision-final",
                "speaker": "林晓",
                "text": source_text,
            }
        ]
        self.assertEqual(
            [], self.validate(source_text, segments=segments, metadata={})
        )
        forged = f"预算{forged_number}元，另有7项安排。"
        self.assertIn(
            "unexpected_final_number",
            self.validate(forged, segments=segments, metadata={}),
        )

    def test_final_dates_and_document_numbers_are_checked_as_structures(self):
        segments = [
            {
                "segment_id": "seg-date",
                "speaker": "林晓",
                "text": "会议于2026年3月12日依据〔2026〕21号执行。",
            }
        ]
        valid = "会议于2026-03-12依据〔2026〕21号执行。\n"
        self.assertEqual([], self.validate(valid, segments=segments))
        wrong_date = valid.replace("2026-03-12", "2026-12-03")
        self.assertIn(
            "unexpected_final_date", self.validate(wrong_date, segments=segments)
        )
        wrong_document = valid.replace("〔2026〕21号", "〔12〕21号")
        self.assertIn(
            "unexpected_final_document_number",
            self.validate(wrong_document, segments=segments),
        )

    def test_fullwidth_final_date_must_match_source(self):
        segments = [
            {
                "segment_id": "seg-fullwidth-date",
                "speaker": "林晓",
                "text": "会议于2026年3月12日执行。",
            }
        ]
        candidate = "会议于２０２６年１２月３日执行。"
        self.assertIn(
            "unexpected_final_date", self.validate(candidate, segments=segments)
        )

    def test_fullwidth_invalid_final_date_is_rejected(self):
        text = "会议于２０２６年２月３０日执行。"
        segments = [
            {
                "segment_id": "seg-invalid-fullwidth-date",
                "speaker": "林晓",
                "text": text,
            }
        ]
        self.assertIn("invalid_final_date", self.validate(text, segments=segments))

    def test_valid_fullwidth_final_date_matches_corresponding_source(self):
        segments = [
            {
                "segment_id": "seg-valid-fullwidth-date",
                "speaker": "林晓",
                "text": "会议于2026年3月12日执行。",
            }
        ]
        candidate = "会议于２０２６年３月１２日执行。"
        self.assertEqual([], self.validate(candidate, segments=segments))

    def test_invalid_body_calendar_dates_fail_without_skipping_number_checks(self):
        for invalid_date in ("2026年2月30日", "2026-02-30"):
            with self.subTest(invalid_date=invalid_date):
                markdown = f"会议日期{invalid_date}，另有7项安排。"
                issues = self.validate(markdown, segments=integration_segments())
                self.assertIn("invalid_final_date", issues)
                self.assertIn("unexpected_final_number", issues)

        for valid_date in ("2026年2月28日", "2026-02-28"):
            with self.subTest(valid_date=valid_date):
                markdown = f"会议日期{valid_date}，另有7项安排。"
                segments = [
                    {
                        "segment_id": "seg-valid-calendar-date",
                        "speaker": "林晓",
                        "text": markdown,
                    }
                ]
                self.assertEqual([], self.validate(markdown, segments=segments))

    def test_meeting_name_is_reused_in_frontmatter_heading_and_agenda(self):
        for label, old, new in (
            ("heading", "# 云杉项目联调会", "# 云杉项目讨论"),
            ("agenda", "- 议题：云杉项目联调会", "- 议题：云杉项目年度联调与风险研判"),
        ):
            with self.subTest(field=label):
                candidate = complete_final_markdown().replace(old, new)
                self.assertIn(
                    "meeting_name_mismatch",
                    self.validate(candidate, require_frontmatter=True),
                )

        missing_agenda = complete_final_markdown().replace(
            "- 议题：云杉项目联调会\n", ""
        )
        self.assertIn(
            "meeting_name_mismatch",
            self.validate(missing_agenda, require_frontmatter=True),
        )

    def test_file_name_reuses_date_and_meeting_name_with_filesystem_escaping(self):
        self.assertEqual(
            [],
            self.validate(
                complete_final_markdown(),
                require_frontmatter=True,
                file_name="2026-12-21 云杉项目联调会.md",
            ),
        )
        for wrong_name in (
            "2026-12-21 云杉项目讨论.md",
            "云杉项目联调会.md",
            "2026-12-22 云杉项目联调会.md",
        ):
            with self.subTest(file_name=wrong_name):
                self.assertIn(
                    "meeting_name_mismatch",
                    self.validate(
                        complete_final_markdown(),
                        require_frontmatter=True,
                        file_name=wrong_name,
                    ),
                )

        escaped = complete_final_markdown().replace("云杉项目联调会", "云杉/项目联调会")
        self.assertEqual(
            [],
            self.validate(
                escaped,
                require_frontmatter=True,
                file_name="2026-12-21 云杉_项目联调会.md",
            ),
        )

    def test_duplicate_frontmatter_title_fails_closed(self):
        for second_title in ("云杉项目联调会", "通用录制名"):
            with self.subTest(second_title=second_title):
                candidate = complete_final_markdown().replace(
                    "title: 云杉项目联调会\n",
                    f"title: 云杉项目联调会\ntitle: {second_title}\n",
                )
                self.assertIn(
                    "duplicate_frontmatter_field",
                    self.validate(candidate, require_frontmatter=True),
                )

    def test_canonical_metadata_meeting_name_is_enforced(self):
        self.assertEqual(
            [],
            self.validate(
                complete_final_markdown(),
                require_frontmatter=True,
                metadata={
                    "title": "云杉项目联调会",
                    "meeting_name": "云杉项目联调会",
                },
            ),
        )
        for metadata in (
            {"meeting_name": "通用录制名"},
            {"title": "云杉项目联调会", "meeting_name": "通用录制名"},
        ):
            with self.subTest(metadata=metadata):
                self.assertIn(
                    "frontmatter_metadata_mismatch",
                    self.validate(
                        complete_final_markdown(),
                        require_frontmatter=True,
                        metadata=metadata,
                    ),
                )

    def test_agenda_must_belong_to_single_meeting_information_section(self):
        for old, new in (
            ("## 会议信息", "## 其他章节"),
            ("## 会议信息\n\n", ""),
            ("## 核心结论", "## 会议信息\n\n## 核心结论"),
        ):
            with self.subTest(replacement=(old, new)):
                candidate = complete_final_markdown().replace(old, new)
                self.assertIn(
                    "meeting_name_mismatch",
                    self.validate(candidate, require_frontmatter=True),
                )

    def test_file_name_replaces_trailing_dots_instead_of_deleting_them(self):
        candidate = complete_final_markdown().replace("云杉项目联调会", "云杉项目联调会.")
        self.assertEqual(
            [],
            self.validate(
                candidate,
                require_frontmatter=True,
                file_name="2026-12-21 云杉项目联调会_.md",
            ),
        )

    def test_file_name_rejects_control_characters_in_full_path(self):
        for file_name in (
            "/bad\x00dir/2026-12-21 云杉项目联调会.md",
            "C:\\bad\x01dir\\2026-12-21 云杉项目联调会.md",
            "/bad\x7fdir/2026-12-21 云杉项目联调会.md",
            "/bad\x85dir/2026-12-21 云杉项目联调会.md",
        ):
            with self.subTest(file_name=file_name):
                self.assertIn(
                    "meeting_name_mismatch",
                    self.validate(
                        complete_final_markdown(),
                        require_frontmatter=True,
                        file_name=file_name,
                    ),
                )

    def test_meeting_name_rejects_unicode_control_characters(self):
        for control in ("\x00", "\x7f", "\x85", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\n", "\r"):
            with self.subTest(control=repr(control)):
                candidate = complete_final_markdown().replace(
                    "云杉项目联调会", f"云杉{control}项目联调会"
                )
                for file_name in (
                    None,
                    "2026-12-21 云杉.md",
                    "2026-12-21 云杉_项目联调会.md",
                ):
                    kwargs = {"require_frontmatter": True}
                    if file_name is not None:
                        kwargs["file_name"] = file_name
                    self.assertIn(
                        "meeting_name_mismatch",
                        self.validate(candidate, **kwargs),
                    )

    def test_multiline_title_cannot_hide_as_unknown_frontmatter_key(self):
        candidate = complete_final_markdown().replace(
            "云杉项目联调会", "云杉\n项目:联调会"
        )
        self.assertIn(
            "meeting_name_mismatch",
            self.validate(candidate, require_frontmatter=True),
        )

    def test_meeting_name_rejects_edge_whitespace_instead_of_trimming(self):
        for name in (" 云杉项目联调会", "云杉项目联调会 "):
            with self.subTest(name=name):
                candidate = complete_final_markdown().replace(
                    "title: 云杉项目联调会", f'title: "{name}"'
                )
                for suffix in ("", "_"):
                    self.assertIn(
                        "meeting_name_mismatch",
                        self.validate(
                            candidate,
                            require_frontmatter=True,
                            metadata={"meeting_name": name},
                            file_name=f"2026-12-21 云杉项目联调会{suffix}.md",
                        ),
                    )

    def test_frontmatter_matches_supplied_metadata_values(self):
        segments = [
            {
                "segment_id": "seg-1",
                "speaker": "林晓",
                "text": "预算3.50万元、1000元，完成率50%，依据发改〔2026〕3号，日期2026-12-21。",
            }
        ]
        matching = {
            "title": "云杉项目联调会",
            "date": "2026-12-21",
            "source": "录音逐字稿",
            "source_url": "",
        }
        self.assertEqual(
            [],
            self.validate(
                complete_final_markdown(),
                segments=segments,
                metadata=matching,
                require_frontmatter=True,
            ),
        )
        for field, wrong_value in (
            ("title", "其他会议"),
            ("date", "2026-12-22"),
            ("source", "本地音频"),
            ("source_url", "https://example.test/other"),
        ):
            with self.subTest(field=field):
                metadata = dict(matching)
                metadata[field] = wrong_value
                self.assertIn(
                    "frontmatter_metadata_mismatch",
                    self.validate(
                        complete_final_markdown(),
                        metadata=metadata,
                        require_frontmatter=True,
                    ),
                )

    def test_required_frontmatter_is_complete_and_semantically_valid(self):
        self.assertIn("missing_frontmatter", self.validate("正文。", require_frontmatter=True))
        invalid = complete_final_markdown().replace("2026-12-21", "2026-02-30", 1)
        invalid = invalid.replace("tags: [学习笔记, 综合]", "tags: [其他]")
        invalid = invalid.replace("source: 录音逐字稿", "source: 网络摘要")
        invalid = invalid.replace('source_url: ""\n', "")
        issues = self.validate(invalid, require_frontmatter=True)
        for issue_type in ("invalid_date", "invalid_tags", "invalid_source", "missing_frontmatter_field"):
            self.assertIn(issue_type, issues)

    def test_template_and_process_residue_is_rejected(self):
        markdown = (
            "---\ntitle: 会议名称\ndate: YYYY-MM-DD\ntags: [学习笔记, 综合]\n"
            "source: 腾讯会议云录制\nsource_url: \"\"\n---\n"
            "# 会议名称\n\n<!-- 使用时替换标题 -->\n"
            "## 议题：按实际内容命名\n\n| 事项 |\n| --- |\n| 具体行动事项 |\n"
        )
        self.assertIn("template_residue", self.validate(markdown))


class ConfigurableFrontmatterProfileTests(unittest.TestCase):
    def generic_markdown(self):
        return (
            "---\n"
            "title: Cedar Pilot Review\n"
            "date: 2026-04-15\n"
            "tags: [meeting, project]\n"
            "source: local transcript\n"
            "source_url: \"\"\n"
            "---\n"
            "# Cedar Pilot Review\n\n"
            "## 会议信息\n\n"
            "- 议题：Cedar Pilot Review\n\n"
            "The team approved the fictional pilot.\n"
        )

    def test_generic_english_frontmatter_passes_without_fixed_profile(self):
        self.assertEqual(
            [],
            verify_module.validate_markdown(
                self.generic_markdown(),
                require_frontmatter=True,
                required_tags=(),
                allowed_sources=None,
            ),
        )

    def test_explicit_required_tags_and_allowed_sources_are_enforced(self):
        markdown = self.generic_markdown()
        self.assertEqual(
            [],
            verify_module.validate_markdown(
                markdown,
                require_frontmatter=True,
                required_tags=("meeting", "project"),
                allowed_sources=("local transcript", "upload"),
            ),
        )
        invalid = markdown.replace("tags: [meeting, project]", "tags: [other]")
        invalid = invalid.replace("source: local transcript", "source: web summary")
        issues = verify_module.validate_markdown(
            invalid,
            require_frontmatter=True,
            required_tags=("meeting", "project"),
            allowed_sources=("local transcript", "upload"),
        )
        self.assertIn("invalid_tags", issues)
        self.assertIn("invalid_source", issues)


class AnomalyLedgerTests(unittest.TestCase):
    def test_verify_anomalies_have_stable_serializable_content_hash_ids(self):
        item = formal_item("fact-wrong")
        item["quote"] = "不存在的原话。"
        first = verify_module.verify_notes({"facts": [item]}, integration_segments())
        second = verify_module.verify_notes({"facts": [item]}, integration_segments())
        self.assertTrue(first["anomalies"])
        for anomaly in first["anomalies"]:
            self.assertIsInstance(anomaly.get("anomaly_id"), str)
            self.assertRegex(anomaly["anomaly_id"], r"^[0-9a-f]{64}$")
        self.assertEqual(
            [entry["anomaly_id"] for entry in first["anomalies"]],
            [entry["anomaly_id"] for entry in second["anomalies"]],
        )
        json.dumps(first, ensure_ascii=False)


def independent_review_fixture():
    candidate = "# 云杉项目联调会\n\n终稿内容。\n"
    bad_item = formal_item("fact-wrong")
    bad_item["quote"] = "不存在的原话。"
    anomalies = verify_module.verify_notes(
        {"facts": [bad_item]}, integration_segments()
    )["anomalies"]
    manifest = {
        "chunks": [
            {"chunk_id": "chunk-0001", "text": "会议内容。", "status": "succeeded"}
        ]
    }
    cards = [empty_evidence_card()]
    report = {
        "pass": True,
        "findings": [
            {
                "severity": "nonblocking",
                "segment_id": "seg-1",
                "final_text": "终稿内容。",
                "problem": "可选编辑建议",
                "fix": "可进一步精简措辞",
            }
        ],
        "missing_topics": [],
        "checked_program_anomalies": True,
        "summary": "独立复审通过",
        "reviewer_id": "reviewer-independent",
        "candidate_sha256": hashlib.sha256(candidate.encode("utf-8")).hexdigest(),
        "chunk_reviews": [
            {
                "chunk_id": "chunk-0001",
                "reviewed": True,
                "status": "reviewed",
                "empty_evidence_confirmed": True,
            }
        ],
        "anomaly_dispositions": [
            {
                "anomaly_id": anomalies[0]["anomaly_id"],
                "disposition": "resolved",
                "reason": "已复核并修正",
            }
        ],
    }
    return {
        "report": report,
        "candidate_markdown": candidate,
        "manifest": manifest,
        "evidence_cards": cards,
        "all_anomalies": anomalies,
        "reviewer_id": "reviewer-independent",
        "forbidden_reviewer_ids": ("writer-a", "extractor-b"),
    }


class IndependentReviewGateTests(unittest.TestCase):
    def setUp(self):
        self.validate = getattr(verify_module, "validate_independent_review", None)
        self.assertIsNotNone(self.validate, "validate_independent_review API is required")
        self.fixture = independent_review_fixture()

    def review_types(self, fixture=None):
        issues = self.validate(**(fixture or self.fixture))
        return {issue["type"] for issue in issues}

    def test_complete_review_binds_candidate_and_allows_nonblocking_findings(self):
        self.assertEqual([], self.validate(**self.fixture))

    def test_summary_must_be_a_nonempty_string(self):
        for value in (None, 42, {}, [], "", "   \t"):
            with self.subTest(value=value):
                invalid = copy.deepcopy(self.fixture)
                invalid["report"]["summary"] = value
                issues = self.validate(**invalid)
                self.assertIn(
                    "invalid_review_field", {issue["type"] for issue in issues}
                )
                self.assertIn("summary", {issue["path"] for issue in issues})

    def test_missing_topics_must_be_an_array_of_nonempty_strings(self):
        for value in (None, "遗漏议题", {}, [""], ["   "], ["议题", 42]):
            with self.subTest(value=value):
                invalid = copy.deepcopy(self.fixture)
                invalid["report"]["missing_topics"] = value
                issues = self.validate(**invalid)
                self.assertIn(
                    "invalid_review_field", {issue["type"] for issue in issues}
                )
                self.assertIn("missing_topics", {issue["path"] for issue in issues})

    def test_pass_true_requires_empty_missing_topics(self):
        invalid = copy.deepcopy(self.fixture)
        invalid["report"]["missing_topics"] = ["虚构遗漏议题"]
        self.assertIn("missing_topics_present", self.review_types(invalid))

        nonpassing = copy.deepcopy(invalid)
        nonpassing["report"]["pass"] = False
        self.assertNotIn("missing_topics_present", self.review_types(nonpassing))

    def test_findings_require_all_five_string_fields(self):
        fields = ("severity", "segment_id", "final_text", "problem", "fix")
        for field in fields:
            for mutation in ("missing", "nonstring"):
                with self.subTest(field=field, mutation=mutation):
                    invalid = copy.deepcopy(self.fixture)
                    finding = invalid["report"]["findings"][0]
                    if mutation == "missing":
                        del finding[field]
                    else:
                        finding[field] = 42
                    issues = self.validate(**invalid)
                    self.assertIn(
                        "invalid_review_finding", {issue["type"] for issue in issues}
                    )
                    self.assertIn("findings[0]", {issue["path"] for issue in issues})

    def test_findings_reject_nonobjects_and_unknown_severity(self):
        for finding in ("畸形审查项", [], None):
            with self.subTest(finding=finding):
                invalid = copy.deepcopy(self.fixture)
                invalid["report"]["findings"] = [finding]
                self.assertIn("invalid_review_finding", self.review_types(invalid))

        invalid = copy.deepcopy(self.fixture)
        invalid["report"]["findings"][0]["severity"] = "critical"
        self.assertIn("invalid_review_finding", self.review_types(invalid))

    def test_candidate_reviewer_manifest_and_blocking_state_are_enforced(self):
        old_candidate = copy.deepcopy(self.fixture)
        old_candidate["report"]["candidate_sha256"] = "0" * 64
        self.assertIn("candidate_hash_mismatch", self.review_types(old_candidate))

        forbidden = copy.deepcopy(self.fixture)
        forbidden["forbidden_reviewer_ids"] = ("reviewer-independent",)
        self.assertIn("forbidden_reviewer", self.review_types(forbidden))

        incomplete = copy.deepcopy(self.fixture)
        incomplete["manifest"]["chunks"][0]["status"] = "pending"
        self.assertIn("manifest_incomplete", self.review_types(incomplete))

        blocking = copy.deepcopy(self.fixture)
        blocking["report"]["findings"][0]["severity"] = "blocking"
        self.assertIn("blocking_findings_present", self.review_types(blocking))

    def test_chunk_empty_evidence_and_anomaly_coverage_are_required(self):
        missing_chunk = copy.deepcopy(self.fixture)
        missing_chunk["report"]["chunk_reviews"] = []
        self.assertIn("missing_chunk_review", self.review_types(missing_chunk))

        unconfirmed = copy.deepcopy(self.fixture)
        unconfirmed["report"]["chunk_reviews"][0]["empty_evidence_confirmed"] = False
        self.assertIn("empty_evidence_not_confirmed", self.review_types(unconfirmed))

        missing_anomaly = copy.deepcopy(self.fixture)
        missing_anomaly["report"]["anomaly_dispositions"] = []
        self.assertIn("missing_anomaly_disposition", self.review_types(missing_anomaly))

    def test_chunk_reviews_require_reviewed_status(self):
        for status in (None, "pending", True):
            with self.subTest(status=status):
                invalid = copy.deepcopy(self.fixture)
                review = invalid["report"]["chunk_reviews"][0]
                if status is None:
                    del review["status"]
                else:
                    review["status"] = status
                self.assertIn("invalid_chunk_review_status", self.review_types(invalid))

    def test_every_anomaly_disposition_requires_a_nonempty_reason(self):
        for reason in (None, "", "   ", 42):
            with self.subTest(reason=reason):
                invalid = copy.deepcopy(self.fixture)
                disposition = invalid["report"]["anomaly_dispositions"][0]
                if reason is None:
                    del disposition["reason"]
                else:
                    disposition["reason"] = reason
                self.assertIn("invalid_anomaly_reason", self.review_types(invalid))

    def test_reviewer_ids_must_be_nonempty_strings(self):
        cases = (
            ("", ""),
            ("reviewer-independent", ""),
            ("", "reviewer-independent"),
        )
        for actual, reported in cases:
            with self.subTest(actual=actual, reported=reported):
                invalid = copy.deepcopy(self.fixture)
                invalid["reviewer_id"] = actual
                invalid["report"]["reviewer_id"] = reported
                self.assertIn("invalid_reviewer_id", self.review_types(invalid))

    def test_duplicate_chunk_review_is_rejected(self):
        invalid = copy.deepcopy(self.fixture)
        invalid["report"]["chunk_reviews"].append(
            copy.deepcopy(invalid["report"]["chunk_reviews"][0])
        )
        self.assertIn("duplicate_chunk_review", self.review_types(invalid))

    def test_duplicate_manifest_chunk_id_is_rejected(self):
        invalid = copy.deepcopy(self.fixture)
        invalid["manifest"]["chunks"].append(
            copy.deepcopy(invalid["manifest"]["chunks"][0])
        )
        self.assertIn("duplicate_manifest_chunk_id", self.review_types(invalid))

    def test_non_list_program_anomaly_ledger_is_rejected(self):
        invalid = copy.deepcopy(self.fixture)
        invalid["all_anomalies"] = {"not": "a list"}
        invalid["report"]["anomaly_dispositions"] = []
        self.assertIn("invalid_program_anomalies", self.review_types(invalid))

    def test_missing_report_fields_cannot_pass(self):
        empty = copy.deepcopy(self.fixture)
        empty["report"] = {}
        self.assertIn("missing_review_field", self.review_types(empty))


if __name__ == "__main__":
    unittest.main()
