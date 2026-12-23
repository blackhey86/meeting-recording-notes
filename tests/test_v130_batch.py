"""Contracts for the v1.3.0 synthesis, review, role-label, and style-gate batch (fictional data only)."""

import re
from pathlib import Path
import unittest

from meeting_recording_notes import validate_markdown, verify_notes


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_SRC = PROJECT_ROOT / "src" / "meeting_recording_notes"


def _seg(sid, text, speaker="Lan"):
    return {"segment_id": sid, "speaker": speaker, "text": text}


class TranscriptDoubtMarkerGateTests(unittest.TestCase):
    def test_strict_style_flags_transcription_doubt_markers_only_when_enabled(self):
        for marker in ("转写名称待确认", "转写名称待核实"):
            md = f"# Draft\n\nNotes about {marker} today.\n"
            segs = [_seg("s1", "Notes about today")]
            strict_issues = validate_markdown(md, segments=segs, strict_style=True)
            default_issues = validate_markdown(md, segments=segs, strict_style=False)
            self.assertIn("transcript_doubt_marker", strict_issues)
            self.assertNotIn("transcript_doubt_marker", default_issues)

    def test_clean_note_does_not_emit_transcript_doubt_marker(self):
        md = "# Draft\n\nVerified plan 7 items.\n"
        segs = [_seg("s1", "Verified plan 7 items")]
        self.assertNotIn("transcript_doubt_marker", validate_markdown(md, segments=segs, strict_style=True))


class NestedAdjudicationWhitelistTests(unittest.TestCase):
    def test_nested_user_confirmed_items_and_lists_exempt_values_but_not_user_raw(self):
        meta = {
            "user_adjudication": {
                "user_confirmed_items": [
                    {"item": "pilot count", "confirmed_value": "128 connectors approved", "user_raw": "not 99"},
                    {"item": "nodes", "confirmed_value": ["64 nodes"], "user_raw": "not 77"},
                ]
            },
            "date_resolution": {"next review": "2026-04-24"},
        }
        segs = [_seg("s1", "Plan discussed.")]
        prof = dict(require_frontmatter=False, strict_style=True)
        ok_md = "# Draft\n\n128 connectors approved, 64 nodes on 2026-04-24.\n"
        self.assertEqual([], validate_markdown(ok_md, segments=segs, metadata=meta, **prof))
        leaked_raw = "# Draft\n\nPlan mentions 99 and 77.\n"
        issues = validate_markdown(leaked_raw, segments=segs, metadata=meta, **prof)
        self.assertIn("unexpected_final_number", issues)

    def test_unknown_top_level_category_still_produces_anomaly_and_is_dropped(self):
        segs = [_seg("s1", "Alpha plan")]
        item = {
            "id": "f1",
            "text": "Alpha plan",
            "quote": "Alpha plan",
            "segment_ids": ["s1"],
            "evidence_status": "pending",
        }
        r = verify_notes({"facts": [item], "unexpected_bucket": [{"x": 1}]}, segs)
        self.assertNotIn("unexpected_bucket", r["notes"])
        self.assertIn("invalid_notes_schema", {a["type"] for a in r["anomalies"]})


class GeneralizablePromptAndDocContractTests(unittest.TestCase):
    def _read(self, rel):
        return (PROJECT_ROOT / rel).read_text(encoding="utf-8")

    def test_synthesis_prompt_encodes_viewpoint_aggregation_and_clean_tone(self):
        syn = self._read("src/meeting_recording_notes/resources/prompts/synthesis.md")
        for token in (
            "topic direction",
            "viewpoint",
            "roll-call",
            "three or more consecutive paragraphs",
            "minimum word count",
            "stacked hedges",
            "parenthetical self-disclaimer",
        ):
            self.assertIn(token, syn, f"synthesis prompt missing {token}")

    def test_review_prompt_encodes_no_overlisting_and_anti_repetition(self):
        review = self._read("src/meeting_recording_notes/resources/prompts/independent-review.md")
        for token in (
            "consolidated",
            "provenance",
            "stacked hedging",
            "roll-call",
            "three or more consecutive paragraphs",
        ):
            self.assertIn(token, review, f"review prompt missing {token}")

    def test_unit_or_speaker_role_rule_consistent_across_prompt_and_schema(self):
        prompt = self._read("src/meeting_recording_notes/resources/prompts/evidence-extraction.md")
        schema = self._read("docs/evidence-schema.md")
        for text, name in ((prompt, "prompt"), (schema, "schema")):
            self.assertIn("unit_or_speaker", text)
            self.assertIn("speaker labels", text)
            self.assertNotIn("Do not infer them", text, f"{name} still forbids role labels flatly")

    def test_skill_and_docs_cover_new_gate_and_writing_rules(self):
        skill = self._read("SKILL.md")
        self.assertIn("transcript_doubt_marker", skill)
        self.assertIn("viewpoint", skill)
        self.assertIn("roll-call", skill)
        out_doc = self._read("docs/output-template.md")
        self.assertIn("transcript_doubt_marker", out_doc)
        self.assertIn("user_confirmed_items", out_doc)
        self.assertIn("1.3.0", self._read("docs/design-rationale.md"))
        for rel in ("README.md", "README.zh-CN.md"):
            self.assertIn("transcript_doubt_marker", self._read(rel))

    def test_generalized_privacy_regexes_zero_exemption_on_all_tracked_text(self):
        patterns = (
            re.compile(r"/Use" r"rs/[^/\s'\"]+/"),
            re.compile(r"\.he" r"rmes[/\\]"),
            re.compile(r"gh[pousr]_" r"[A-Za-z0-9]{20,}"),
            re.compile(r"github" r"_pat_" r"[A-Za-z0-9_]{20,}"),
            re.compile(r"ideas" r"hell", re.I),
            re.compile(r"power" r"-knowledge" r"-base"),
            re.compile(r"lee" r"hey", re.I),
            re.compile(r"speech" r"-recording" r"-digest"),
        )
        targets = [
            PROJECT_ROOT / name
            for name in ("pyproject.toml", "MANIFEST.in", "SKILL.md", "README.md", "README.zh-CN.md")
        ]
        targets.extend((PROJECT_ROOT / ".github").rglob("*.yml"))
        targets.extend((PROJECT_ROOT / "docs").glob("*.md"))
        targets.extend(PACKAGE_SRC.rglob("*.md"))
        targets.extend(PACKAGE_SRC.rglob("*.py"))
        targets.extend((PROJECT_ROOT / "tests").rglob("*.py"))
        for path in targets:
            text = path.read_text(encoding="utf-8")
            for pat in patterns:
                with self.subTest(path=str(path), pattern=pat.pattern):
                    self.assertIsNone(pat.search(text))

    def test_synthetic_privacy_sentinels_are_caught(self):
        pat = re.compile(r"power" r"-knowledge" r"-base")
        sample = "power" + "-knowledge" + "-base"
        self.assertIsNotNone(pat.search(sample))


if __name__ == "__main__":
    unittest.main()
