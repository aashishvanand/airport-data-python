#!/usr/bin/env python3
"""
Print the CHANGELOG.md section of a version (used as the GitHub release notes).
Exits with 1 if there is none.

  python scripts/changelog_section.py 3.2.0
"""

import re
import sys
from pathlib import Path


def section(changelog, version):
    match = re.search(rf'^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)', changelog, re.M | re.S)
    return match.group(1).strip() if match else ''


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    text = section((Path(__file__).resolve().parent.parent / 'CHANGELOG.md').read_text(encoding='utf-8'), sys.argv[1])
    if not text:
        sys.exit(f'CHANGELOG.md has no section for {sys.argv[1]}')
    print(text)
