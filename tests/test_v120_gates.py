"""Regression tests for v1.2.0 evidence, review, input, and style gates (fictional data only)."""

import hashlib
import json
import unittest

from meeting_recording_notes.light_notes import validate_light_markdown, validate_light_review, verify_quote_ledger
from meeting_recording_notes.prepare_transcript import (
    chunk_segments,
    chunks_to_resume,
    create_manifest,
    is_manifest_complete,
    parse_transcript,
)
from meeting_recording_notes.verify_notes import (
    locate_quote,
    validate_evidence_card,
    validate_independent_review,
    validate_markdown,
    verify_notes,
)


def _seg(sid, text, speaker="Lan"):
    return {"segment_id": sid, "speaker": speaker, "text": text}


def _item(iid, text, quote, sids, category="facts", **extra):
    item = {
        "id": iid,
        "text": text,
        "segment_ids": list(sids),
        "quote": quote,
        "evidence_status": "pending",
    }
    if category in {"decisions", "leadership_requirements", "actions"}:
        item["status"] = "decided" if category == "decisions" else "active"
    if category == "actions":
        item.update({"owner": "", "due": "", "dependency": ""})
    item.update(extra)
    return item


def _card(chunk_id="chunk-0001"):
    card = {"chunk_id": chunk_id, "topic": "Fictional pilot", "unit_or_speaker": "Starling team"}
    for cat in ("facts", "decisions", "proposals", "leadership_requirements", "actions", "open_questions", "uncertainties"):
        card[cat] = []
    return card


def _anomaly_types(result):
    return {a["type"] for a in result["anomalies"]}


class MultiFragmentQuoteTests(unittest.TestCase):
    def setUp(self):
        self.segs = [
            _seg("s1", "The Starling pilot runs 18 interfaces in simulation."),
            _seg("s2", "Both sides agreed to sign off the checklist."),
            _seg("s3", "Unrelated budget remarks mention 999 credits."),
        ]

    def test_multi_fragment_quote_opt_in_and_default_single_segment(self):
        quote = "The Starling pilot runs 18 interfaces … Both sides agreed to sign off"
        self.assertEqual(["s1", "s2"], locate_quote(quote, self.segs, allow_multi_fragment=True))
        self.assertEqual([], locate_quote(quote, self.segs))

    def test_same_segment_fragments_must_not_touch_and_ellipsis_length_preserved(self):
        segs = [_seg("s1", "推进联调核对测试环境")]
        self.assertEqual([], locate_quote("推进联调…核对测试", segs, allow_multi_fragment=True))
        self.assertEqual(["s1"], locate_quote("推进联调…测试环境", segs, allow_multi_fragment=True))
        ell = [_seg("s1", "We waited … and then checked.")]
        self.assertEqual(["s1"], locate_quote("We waited … and then checked", ell, allow_multi_fragment=True))
        self.assertEqual([], locate_quote("We waited …… and then checked", ell, allow_multi_fragment=True))

    def test_unrelated_cited_segment_cannot_lend_numbers_or_owner(self):
        segs = [
            _seg("s1", "The pilot uses 18 interfaces."),
            _seg("s2", "Qi manages 42 servers."),
            _seg("s3", "Separate budget of 999 credits."),
        ]
        # Item text mentions 42 from s2 but quote only lands in s1 -> number unsupported.
        bad_num = _item("f1", "Pilot uses 42 interfaces.", "The pilot uses 18 interfaces", ["s1", "s2"])
        r = verify_notes({"facts": [bad_num]}, segs)
        self.assertIn("unexpected_arabic_number", _anomaly_types(r))

        # Action owner from non-matched segment s2 must be cleared with anomaly, not trusted via segment_ids.
        act = _item(
            "a1", "Deliver checklist.",
            "The pilot uses 18 interfaces",
            ["s1", "s2"],
            category="actions",
            owner="Qi",
        )
        r2 = verify_notes({"actions": [act]}, segs)
        self.assertEqual("", r2["notes"]["actions"][0]["owner"])
        self.assertIn("unsupported_owner", _anomaly_types(r2))

    def test_singular_segment_id_ignored_when_plural_present_and_unknown_category_flagged(self):
        segs = [_seg("s1", "Alpha plan"), _seg("s9", "Secret 777 budget")]
        item = _item("f1", "Alpha plan", "Alpha plan", ["s1"], segment_id="s9")
        r = verify_notes({"facts": [item], "unverified_extra": [{"x": 1}]}, segs)
        self.assertEqual(1, len(r["notes"]["facts"]))
        self.assertNotIn("unverified_extra", r["notes"])
        self.assertIn("invalid_notes_schema", _anomaly_types(r))


class MetadataAndReviewBindingTests(unittest.TestCase):
    def _base_md(self):
        return (
            "---\n"
            'title: "Starling Review"\n'
            'date: "2026-04-15"\n'
            "tags: [meeting, notes]\n"
            'source: "local transcript"\n'
            'source_url: ""\n'
            "---\n"
            "# Starling Review\n\n"
            "## 会议信息\n\n"
            "- 日期：2026-04-15\n"
            "- 议题：Starling Review\n\n"
        )

    def test_only_confirmed_value_and_iso_date_resolution_exempt_metadata_numbers(self):
        segs = [_seg("s1", "Discuss pilot rollout.")]
        meta = {
            "title": "Starling Review",
            "date": "2026-04-15",
            "source_url": "",
            "acquisition_note": "ref 8888",
            "user_adjudication": {
                "user_raw": "Do not write 99 items or 2027-09-09",
                "unanswered": ["77"],
                "confirmed_value": "88 interfaces approved",
            },
            "date_resolution": {"Friday": "2026-04-17"},
        }
        # Generic profile requires required_tags=() and allowed_sources=None.
        prof = dict(require_frontmatter=True, required_tags=(), allowed_sources=None)
        ok = self._base_md() + "\n88 interfaces approved; refer to 2026-04-17.\n"
        self.assertEqual([], validate_markdown(ok, segments=segs, metadata=meta, **prof))
        bad_meta_leak = self._base_md() + "\n99 items reported on 2027-09-09.\n"
        issues = validate_markdown(bad_meta_leak, segments=segs, metadata=meta, **prof)
        self.assertIn("unexpected_final_number", issues)
        self.assertIn("unexpected_final_date", issues)
        bad_url_leak = self._base_md() + "\nToken 8888 issued.\n"
        self.assertIn("unexpected_final_number", validate_markdown(bad_url_leak, segments=segs, metadata=meta, **prof))

    def test_public_required_tags_and_sources_parameters_still_work(self):
        meta = {"title": "Starling Review", "date": "2026-04-15"}
        md = self._base_md() + "\nBody.\n"
        self.assertEqual([], validate_markdown(md, segments=[_seg("s1", "Body.")], metadata=meta, require_frontmatter=True, required_tags=("meeting", "notes"), allowed_sources=("local transcript",)))
        self.assertIn("invalid_tags", validate_markdown(md, segments=[_seg("s1", "Body.")], metadata=meta, require_frontmatter=True))

    def test_review_forbidden_ids_fail_closed_and_source_hash_binding(self):
        cand = "# Draft\n"
        sha = hashlib.sha256(cand.encode()).hexdigest()
        man = {"chunks": [{"chunk_id": "chunk-0001", "status": "succeeded"}]}
        card = _card("chunk-0001")
        rep = {
            "pass": True, "findings": [], "missing_topics": [], "checked_program_anomalies": True,
            "summary": "ok", "reviewer_id": "rev-1", "candidate_sha256": sha,
            "chunk_reviews": [{"chunk_id": "chunk-0001", "reviewed": True, "status": "reviewed", "empty_evidence_confirmed": True}],
            "anomaly_dispositions": [],
        }
        self.assertEqual([], validate_independent_review(rep, cand, man, [card], [], "rev-1", {"w1"}))
        self.assertTrue(validate_independent_review(rep, cand, man, [card], [], "rev-1", "rev-1"))
        self.assertTrue(validate_independent_review(dict(rep, source_sha256="abc"), cand, man, [card], [], "rev-1", (), expected_source_sha256="def"))
        self.assertEqual([], validate_independent_review(dict(rep, source_sha256="abc"), cand, man, [card], [], "rev-1", (), expected_source_sha256="abc"))
        self.assertTrue(validate_independent_review(rep, cand, man, [card], [], "rev-1", (), expected_source_sha256=123))

    def test_unhashable_status_and_disposition_do_not_raise(self):
        card = _card()
        card["facts"] = [_item("f1", "x", "x", ["s1"], evidence_status=[])]
        self.assertTrue(validate_evidence_card(card))
        cand = "# T\n"
        sha = hashlib.sha256(cand.encode()).hexdigest()
        man = {"chunks": [{"chunk_id": "chunk-0001", "status": "succeeded"}]}
        rep = {
            "pass": True, "findings": [], "missing_topics": [], "checked_program_anomalies": True,
            "summary": "ok", "reviewer_id": "rev-1", "candidate_sha256": sha,
            "chunk_reviews": [{"chunk_id": "chunk-0001", "reviewed": True, "status": "reviewed", "empty_evidence_confirmed": True}],
            "anomaly_dispositions": [{"anomaly_id": "an-1", "disposition": [], "reason": "r"}],
        }
        self.assertTrue(validate_independent_review(rep, cand, man, [_card()], [{"anomaly_id": "an-1"}], "rev-1", ()))


class StyleTableAndPublicDefaultTests(unittest.TestCase):
    def test_table_ordinal_masking_requires_separator_and_resets_across_tables(self):
        segs = [_seg("s1", "Discuss checklist only.")]
        good_table = "| # | Action |\n| --- | --- |\n| 7 | Check list |\n\n2027 plan\n"
        self.assertIn("unexpected_final_number", validate_markdown(good_table, segments=segs))
        fake_no_sep = "| # | Action |\n| 42 | Check list |\n"
        self.assertIn("unexpected_final_number", validate_markdown(fake_no_sep, segments=segs))
        two_tables = "| # | A |\n| --- | --- |\n| 1 | ok |\n\n| Note |\n| 56 |\n"
        self.assertIn("unexpected_final_number", validate_markdown(two_tables, segments=segs))

    def test_strict_style_prefixes_and_gap_only_when_enabled(self):
        md = "## 一、背景\n\n## 三、方案\n"
        default_issues = validate_markdown(md, segments=[_seg("s1", "背景方案")])
        self.assertNotIn("section_ordinal_gap", default_issues)
        self.assertIn("section_ordinal_gap", validate_markdown(md, segments=[_seg("s1", "背景方案")], strict_style=True))
        self.assertNotIn("forbidden_section", validate_markdown("## 一、待确认事项\n", strict_style=False))
        self.assertIn("forbidden_section", validate_markdown("## 一、待确认事项\n", strict_style=True))
        for variant in ("## 1．待确认事项\n", "## 1) 待确认事项\n", "## （一）待确认事项\n"):
            self.assertIn("forbidden_section", validate_markdown(variant, strict_style=True))

    def test_invalid_segments_type_flagged(self):
        self.assertIn("invalid_segments", validate_markdown("Some text", segments="not-a-list"))


class InputAndLightGateTests(unittest.TestCase):
    def test_srt_bom_and_blank_lines_and_expect_speaker_labels_false(self):
        srt = "\ufeff1\n00:00:01,000 --> 00:00:02,000\nLan: Hello.\n\n\n2\n00:00:03,000 --> 00:00:04,000\nWei: Hi.\n"
        parsed = parse_transcript(srt, "srt")
        self.assertEqual(2, len(parsed["segments"]))
        raw_notes = "Topic intro paragraph.\n\nDefinition: margin is cost per unit.\n\n- Note detail"
        with self.assertRaises(ValueError):
            parse_transcript(raw_notes, "txt")
        p2 = parse_transcript(raw_notes, "txt", expect_speaker_labels=False)
        self.assertTrue(p2["segments"])
        self.assertTrue(all(s["speaker"] == "" for s in p2["segments"]))
        with self.assertRaises(ValueError):
            parse_transcript(raw_notes, "srt", expect_speaker_labels=False)

    def test_tencent_explicit_more_true_and_whitespace_ids_rejected(self):
        payload = {
            "raw_paragraphs": [{"pid": "1", "speaker": "Lan", "start_time": 0, "end_time": 2000, "text": "Hello"}],
            "more": True,
        }
        with self.assertRaises(ValueError):
            parse_transcript(json.dumps(payload), "tencent_json")
        payload["more"] = False
        self.assertEqual(1, len(parse_transcript(json.dumps(payload), "tencent_json")["segments"]))

        with self.assertRaises(ValueError):
            chunk_segments([_seg("   ", "Text")])
        man = create_manifest(chunk_segments([_seg("s1", "Text")]))
        man["chunks"][0]["chunk_id"] = "   "
        with self.assertRaises(ValueError):
            is_manifest_complete(man)
        with self.assertRaises(ValueError):
            chunks_to_resume(man)

    def test_light_gates_type_checks_and_uncertainty_marker(self):
        self.assertIn("invalid_candidate_markdown", verify_quote_ledger({"quotes": []}, [], candidate_markdown=123))
        rep = {"pass": True, "mode": "interview", "reviewer_id": "rev-1", "candidate_sha256": None, "quote_ledger_sha256": None, "source_sha256": None, "findings": [], "quote_issues": [], "summary": "ok"}
        self.assertTrue(validate_light_review(rep, "cand", "rev-1", "writer-1", "interview", {"quotes": []}, "src"))
        self.assertTrue(validate_light_review(rep, "cand", "rev-1", ["writer-1"], "interview", {"quotes": []}, "src"))
        self.assertIn("uncertainty_marker", validate_light_markdown("# Notes\n\nText 〔转写存疑〕\n", mode="interview"))


if __name__ == "__main__":
    unittest.main()
