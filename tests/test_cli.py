"""End-to-end contracts for the standard-library ``meeting-notes`` CLI."""

import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from meeting_recording_notes.cli import main


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def write_json(self, relative_path, value):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return path

    def run_cli(self, *arguments):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = main([str(argument) for argument in arguments])
        return exit_code, stdout.getvalue(), stderr.getvalue()


class InputErrorTests(CliTestCase):
    def assert_concise_input_error(self, *arguments):
        exit_code, stdout, stderr = self.run_cli(*arguments)
        self.assertEqual(2, exit_code)
        self.assertEqual("", stdout)
        self.assertTrue(stderr.startswith("error: "))
        self.assertNotIn("Traceback", stderr)
        self.assertEqual(1, len(stderr.splitlines()))

    def test_missing_markdown_candidate_is_a_concise_input_error(self):
        self.assert_concise_input_error(
            "validate-markdown", self.root / "missing.md"
        )

    def test_malformed_verify_json_is_a_concise_input_error(self):
        evidence = self.root / "bad.json"
        evidence.write_text("{not json", encoding="utf-8")
        transcript = self.write_json(
            "transcript.normalized.json", {"parsed": {"segments": []}}
        )
        self.assert_concise_input_error("verify", evidence, transcript)

    def test_invalid_chunk_options_do_not_create_an_output_directory(self):
        source = self.root / "input.txt"
        source.write_text("Alex: Fictional text.", encoding="utf-8")
        output = self.root / "not-created"
        self.assert_concise_input_error(
            "prepare",
            source,
            "--format",
            "txt",
            "--output-dir",
            output,
            "--min-chars",
            "0",
        )
        self.assertFalse(output.exists())


class PublicApiTests(unittest.TestCase):
    def test_package_exports_the_documented_python_api(self):
        import meeting_recording_notes as package

        expected = {
            "DEFAULT_MIN_CHARS",
            "DEFAULT_MAX_CHARS",
            "parse_transcript",
            "chunk_segments",
            "create_manifest",
            "is_manifest_complete",
            "chunks_to_resume",
            "locate_quote",
            "verify_notes",
            "validate_markdown",
            "validate_evidence_card",
            "validate_independent_review",
        }
        for name in expected:
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(package, name)) or name.startswith("DEFAULT_"))


class ValidateReviewCommandTests(CliTestCase):
    def setUp(self):
        super().setUp()
        self.candidate_text = "# Fictional Review\n\nThe pilot was approved.\n"
        self.candidate = self.root / "candidate.md"
        self.candidate.write_bytes(self.candidate_text.encode("utf-8"))
        self.manifest = self.write_json(
            "manifest.json",
            {
                "chunks": [
                    {"chunk_id": "chunk-1", "text": "One.", "status": "succeeded"},
                    {"chunk_id": "chunk-2", "text": "Two.", "status": "succeeded"},
                ]
            },
        )
        self.cards = []
        for number in (1, 2):
            self.cards.append(
                self.write_json(
                    f"evidence-{number}.json",
                    {
                        "chunk_id": f"chunk-{number}",
                        "topic": "Fictional topic",
                        "unit_or_speaker": "Fictional team",
                        "facts": [],
                        "decisions": [],
                        "proposals": [],
                        "leadership_requirements": [],
                        "actions": [],
                        "open_questions": [],
                        "uncertainties": [],
                    },
                )
            )
        self.anomalies = self.write_json("anomalies.json", [])
        self.report_data = {
            "pass": True,
            "findings": [],
            "missing_topics": [],
            "checked_program_anomalies": True,
            "summary": "Independent fictional review completed.",
            "reviewer_id": "reviewer-c",
            "candidate_sha256": hashlib.sha256(
                self.candidate_text.encode("utf-8")
            ).hexdigest(),
            "chunk_reviews": [
                {
                    "chunk_id": f"chunk-{number}",
                    "reviewed": True,
                    "status": "reviewed",
                    "empty_evidence_confirmed": True,
                }
                for number in (1, 2)
            ],
            "anomaly_dispositions": [],
        }
        self.report = self.write_json("review.json", self.report_data)

    def run_review(self):
        return self.run_cli(
            "validate-review",
            self.report,
            "--candidate",
            self.candidate,
            "--manifest",
            self.manifest,
            "--evidence-card",
            self.cards[0],
            "--evidence-card",
            self.cards[1],
            "--anomalies",
            self.anomalies,
            "--reviewer-id",
            "reviewer-c",
            "--forbidden-reviewer",
            "writer-a",
            "--forbidden-reviewer",
            "extractor-b",
        )

    def test_valid_independent_review_exits_zero(self):
        exit_code, stdout, stderr = self.run_review()
        self.assertEqual(0, exit_code)
        self.assertEqual([], json.loads(stdout))
        self.assertEqual("", stderr)

    def test_crlf_candidate_with_original_byte_hash_exits_zero(self):
        candidate_bytes = self.candidate_text.replace("\n", "\r\n").encode("utf-8")
        self.candidate.write_bytes(candidate_bytes)
        self.report_data["candidate_sha256"] = hashlib.sha256(
            candidate_bytes
        ).hexdigest()
        self.write_json("review.json", self.report_data)

        exit_code, stdout, stderr = self.run_review()

        self.assertEqual(0, exit_code)
        self.assertEqual([], json.loads(stdout))
        self.assertEqual("", stderr)

    def test_report_pass_false_exits_one_even_without_structural_issues(self):
        self.report_data["pass"] = False
        self.write_json("review.json", self.report_data)
        exit_code, stdout, stderr = self.run_review()
        self.assertEqual(1, exit_code)
        self.assertEqual([], json.loads(stdout))
        self.assertEqual("", stderr)

    def test_review_issues_exit_one(self):
        self.report_data["candidate_sha256"] = "0" * 64
        self.write_json("review.json", self.report_data)
        exit_code, stdout, stderr = self.run_review()
        self.assertEqual(1, exit_code)
        self.assertIn(
            "candidate_hash_mismatch",
            {issue["type"] for issue in json.loads(stdout)},
        )
        self.assertEqual("", stderr)


class ValidateMarkdownCommandTests(CliTestCase):
    def candidate(self):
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
            "The fictional pilot was approved.\n"
        )

    def test_generic_frontmatter_passes_by_default(self):
        candidate = self.root / "candidate.md"
        candidate.write_text(self.candidate(), encoding="utf-8")
        exit_code, stdout, stderr = self.run_cli(
            "validate-markdown", candidate, "--require-frontmatter"
        )
        self.assertEqual(0, exit_code)
        self.assertEqual([], json.loads(stdout))
        self.assertEqual("", stderr)

    def test_repeated_tag_and_source_options_are_enforced(self):
        candidate = self.root / "candidate.md"
        candidate.write_text(self.candidate(), encoding="utf-8")
        arguments = [
            "validate-markdown",
            candidate,
            "--require-frontmatter",
            "--required-tag",
            "meeting",
            "--required-tag",
            "required-but-absent",
            "--allowed-source",
            "upload",
            "--allowed-source",
            "audio",
        ]
        exit_code, stdout, stderr = self.run_cli(*arguments)
        self.assertEqual(1, exit_code)
        issues = json.loads(stdout)
        self.assertIn("invalid_tags", issues)
        self.assertIn("invalid_source", issues)
        self.assertEqual("", stderr)

    def test_transcript_and_metadata_are_used_for_validation(self):
        candidate = self.root / "candidate.md"
        candidate.write_text(
            self.candidate().replace(
                "The fictional pilot was approved.", "The pilot budget is 25."
            ),
            encoding="utf-8",
        )
        transcript = self.write_json(
            "transcript.normalized.json",
            {
                "parsed": {
                    "segments": [
                        {
                            "segment_id": "source-1",
                            "speaker": "Alex",
                            "text": "The pilot budget is 25.",
                        }
                    ]
                }
            },
        )
        metadata = self.write_json(
            "metadata.json",
            {
                "title": "Cedar Pilot Review",
                "date": "2026-04-15",
                "source": "local transcript",
                "source_url": "",
            },
        )
        exit_code, stdout, stderr = self.run_cli(
            "validate-markdown",
            candidate,
            "--transcript",
            transcript,
            "--metadata",
            metadata,
            "--require-frontmatter",
        )
        self.assertEqual(0, exit_code)
        self.assertEqual([], json.loads(stdout))
        self.assertEqual("", stderr)


class VerifyCommandTests(CliTestCase):
    def setUp(self):
        super().setUp()
        self.transcript = self.write_json(
            "transcript.normalized.json",
            {
                "parsed": {
                    "source_text": "Alex: The pilot was approved.",
                    "segments": [
                        {
                            "segment_id": "seg-1",
                            "speaker": "Alex",
                            "text": "The pilot was approved.",
                        }
                    ],
                    "no_permission_ranges": [],
                },
                "source_sha256": "fictional-hash",
            },
        )
        self.evidence = self.write_json(
            "evidence.json",
            {
                "facts": [
                    {
                        "id": "fact-1",
                        "text": "The pilot was approved.",
                        "segment_ids": ["seg-1"],
                        "quote": "The pilot was approved.",
                        "evidence_status": "pending",
                    }
                ]
            },
        )

    def assert_nonfinite_input_error(self):
        exit_code, stdout, stderr = self.run_cli(
            "verify", self.evidence, self.transcript
        )
        self.assertEqual(2, exit_code)
        self.assertEqual("", stdout)
        self.assertTrue(stderr.startswith("error: "))
        self.assertNotIn("Traceback", stderr)

    def test_nonstandard_json_constants_in_evidence_are_input_errors(self):
        for constant in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(constant=constant):
                self.evidence.write_text(
                    '{"facts": [], "nonfinite": ' + constant + "}",
                    encoding="utf-8",
                )
                self.assert_nonfinite_input_error()

    def test_nonfinite_verify_result_is_not_emitted(self):
        self.evidence.write_text(
            '{"facts": [], "nonfinite": 1e400}', encoding="utf-8"
        )
        self.assert_nonfinite_input_error()

    def test_verify_writes_result_to_stdout_when_output_is_omitted(self):
        exit_code, stdout, stderr = self.run_cli(
            "verify", self.evidence, self.transcript
        )
        self.assertEqual(0, exit_code)
        self.assertEqual("", stderr)
        result = json.loads(stdout)
        self.assertEqual("verified", result["notes"]["facts"][0]["evidence_status"])
        self.assertEqual([], result["anomalies"])

    def test_verify_writes_only_to_the_explicit_output_path(self):
        output = self.root / "qa" / "result.json"
        exit_code, stdout, stderr = self.run_cli(
            "verify", self.evidence, self.transcript, "--output", output
        )
        self.assertEqual(0, exit_code)
        self.assertEqual("", stdout)
        self.assertEqual("", stderr)
        self.assertIn("notes", json.loads(output.read_text(encoding="utf-8")))


class PrepareCommandTests(CliTestCase):
    def test_documented_fictional_example_prepares_two_paragraphs(self):
        source = Path(__file__).resolve().parents[1] / "examples" / "fictional.txt"
        self.assertTrue(source.is_file(), "README example input is missing")
        raw = source.read_bytes().decode("utf-8")
        self.assertEqual(2, len(raw.replace("\r\n", "\n").strip().split("\n\n")))
        self.assertTrue(raw.isascii())

        exit_code, stdout, stderr = self.run_cli(
            "prepare",
            source,
            "--format",
            "txt",
            "--output-dir",
            self.root / "run",
        )

        self.assertEqual(0, exit_code, stderr)
        self.assertEqual("", stdout)
        self.assertEqual("", stderr)
        normalized = json.loads(
            (self.root / "run" / "transcript.normalized.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(raw, normalized["parsed"]["source_text"])
        self.assertEqual(2, len(normalized["parsed"]["segments"]))

    def test_prepare_writes_normalized_transcript_chunks_and_manifest(self):
        raw = "Alex: Approve the fictional pilot.\nBlake: Prepare the demo data."
        source = self.root / "input.txt"
        source.write_bytes(raw.encode("utf-8"))
        unrelated = self.root / "run" / "keep.json"
        unrelated.parent.mkdir()
        unrelated.write_text('{"keep": true}\n', encoding="utf-8")

        exit_code, stdout, stderr = self.run_cli(
            "prepare",
            source,
            "--format",
            "txt",
            "--output-dir",
            self.root / "run",
            "--min-chars",
            "5",
            "--max-chars",
            "20",
            "--overlap-segments",
            "0",
        )

        self.assertEqual(0, exit_code)
        self.assertEqual("", stdout)
        self.assertEqual("", stderr)
        normalized = json.loads(
            (self.root / "run" / "transcript.normalized.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(raw, normalized["parsed"]["source_text"])
        self.assertEqual(2, len(normalized["parsed"]["segments"]))
        self.assertEqual(
            hashlib.sha256(raw.encode("utf-8")).hexdigest(),
            normalized["source_sha256"],
        )
        chunks = json.loads((self.root / "run" / "chunks.json").read_text("utf-8"))
        manifest = json.loads((self.root / "run" / "manifest.json").read_text("utf-8"))
        self.assertGreaterEqual(len(chunks), 2)
        self.assertTrue(all(len(chunk["text"]) <= 20 for chunk in chunks))
        self.assertEqual(len(chunks), len(manifest["chunks"]))
        self.assertEqual(
            {"pending"}, {chunk["status"] for chunk in manifest["chunks"]}
        )
        self.assertEqual('{"keep": true}\n', unrelated.read_text(encoding="utf-8"))

    def test_prepare_preserves_crlf_source_text_and_hashes_original_bytes(self):
        raw_bytes = (
            "Alex: Approve the fictional pilot.\r\n"
            "Blake: Prepare the demo data.\r\n"
        ).encode("utf-8")
        source = self.root / "crlf-input.txt"
        source.write_bytes(raw_bytes)

        exit_code, stdout, stderr = self.run_cli(
            "prepare",
            source,
            "--format",
            "txt",
            "--output-dir",
            self.root / "run",
        )

        self.assertEqual(0, exit_code)
        self.assertEqual("", stdout)
        self.assertEqual("", stderr)
        normalized = json.loads(
            (self.root / "run" / "transcript.normalized.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(raw_bytes.decode("utf-8"), normalized["parsed"]["source_text"])
        self.assertEqual(
            hashlib.sha256(raw_bytes).hexdigest(), normalized["source_sha256"]
        )


class StrictStyleCliTests(CliTestCase):
    def test_validate_markdown_strict_style_and_allow_dash(self):
        candidate = self.root / "candidate.md"
        candidate.write_text("# Title\n\nBody with — dash.\n", encoding="utf-8")

        code, out, err = self.run_cli("validate-markdown", candidate)
        self.assertEqual((0, "[]\n", ""), (code, out, err))

        code, out, err = self.run_cli(
            "validate-markdown", candidate, "--strict-style"
        )
        self.assertEqual(1, code)
        self.assertIn("prohibited_dash", json.loads(out))
        self.assertEqual("", err)

        code, out, err = self.run_cli(
            "validate-markdown", candidate, "--strict-style", "--allow-dash"
        )
        self.assertEqual((0, "[]\n", ""), (code, out, err))

    def test_validate_markdown_strict_style_flag_rejects_emoji(self):
        candidate = self.root / "emoji.md"
        candidate.write_text("# Title 📌\n\nPlain text.\n", encoding="utf-8")
        code, out, _ = self.run_cli(
            "validate-markdown", candidate, "--strict-style"
        )
        self.assertEqual(1, code)
        self.assertIn("prohibited_emoji", json.loads(out))


if __name__ == "__main__":
    unittest.main()
