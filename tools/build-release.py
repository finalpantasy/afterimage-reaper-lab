#!/usr/bin/env python3
"""Build reproducible release assets from a committed Git revision."""

from __future__ import annotations

import argparse
import hashlib
import html.parser
import io
import re
import subprocess
import sys
import wave
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit


PACKAGE_ROOT = "Afterimage-REAPER-Lab"
EXAMPLES_ROOT = "Afterimage-REAPER-Lab-Examples"
REQUIRED_FILES = {
    "README.md",
    "Take Two.html",
    "docs/afterimage.md",
    "media/afterimage-demo.wav",
}
IMAGE_FILES = {"media/afterimage.png", "media/take-two.png"}
OPTIONAL_FILES = {"LICENSE"}
EXAMPLE_SUFFIXES = {
    ".aif",
    ".aiff",
    ".bmp",
    ".flac",
    ".gif",
    ".jpeg",
    ".jpg",
    ".mid",
    ".midi",
    ".mp3",
    ".ogg",
    ".opus",
    ".png",
    ".rpp",
    ".tif",
    ".tiff",
    ".wav",
    ".wave",
}
UNSAFE_GUIDE_MARKERS = ("test", "diagnostic", "profile", "debug", "trace", "log")
PRIVATE_PATH = re.compile(
    rb"(?i)(?:\b[A-Z]:[\\/]|\\\\[^\\/\s]+[\\/][^\\/\s]+|"
    rb"(?m:(?:^|[\s\"'])/(?:Users|home|mnt|Volumes)/))"
)
CREDENTIAL_ASSIGNMENT = re.compile(
    rb"(?i)\b(?:api[_ -]?key|access[_ -]?token|client[_ -]?secret|password)"
    rb"\b\s*[\"']?\s*[:=]\s*[\"']?[^\s\"']{6,}"
)
CSS_RESOURCE = re.compile(r"(?is)url\(\s*(['\"]?)(.*?)\1\s*\)")


class ReleaseError(Exception):
    """An input revision or release asset is not safe to package."""


class ResourceScanner(html.parser.HTMLParser):
    RESOURCE_ATTRIBUTES = {
        "audio": ("src",),
        "embed": ("src",),
        "iframe": ("src",),
        "img": ("src",),
        "link": ("href",),
        "object": ("data",),
        "script": ("src",),
        "source": ("src",),
        "track": ("src",),
        "video": ("src",),
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.external: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if name not in self.RESOURCE_ATTRIBUTES.get(tag, ()) or not value:
                continue
            parsed = urlsplit(value)
            if parsed.scheme.lower() not in ("", "data") or parsed.netloc:
                self.external.append(value)


def run_git(repository: Path, *args: str, allow_failure: bool = False) -> str:
    result = subprocess.run(
        ["git", "-C", str(repository), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode and not allow_failure:
        detail = result.stderr.strip() or "Git returned a non-zero exit code."
        raise ReleaseError(f"Git could not read the selected revision: {detail}")
    return result.stdout.strip()


def resolve_revision(repository: Path, revision: str) -> tuple[str, str | None, str]:
    if not revision or "\n" in revision or "\r" in revision:
        raise ReleaseError("Provide a Git commit or tag name.")
    commit = run_git(
        repository,
        "rev-parse",
        "--verify",
        "--quiet",
        "--end-of-options",
        f"{revision}^{{commit}}",
    )
    if not re.fullmatch(r"[0-9a-fA-F]{40,64}", commit):
        raise ReleaseError("The selected revision did not resolve to a Git commit.")
    commit = commit.lower()
    tree = run_git(repository, "rev-parse", "--verify", f"{commit}^{{tree}}")

    tag_name = revision.removeprefix("refs/tags/")
    tag_ref = f"refs/tags/{tag_name}"
    tag_commit = run_git(
        repository,
        "rev-parse",
        "--verify",
        "--quiet",
        "--end-of-options",
        f"{tag_ref}^{{commit}}",
        allow_failure=True,
    )
    if tag_commit.lower() != commit:
        tag_name = None
    return commit, tag_name, tree


def version_component(tag_name: str | None, commit: str) -> str:
    if tag_name is None:
        return f"commit-{commit[:12]}"
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", tag_name).strip(".-")
    if not slug:
        raise ReleaseError("The Git tag cannot be used in a release filename.")
    if len(slug) > 80:
        suffix = hashlib.sha256(tag_name.encode("utf-8")).hexdigest()[:8]
        slug = f"{slug[:70].rstrip('.-')}-{suffix}"
    return slug


def archive_tree(repository: Path, commit: str) -> dict[str, bytes]:
    result = subprocess.run(
        ["git", "-C", str(repository), "ls-tree", "-r", "-z", "--full-tree", commit],
        capture_output=True,
    )
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise ReleaseError(f"Git could not list the selected revision: {detail}")
    files: dict[str, bytes] = {}
    for record in result.stdout.split(b"\0"):
        if not record:
            continue
        try:
            metadata, raw_name = record.split(b"\t", maxsplit=1)
            mode, object_type, object_id = metadata.decode("ascii").split()
            name = raw_name.decode("utf-8", errors="strict")
        except (UnicodeDecodeError, ValueError) as error:
            raise ReleaseError("The selected Git tree contains a non-portable path.") from error
        if not is_candidate_path(name):
            continue
        validate_portable_path(name)
        if object_type != "blob" or mode == "120000":
            raise ReleaseError(f"Release input is not a regular file: {name}")
        blob = subprocess.run(
            ["git", "-C", str(repository), "cat-file", "blob", object_id],
            capture_output=True,
        )
        if blob.returncode:
            detail = blob.stderr.decode("utf-8", errors="replace").strip()
            raise ReleaseError(f"Git could not read release input {name}: {detail}")
        files[name] = blob.stdout
    return files


def is_candidate_path(name: str) -> bool:
    return (
        name in REQUIRED_FILES
        or name in IMAGE_FILES
        or name in OPTIONAL_FILES
        or (name.startswith("effects/") and name.lower().endswith(".jsfx"))
        or (name.startswith("docs/") and name.lower().endswith(".md"))
        or name.startswith("examples/")
    )


def validate_portable_path(name: str) -> None:
    path = PurePosixPath(name)
    invalid = (
        path.is_absolute()
        or "\\" in name
        or any(part in ("", ".", "..") for part in name.split("/"))
        or any(ord(character) < 32 or character in '<>:"|?*' for character in name)
        or any(part.endswith((".", " ")) for part in path.parts)
        or any(
            re.fullmatch(r"(?i)(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", part)
            for part in path.parts
        )
    )
    if invalid:
        raise ReleaseError(f"Release path is not portable: {name!r}")


def check_text_file(name: str, data: bytes) -> None:
    if PRIVATE_PATH.search(data):
        raise ReleaseError(f"Refusing to include a private absolute machine path in {name}.")
    if CREDENTIAL_ASSIGNMENT.search(data):
        raise ReleaseError(f"Refusing to include a credential-like value in {name}.")


def check_offline_html(data: bytes) -> None:
    source = data.decode("utf-8", errors="strict")
    scanner = ResourceScanner()
    scanner.feed(source)
    scanner.close()
    for _, url in CSS_RESOURCE.findall(source):
        parsed = urlsplit(url.strip())
        if parsed.scheme.lower() not in ("", "data") or parsed.netloc:
            scanner.external.append(url)
    if scanner.external:
        raise ReleaseError(
            "Take Two.html must be self-contained for offline use; external resources found."
        )


def check_listening_demo(data: bytes) -> None:
    try:
        with wave.open(io.BytesIO(data), "rb") as audio:
            params = audio.getparams()
            frames = audio.readframes(params.nframes)
    except (EOFError, OSError, wave.Error) as error:
        raise ReleaseError("The listening demo is not a readable WAV file.") from error
    expected_bytes = params.nframes * params.nchannels * params.sampwidth
    if (
        params.nchannels != 2
        or params.framerate <= 0
        or params.nframes <= 0
        or params.sampwidth not in (1, 2, 3, 4)
        or params.comptype != "NONE"
        or len(frames) != expected_bytes
    ):
        raise ReleaseError("The listening demo must be a complete stereo PCM WAV file.")


def select_release_files(files: dict[str, bytes]) -> tuple[dict[str, bytes], dict[str, bytes]]:
    missing = sorted(REQUIRED_FILES - files.keys())
    if missing:
        raise ReleaseError("The selected revision is missing required release files: " + ", ".join(missing))
    effects = sorted(
        name
        for name in files
        if name.startswith("effects/") and name.lower().endswith(".jsfx")
    )
    if not effects:
        raise ReleaseError("The selected revision has no installable effects/*.jsfx files.")

    guides = sorted(
        name
        for name in files
        if name.startswith("docs/")
        and name.lower().endswith(".md")
        and not any(marker in PurePosixPath(name).name.lower() for marker in UNSAFE_GUIDE_MARKERS)
    )
    release = {
        name: files[name]
        for name in REQUIRED_FILES | IMAGE_FILES | OPTIONAL_FILES
        if name in files
    }
    release.update({name: files[name] for name in effects + guides})

    for name, data in release.items():
        if PurePosixPath(name).suffix.lower() in {".md", ".html", ".txt", ".jsfx"}:
            check_text_file(name, data)
    check_offline_html(release["Take Two.html"])
    check_listening_demo(release["media/afterimage-demo.wav"])

    example_source = {
        name: data
        for name, data in files.items()
        if name.startswith("examples/") and PurePosixPath(name).suffix.lower() in EXAMPLE_SUFFIXES
    }
    projects = [name for name in example_source if name.lower().endswith(".rpp")]
    examples: dict[str, bytes] = {}
    if projects:
        for name, data in example_source.items():
            check_text_file(name, data) if PurePosixPath(name).suffix.lower() == ".rpp" else None
            examples[name.removeprefix("examples/")] = data
    return release, examples


def install_text(version: str, effects: list[str], guides: list[str]) -> bytes:
    effect_names = "\n".join(f"   {PurePosixPath(name).name}" for name in effects)
    guide_names = "\n".join(f"   {name}" for name in guides)
    content = f"""Afterimage REAPER Lab — {version}

Install the REAPER effects
1. In REAPER, choose Options → Show REAPER resource path in explorer/finder.
2. Copy these files into the Effects folder:
{effect_names}
3. In the FX browser, press F5 to refresh the list and insert the effect you want.
4. Read the matching quick guide before routing or measuring a signal:
{guide_names}

Take Two
Open Take Two.html in a modern browser. The comparison desk is self-contained
and works offline. Drop in two exported audio takes to compare them.

Listening demo
Play media/afterimage-demo.wav. The README.md describes the demo's sections.
"""
    return content.encode("utf-8")


def manifest_text(
    package_name: str,
    version: str,
    commit: str,
    tree: str,
    tag_name: str | None,
    contents: dict[str, bytes],
) -> bytes:
    source = f"Git tag: {tag_name}\n" if tag_name else "Git tag: (not supplied)\n"
    source += f"Git commit: {commit}\nGit tree: {tree}\n"
    inventory = "\n".join(
        f"  {name}  ({len(contents[name])} bytes)"
        for name in sorted(contents)
    )
    text = f"""{package_name}
Version: {version}
{source}
Inventory (paths are relative to this package directory):
{inventory}
  RELEASE-MANIFEST.txt  (this provenance and inventory file)
  SHA256SUMS.txt  (SHA-256 for every other package file; this file is not self-hashed)
"""
    return text.encode("utf-8")


def sha256sums(files: dict[str, bytes]) -> bytes:
    lines = [f"{hashlib.sha256(files[name]).hexdigest()}  {name}" for name in sorted(files)]
    return ("\n".join(lines) + "\n").encode("utf-8")


def make_zip(root: str, files: dict[str, bytes]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, mode="w", compression=zipfile.ZIP_STORED) as archive:
        archive.comment = b""
        for name in sorted(files):
            info = zipfile.ZipInfo(f"{root}/{name}", date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_STORED
            archive.writestr(info, files[name])
    return output.getvalue()


def build_assets(repository: Path, revision: str) -> dict[str, bytes]:
    root = Path(run_git(repository, "rev-parse", "--show-toplevel")).resolve()
    commit, tag_name, tree = resolve_revision(root, revision)
    version = version_component(tag_name, commit)
    source_files = archive_tree(root, commit)
    release_files, example_files = select_release_files(source_files)
    guides = sorted(
        name
        for name in release_files
        if name.startswith("docs/")
    )
    effects = sorted(name for name in release_files if name.startswith("effects/"))

    install = install_text(version, effects, guides)
    release_contents = dict(release_files)
    release_contents["INSTALL.txt"] = install
    release_contents["RELEASE-MANIFEST.txt"] = manifest_text(
        PACKAGE_ROOT, version, commit, tree, tag_name, release_contents
    )
    release_contents["SHA256SUMS.txt"] = sha256sums(release_contents)
    assets = {
        f"{PACKAGE_ROOT}-{version}.zip": make_zip(PACKAGE_ROOT, release_contents),
        f"{PACKAGE_ROOT}.zip": make_zip(PACKAGE_ROOT, release_contents),
    }

    if example_files:
        example_contents = dict(example_files)
        example_contents["INSTALL.txt"] = (
            f"{EXAMPLES_ROOT} — {version}\n\n"
            "Open a .rpp project in REAPER. Media files are kept beside the project\n"
            "in the relative paths shown in the archive.\n"
        ).encode("utf-8")
        example_contents["RELEASE-MANIFEST.txt"] = manifest_text(
            EXAMPLES_ROOT, version, commit, tree, tag_name, example_contents
        )
        example_contents["SHA256SUMS.txt"] = sha256sums(example_contents)
        assets[f"{EXAMPLES_ROOT}-{version}.zip"] = make_zip(EXAMPLES_ROOT, example_contents)

    assets["SHA256SUMS.txt"] = sha256sums(assets)
    return assets


def write_assets(output: Path, assets: dict[str, bytes]) -> None:
    collisions: list[str] = []
    for name, contents in assets.items():
        path = output / name
        if path.exists() and (not path.is_file() or path.read_bytes() != contents):
            collisions.append(name)
    if collisions:
        raise ReleaseError(
            "Refusing to overwrite different existing release files: "
            + ", ".join(sorted(collisions))
            + ". Choose a new --output-dir."
        )

    output.mkdir(parents=True, exist_ok=True)
    for name, contents in assets.items():
        path = output / name
        if path.exists():
            continue
        path.write_bytes(contents)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build deterministic Afterimage release ZIPs from a committed Git revision."
    )
    parser.add_argument("revision", help="Git tag (recommended) or commit hash")
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="repository containing the revision (default: this checkout)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("release-assets"),
        help="new or previously generated output directory (default: ./release-assets)",
    )
    args = parser.parse_args(argv)
    try:
        assets = build_assets(args.repo, args.revision)
        write_assets(args.output_dir.resolve(), assets)
    except (OSError, ReleaseError, UnicodeError, zipfile.BadZipFile) as error:
        print(f"release error: {error}", file=sys.stderr)
        return 1
    for name in sorted(assets):
        print(f"{args.output_dir.resolve() / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
