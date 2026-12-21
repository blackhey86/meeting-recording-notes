"""Release-configuration contracts for reproducible source distributions."""

from pathlib import Path
import subprocess
import tempfile
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class GitIgnoreTests(unittest.TestCase):
    def test_readme_run_artifacts_are_ignored_by_git(self):
        artifacts = (
            "run/evidence.json",
            "run/evidence/chunk-0001.json",
            "run/source/real.txt",
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / ".gitignore").write_text(
                (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            subprocess.run(["git", "init", "--quiet"], cwd=root, check=True)
            for relative_path in artifacts:
                path = root / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fictional\n", encoding="utf-8")

            result = subprocess.run(
                ["git", "check-ignore", "--", *artifacts],
                cwd=root,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual(set(artifacts), set(result.stdout.splitlines()))


class SourceDistributionManifestTests(unittest.TestCase):
    def test_manifest_covers_documentation_tests_fixtures_and_resources(self):
        manifest_path = PROJECT_ROOT / "MANIFEST.in"
        self.assertTrue(manifest_path.is_file(), "MANIFEST.in is missing")
        manifest = manifest_path.read_text(encoding="utf-8")
        required_directives = (
            "include README*.md LICENSE SKILL.md PRIVACY.md SECURITY.md CONTRIBUTING.md",
            "include .gitignore",
            "recursive-include docs *.md",
            "recursive-include examples *",
            "recursive-include tests *.py",
            "recursive-include tests/fixtures *",
            "recursive-include src/meeting_recording_notes/resources *.md",
        )

        for directive in required_directives:
            with self.subTest(directive=directive):
                self.assertIn(directive, manifest.splitlines())


if __name__ == "__main__":
    unittest.main()
