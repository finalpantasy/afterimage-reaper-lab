import hashlib
import io
import re
import subprocess
import sys
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "tools" / "build-release.py"
PACKAGE_ROOT = "Afterimage-REAPER-Lab"
EXAMPLES_ROOT = "Afterimage-REAPER-Lab-Examples"


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def make_repository(
    repo,
    version="v1.2.3",
    with_examples=True,
    with_handoff=True,
    with_license=True,
):
    repo.mkdir()
    git(repo, "init", "--quiet")
    git(repo, "config", "user.name", "Release test")
    git(repo, "config", "user.email", "release-test@example.invalid")
    files = {
        "README.md": (
            "# Afterimage REAPER Lab\n\n"
            "[Plug-in](effects/Afterimage.jsfx) · "
            "[Guide](docs/afterimage.md) · "
            "[Take Two](Take%20Two.html)\n\n"
            "![Afterimage](media/afterimage.png)\n"
            "![Take Two](media/take-two.png)\n"
            "[Listening demo](media/afterimage-demo.wav)\n"
        ),
        "LICENSE": "MIT license text from tag\n",
        "docs/afterimage.md": "# Afterimage quick guide\n",
        "docs/handoff.md": "# Handoff quick guide\n",
        "docs/native-testing.md": "Machine-specific test profile notes.\n",
        "effects/Afterimage.jsfx": "desc:Afterimage from tag\n",
        "effects/Handoff.jsfx": "desc:Handoff from tag\n",
        "Take Two.html": (
            "<!doctype html><html><head><style>body { color: black; }</style>"
            "</head><body><button>Play</button><script>const demo = true;</script>"
            "</body></html>"
        ),
        "media/afterimage-demo.wav": listening_demo_fixture(),
        "media/afterimage.png": b"PNG fixture",
        "media/take-two.png": b"PNG fixture",
        "build/panel-profile/reaper.ini": "diagnostic profile\n",
        "tests/native/runner.py": "local harness\n",
    }
    if not with_handoff:
        files.pop("effects/Handoff.jsfx")
    if not with_license:
        files.pop("LICENSE")
    if with_examples:
        files.update(
            {
                "examples/mix/demo.rpp": '<REAPER_PROJECT 0.1\n  <SOURCE WAVE\n    FILE "media/demo.wav"\n  >\n>\n',
                "examples/mix/media/demo.wav": b"example audio",
            }
        )
    for name, contents in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents if isinstance(contents, bytes) else contents.encode("utf-8"))
    git(repo, "add", "--all")
    git(repo, "commit", "--quiet", "-m", "Release fixture")
    commit = git(repo, "rev-parse", "HEAD")
    git(repo, "tag", "-a", version, "-m", "Release fixture")
    return commit


def listening_demo_fixture():
    audio = io.BytesIO()
    with wave.open(audio, "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(48000)
        output.writeframes(b"\x00\x00\x00\x00" * 10)
    return audio.getvalue()


def run_builder(repo, output, revision="v1.2.3"):
    return subprocess.run(
        [
            sys.executable,
            str(BUILDER),
            revision,
            "--repo",
            str(repo),
            "--output-dir",
            str(output),
        ],
        capture_output=True,
        text=True,
    )


def checksum_lines(contents):
    lines = contents.decode("utf-8").splitlines()
    parsed = {}
    for line in lines:
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if match is None:
            raise AssertionError(f"not a sha256sum line: {line!r}")
        digest, name = match.groups()
        if name in parsed:
            raise AssertionError(f"duplicate checksum path: {name}")
        parsed[name] = digest
    return parsed


def verify_archive_checksums(test, archive, prefix):
    with zipfile.ZipFile(archive) as package:
        members = {
            name.removeprefix(prefix + "/"): package.read(name)
            for name in package.namelist()
            if name.startswith(prefix + "/")
        }
        sums = checksum_lines(members["SHA256SUMS.txt"])
        expected = set(members) - {"SHA256SUMS.txt"}
        test.assertEqual(set(sums), expected)
        for name in sorted(expected):
            test.assertEqual(hashlib.sha256(members[name]).hexdigest(), sums[name], name)


class ReleaseKitTests(unittest.TestCase):
    def test_release_uses_tag_snapshot_and_produces_reproducible_verified_assets(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            repo = base / "repo"
            commit = make_repository(repo)

            # A release must ignore worktree edits, additions, and local profiles.
            (repo / "effects" / "Afterimage.jsfx").write_text("dirty replacement\n", encoding="utf-8")
            (repo / "effects" / "Unreleased.jsfx").write_text("uncommitted\n", encoding="utf-8")
            (repo / "docs" / "private-debug.md").write_text("private\n", encoding="utf-8")
            (repo / "build" / "panel-profile" / "private.ini").write_text("private\n", encoding="utf-8")

            first_output = base / "first"
            result = run_builder(repo, first_output)
            self.assertEqual(result.returncode, 0, result.stderr)

            versioned = first_output / "Afterimage-REAPER-Lab-v1.2.3.zip"
            canonical = first_output / "Afterimage-REAPER-Lab.zip"
            examples = first_output / "Afterimage-REAPER-Lab-Examples-v1.2.3.zip"
            self.assertTrue(versioned.is_file())
            self.assertTrue(canonical.is_file())
            self.assertTrue(examples.is_file())
            self.assertEqual(versioned.read_bytes(), canonical.read_bytes())

            with zipfile.ZipFile(versioned) as package:
                self.assertIsNone(package.testzip())
                names = set(package.namelist())
                self.assertEqual(
                    names,
                    {
                        f"{PACKAGE_ROOT}/{name}"
                        for name in (
                            "INSTALL.txt",
                            "LICENSE",
                            "README.md",
                            "RELEASE-MANIFEST.txt",
                            "SHA256SUMS.txt",
                            "Take Two.html",
                            "docs/afterimage.md",
                            "docs/handoff.md",
                            "effects/Afterimage.jsfx",
                            "effects/Handoff.jsfx",
                            "media/afterimage-demo.wav",
                            "media/afterimage.png",
                            "media/take-two.png",
                        )
                    },
                )
                self.assertEqual(
                    package.read(f"{PACKAGE_ROOT}/effects/Afterimage.jsfx"),
                    b"desc:Afterimage from tag\n",
                )
                self.assertEqual(
                    package.read(f"{PACKAGE_ROOT}/LICENSE"),
                    b"MIT license text from tag\n",
                )
                self.assertNotIn(b"private", b"".join(package.read(n) for n in names))
                manifest = package.read(f"{PACKAGE_ROOT}/RELEASE-MANIFEST.txt").decode("utf-8")
                self.assertIn(f"Git tag: v1.2.3\n", manifest)
                self.assertIn(f"Git commit: {commit}\n", manifest)
                self.assertIn("effects/Handoff.jsfx", manifest)
                installer = package.read(f"{PACKAGE_ROOT}/INSTALL.txt").decode("utf-8")
                self.assertIn("Effects", installer)
                self.assertIn("F5", installer)
                self.assertIn("docs/handoff.md", installer)
                html = package.read(f"{PACKAGE_ROOT}/Take Two.html").decode("utf-8")
                self.assertNotRegex(html, r"(?i)(?:src|href)\s*=\s*['\"]https?://")
                self.assertNotRegex(html, r"(?i)@import\s+url\(['\"]?https?://")
            verify_archive_checksums(self, versioned, PACKAGE_ROOT)

            with zipfile.ZipFile(examples) as package:
                self.assertIsNone(package.testzip())
                self.assertIn(f"{EXAMPLES_ROOT}/mix/demo.rpp", package.namelist())
                self.assertIn(f"{EXAMPLES_ROOT}/mix/media/demo.wav", package.namelist())
                self.assertNotIn(f"{EXAMPLES_ROOT}/mix/demo.rpp", names)
            verify_archive_checksums(self, examples, EXAMPLES_ROOT)

            output_sums = checksum_lines((first_output / "SHA256SUMS.txt").read_bytes())
            self.assertEqual(
                set(output_sums),
                {versioned.name, canonical.name, examples.name},
            )
            for name, digest in output_sums.items():
                self.assertEqual(hashlib.sha256((first_output / name).read_bytes()).hexdigest(), digest)

            second_output = base / "second"
            second = run_builder(repo, second_output)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(versioned.read_bytes(), (second_output / versioned.name).read_bytes())
            self.assertEqual(examples.read_bytes(), (second_output / examples.name).read_bytes())

    def test_example_archive_is_omitted_without_a_committed_project(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            repo = base / "repo"
            make_repository(
                repo,
                version="v1.0.0",
                with_examples=False,
                with_handoff=False,
                with_license=False,
            )
            output = base / "release"
            result = run_builder(repo, output, revision="v1.0.0")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((output / "Afterimage-REAPER-Lab-Examples-v1.0.0.zip").exists())
            with zipfile.ZipFile(output / "Afterimage-REAPER-Lab-v1.0.0.zip") as package:
                members = set(package.namelist())
                self.assertIn(f"{PACKAGE_ROOT}/effects/Afterimage.jsfx", members)
                self.assertNotIn(f"{PACKAGE_ROOT}/effects/Handoff.jsfx", members)
                self.assertNotIn(f"{PACKAGE_ROOT}/LICENSE", members)
            sums = checksum_lines((output / "SHA256SUMS.txt").read_bytes())
            self.assertEqual(
                set(sums),
                {"Afterimage-REAPER-Lab-v1.0.0.zip", "Afterimage-REAPER-Lab.zip"},
            )

    def test_example_with_machine_absolute_path_is_rejected_before_writing_assets(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            repo = base / "repo"
            make_repository(repo)
            project = repo / "examples" / "mix" / "demo.rpp"
            project.write_text('<REAPER_PROJECT\n  FILE "Q:\\Studio\\Audio\\mix.wav"\n>\n', encoding="utf-8")
            git(repo, "add", "--all")
            git(repo, "commit", "--quiet", "-m", "Add local path")
            git(repo, "tag", "-fa", "v1.2.3", "-m", "Release with a private path")
            output = base / "release"

            result = run_builder(repo, output)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("absolute machine path", result.stderr.lower())
            self.assertEqual(list(output.glob("*.zip")) if output.exists() else [], [])


if __name__ == "__main__":
    unittest.main()
