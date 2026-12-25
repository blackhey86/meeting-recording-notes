"""Contracts for the v1.4.0 information-usability and action-intake batch (fictional data only)."""

from pathlib import Path
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class V140PromptDocContracts(unittest.TestCase):
    def _read(self, rel):
        return (PROJECT_ROOT / rel).read_text(encoding="utf-8")

    def test_synthesis_prompt_encodes_usability_threshold_and_action_intake(self):
        syn = self._read("src/meeting_recording_notes/resources/prompts/synthesis.md")
        for token in (
            "Information-usability threshold",
            "complete, usable meaning",
            "keep the main point and drop only the debris",
            "Action-item intake: three questions",
            "explicitly assigned",
            "verifiable deliverable",
            "verbal pledges",
        ):
            self.assertIn(token, syn, f"synthesis prompt missing {token}")

    def test_review_prompt_checks_both_directions(self):
        review = self._read("src/meeting_recording_notes/resources/prompts/independent-review.md")
        for token in (
            "Information-usability check (blocking)",
            "Intake two-way check (blocking)",
            "Never demand that such no-information content be added back",
            "not an omission",
        ):
            self.assertIn(token, review, f"review prompt missing {token}")

    def test_template_and_docs_cover_rules_and_default_profile_unchanged(self):
        tpl = self._read("src/meeting_recording_notes/resources/templates/meeting-notes.md")
        self.assertIn("information-usability threshold", tpl)
        self.assertIn("explicitly assigned", tpl)
        self.assertIn("em dash", tpl)
        out_doc = self._read("docs/output-template.md")
        self.assertIn("information-usability threshold", out_doc)
        self.assertIn("three-question action intake", out_doc)
        self.assertIn("strict_style` defaults to `False", out_doc)
        self.assertIn("1.4.0", self._read("docs/design-rationale.md"))
        skill = self._read("SKILL.md")
        self.assertIn("information-usability threshold", skill)
        self.assertIn("three-question action intake", skill)
        for rel in ("README.md", "README.zh-CN.md"):
            self.assertIn("information-usability", self._read(rel))

    def test_examples_use_fictional_generic_values(self):
        syn = self._read("src/meeting_recording_notes/resources/prompts/synthesis.md")
        review = self._read("src/meeting_recording_notes/resources/prompts/independent-review.md")
        # Fictional swing example must be the generic one, and no real source values leak.
        for text in (syn, review):
            self.assertIn("about 10, then roughly 12 or 13", text)


if __name__ == "__main__":
    unittest.main()
