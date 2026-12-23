#!/usr/bin/env python3
"""
Write airports/data/tools.json from the tool definitions of airport-data-js.

Tools for functions this library does not have are left out, and descriptions of
features that differ are adapted. Export the definitions from an airport-data-js
checkout (Node.js 24+ runs TypeScript directly; .mts marks the file as an ES module),
then run this script:

  cp /path/to/airport-data-js/src/tools.ts /tmp/tools.mts
  node -e 'import("/tmp/tools.mts").then(t =>
    console.log(JSON.stringify(t.airportTools)))' > js-tools.json
  python scripts/sync_js_tools.py js-tools.json          # update tools.json
  python scripts/sync_js_tools.py js-tools.json --check  # only compare
"""

import argparse
import json
import sys
from pathlib import Path

TOOLS_FILE = Path(__file__).resolve().parent.parent / 'airports' / 'data' / 'tools.json'

# airport-data-js functions without a counterpart here.
NOT_AVAILABLE = {'convertAirportTime', 'distanceAndBearing', 'getAirportByAnyCode', 'getAirportByFaaCode'}

# Local-script search is only in airport-data-js.
JS_ONLY_SEARCH_TEXT = ' City and airport names in other scripts also work (e.g., "東京", "Москва").'


def adapt(js_tools):
    tools = [json.loads(json.dumps(tool)) for tool in js_tools if tool['name'] not in NOT_AVAILABLE]
    for tool in tools:
        if tool['name'] == 'search':
            tool['description'] = tool['description'].replace(JS_ONLY_SEARCH_TEXT, '')
        elif tool['name'] == 'formatAirportTime':
            # Python has no locale-aware date styles in its standard library.
            tool['description'] = ("Format a moment as a human-readable string in the airport's local "
                                   'time zone (e.g., "Nov 10, 2026, 9:00 AM").')
            properties = tool['parameters']['properties']
            tool['parameters']['properties'] = {key: properties[key] for key in ('code', 'date')}
    return tools


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('js_tools', type=Path, help='airportTools exported as JSON')
    parser.add_argument('--check', action='store_true', help='Compare only; exit with 1 if anything differs')
    args = parser.parse_args()

    expected = adapt(json.loads(args.js_tools.read_text(encoding='utf-8')))
    if not args.check:
        TOOLS_FILE.write_text(json.dumps(expected, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        print(f'Wrote {len(expected)} tools to {TOOLS_FILE}')
        return 0

    old = {tool['name']: tool for tool in json.loads(TOOLS_FILE.read_text(encoding='utf-8'))}
    new = {tool['name']: tool for tool in expected}
    changed = [f'{name}: only in airport-data-js' for name in new if name not in old]
    changed += [f'{name}: no longer in airport-data-js' for name in old if name not in new]
    changed += [f'{name}: definition differs' for name in new if name in old and new[name] != old[name]]
    print('\n'.join(f'- {line}' for line in changed) or 'Tool definitions match airport-data-js.')
    return 1 if changed else 0


if __name__ == '__main__':
    sys.exit(main())
