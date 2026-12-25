"""Public release, resource-packaging, and documentation contracts for v1.1.0."""

from importlib import resources
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

import meeting_recording_notes


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_SRC = PROJECT_ROOT / "src" / "meeting_recording_notes"
EXPECTED_VERSION = "1.4.0"
FORBIDDEN_PRIVATE_PATTERNS = (
    re.compile(r"/Use" r"rs/[^/\s'\"]+/"),
    re.compile(r"\.he" r"rmes[/\\]"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
)


def resource_markdown_files():
    base = PACKAGE_SRC / "resources"
    return sorted(
        path.relative_to(base).as_posix()
        for path in base.rglob("*.md")
        if path.is_file()
    )


class VersionConsistencyTests(unittest.TestCase):
    def test_three_version_declarations_match_and_equal_expected_version(self):
        pyproject = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        skill = (PROJECT_ROOT / "SKILL.md").read_text(encoding="utf-8")
        project_match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.M)
        skill_match = re.search(r"^version:\s*(\S+)\s*$", skill, re.M)
        self.assertIsNotNone(project_match)
        self.assertIsNotNone(skill_match)
        assert project_match is not None and skill_match is not None
        self.assertEqual(project_match.group(1), meeting_recording_notes.__version__)
        self.assertEqual(skill_match.group(1), meeting_recording_notes.__version__)
        self.assertEqual(EXPECTED_VERSION, meeting_recording_notes.__version__)

    def test_package_data_globs_cover_modes_and_existing_resources(self):
        pyproject = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        for glob in (
            "resources/prompts/*.md",
            "resources/templates/*.md",
            "resources/modes/*.md",
        ):
            self.assertIn(f'"{glob}"', pyproject)
        manifest = (PROJECT_ROOT / "MANIFEST.in").read_text(encoding="utf-8")
        self.assertIn(
            "recursive-include src/meeting_recording_notes/resources *.md",
            manifest.splitlines(),
        )


class PackagedResourceTests(unittest.TestCase):
    def test_all_packaged_markdown_resources_readable_and_match_repo(self):
        package_root = resources.files("meeting_recording_notes")
        rel_files = resource_markdown_files()
        self.assertTrue(rel_files)
        for rel in rel_files:
            with self.subTest(resource=rel):
                packaged_text = (
                    package_root.joinpath("resources").joinpath(rel)
                    .read_text(encoding="utf-8")
                    .replace("\r\n", "\n")
                    .replace("\r", "\n")
                )
                repo_text = (
                    (PACKAGE_SRC / "resources" / rel)
                    .read_text(encoding="utf-8")
                    .replace("\r\n", "\n")
                    .replace("\r", "\n")
                )
                self.assertEqual(repo_text, packaged_text)

    def test_skill_lists_every_packaged_resource_and_existing_doc_paths(self):
        skill = (PROJECT_ROOT / "SKILL.md").read_text(encoding="utf-8")
        for rel in resource_markdown_files():
            self.assertIn(rel, skill, f"SKILL.md must list resources/{rel}")
        referenced = set(
            re.findall(r"`((?:src/meeting_recording_notes/)?resources/[A-Za-z0-9_./-]+\.md)`", skill)
        ) | set(re.findall(r"`(docs/[A-Za-z0-9_./-]+\.md)`", skill))
        self.assertTrue(referenced)
        for ref in referenced:
            with self.subTest(reference=ref):
                self.assertTrue((PROJECT_ROOT / ref).is_file(), f"Missing {ref}")

    def test_real_sdist_and_wheel_contain_all_resource_markdown(self):
        out_dir_name = "dist-out"
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "src-tree"
            work.mkdir()
            for name in (
                "pyproject.toml", "MANIFEST.in", "README.md", "README.zh-CN.md",
                "LICENSE", "SKILL.md", "PRIVACY.md", "SECURITY.md", "CONTRIBUTING.md",
            ):
                shutil.copy2(PROJECT_ROOT / name, work / name)
            shutil.copytree(
                PACKAGE_SRC.parent,
                work / "src",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info"),
            )
            scripts = (
                "import setuptools.build_meta as b, sys; b.build_sdist(sys.argv[1])",
                "import setuptools.build_meta as b, sys; b.build_wheel(sys.argv[1])",
            )
            env = dict(os.environ)
            env.pop("PYTHONPATH", None)
            out_dir = (work / out_dir_name).resolve()
            out_dir.mkdir(parents=True, exist_ok=True)
            for script in scripts:
                result = subprocess.run(
                    [sys.executable, "-c", script, str(out_dir)],
                    cwd=work,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=180,
                    check=False,
                )
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)

            sdists = list(out_dir.glob("*.tar.gz"))
            wheels = list(out_dir.glob("*.whl"))
            self.assertEqual(1, len(sdists))
            self.assertEqual(1, len(wheels))
            rel_files = resource_markdown_files()
            with tarfile.open(sdists[0], "r:gz") as tar:
                names = set(tar.getnames())
            for rel in rel_files:
                suffix = f"/src/meeting_recording_notes/resources/{rel}"
                self.assertTrue(
                    any(name.endswith(suffix) for name in names),
                    f"sdist missing {suffix}",
                )
            with zipfile.ZipFile(wheels[0]) as zf:
                wheel_names = set(zf.namelist())
            for rel in rel_files:
                expected = f"meeting_recording_notes/resources/{rel}"
                self.assertIn(expected, wheel_names)


class ModeAndPromptContractTests(unittest.TestCase):
    def test_light_review_prompt_matches_validator_fields(self):
        prompt = (
            PACKAGE_SRC / "resources" / "prompts" / "light-review.md"
        ).read_text(encoding="utf-8")
        for field in (
            '"pass"', '"mode"', '"reviewer_id"', '"candidate_sha256"',
            '"quote_ledger_sha256"', '"source_sha256"', '"findings"',
            '"quote_issues"', '"summary"', '"severity"', '"segment_id"',
            '"final_text"', '"problem"', '"fix"', '"quote"', '"source_segment_id"',
            "source_text", "segments", "no_permission_ranges",
            "forbidden_reviewer_ids", "expected_mode", "review-participants.json",
            "validate_light_review", "verify_quote_ledger",
        ):
            self.assertIn(field, prompt)
        self.assertNotIn('\\"', prompt)

    def test_mode_docs_cover_required_lightweight_contracts(self):
        for rel, mode in (
            ("interview-notes.md", "interview"),
            ("class-notes.md", "class"),
        ):
            text = (PACKAGE_SRC / "resources" / "modes" / rel).read_text(encoding="utf-8")
            tokens = [
                f'"{mode}"', "source_kind", "transcript",
                "source_text", "no_permission_ranges", "quote-ledger.json",
                "speaker_aliases", "candidate-v", "reviews/light-review-v",
                "review-participants.json", "from meeting_recording_notes import",
                "verify_quote_ledger(", "validate_light_markdown(",
                "validate_light_review(", "create_light_run_dir(",
                "write_text_no_overwrite(", "FileExistsError",
            ]
            if mode == "class":
                tokens.append("provided_notes")
            for token in tokens:
                self.assertIn(token, text, f"{rel} missing {token}")
        class_text = (PACKAGE_SRC / "resources" / "modes" / "class-notes.md").read_text(encoding="utf-8")
        for method in ("Cornell", "Outline", "QEC", "Charting", "Flow", "Feynman"):
            self.assertIn(method, class_text)
        self.assertIn("mermaid", class_text)

    def test_public_docs_have_no_private_patterns(self):
        targets = [PROJECT_ROOT / "SKILL.md", PROJECT_ROOT / "README.md", PROJECT_ROOT / "README.zh-CN.md"]
        targets.extend(PACKAGE_SRC.glob("resources/**/*.md"))
        targets.extend((PROJECT_ROOT / "docs").glob("*.md"))
        for path in targets:
            text = path.read_text(encoding="utf-8")
            for pattern in FORBIDDEN_PRIVATE_PATTERNS:
                with self.subTest(path=str(path), pattern=pattern.pattern):
                    self.assertIsNone(pattern.search(text))

    def test_python_source_and_test_files_contain_no_private_patterns(self):
        targets = list(PACKAGE_SRC.glob("**/*.py"))
        targets.extend((PROJECT_ROOT / "tests").glob("*.py"))
        for path in targets:
            text = path.read_text(encoding="utf-8")
            for pattern in FORBIDDEN_PRIVATE_PATTERNS:
                with self.subTest(path=str(path), pattern=pattern.pattern):
                    self.assertIsNone(pattern.search(text))

    def test_forbidden_patterns_catch_synthetic_violations(self):
        samples = (
            "/" + "Users" + "/someuser/file",
            "C:" + "\\" + ".hermes" + "\\" + "config",
            "gh" + "p_" + "A" * 24,
        )
        for sample in samples:
            with self.subTest(sample_kind=sample[:4]):
                self.assertTrue(any(p.search(sample) for p in FORBIDDEN_PRIVATE_PATTERNS))

    def test_overlap_dedup_keys_use_segment_ids_not_fragment_offsets(self):
        skill = (PROJECT_ROOT / "SKILL.md").read_text(encoding="utf-8")
        contract = (PROJECT_ROOT / "docs" / "input-contract.md").read_text(encoding="utf-8")
        self.assertIn("(category, text, segment_ids, quote)", skill)
        self.assertIn("(category, text, segment_ids, quote)", contract)
        self.assertNotIn("quote, and fragment offsets", skill)

    def test_readmes_document_light_modes_and_strict_style_without_deleted_section(self):
        en = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
        zh = (PROJECT_ROOT / "README.zh-CN.md").read_text(encoding="utf-8")
        for text in (en, zh):
            self.assertIn("--strict-style", text)
            self.assertIn("--allow-dash", text)
            self.assertIn("verify_quote_ledger", text)
            self.assertIn("validate_light_review", text)
            self.assertIn("speaker_heading_levels", text)
        self.assertNotIn("\n## Meeting-name and filename consistency\n", en)
        self.assertNotIn("\n## 会议名称与终稿文件名一致性\n", zh)


if __name__ == "__main__":
    unittest.main()
