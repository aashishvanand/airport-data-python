"""Results are copies (issue #20), and the indexed queries equal a full scan (issue #23)."""

import copy
import random
import threading
import unittest
from unittest import mock

from airports import airport_data as ad

CALLS = {
    'get_airport_by_iata': ('LHR',),
    'get_airport_by_icao': ('EGLL',),
    'get_airport_by_city_code': ('LON',),
    'get_airport_by_country_code': ('GB',),
    'get_airport_by_continent': ('EU',),
    'search_by_name': ('Heathrow',),
    'find_nearby_airports': (51.47, -0.45, 20),
    'get_airports_by_type': ('large_airport',),
    'get_autocomplete_suggestions': ('LHR',),
    'find_airports': ({'iata': 'LHR'},),
    'get_airports_by_timezone': ('Europe/London',),
    'get_largest_airports_by_continent': ('EU', 1000),
    'get_multiple_airports': (['LHR'],),
    'find_nearest_airport': (51.4706, -0.461941),
    'search': ('LHR',),
    'get_airports_by_city': ('London',),
    'get_airports_by_city_code': ('LON',),
}


class TestResultsAreCopies(unittest.TestCase):
    def test_changing_a_result_does_not_change_the_dataset(self):
        original = copy.deepcopy(ad.get_airport_by_iata('LHR')[0])
        for name, args in CALLS.items():
            with self.subTest(name):
                result = getattr(ad, name)(*args)
                found = [result] if isinstance(result, dict) else result
                self.assertIn('LHR', [a['iata'] for a in found])
                for airport in found:
                    airport['city'] = 'Mutated'
                    airport.pop('icao')
                self.assertEqual(ad.get_airport_by_iata('LHR')[0], original)
        self.assertFalse(any(a['city'] == 'Mutated' for a in ad.airports))

    def test_unfiltered_and_airport_type(self):
        for found in (ad.find_airports({}), ad.get_airports_by_type('airport', limit=1)):
            found[0]['city'] = 'Mutated'
            self.assertNotEqual(ad.airports[0]['city'], 'Mutated')


class TestIndexedQueries(unittest.TestCase):
    def test_nearby_and_nearest_equal_a_full_scan(self):
        rng = random.Random(23)
        points = [(rng.uniform(-90, 90), rng.uniform(-180, 180)) for _ in range(12)]
        # Poles, both sides of the antimeridian, and an airport's own position
        points += [(90, 0), (-90, 0), (-16.8, -179.99), (-16.8, 180), (1.361173, 103.990201)]
        for lat, lon in points:
            scan = sorted((ad._haversine_distance(lat, lon, a['latitude'], a['longitude']), i)
                          for i, a in enumerate(ad.airports))
            for radius in (0.01, 300, 5000, 15000):
                expected = [(d, ad.airports[i]['airport']) for d, i in scan if d <= radius]
                found = [(a['distance'], a['airport']) for a in ad.find_nearby_airports(lat, lon, radius)]
                self.assertEqual(found, expected, (lat, lon, radius))
            nearest = ad.find_nearest_airport(lat, lon)
            self.assertEqual((nearest['distance'], nearest['airport']),
                             (round(scan[0][0], 2), ad.airports[scan[0][1]]['airport']), (lat, lon))

    def test_antipodal_point(self):
        # Exactly opposite ABN, where rounding makes the haversine term exceed 1.
        lat, lon = -5.5, 125.91666699999999
        self.assertEqual(ad.find_nearest_airport(lat, lon, {'iata': 'ABN'})['distance'], 20015.09)
        self.assertEqual(len(ad.find_nearby_airports(lat, lon, 21000)), len(ad.airports))

    def test_airport_without_coordinates(self):
        record = {'iata': 'QQ1', 'latitude': None, 'longitude': None}
        with mock.patch.object(ad, '_find_airports', return_value=[record]):
            self.assertIsNone(ad.find_nearest_airport(0, 0, {'city': 'x'}))
        with mock.patch.object(ad, '_get_airport_by_code', return_value=record), \
                self.assertRaises(ad.AirportDataError):
            ad.calculate_distance_matrix(['AAA', 'BBB'])

    def test_unknown_elevation_ranks_last(self):
        records = [{'elevation_ft': value} for value in (None, -1200, 0, 50)]
        with mock.patch.dict(ad._continent_index, AS=records):
            ranked = ad.get_largest_airports_by_continent('AS', 4, 'elevation')
        self.assertEqual([a['elevation_ft'] for a in ranked], [50, 0, -1200, None])

    def test_nearest_without_matches(self):
        self.assertIsNone(ad.find_nearest_airport(0, 0, {'iata': 'ZZZ'}))

    def test_fuzzy_matches_fill_the_remaining_places(self):
        exact = ad.search('london', limit=100, fuzzy=False)
        both = ad.search('london', limit=100)
        self.assertEqual(both[:len(exact)], exact)
        self.assertGreater(len(both), len(exact))
        self.assertEqual({a['match_type'] for a in both[len(exact):]}, {'fuzzy'})


class TestSearchIndex(unittest.TestCase):
    def test_concurrent_first_calls_build_it_once(self):
        start = threading.Barrier(8)
        results = []

        def first_call():
            start.wait()
            results.append(ad.search('LHR')[0]['iata'])

        with mock.patch.object(ad, '_search_index', None), \
                mock.patch.object(ad, '_build_search_index', wraps=ad._build_search_index) as build:
            threads = [threading.Thread(target=first_call) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            ad.preload()
        self.assertEqual(results, ['LHR'] * 8)
        build.assert_called_once()


if __name__ == '__main__':
    unittest.main()
