"""Behaviour of airport-data-js 4.1.2; expected values come from running it (issue #22)."""

import unittest
from datetime import datetime

import airports
from airports import AirportDataError, AirportNotFoundError, ValidationError
from airports import airport_data as ad

# From airport-data-js
MATRIX = {
    'SIN': {'SIN': 0, 'LHR': 10882, 'JFK': 15339},
    'LHR': {'SIN': 10882, 'LHR': 0, 'JFK': 5541},
    'JFK': {'SIN': 15339, 'LHR': 5541, 'JFK': 0},
}
SG_STATS = {
    'total': 5, 'by_type': {'medium_airport': 4, 'large_airport': 1}, 'with_scheduled_service': 3,
    'average_runway_length': 9360, 'average_elevation': 52, 'timezones': ['Asia/Singapore'],
}


def codes(found):
    return [a['iata'] or a['icao'] for a in found]


class TestCities(unittest.TestCase):
    def test_izmir_alias(self):
        self.assertEqual(codes(ad.get_airports_by_city('Izmir')), ['ADB', 'IGL'])
        self.assertEqual(codes(ad.search('izmir')), ['ADB', 'IGL'])

    def test_name_length(self):
        with self.assertRaises(ValidationError):
            ad.get_airports_by_city('a' * 101)


class TestTimezones(unittest.TestCase):
    def test_time_filter_accepts_retired_spellings_and_spaces(self):
        for name in ('Europe/Kyiv', 'Europe/Kiev', ' Europe/Kyiv '):
            self.assertEqual(ad.get_airport_count({'time': name}), 67, name)
            # 'time' next to a more selective filter, so it is not the index used
            self.assertEqual(codes(ad.find_airports({'time': name, 'iata': 'KBP'})), ['KBP'], name)

    def test_blank_and_non_string(self):
        for value in ('', '   ', None, 5):
            with self.assertRaises(ValidationError, msg=repr(value)):
                ad.get_airports_by_timezone(value)


class TestFilters(unittest.TestCase):
    def test_scheduled_service(self):
        expected = ad.find_airports({'has_scheduled_service': True, 'country_code': 'SG'})
        self.assertTrue(expected)
        for value in (True, 'TRUE', 'true', 'yes'):
            self.assertEqual(ad.find_airports({'scheduled_service': value, 'country_code': 'SG'}), expected)
        for value in (False, 'FALSE'):
            self.assertNotIn('SIN', codes(ad.find_airports({'scheduled_service': value, 'country_code': 'SG'})))

    def test_invalid_filters(self):
        for filters in ({'bogus': 1}, {1: 2}, {'has_scheduled_service': 'yes'}, {'scheduled_service': 'maybe'},
                        {'scheduled_service': 1}, {'min_runway_ft': '3000'}, {'min_runway_ft': True},
                        {'min_runway_ft': float('nan')}, {'latitude': None}, {'elevation_ft': '1'},
                        {'iata': None}, {'type': 5}, None, [], 'US', [('iata', 'LHR')]):
            with self.assertRaises(ValidationError, msg=repr(filters)):
                ad.find_airports(filters)
            with self.assertRaises(ValidationError, msg=repr(filters)):
                ad.get_airport_count(filters)
            if filters is not None:  # None is the documented default here
                with self.assertRaises(ValidationError, msg=repr(filters)):
                    ad.find_nearest_airport(0, 0, filters)

    def test_every_field_can_be_filtered(self):
        for airport in (ad.get_airport_by_iata('SIN')[0], ad.find_airports({'faa_code': '80F'})[0]):
            for field, value in airport.items():
                self.assertIn(airport, ad.find_airports({field: value}), field)
            self.assertEqual(ad.find_airports(airport), [airport])

    def test_empty_and_null_values(self):
        self.assertEqual(ad.get_airport_count({'iata': ''}), sum(not a['iata'] for a in ad.airports))
        self.assertEqual(ad.get_airport_count({'elevation_ft': None}),
                         sum(a['elevation_ft'] is None for a in ad.airports))
        self.assertEqual(ad.get_airport_count({}), len(ad.airports))
        self.assertEqual(ad.get_airport_count({'min_runway_ft': 0}), len(ad.airports))


class TestArguments(unittest.TestCase):
    def test_nearest_coordinates(self):
        for lat, lon in ((200, 103.99), ('x', 103.99), (0, 181), (None, 0), (float('nan'), 0), (10 ** 400, 0)):
            with self.assertRaises(ValidationError, msg=repr((lat, lon))):
                ad.find_nearest_airport(lat, lon)

    def test_largest_airports(self):
        for args in (('EU', 1.5), ('EU', -1), ('EU', 0), ('EU', 1001), ('EU', True), ('EU', '5'), ('EU', 5, 'size')):
            with self.assertRaises(ValidationError, msg=repr(args)):
                ad.get_largest_airports_by_continent(*args)
        self.assertEqual(len(ad.get_largest_airports_by_continent('EU', 1000)), 1000)

    def test_multiple_airports(self):
        for value in ('LHR', None, 5, {'LHR': 1}, ['LHR'] * 501):
            with self.assertRaises(ValidationError):
                ad.get_multiple_airports(value)
        self.assertEqual(len(ad.get_multiple_airports(['LHR'] * 500)), 500)
        self.assertEqual(codes(ad.get_multiple_airports(c for c in ('LHR', 'jfk'))), ['LHR', 'JFK'])

    def test_distance_matrix(self):
        self.assertEqual(ad.calculate_distance_matrix(('SIN', 'LHR', 'JFK'))['distances'], MATRIX)
        for value in ('LHR', None, [], ['LHR'], ['LHR'] * 101):
            with self.assertRaises(ValidationError):
                ad.calculate_distance_matrix(value)
        with self.assertRaises(AirportNotFoundError) as caught:
            ad.calculate_distance_matrix(['SIN', 'XYZ', 'LHR', None])
        self.assertEqual(caught.exception.codes, ['XYZ', None])

    def test_search_error_mentions_latin(self):
        for function in (ad.search, ad.search_by_name):
            with self.assertRaisesRegex(ValidationError, 'at least 2 Latin letters or digits'):
                function('東京')


class TestStats(unittest.TestCase):
    def test_country(self):
        stats = ad.get_airport_stats_by_country('SG')
        self.assertEqual(stats, SG_STATS)
        self.assertIsInstance(stats['average_runway_length'], int)
        self.assertEqual(stats['by_type']['heliport'], 0)  # types without airports count as 0

    def test_nothing_found(self):
        with self.assertRaises(AirportNotFoundError):
            ad.get_airport_stats_by_country('ZZ')
        with self.assertRaises(AirportNotFoundError):
            ad.get_airport_stats_by_continent('ZZ')

    def test_operational(self):
        for code in ('ZZZ', None, ''):
            with self.assertRaises(AirportNotFoundError):
                ad.is_airport_operational(code)


class TestErrorsAndPackage(unittest.TestCase):
    def test_errors_are_value_errors(self):
        self.assertTrue(issubclass(AirportDataError, ValueError))
        self.assertEqual({ValidationError.code, AirportNotFoundError.code}, {'INVALID_ARGUMENT', 'AIRPORT_NOT_FOUND'})
        with self.assertRaises(ValidationError):
            ad.get_airport_by_iata('AB')
        with self.assertRaises(ValidationError):
            ad.get_utc_offset('JFK', 'not a date')

    def test_public_api(self):
        self.assertRegex(airports.__version__, r'^\d+\.\d+\.\d+$')
        self.assertIs(airports.search, ad.search)
        for name in airports.__all__:
            self.assertTrue(hasattr(airports, name), name)
        public = {name for name, value in vars(ad).items() if callable(value) and not name.startswith('_')
                  and getattr(value, '__module__', '') == ad.__name__}
        self.assertEqual(public - set(airports.__all__), set())
        self.assertIsInstance(ad.get_local_time('LHR')['local'], datetime)


if __name__ == '__main__':
    unittest.main()
