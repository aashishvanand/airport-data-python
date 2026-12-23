#!/usr/bin/env python3
"""
Correct known data problems in airports/data/airports.json.

1. Elevation: take ``elevation_ft`` from OurAirports (airports.csv), which is the
   reference for this field. An airport is matched by ICAO code, ident, GPS code or
   IATA code, and only when the OurAirports record lies within MAX_MATCH_KM of the
   dataset's coordinates. Unmatched airports whose elevation is physically
   impossible (above the highest airport in the world) are set to null.
   ELEVATION_OVERRIDES then corrects values that are wrong in OurAirports too.
2. Cities and runways: CITY_OVERRIDES corrects garbled municipality names and
   RUNWAY_OVERRIDES impossible runway lengths.
3. Time zones: replace retired spellings of a location's IANA name (``Europe/Kiev`` ->
   ``Europe/Kyiv``, from tzdb's 'backward' file). Merged zones such as
   ``America/Yellowknife`` keep their own name; the library resolves them at runtime.

Run it, then regenerate the compressed file:

  python scripts/fix_airport_data.py --ourairports /path/to/ourairports.csv
  python scripts/generate_airports_gz.py

OurAirports data: https://ourairports.com/data/ (public domain).
"""

import argparse
import csv
import json
import math
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from airports._tz_data import TZ_RENAMES  # noqa: E402

MAX_MATCH_KM = 10.0
# Daocheng Yading (DCY), the highest airport in the world, is 14,472 ft.
MAX_PLAUSIBLE_ELEVATION_FT = 14_600
# Dead Sea area is about -1,400 ft; nothing with a runway sits lower.
MIN_PLAUSIBLE_ELEVATION_FT = -1_500

# Wrong in OurAirports as well: the first three hold the runway length (2,600 m, 2,400 m
# and 3,000 m in feet); ZUWL, ZLHX and YCMW hold the elevation in metres; ZUZH is simply
# off. Same list as airport-data-js. ICAO -> (elevation_ft, source).
ELEVATION_OVERRIDES = {
    'ZGDY': (712, 'https://en.wikipedia.org/wiki/Zhangjiajie_Hehua_International_Airport'),
    'ZUMY': (1703, 'https://zh.wikipedia.org/wiki/绵阳南郊机场 (aerodrome elevation 519.2 m)'),
    'ZLDL': (9380, 'https://en.wikipedia.org/wiki/Delingha_Airport'),
    'ZUWL': (5730, 'https://en.wikipedia.org/wiki/Chongqing_Xiannüshan_Airport (1,746.5 m)'),
    'ZLHX': (9662, 'https://en.wikipedia.org/wiki/Huatugou_Airport (2,945 m)'),
    'ZUZH': (6483, "https://en.wikipedia.org/wiki/Panzhihua_Bao'anying_Airport (1,976 m)"),
    'YCMW': (780, 'https://en.wikipedia.org/wiki/Camooweal_Airport (780 ft)'),
}

# ICAO -> city, where the stored name is garbled or misspelled.
CITY_OVERRIDES = {
    'VVCR': 'Nha Trang',
    'DNEN': 'Enugu',
}

# ICAO -> longest runway in feet, where the stored length was -10 (values from
# airport-data-js, which takes them from OurAirports).
RUNWAY_OVERRIDES = {
    'YKII': 5198,
    'YMLT': 6499,
}


def haversine_km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


def to_number(value):
    if value in (None, ''):
        return None
    number = float(value)
    return int(number) if number.is_integer() else number


def load_ourairports(path: Path):
    indexes = {'icao_code': {}, 'ident': {}, 'gps_code': {}, 'iata_code': {}}
    with path.open(encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            for field, index in indexes.items():
                key = row.get(field)
                if key:
                    index.setdefault(key, row)
    return indexes


def find_match(airport, indexes):
    lat, lon = airport.get('latitude'), airport.get('longitude')
    if lat is None or lon is None:
        return None
    candidates = []
    if airport.get('icao'):
        candidates += [indexes['icao_code'].get(airport['icao']),
                       indexes['ident'].get(airport['icao']),
                       indexes['gps_code'].get(airport['icao'])]
    if airport.get('iata'):
        candidates.append(indexes['iata_code'].get(airport['iata']))
    for row in candidates:
        if not row:
            continue
        try:
            row_lat, row_lon = float(row['latitude_deg']), float(row['longitude_deg'])
        except (TypeError, ValueError):
            continue
        if haversine_km(lat, lon, row_lat, row_lon) <= MAX_MATCH_KM:
            return row
    return None


def fix_elevations(airports, indexes):
    stats = {'updated': 0, 'filled': 0, 'unchanged': 0, 'nulled': 0, 'unmatched': 0,
             'overridden': 0}
    for airport in airports:
        current = airport.get('elevation_ft')
        override = ELEVATION_OVERRIDES.get(airport.get('icao'))
        if override:
            if current != override[0]:
                stats['overridden'] += 1
            airport['elevation_ft'] = override[0]
            continue
        row = find_match(airport, indexes)
        reference = to_number(row['elevation_ft']) if row else None
        if reference is not None:
            if current is None:
                stats['filled'] += 1
            elif current != reference:
                stats['updated'] += 1
            else:
                stats['unchanged'] += 1
            airport['elevation_ft'] = reference
            continue
        if row is None:
            stats['unmatched'] += 1
        if current is not None and not (
                MIN_PLAUSIBLE_ELEVATION_FT <= current <= MAX_PLAUSIBLE_ELEVATION_FT):
            airport['elevation_ft'] = None
            stats['nulled'] += 1
    return stats


def apply_overrides(airports, field, overrides):
    changed = 0
    for airport in airports:
        value = overrides.get(airport.get('icao'))
        if value is not None and airport.get(field) != value:
            airport[field] = value
            changed += 1
    return changed


def fix_timezones(airports):
    changed = 0
    for airport in airports:
        current = airport.get('time')
        if current in TZ_RENAMES:
            airport['time'] = TZ_RENAMES[current]
            changed += 1
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--ourairports', required=True, type=Path,
                        help='Path to OurAirports airports.csv')
    parser.add_argument('--data', type=Path,
                        default=_PROJECT_ROOT / 'airports' / 'data' / 'airports.json',
                        help='Dataset to update in place (default: airports/data/airports.json)')
    args = parser.parse_args()

    airports = json.loads(args.data.read_text(encoding='utf-8'))
    elevation_stats = fix_elevations(airports, load_ourairports(args.ourairports))
    city_changes = apply_overrides(airports, 'city', CITY_OVERRIDES)
    runway_changes = apply_overrides(airports, 'runway_length', RUNWAY_OVERRIDES)
    timezone_changes = fix_timezones(airports)
    args.data.write_text(json.dumps(airports, indent=2, ensure_ascii=False) + '\n',
                         encoding='utf-8')

    print(f"Elevation: {elevation_stats}")
    print(f"Cities corrected: {city_changes}")
    print(f"Runway lengths corrected: {runway_changes}")
    print(f"Time zones renamed: {timezone_changes}")


if __name__ == '__main__':
    main()
