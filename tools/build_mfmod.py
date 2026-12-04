"""Build or verify the AniFilter .mfmod package.

    python tools/build_mfmod.py                 # build dist/AniFilter-MediaForge-<version>.mfmod
    python tools/build_mfmod.py --check v1.0.4  # verify a release (used by GitHub Actions)

The package folder and file name follow MODULE_ID: "anifilter_mediaforge" builds
AniFilter-MediaForge-<v>.mfmod, the dev variant "anifilter_mediaforge_dev" (dev
branch, tags v<version>-dev) builds AniFilter-MediaForge-Dev-<v>.mfmod. MediaForge
requires the archive to hold exactly one folder named like the index "folder".

--check makes sure that
  * the tag, MODULE_VERSION and index-all.json name the same version,
  * the .mfmod referenced by index-all.json is checked in, with the sha256 and
    size written in index-all.json and SHA256SUMS.txt,
  * that package contains exactly the files in anifilter_mediaforge/ (byte for
    byte, line endings normalised), i.e. it was built from the tagged source.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "anifilter_mediaforge"
DATE_TIME = (2026, 1, 1, 0, 0, 0)


def _constant(name: str) -> str:
    text = (MODULE / "__init__.py").read_text(encoding="utf-8")
    match = re.search(rf'^{name}\s*=\s*"([^"]+)"', text, re.M)
    if not match:
        raise SystemExit(f"{name} not found in anifilter_mediaforge/__init__.py")
    return match.group(1)


def module_version() -> str:
    return _constant("MODULE_VERSION")


def module_id() -> str:
    return _constant("MODULE_ID")


def is_dev() -> bool:
    return module_id().endswith("_dev")


def package_name(version: str | None = None) -> str:
    base = "AniFilter-MediaForge-Dev" if is_dev() else "AniFilter-MediaForge"
    return f"{base}-{version or module_version()}.mfmod"


def source_files() -> dict[str, bytes]:
    files = {}
    for path in sorted(MODULE.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        name = f"{module_id()}/{path.relative_to(MODULE).as_posix()}"
        files[name] = path.read_bytes().replace(b"\r\n", b"\n")
    return files


def build(out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in source_files().items():
            info = zipfile.ZipInfo(name, date_time=DATE_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    return out


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(tag: str) -> Path:
    errors = []
    version = module_version()
    mid = module_id()
    if tag:
        if tag.endswith("-dev") != is_dev():
            errors.append(f"tag {tag} does not fit MODULE_ID {mid} (-dev tags belong to the dev variant)")
        if tag.removeprefix("v").removesuffix("-dev") != version:
            errors.append(f"tag {tag} does not match MODULE_VERSION {version}")

    index = json.loads((ROOT / "index-all.json").read_text(encoding="utf-8"))
    entry = next((m for m in index.get("modules", []) if m.get("id") == mid), None)
    if not entry:
        raise SystemExit(f"index-all.json has no {mid} entry")
    if entry.get("folder") != mid:
        errors.append(f"index-all.json folder {entry.get('folder')!r} != {mid!r}")
    if entry.get("version") != version:
        errors.append(f"index-all.json version {entry.get('version')} != MODULE_VERSION {version}")

    # index.json is what MediaForge reads while "allow unverified modules" is off;
    # it must offer the same package as index-all.json.
    reviewed = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))
    reviewed_entry = next(
        (m for m in reviewed.get("modules", []) if m.get("id") == mid), None
    )
    if not reviewed_entry:
        errors.append(f"index.json has no {mid} entry")
    else:
        for key in ("folder", "version", "download_url", "sha256", "size"):
            if reviewed_entry.get(key) != entry.get(key):
                errors.append(
                    f"index.json {key} {reviewed_entry.get(key)!r} != index-all.json {entry.get(key)!r}"
                )

    package = ROOT / entry.get("download_url", "")
    expected_name = package_name(version)
    if package.name != expected_name:
        errors.append(f"index-all.json download_url {package.name} != {expected_name}")
    if not package.is_file():
        raise SystemExit("\n".join(errors + [f"package {package.name} is not checked in"]))

    digest = sha256(package)
    if entry.get("sha256") != digest:
        errors.append(f"index-all.json sha256 {entry.get('sha256')} != {digest}")
    if entry.get("size") != package.stat().st_size:
        errors.append(f"index-all.json size {entry.get('size')} != {package.stat().st_size}")
    sums = (ROOT / "SHA256SUMS.txt").read_text(encoding="utf-8")
    if f"{digest}  {package.name}" not in sums:
        errors.append(f"SHA256SUMS.txt has no line for {package.name} with {digest}")

    expected = source_files()
    with zipfile.ZipFile(package) as archive:
        packaged = {info.filename: archive.read(info) for info in archive.infolist() if not info.is_dir()}
    for name in sorted(set(expected) | set(packaged)):
        if name not in packaged:
            errors.append(f"{name} missing from {package.name}")
        elif name not in expected:
            errors.append(f"{name} in {package.name} but not in source")
        elif packaged[name].replace(b"\r\n", b"\n") != expected[name]:
            errors.append(f"{name} in {package.name} differs from source")

    if errors:
        raise SystemExit("Release check failed:\n  - " + "\n  - ".join(errors))
    print(f"OK {package.name} {digest} ({len(expected)} files) matches source and index")
    return package


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", metavar="TAG", nargs="?", const="", help="verify instead of building")
    parser.add_argument("--out", type=Path, help="output path for a build")
    args = parser.parse_args()
    if args.check is not None:
        check(args.check)
        return
    out = args.out or ROOT / "dist" / package_name()
    build(out)
    print(f"built {out} sha256={sha256(out)} size={out.stat().st_size}")


if __name__ == "__main__":
    sys.exit(main())
