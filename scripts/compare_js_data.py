#!/usr/bin/env python3
"""
Compare airports/data/airports.json with airport-data-js data/airports.json.

Prints a Markdown report; exits with 1 if the datasets differ.

  python scripts/compare_js_data.py /path/to/airport-data-js/data/airports.json
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent.parent / 'airports' / 'data' / 'airports.json'
MAX_LINES = 100


def record_key(airport):
    return airport.get('iata') or airport.get('icao') or airport.get('faa_code') or airport.get('airport')


def compare(ours, theirs):
    """(added keys, removed keys, [(key, field, our value, their value)])"""
    ours = {record_key(a): a for a in ours}
    theirs = {record_key(a): a for a in theirs}
    changes = [(key, field, ours[key].get(field), theirs[key].get(field))
               for key in ours if key in theirs
               for field in dict.fromkeys([*ours[key], *theirs[key]])
               if ours[key].get(field) != theirs[key].get(field)]
    return [k for k in theirs if k not in ours], [k for k in ours if k not in theirs], changes


def report(added, removed, changes):
    if not (added or removed or changes):
        return 'The dataset matches airport-data-js.'
    lines = [f'{len(added)} airports added, {len(removed)} removed, {len(changes)} values changed in airport-data-js.', '']
    if added:
        lines.append('- Added: ' + ', '.join(added[:MAX_LINES]) + (', …' if len(added) > MAX_LINES else ''))
    if removed:
        lines.append('- Removed: ' + ', '.join(removed[:MAX_LINES]) + (', …' if len(removed) > MAX_LINES else ''))
    if changes:
        fields = Counter(field for _, field, _, _ in changes).most_common()
        lines.append('- Changed fields: ' + ', '.join(f'`{field}` ({count})' for field, count in fields))
        lines += ['', '| Airport | Field | Here | airport-data-js |', '|---|---|---|---|']
        for change in changes[:MAX_LINES]:
            cells = [json.dumps(c, ensure_ascii=False) if i > 1 else str(c) for i, c in enumerate(change)]
            lines.append('| ' + ' | '.join(cell.replace('|', '\\|') for cell in cells) + ' |')
        if len(changes) > MAX_LINES:
            lines += ['', f'… and {len(changes) - MAX_LINES} more.']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('js_data', type=Path, help='airport-data-js data/airports.json')
    args = parser.parse_args()
    difference = compare(json.loads(DATA_FILE.read_text(encoding='utf-8')),
                         json.loads(args.js_data.read_text(encoding='utf-8')))
    print(report(*difference))
    return 1 if any(difference) else 0


if __name__ == '__main__':
    sys.exit(main())
