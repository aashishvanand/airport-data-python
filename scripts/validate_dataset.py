#!/usr/bin/env python3
"""
Check the dataset: code formats and uniqueness, value ranges, enums, time zones, URLs
and duplicate coordinates, and that airports.json and airports.gz hold the same data.

Same rules as `npm run check:duplicates` in airport-data-js. Exits with 1 on any problem.

  python scripts/validate_dataset.py
"""

import gzip
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from zoneinfo import available_timezones

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from airports._tz_data import TZ_BACKWARD_LINKS, TZ_RENAMES  # noqa: E402

DATA_DIR = _PROJECT_ROOT / 'airports' / 'data'
CONTINENTS = {'AF', 'AN', 'AS', 'EU', 'NA', 'OC', 'SA'}
TYPES = {'large_airport', 'medium_airport', 'small_airport', 'heliport', 'seaplane_base', 'closed'}
MIN_ELEVATION_FT = -1_500  # the Dead Sea area is about -1,400 ft
MAX_ELEVATION_FT = 14_600  # Daocheng Yading (DCY), the highest airport, is 14,472 ft
MIN_RUNWAY_FT = 300  # shorter values are helipads or mistyped, except at heliports
MAX_RUNWAY_FT = 16_500
# ICAO prefixes per country, for countries whose records have been cleaned up.
ICAO_PREFIXES = {'NL': ('EH',)}
URL_FIELDS = ('website', 'wikipedia', 'flightradar24_url', 'radarbox_url', 'flightaware_url')
# Not a valid IATA code (it is Canada's CYR6 without the C), but airport-data-js has it too.
KNOWN_BAD_IATA = {'YR6'}
MAX_SHOWN = 20


def in_range(value, low, high):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and low <= value <= high)


def matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def find_problems(airports, zones):
    problems = []
    for position, airport in enumerate(airports):
        get = airport.get
        checks = {
            'iata': matches(r'([A-Z]{3})?', get('iata')) or get('iata') in KNOWN_BAD_IATA,
            'icao': matches(r'([A-Z0-9]{4})?', get('icao'))
            and (get('icao') == '' or get('icao').startswith(ICAO_PREFIXES.get(get('country_code'), ''))),
            'faa_code': 'faa_code' not in airport or matches(r'[A-Z0-9]{3}', get('faa_code')),
            'airport': matches(r'.*\S.*', get('airport')),
            'latitude': in_range(get('latitude'), -90, 90),
            'longitude': in_range(get('longitude'), -180, 180),
            'continent': get('continent') in CONTINENTS,
            'country_code': matches(r'[A-Z]{2}', get('country_code')),
            'type': get('type') in TYPES,
            'scheduled_service': get('scheduled_service') in ('TRUE', 'FALSE'),
            'utc': in_range(get('utc'), -12, 14),
            'elevation_ft': get('elevation_ft') is None
            or in_range(get('elevation_ft'), MIN_ELEVATION_FT, MAX_ELEVATION_FT),
            'runway_length': get('runway_length') is None
            or in_range(get('runway_length'), 1 if get('type') == 'heliport' else MIN_RUNWAY_FT, MAX_RUNWAY_FT),
            # A retired spelling ('Europe/Kiev') is still a valid zone name, so check it separately.
            # TZ_BACKWARD_LINKS has valid names that some systems' databases leave out.
            'time': (get('time') in zones or get('time') in TZ_BACKWARD_LINKS) and get('time') not in TZ_RENAMES,
            'city': isinstance(get('city'), str),
            'city_code': matches(r'([A-Z]{3})?', get('city_code')),
        }
        for field in URL_FIELDS:
            checks[field] = matches(r'(https?://\S+)?', get(field, ''))
        label = get('iata') or get('icao') or get('airport') or f'record {position}'
        problems += [f'{label}: invalid {field} {get(field)!r}' for field, ok in checks.items() if not ok]

    for field in ('iata', 'icao', 'faa_code'):
        counts = Counter(a.get(field) for a in airports if a.get(field))
        problems += [f'{field} {code} is used {n} times' for code, n in counts.items() if n > 1]
    # Two records at the same position are almost always one airport stored twice.
    positions = Counter((a.get('latitude'), a.get('longitude')) for a in airports)
    problems += [f'{n} airports share the coordinates {place}' for place, n in positions.items() if n > 1]
    return problems


def main():
    airports = json.loads((DATA_DIR / 'airports.json').read_text(encoding='utf-8'))
    with gzip.open(DATA_DIR / 'airports.gz', 'rt', encoding='utf-8') as f:
        packaged = json.load(f)

    problems = find_problems(airports, available_timezones())
    if packaged != airports:
        problems.append('airports.gz differs from airports.json: run python scripts/generate_airports_gz.py')

    if problems:
        print(f'{len(problems)} problem(s) in the dataset:')
        print('\n'.join(f'  - {problem}' for problem in problems[:MAX_SHOWN]))
        if len(problems) > MAX_SHOWN:
            print(f'  ... and {len(problems) - MAX_SHOWN} more')
        return 1
    print(f'{len(airports)} airports are valid, and airports.json matches airports.gz.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
