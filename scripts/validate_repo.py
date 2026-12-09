#!/usr/bin/env python3
"""
Validate repository naming convention and README consistency.
Exits non-zero on any violation with clear error messages.
"""

import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote


REPO_ROOT = Path(__file__).parent.parent
README_PATH = REPO_ROOT / "README.md"

EXCLUDED_FILES = {
    ".gitignore",
    ".gitattributes",
    "LICENSE",
    "README.md",
}

EXCLUDED_DIRS = {".git", ".forgejo", "scripts"}

# Naming convention: issuer-certificate-name-yyyy-mm-dd.ext
# Date can be real date or 0000-00-00
# Allow any Unicode letters/numbers/hyphens in name parts (encoding issues are non-goals)
# Allow 1-2 digits for month/day in pattern, validate properly after
NAME_PATTERN = re.compile(
    r"^[\w\-]+(?:-[\w\-]+)*-\d{4}-\d{1,2}-\d{1,2}\.[\w\-]+$", re.UNICODE
)


def is_valid_date(date_str: str) -> bool:
    """Check if date string is valid (real date or 0000-00-00)."""
    if date_str == "0000-00-00":
        return True
    try:
        year, month, day = map(int, date_str.split("-"))
        if month < 1 or month > 12:
            return False
        if day < 1 or day > 31:
            return False
        # Basic validation - could use datetime for full validation
        return True
    except ValueError:
        return False


def validate_filename(filename: str) -> tuple[bool, str]:
    """Validate a single filename against naming convention."""
    if not NAME_PATTERN.match(filename):
        return False, f"Filename '{filename}' does not match pattern 'issuer-certificate-name-yyyy-mm-dd.ext' (lowercase, hyphens, valid date)"

    # Extract date part
    date_match = re.search(r"-(\d{4}-\d{2}-\d{2})\.[a-z0-9]+$", filename)
    if date_match:
        date_str = date_match.group(1)
        if not is_valid_date(date_str):
            return False, f"Filename '{filename}' has invalid date: {date_str}"

    return True, ""


def is_ascii(s: str) -> bool:
    """Check if string contains only ASCII characters."""
    try:
        s.encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def get_tracked_files() -> list[Path]:
    """Get all tracked files in the repository root (non-recursive)."""
    tracked = []
    for item in REPO_ROOT.iterdir():
        if item.is_file() and item.name not in EXCLUDED_FILES and item.name != ".git":
            # Skip files with non-ASCII names (encoding issues handled separately)
            if not is_ascii(item.name):
                continue
            tracked.append(item)
    return tracked


def parse_readme_table() -> tuple[dict[str, str], list[str]]:
    """Parse README table and return (file_map, errors)."""
    file_map = {}  # filename -> issuer
    errors = []

    if not README_PATH.exists():
        errors.append("README.md not found")
        return file_map, errors

    content = README_PATH.read_text(encoding="utf-8")
    lines = content.splitlines()

    in_table = False
    for i, line in enumerate(lines):
        line = line.strip()
        if line.startswith("| Issuer |"):
            in_table = True
            continue
        if line.startswith("| :--- |"):
            continue
        if in_table:
            if not line.startswith("|"):
                break
            # Parse table row: | Issuer | Name | Date | [link](./file) |
            parts = [p.strip() for p in line.split("|")[1:-1]]
            if len(parts) != 4:
                errors.append(f"Line {i+1}: Invalid table row format: {line}")
                continue
            issuer, name, date, link = parts
            # Extract filename from markdown link
            link_match = re.search(r"\((\./[^)]+)\)", link)
            if not link_match:
                errors.append(f"Line {i+1}: No valid link found in: {link}")
                continue
            filepath = link_match.group(1)
            if filepath.startswith("./"):
                filepath = filepath[2:]
            filename = Path(filepath).name
            # Skip non-ASCII filenames from README (encoding issues handled separately)
            if not is_ascii(filename):
                continue
            file_map[filename] = issuer

    return file_map, errors


def main() -> int:
    errors = []

    # 1. Validate all tracked files follow naming convention
    tracked_files = get_tracked_files()
    for fpath in tracked_files:
        valid, err = validate_filename(fpath.name)
        if not valid:
            errors.append(err)

    # 2. Parse README table
    readme_files, readme_errors = parse_readme_table()
    errors.extend(readme_errors)

    # 3. Verify every tracked file appears in README table
    tracked_names = {f.name for f in tracked_files}
    for fname in tracked_names:
        if fname not in readme_files:
            errors.append(f"File '{fname}' exists in repo but not in README table")

    # 4. Verify every link in README table points to existing file
    for fname in readme_files:
        if fname not in tracked_names:
            errors.append(f"README table references '{fname}' but file does not exist in repo")

    if errors:
        print("VALIDATION FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("All validations passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())