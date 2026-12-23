"""Contracts for meeting_recording_notes.light_notes (all fixtures are fictional)."""

import hashlib
import json
import pathlib
import tempfile
import unittest

from meeting_recording_notes.light_notes import (
    create_light_run_dir,
    validate_light_markdown,
    validate_light_review,
    verify_quote_ledger,
    write_text_no_overwrite,
)


def sample_segments():
    return [
        {
            "segment_id": "md-0001",
            "speaker": "林澈",
            "text": "我们先核对虚构星舟项目的联调环境。",
        },
        {
            "segment_id": "md-0002",
            "speaker": "林澈",
            "text": "确认无误后再安排演练。",
        },
        {
            "segment_id": "md-0003",
            "speaker": "苏遥",
            "text": "演练安排需要保留完整记录。",
        },
        {
            "segment_id": "md-0004",
            "speaker": "",
            "text": "无人标注段落补充说明。",
        },
    ]


def ledger_item(quote, speaker, fragments):
    return {
        "quote": quote,
        "speaker": speaker,
        "fragments": [
            {"text": text, "segment_ids": list(ids)} for text, ids in fragments
        ],
    }


class VerifyQuoteLedgerTests(unittest.TestCase):
    def verify(self, ledger, **kwargs):
        params = {"segments": sample_segments()}
        params.update(kwargs)
        return verify_quote_ledger(ledger, params.pop("segments"), **params)

    def test_valid_single_fragment_and_candidate(self):
        ledger = {
            "quotes": [
                ledger_item(
                    "我们先核对虚构星舟项目的联调环境。",
                    "林澈",
                    [("我们先核对虚构星舟项目的联调环境。", ["md-0001"])],
                )
            ]
        }
        self.assertEqual([], self.verify(ledger))
        self.assertEqual(
            [],
            self.verify(
                ledger,
                candidate_markdown="正文引用：“我们先核对虚构星舟项目的联调环境。”",
                source_text="任意非空原文",
            ),
        )

    def test_ellipsis_normalization_in_display_quote(self):
        ledger = {
            "quotes": [
                ledger_item(
                    "我们先核对……确认无误后再安排演练。",
                    "林澈",
                    [
                        ("我们先核对虚构星舟项目的联调环境。", ["md-0001"]),
                        ("确认无误后再安排演练。", ["md-0002"]),
                    ],
                )
            ]
        }
        # quote with …… normalizes to …, but fragment 1 text here also includes extra words
        # Adjust fragment 1 to exact prefix so display matches literal join.
        ledger["quotes"][0]["fragments"][0]["text"] = "我们先核对"
        self.assertEqual([], self.verify(ledger))

    def test_display_quote_mismatch(self):
        ledger = {
            "quotes": [
                ledger_item(
                    "我们先核对 确认无误后再安排演练。",
                    "林澈",
                    [
                        ("我们先核对", ["md-0001"]),
                        ("确认无误后再安排演练。", ["md-0002"]),
                    ],
                )
            ]
        }
        self.assertIn("display_quote_mismatch", self.verify(ledger))

    def test_quote_not_in_candidate(self):
        ledger = {
            "quotes": [
                ledger_item(
                    "我们先核对",
                    "林澈",
                    [("我们先核对", ["md-0001"])],
                )
            ]
        }
        self.assertEqual([], self.verify(ledger, candidate_markdown="我们先核对"))
        self.assertIn(
            "quote_not_in_candidate",
            self.verify(ledger, candidate_markdown="完全不同的候选稿"),
        )

    def test_invalid_source_text(self):
        ledger = {
            "quotes": [
                ledger_item("我们先核对", "林澈", [("我们先核对", ["md-0001"])])
            ]
        }
        for bad in ("", "   ", 123):
            with self.subTest(bad=bad):
                self.assertIn(
                    "invalid_source_text", self.verify(ledger, source_text=bad)
                )
        self.assertEqual([], self.verify(ledger, source_text=None))

    def test_schema_validation_fail_closed(self):
        bad_ledgers = [
            [],
            {},
            {"quotes": "not-a-list"},
            {"quotes": ["not-a-dict"]},
            {"quotes": [{"speaker": "林澈", "fragments": []}]},
            {"quotes": [ledger_item("", "林澈", [("我们先核对", ["md-0001"])])]},
            {"quotes": [ledger_item("我们先核对", "", [("我们先核对", ["md-0001"])])]},
            {"quotes": [ledger_item("我们先核对", "林澈", [])]},
            {
                "quotes": [
                    ledger_item("我们先核对", "林澈", [("我们先核对", [])])
                ]
            },
            {
                "quotes": [
                    {
                        "quote": "我们先核对",
                        "speaker": "林澈",
                        "fragments": [{"text": "", "segment_ids": ["md-0001"]}],
                    }
                ]
            },
            {
                "quotes": [
                    {
                        "quote": "我们先核对",
                        "speaker": "林澈",
                        "fragments": [
                            {"text": "我们先核对", "segment_ids": [123]}
                        ],
                    }
                ]
            },
        ]
        for bad in bad_ledgers:
            with self.subTest(ledger=bad):
                self.assertTrue(self.verify(bad))

    def test_invalid_or_duplicate_segments_rejected(self):
        ledger = {
            "quotes": [
                ledger_item("我们先核对", "林澈", [("我们先核对", ["md-0001"])])
            ]
        }
        bad_segment_sets = [
            [],
            [{"segment_id": "md-0001", "speaker": "林澈"}],
            [
                {"segment_id": "", "speaker": "林澈", "text": "我们先核对"},
            ],
            [
                {"segment_id": "md-0001", "speaker": 1, "text": "我们先核对"},
            ],
            [
                {"segment_id": "md-0001", "speaker": "林澈", "text": "  "},
            ],
            sample_segments() + [dict(sample_segments()[0])],
        ]
        for segs in bad_segment_sets:
            with self.subTest(segs=segs):
                self.assertTrue(
                    verify_quote_ledger(ledger, segs, source_text=None)
                )

    def test_speaker_mapping_segment_id_key_priority_and_raw_fallback(self):
        ledger = {
            "quotes": [
                ledger_item("我们先核对", "林老师", [("我们先核对", ["md-0001"])])
            ]
        }
        self.assertEqual(
            [],
            self.verify(
                ledger,
                speaker_aliases={"md-0001": "林老师", "林澈": "别的名字"},
            ),
        )
        self.assertEqual(
            [],
            self.verify(ledger, speaker_aliases={"林澈": "林老师"}),
        )
        self.assertIn("speaker_mismatch", self.verify(ledger))

    def test_empty_raw_speaker_fails_closed_without_mapping(self):
        ledger = {
            "quotes": [
                ledger_item(
                    "无人标注段落补充说明。",
                    "苏遥",
                    [("无人标注段落补充说明。", ["md-0004"])],
                )
            ]
        }
        self.assertIn("speaker_mismatch", self.verify(ledger))
        self.assertEqual(
            [],
            self.verify(ledger, speaker_aliases={"md-0004": "苏遥"}),
        )

    def test_all_referenced_segments_must_match_item_speaker(self):
        ledger = {
            "quotes": [
                ledger_item(
                    "确认无误后再安排演练。",
                    "林澈",
                    [("确认无误后再安排演练。", ["md-0002", "md-0003"])],
                )
            ]
        }
        self.assertIn("speaker_mismatch", self.verify(ledger))

    def test_fragment_only_matches_declared_segments(self):
        ledger = {
            "quotes": [
                ledger_item(
                    "演练安排需要保留完整记录。",
                    "苏遥",
                    [("演练安排需要保留完整记录。", ["md-0001"])],
                )
            ]
        }
        issues = self.verify(ledger)
        self.assertIn("fragment_not_found_in_declared_segments", issues)

    def test_missing_declared_segment_id_not_found(self):
        ledger = {
            "quotes": [
                ledger_item(
                    "我们先核对",
                    "林澈",
                    [("我们先核对", ["md-9999"])],
                )
            ]
        }
        self.assertIn(
            "fragment_not_found_in_declared_segments", self.verify(ledger)
        )

    def test_non_contiguous_declared_segments(self):
        ledger = {
            "quotes": [
                ledger_item(
                    "我们先核对",
                    "林澈",
                    [("我们先核对", ["md-0001", "md-0003"])],
                )
            ]
        }
        self.assertIn("segment_ids_not_contiguous", self.verify(ledger))

    def test_cross_segment_match_within_same_speaker_contiguous_group(self):
        ledger = {
            "quotes": [
                ledger_item(
                    "虚构星舟项目的联调环境确认无误",
                    "林澈",
                    [("虚构星舟项目的联调环境确认无误", ["md-0001", "md-0002"])],
                )
            ]
        }
        self.assertEqual([], self.verify(ledger))

    def test_fragment_order_reversed_fails_with_order_issue_not_not_found(self):
        segments = [
            {"segment_id": "s1", "speaker": "林澈", "text": "甲方案先提出，乙方案后补充。"}
        ]
        ledger = {
            "quotes": [
                ledger_item(
                    "乙方案后补充…甲方案先提出",
                    "林澈",
                    [
                        ("乙方案后补充", ["s1"]),
                        ("甲方案先提出", ["s1"]),
                    ],
                )
            ]
        }
        issues = verify_quote_ledger(ledger, segments)
        self.assertIn("fragment_order_or_overlap", issues)
        self.assertNotIn("fragment_not_found_in_declared_segments", issues)

    def test_fragment_overlap_fails_with_order_issue(self):
        segments = [
            {"segment_id": "s1", "speaker": "林澈", "text": "甲方案先提出，乙方案后补充。"}
        ]
        ledger = {
            "quotes": [
                ledger_item(
                    "甲方案先提出…方案先提出，乙方案",
                    "林澈",
                    [
                        ("甲方案先提出", ["s1"]),
                        ("方案先提出，乙方案", ["s1"]),
                    ],
                )
            ]
        }
        self.assertIn("fragment_order_or_overlap", verify_quote_ledger(ledger, segments))

    def test_fragments_across_segments_must_follow_source_order(self):
        ledger = {
            "quotes": [
                ledger_item(
                    "确认无误…我们先核对",
                    "林澈",
                    [
                        ("确认无误", ["md-0002"]),
                        ("我们先核对", ["md-0001"]),
                    ],
                )
            ]
        }
        self.assertIn("fragment_order_or_overlap", self.verify(ledger))

    def test_issue_codes_are_deduplicated(self):
        ledger = {
            "quotes": [
                ledger_item("", "", []),
                ledger_item("", "", []),
            ]
        }
        issues = self.verify(ledger)
        self.assertEqual(len(issues), len(set(issues)))


def canonical_sha256(obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def text_sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ValidateLightReviewTests(unittest.TestCase):
    def setUp(self):
        self.candidate = "# 虚构星舟访谈纪要\n\n林澈认为应推进核对。\n"
        self.source = "林澈：虚构星舟应推进核对。\n"
        self.ledger = {
            "quotes": [
                {
                    "quote": "虚构星舟应推进核对。",
                    "speaker": "林澈",
                    "fragments": [
                        {"text": "虚构星舟应推进核对。", "segment_ids": ["s1"]}
                    ],
                }
            ]
        }
        self.base_report = {
            "pass": True,
            "mode": "interview",
            "reviewer_id": "reviewer-林澈复核",
            "candidate_sha256": text_sha256(self.candidate),
            "quote_ledger_sha256": canonical_sha256(self.ledger),
            "source_sha256": text_sha256(self.source),
            "findings": [],
            "quote_issues": [],
            "summary": "未发现阻断问题。",
        }

    def check(self, report=None, **overrides):
        params = {
            "candidate_markdown": self.candidate,
            "reviewer_id": "reviewer-林澈复核",
            "forbidden_reviewer_ids": {"author-林澈", "draft-苏遥"},
            "expected_mode": "interview",
            "quote_ledger": self.ledger,
            "source_text": self.source,
        }
        params.update(overrides)
        rep = self.base_report if report is None else report
        return validate_light_review(rep, **params)

    def test_valid_pass_report(self):
        self.assertEqual([], self.check())
        self.assertEqual([], self.check(report=json.loads(json.dumps(self.base_report))))

    def test_quote_ledger_canonical_json_order_independent(self):
        reordered = {"quotes": [dict(reversed(list(self.ledger["quotes"][0].items())))]}
        self.assertEqual([], self.check(quote_ledger=reordered))

    def test_missing_required_fields_fail(self):
        for field in self.base_report:
            with self.subTest(field=field):
                broken = dict(self.base_report)
                del broken[field]
                self.assertTrue(self.check(report=broken))

    def test_invalid_field_types_and_mode(self):
        mutations = [
            {"pass": "true"},
            {"summary": "  "},
            {"summary": 7},
            {"findings": "none"},
            {"quote_issues": {}},
            {"mode": "meeting"},
            {"mode": 123},
            {"candidate_sha256": 123},
        ]
        for patch in mutations:
            with self.subTest(patch=patch):
                self.assertTrue(self.check(report={**self.base_report, **patch}))

    def test_mode_must_match_expected_mode(self):
        report = {**self.base_report, "mode": "class"}
        self.assertTrue(self.check(report=report))
        self.assertEqual([], self.check(report=report, expected_mode="class"))

    def test_reviewer_identity_rules(self):
        for bad_id in ("", "  ", 99):
            self.assertTrue(
                self.check(report={**self.base_report, "reviewer_id": bad_id})
            )
        self.assertTrue(
            self.check(report={**self.base_report, "reviewer_id": "另一个审稿人"})
        )
        self.assertTrue(
            self.check(
                report={**self.base_report, "reviewer_id": "author-林澈"},
                forbidden_reviewer_ids=["author-林澈"],
            )
        )

    def test_artifact_hashes_checked(self):
        self.assertTrue(
            self.check(report=self.base_report, candidate_markdown=self.candidate + "改")
        )
        changed_ledger = {"quotes": []}
        self.assertTrue(self.check(quote_ledger=changed_ledger))
        self.assertTrue(self.check(source_text=self.source + "\n"))
        for field in (
            "candidate_sha256",
            "quote_ledger_sha256",
            "source_sha256",
        ):
            broken = {**self.base_report, field: "0" * 64}
            self.assertTrue(self.check(report=broken))

    def test_finding_schema_rules(self):
        valid_nonblocking = {
            "severity": "nonblocking",
            "segment_id": "",
            "final_text": "",
            "problem": "表述可更凝练",
            "fix": "删减重复词",
        }
        self.assertEqual(
            [], self.check(report={**self.base_report, "findings": [valid_nonblocking]})
        )
        bad_findings = [
            {"severity": "critical", "segment_id": "", "final_text": "", "problem": "p", "fix": "f"},
            {"severity": "nonblocking", "segment_id": "", "final_text": "", "problem": "", "fix": "f"},
            {"severity": "nonblocking", "segment_id": "", "final_text": "", "problem": "p", "fix": " "},
            {"severity": "nonblocking", "segment_id": "", "problem": "p", "fix": "f"},
            "not-a-dict",
        ]
        for finding in bad_findings:
            with self.subTest(finding=finding):
                self.assertTrue(
                    self.check(
                        report={**self.base_report, "findings": [finding]}
                    )
                )

    def test_blocking_findings_gate_only_on_pass_true(self):
        blocking = {
            "severity": "blocking",
            "segment_id": "s1",
            "final_text": "原文",
            "problem": "数字无出处",
            "fix": "删除该数字",
        }
        passed = {**self.base_report, "pass": True, "findings": [blocking]}
        self.assertTrue(self.check(report=passed))
        failed = {**self.base_report, "pass": False, "findings": [blocking]}
        self.assertEqual([], self.check(report=failed))

    def test_quote_issues_gate_and_pass_with_quote_issues_code(self):
        qi = {"quote": "引用句", "problem": "与原文不一致", "source_segment_id": ""}
        report_pass = {**self.base_report, "pass": True, "quote_issues": [qi]}
        self.assertEqual(["pass_with_quote_issues"], self.check(report=report_pass))
        report_fail = {**self.base_report, "pass": False, "quote_issues": [qi]}
        self.assertEqual([], self.check(report=report_fail))

        for bad_qi in (
            {"quote": "", "problem": "p", "source_segment_id": ""},
            {"quote": "q", "problem": " ", "source_segment_id": "s1"},
            {"quote": "q", "problem": "p"},
            {"quote": "q", "problem": "p", "source_segment_id": None},
            "bad",
        ):
            with self.subTest(bad_qi=bad_qi):
                self.assertTrue(
                    self.check(
                        report={**self.base_report, "pass": False, "quote_issues": [bad_qi]}
                    )
                )

    def test_pass_false_with_nonblocking_suggestions_is_clean(self):
        suggestion = {
            "severity": "nonblocking",
            "segment_id": "s1",
            "final_text": "句",
            "problem": "可读性建议",
            "fix": "可微调措辞",
        }
        report = {**self.base_report, "pass": False, "findings": [suggestion]}
        self.assertEqual([], self.check(report=report))

    def test_returned_issue_codes_deduplicated(self):
        bad_finding = {"severity": "wrong", "segment_id": 1, "final_text": "", "problem": "", "fix": ""}
        issues = self.check(
            report={**self.base_report, "findings": [bad_finding, dict(bad_finding)]}
        )
        self.assertTrue(issues)
        self.assertEqual(len(issues), len(set(issues)))


class ValidateLightMarkdownTests(unittest.TestCase):
    def test_invalid_mode_or_source_kind_raises_value_error(self):
        with self.assertRaises(ValueError):
            validate_light_markdown("# 标题\n", "meeting")
        with self.assertRaises(ValueError):
            validate_light_markdown("# 标题\n", "interview", source_kind="unknown")
        with self.assertRaises(ValueError):
            validate_light_markdown("# 标题\n", "interview", source_kind="provided")

    def test_provided_notes_source_kind_still_checks_structure(self):
        messy = "# 标题\n\n{{主题}}\n\n## 讨论\n\n| a | b |\n| --- |\n"
        self.assertEqual(
            ["template_placeholder", "table_column_mismatch"],
            validate_light_markdown(messy, "class", source_kind="provided_notes"),
        )

    def test_clean_markdown_with_mermaid_and_escaped_pipe_passes(self):
        markdown = (
            "# 虚构星舟访谈整理\n\n"
            "## 核心观点\n\n"
            "林澈提出了清晰判断。\n\n"
            "| 维度 | 内容 |\n"
            "| --- | --- |\n"
            "| 架构 | 使用 a \\| b 双通道 |\n\n"
            "```mermaid\n"
            "graph TD\n"
            "  A[主题节点] --> B[结果节点]\n"
            "  C[...] --> D[步骤]\n"
            "```\n\n"
            "```text\n"
            "| 代码内 | 表格 |\n"
            "| --- |\n"
            "```\n"
        )
        for mode in ("interview", "class"):
            self.assertEqual(
                [], validate_light_markdown(markdown, mode), msg=markdown
            )

    def test_uncertainty_marker(self):
        self.assertIn(
            "uncertainty_marker",
            validate_light_markdown("这句话【?】没听清。\n", "interview"),
        )
        self.assertIn(
            "uncertainty_marker",
            validate_light_markdown("这句话[?]存疑。\n", "class"),
        )
        self.assertNotIn(
            "uncertainty_marker",
            validate_light_markdown("这句话【注】已确认。\n", "interview"),
        )

    def test_html_comment(self):
        self.assertIn(
            "html_comment",
            validate_light_markdown("# 标题\n<!-- 内部注释 -->\n", "interview"),
        )
        self.assertNotIn(
            "html_comment",
            validate_light_markdown("# 标题\n正文。\n", "interview"),
        )

    def test_template_placeholder_variants(self):
        cases = [
            "{{核心概念}}",
            "{{...}}",
            "[...]",
            "日期：YYYY-MM-DD",
            "状态 TBD 待定",
            "TODO: 补全",
            "FIXME 一下",
            "\n……\n",
            "\n...\n",
            "\n  ……  \n",
            "[主题]",
            "[核心概念]",
            "[主标题...]",
            "[章节...]",
            "[受访者]",
        ]
        for snippet in cases:
            with self.subTest(snippet=snippet):
                self.assertIn(
                    "template_placeholder",
                    validate_light_markdown(f"## 标题\n\n{snippet}\n", "interview"),
                )

    def test_normal_links_and_inline_ellipsis_not_placeholders(self):
        markdown = (
            "## 标题\n\n"
            "详见 [访谈说明](https://example.invalid/doc) 的说明，语气停顿……仍在句中。\n"
            "另外 [核心概念图](https://example.invalid/png) 是链接。\n"
        )
        self.assertNotIn(
            "template_placeholder",
            validate_light_markdown(markdown, "interview"),
        )

    def test_segment_id_leak(self):
        self.assertIn(
            "segment_id_leak",
            validate_light_markdown("引用 seg-009 的结论。\n", "interview"),
        )
        self.assertIn(
            "segment_id_leak",
            validate_light_markdown("这里出现 segment_id 字样。\n", "class"),
        )
        self.assertNotIn(
            "segment_id_leak",
            validate_light_markdown("第 3 段讨论了这个话题。\n", "class"),
        )

    def test_duplicate_section_uses_heading_path(self):
        dup = "## 背景\n\n内容一。\n\n## 背景\n\n内容二。\n"
        self.assertIn("duplicate_section", validate_light_markdown(dup, "class"))
        distinct_parents = (
            "# 甲主题\n\n## 小结\n\n## 乙主题\n\n### 小结\n\n## 另一背景\n\n### 细节\n\n### 细节\n"
        )
        self.assertIn(
            "duplicate_section", validate_light_markdown(distinct_parents, "class")
        )
        ok = "## 甲\n\n### 细节\n\n## 乙\n\n### 细节\n"
        self.assertNotIn("duplicate_section", validate_light_markdown(ok, "class"))

    def test_table_column_mismatch_and_code_fence_exclusion(self):
        bad_row = "| 列一 | 列二 |\n| --- | --- |\n| 1 | 2 | 3 |\n"
        self.assertIn(
            "table_column_mismatch",
            validate_light_markdown(bad_row, "interview"),
        )
        bad_sep = "| 列一 | 列二 |\n| --- |\n"
        self.assertIn(
            "table_column_mismatch",
            validate_light_markdown(bad_sep, "interview"),
        )
        fenced = "```markdown\n" + bad_row + "\n```\n"
        self.assertNotIn(
            "table_column_mismatch",
            validate_light_markdown(fenced, "interview"),
        )

    def test_light_markdown_issue_codes_deduplicated(self):
        markdown = "【?】\n\n[?]\n\n<!-- a --><!-- b -->\n\n{{x}} {{y}}\n"
        issues = validate_light_markdown(markdown, "class")
        self.assertEqual(len(issues), len(set(issues)))


class LightPathAndNoOverwriteTests(unittest.TestCase):
    def test_create_light_run_dir_default_and_explicit_run_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = pathlib.Path(tmp)
            path = create_light_run_dir(base, "interview", "2026-12-23", "虚构星舟访谈")
            self.assertIsInstance(path, pathlib.Path)
            self.assertTrue(path.is_dir())
            self.assertEqual(path.parent, base / "interview")
            self.assertRegex(path.name, r"^2026-12-23-虚构星舟访谈-[0-9a-f]{8}$")

            path2 = create_light_run_dir(
                str(base), "class", "2026-02-28", "我的 课堂", run_id="Run_01-a"
            )
            self.assertEqual(path2.name, "2026-02-28-我的 课堂-Run_01-a")
            self.assertEqual(path2.parent, base / "class")

    def test_create_light_run_dir_never_overwrites_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = create_light_run_dir(
                tmp, "interview", "2026-12-23", "访谈", run_id="fixed1"
            )
            sentinel = first / "keep.txt"
            sentinel.write_text("原始内容", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                create_light_run_dir(
                    tmp, "interview", "2026-12-23", "访谈", run_id="fixed1"
                )
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "原始内容")

    def test_short_name_sanitization_and_traversal_safety(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = create_light_run_dir(
                tmp, "class", "2026-12-23", "虚/构:名*?", run_id="r1"
            )
            self.assertEqual(path.name, "2026-12-23-虚_构_名__-r1")

            trailing = create_light_run_dir(
                tmp, "class", "2026-12-23", "访谈标题...  ", run_id="r2"
            )
            self.assertEqual(trailing.name, "2026-12-23-访谈标题___-r2")

            tricky = create_light_run_dir(
                tmp, "class", "2026-12-23", "../..", run_id="r3"
            )
            self.assertEqual(tricky.parent, pathlib.Path(tmp) / "class")

    def test_invalid_short_name_rejected(self):
        bad_names = ["", "   ", "换\n行", "制\t表", "铃\x07声", "尾换行\n", 123, None]
        with tempfile.TemporaryDirectory() as tmp:
            for name in bad_names:
                with self.subTest(name=name):
                    with self.assertRaises(ValueError):
                        create_light_run_dir(
                            tmp, "interview", "2026-12-23", name, run_id="r1"
                        )

    def test_invalid_date_mode_and_run_id_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            for bad_date in (
                "2026-02-30",
                "2026-13-01",
                "2026-1-5",
                "20261223",
                "",
                None,
                20261223,
            ):
                with self.subTest(date=bad_date):
                    with self.assertRaises(ValueError):
                        create_light_run_dir(
                            tmp, "interview", bad_date, "标题", run_id="r1"
                        )
            for bad_mode in ("meeting", "", None):
                with self.subTest(mode=bad_mode):
                    with self.assertRaises(ValueError):
                        create_light_run_dir(
                            tmp, bad_mode, "2026-12-23", "标题", run_id="r1"
                        )
            for bad_run in ("", "a" * 33, "含 空格", "../x", "中文", 123):
                with self.subTest(run_id=bad_run):
                    with self.assertRaises(ValueError):
                        create_light_run_dir(
                            tmp, "interview", "2026-12-23", "标题", run_id=bad_run
                        )

    def test_write_text_no_overwrite_creates_parents_and_exclusively_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "a" / "b" / "笔记.md"
            returned = write_text_no_overwrite(str(target), "第一行\n第二行\n")
            self.assertIsInstance(returned, pathlib.Path)
            self.assertEqual(returned, target)
            self.assertEqual(
                target.read_text(encoding="utf-8"), "第一行\n第二行\n"
            )
            with self.assertRaises(FileExistsError):
                write_text_no_overwrite(target, "覆盖内容")
            self.assertEqual(
                target.read_text(encoding="utf-8"), "第一行\n第二行\n"
            )


if __name__ == "__main__":
    unittest.main()
