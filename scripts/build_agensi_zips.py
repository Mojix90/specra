#!/usr/bin/env python3
"""Build and validate Agensi.io marketplace ZIP archives for all Specra skills."""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = REPO_ROOT / "skills"
DEFAULT_OUT_DIR = Path.home() / "Desktop" / "specra-agensi-zips"
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024

ALLOWED_SUBDIRS = {"scripts", "references", "templates", "assets"}
EXCLUDED_DIRS = {"tests", "__pycache__", ".specra"}
EXCLUDED_FILES = {".DS_Store", "desktop.ini"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".ico"}


def is_excluded(rel_path: Path) -> bool:
    """Return True if rel_path is a test, cache, or OS noise file."""
    if any(part in EXCLUDED_DIRS for part in rel_path.parts):
        return True
    if rel_path.name in EXCLUDED_FILES:
        return True
    if rel_path.suffix.lower() in EXCLUDED_SUFFIXES:
        return True
    return False


def is_included_skill_file(rel_path: Path) -> bool:
    """Return True if rel_path belongs in the Agensi.io skill archive."""
    if is_excluded(rel_path):
        return False
    if rel_path.as_posix() == "SKILL.md":
        return True
    return len(rel_path.parts) >= 2 and rel_path.parts[0] in ALLOWED_SUBDIRS


def parse_frontmatter(text: str) -> dict[str, str] | None:
    """Parse key: value YAML frontmatter from SKILL.md."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    end_idx = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end_idx is None:
        return None
    data: dict[str, str] = {}
    for line in lines[1:end_idx]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        k, v = stripped.split(":", 1)
        data[k.strip()] = v.strip().strip("\"'")
    return data


def validate_archive(zip_path: Path) -> tuple[bool, str, int]:
    """Open zip_path in read mode and verify Agensi.io layout and frontmatter."""
    size_bytes = zip_path.stat().st_size
    if size_bytes >= MAX_ARCHIVE_BYTES:
        return False, f"Archive exceeds 50 MB limit ({size_bytes} bytes)", 0

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        if "SKILL.md" not in names:
            return False, "SKILL.md missing at archive root", len(names)

        for name in names:
            rel = Path(name)
            if is_excluded(rel):
                return False, f"Excluded file found in archive: {name}", len(names)

        skill_text = zf.read("SKILL.md").decode("utf-8")
        fm = parse_frontmatter(skill_text)
        if not fm or not fm.get("name") or not fm.get("description"):
            return False, "Invalid SKILL.md YAML frontmatter (missing name or description)", len(names)

        if not re.match(r"^[a-z0-9-]+$", fm["name"]):
            return False, f"Invalid skill name '{fm['name']}'", len(names)

    return True, "PASS", len(names)


def build_skill_zip(skill_dir: Path, out_dir: Path) -> tuple[Path, int, int]:
    """Package a single skill directory into out_dir/<skill_name>.zip."""
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{skill_dir.name}.zip"

    files_to_pack: list[tuple[Path, str]] = []
    for path in sorted(skill_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(skill_dir)
        if is_included_skill_file(rel):
            files_to_pack.append((path, rel.as_posix()))

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for src, arcname in files_to_pack:
            zf.write(src, arcname=arcname)

    ok, msg, count = validate_archive(zip_path)
    if not ok:
        raise RuntimeError(f"{zip_path.name}: {msg}")

    return zip_path, count, zip_path.stat().st_size


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build and validate Agensi.io marketplace ZIPs for Specra skills."
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help=f"Output directory (default: {DEFAULT_OUT_DIR}).",
    )
    args = parser.parse_args(argv)

    if not SKILLS_DIR.is_dir():
        print("ERROR: skills/ directory not found.", file=sys.stderr)
        return 1

    skill_dirs = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())
    if not skill_dirs:
        print("ERROR: No skill directories found under skills/.", file=sys.stderr)
        return 1

    print(f"Building Agensi.io skill archives in: {args.out_dir}\n")
    print(f"{'Archive Path':<62} {'Files':>5} {'Size (KB)':>10}  {'Status'}")
    print("-" * 90)

    for skill_dir in skill_dirs:
        try:
            zip_path, file_count, size_bytes = build_skill_zip(skill_dir, args.out_dir)
        except Exception as exc:
            print(f"ERROR packaging {skill_dir.name}: {exc}", file=sys.stderr)
            return 1
        print(f"{str(zip_path):<62} {file_count:>5} {size_bytes / 1024:>10.2f}  [PASS]")

    return 0


if __name__ == "__main__":
    sys.exit(main())
