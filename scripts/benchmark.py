#!/usr/bin/env python3
"""
Time the main operations, so that a performance regression shows up.

  python scripts/benchmark.py
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

start = time.perf_counter()
from airports import airport_data as ad  # noqa: E402

POINTS = [(1.35019, 103.994003), (51.5074, -0.1278), (40.7128, -74.006), (0, -140), (89, 0), (-89, 0), (-17.7, 178)]

CASES = {
    'get_airport_by_iata': [lambda: ad.get_airport_by_iata('LHR')],
    'find_nearby_airports (100 km)': [lambda p=p: ad.find_nearby_airports(*p, 100) for p in POINTS],
    'find_nearest_airport': [lambda p=p: ad.find_nearest_airport(*p) for p in POINTS],
    'find_nearest_airport (filtered)': [
        lambda p=p: ad.find_nearest_airport(*p, {'type': 'large_airport'}) for p in POINTS],
    'find_airports (country + type)': [lambda: ad.find_airports({'country_code': 'GB', 'type': 'large_airport'})],
    'find_airports (runway only)': [lambda: ad.find_airports({'min_runway_ft': 12000})],
    'search (many matches)': [lambda q=q: ad.search(q) for q in ('London', 'airport', 'san')],
    'search (typo)': [lambda q=q: ad.search(q) for q in ('frankfrut', 'john f kenedy')],
}


def main():
    print(f'{"import and load":34}{(time.perf_counter() - start) * 1000:10.2f} ms')
    began = time.perf_counter()
    ad.preload()
    print(f'{"preload (search index)":34}{(time.perf_counter() - began) * 1000:10.2f} ms')
    for name, calls in CASES.items():
        runs = 0
        began = time.perf_counter()
        while (elapsed := time.perf_counter() - began) < 0.5:
            for call in calls:
                call()
            runs += len(calls)
        print(f'{name:34}{elapsed / runs * 1000:10.3f} ms per call')


if __name__ == '__main__':
    main()
