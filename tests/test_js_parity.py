"""Expected values come from airport-data-js 4.1.1 on the same dataset."""

import unittest
from datetime import datetime, timezone

from airports import airport_data as ad


def code(airport):
    return airport['iata'] or airport['icao']


def codes(airports):
    return [code(a) for a in airports]


class TestNormalizeText(unittest.TestCase):
    def test_normalizes_like_js(self):
        cases = {
            'Zürich': 'zurich', 'Tromsø': 'tromso', 'Łódź': 'lodz', 'Straße': 'strasse',
            'São Paulo': 'sao paulo', '  New-York!': 'new york', 'éte': 'ete',
            'Hồ Chí Minh': 'ho chi minh',
        }
        for value, expected in cases.items():
            self.assertEqual(ad.normalize_text(value), expected, value)


class TestSearch(unittest.TestCase):
    def test_ranking_matches_js(self):
        cases = {
            'New York': ['JFK', 'EWR', 'LGA', 'JRE', 'NBP', 'NES'],
            'LON': ['LHR', 'LGW', 'STN', 'LTN', 'LCY', 'SEN'],
            'heathrow': ['LHR'],
            'frankfrut': ['FRA', 'HHN', 'KFKR', 'FFT', 'QEF', 'K6B4'],
            'paris': ['ORY', 'CDG', 'BVA', 'XCR', 'JDP', 'JPU'],
            'zurich': ['ZRH', 'LSMD'],
            'Bombay': ['BOM', 'HLBU'],
            'lhr': ['LHR'],
            'EGL': ['EGL', 'LFDE', 'KZ01', 'EGLB', 'KEG', 'YABG'],
            'Tromsø': ['TOS'],
            'san fran': ['SFO', 'SPTE', 'SPSF', 'SEFM', 'PEG', 'SI79'],
            'munchen': ['MUC', 'AGB', 'EDNS'],
            'sao paulo': ['GRU', 'VCP', 'CGH', 'JHF', 'RTE', 'OLC'],
            'KJFK': ['JFK'],
            'tokyo': ['NRT', 'HND', 'OKO', 'TYQ', 'RJTI'],
            'kiev': ['KBP', 'IEV', 'GML', 'KEL'],
        }
        for query, expected in cases.items():
            self.assertEqual(codes(ad.search(query, limit=6)), expected, query)

    def test_scores_and_match_types(self):
        ny = ad.search('New York')
        self.assertEqual(ny[0]['score'], 8129.57)
        self.assertEqual(ny[0]['match_type'], 'city')
        self.assertEqual(ny[1]['match_type'], 'city_code')
        self.assertEqual(ad.search('KJFK')[0]['match_type'], 'icao')
        self.assertEqual(ad.search('frankfrut')[0]['match_type'], 'fuzzy')
        # Results are copies: the dataset is not modified.
        self.assertNotIn('score', ad.get_airport_by_iata('JFK')[0])

    def test_options(self):
        self.assertEqual(codes(ad.search('paris', scheduled_only=True, limit=3)), ['ORY', 'CDG', 'BVA'])
        self.assertEqual(codes(ad.search('london', country_code='gb', types=['large_airport'])),
                         ['LHR', 'LGW', 'STN', 'LTN', 'LCY'])
        self.assertEqual(ad.search('frankfrut', fuzzy=False), [])

    def test_invalid_input(self):
        for kwargs in ({'query': '!!'}, {'query': 'a' * 101}, {'query': 'paris', 'limit': 0},
                       {'query': 'paris', 'limit': 101}, {'query': 'paris', 'country_code': 'GBR'},
                       {'query': 'paris', 'types': [' ']}, {'query': 'paris', 'types': []},
                       {'query': 'paris', 'fuzzy': 'no'}):
            with self.assertRaises(ValueError, msg=str(kwargs)):
                ad.search(**kwargs)

    def test_autocomplete_uses_ranking(self):
        self.assertEqual(codes(ad.get_autocomplete_suggestions('Lon')),
                         ['LHR', 'LGW', 'STN', 'LTN', 'LCY', 'SEN', 'QQW', 'BQH', 'QQS', 'QQK'])
        self.assertEqual(codes(ad.get_autocomplete_suggestions('EGL')),
                         ['EGL', 'LFDE', 'KZ01', 'EGLB', 'KEG', 'YABG', 'WIHI', 'LHR', 'LCY', 'EGLJ'])
        self.assertEqual(codes(ad.get_autocomplete_suggestions('zur')),
                         ['ZRH', 'LSMD', 'NCE', 'ERZ', 'SZY', 'SLSU', 'EPRD', 'RKZ'])
        self.assertEqual(ad.get_autocomplete_suggestions('L'), [])

    def test_search_by_name_is_accent_insensitive(self):
        self.assertEqual(codes(ad.search_by_name('Zurich')), ['ZRH'])
        with self.assertRaises(ValueError):
            ad.search_by_name('!!')


class TestCityLookups(unittest.TestCase):
    def test_airports_by_city(self):
        def top6(city):
            return codes(ad.get_airports_by_city(city)[:6])
        self.assertEqual(top6('London'), ['LHR', 'LGW', 'STN', 'LCY', 'YXU', 'KUYF'])
        self.assertEqual(top6('sao paulo'), ['GRU', 'CGH', 'RTE'])
        self.assertEqual(top6('Bombay'), ['BOM'])
        self.assertEqual(top6('New York'), ['JFK', 'LGA', 'TSS', 'JRA', 'NYS', 'JRB'])
        self.assertEqual(top6('Paris'), ['ORY', 'CDG', 'KPRG', 'LBG', 'PRX', 'PHT'])
        self.assertEqual(top6('Nowhere'), [])
        self.assertEqual(len(ad.get_airports_by_city('London')), 10)
        with self.assertRaises(ValueError):
            ad.get_airports_by_city(' - ')

    def test_airports_by_city_code(self):
        self.assertEqual(codes(ad.get_airports_by_city_code('NYC')),
                         ['JFK', 'EWR', 'LGA', 'JRE', 'NBP', 'NES', 'NWS', 'TSS', 'JRA', 'NYS', 'JRB'])
        self.assertEqual(codes(ad.get_airports_by_city_code('lon')),
                         ['LHR', 'LGW', 'STN', 'LTN', 'LCY', 'SEN', 'QQW', 'BQH', 'QQS', 'QQK', 'QQP', 'QQU'])
        self.assertEqual(codes(ad.get_airports_by_city_code('TYO')), ['NRT', 'HND', 'OKO', 'TYQ'])
        self.assertEqual(ad.get_airports_by_city_code('ZZZ'), [])
        with self.assertRaises(ValueError):
            ad.get_airports_by_city_code('NY')


class TestNearbyAndLimits(unittest.TestCase):
    def test_nearby(self):
        self.assertEqual(len(ad.find_nearby_airports(51.5074, -0.1278, 50)), 26)
        limited = ad.find_nearby_airports(51.5074, -0.1278, 50, limit=3)
        self.assertEqual(codes(limited), ['QQW', 'QQU', 'QQS'])
        self.assertTrue(all('distance' in a for a in limited))
        self.assertLessEqual(limited[0]['distance'], limited[1]['distance'])
        self.assertEqual(ad.find_nearby_airports(-16.8, -179.99, 100)[0]['iata'], 'TVU')
        for args in ((91, 0, 10), (0, 181, 10), (0, 0, 0), (0, 0, 10, 0)):
            with self.assertRaises(ValueError, msg=str(args)):
                ad.find_nearby_airports(*args)

    def test_type_limit(self):
        self.assertEqual(codes(ad.get_airports_by_type('large_airport', limit=3)), ['AAL', 'ABE', 'ABQ'])
        self.assertEqual(len(ad.get_airports_by_type('airport', limit=5)), 5)


class TestDataAndCodes(unittest.TestCase):
    def test_new_fields_filters_and_codes(self):
        self.assertEqual(ad.get_airport_count(), 18765)
        faa = ad.find_airports({'faa_code': '80f'})
        self.assertEqual(len(faa), 1)
        self.assertEqual((faa[0]['iata'], faa[0]['icao'], faa[0]['faa_code']), ('ATE', '', '80F'))
        self.assertEqual(ad.get_airport_count({'city_code': 'nyc'}), 11)
        lhr = ad.get_airport_by_iata(' lhr ')[0]
        self.assertEqual((lhr['icao'], lhr['city'], lhr['city_code']), ('EGLL', 'London', 'LON'))
        self.assertTrue(ad.validate_iata_code('sin'))
        self.assertTrue(ad.validate_icao_code(' wsss '))
        self.assertFalse(ad.validate_iata_code('HBE'))
        aly = ad.get_airport_by_iata('ALY')[0]
        self.assertEqual((aly['icao'], aly['elevation_ft'], aly['city_code']), ('HEAX', 171, 'ALY'))


class TestTimeHelpers(unittest.TestCase):
    def test_utc_offset(self):
        self.assertEqual(ad.get_utc_offset('JFK', '2026-07-01T12:00:00Z'), -4)
        self.assertEqual(ad.get_utc_offset('jfk', datetime(2026, 12, 1, 12, tzinfo=timezone.utc)), -5)
        self.assertEqual(ad.get_utc_offset('DEL', 1767225600), 5.5)  # 2026-01-01T00:00:00Z
        self.assertIsNone(ad.get_utc_offset('ZZZ'))
        self.assertIsInstance(ad.get_utc_offset('LHR'), float)
        with self.assertRaises(ValueError):
            ad.get_utc_offset('JFK', 'not a date')

    def test_local_time(self):
        cases = [
            ('LHR', '2026-07-01T12:00:00Z', 'Europe/London', '2026-07-01T13:00:00+01:00', 1, True),
            ('KJFK', '2026-11-10T12:00:00Z', 'America/New_York', '2026-11-10T07:00:00-05:00', -5, False),
            ('SYD', '2026-01-15T00:00:00Z', 'Australia/Sydney', '2026-01-15T11:00:00+11:00', 11, True),
            # Ramadan 2025 (2026 is avoided: tzdb 2026f moves Morocco to UTC+0 for good).
            ('CMN', '2025-03-15T12:00:00Z', 'Africa/Casablanca', '2025-03-15T12:00:00+00:00', 0, True),
        ]
        for code_, instant, tz, iso, offset, dst in cases:
            t = ad.get_local_time(code_, instant)
            self.assertEqual(t['time_zone'], tz)
            self.assertEqual(t['iso'], iso)
            self.assertEqual(t['date'], iso[:10])
            self.assertEqual(t['time'], iso[11:19])
            self.assertEqual(t['utc_offset'], offset)
            self.assertEqual(t['utc_offset_string'], iso[19:])
            self.assertEqual(t['is_dst'], dst, code_)
            self.assertEqual(t['local'].isoformat(), iso)
        self.assertIsNone(ad.get_local_time('ZZZ'))

    def test_format_airport_time(self):
        nrt = '2026-11-10T00:00:00Z'
        self.assertEqual(ad.format_airport_time('NRT', nrt), 'Nov 10, 2026, 9:00 AM')
        self.assertEqual(ad.format_airport_time('NRT', nrt, '%H:%M %Z'), '09:00 JST')
        self.assertEqual(ad.format_airport_time('JFK', '2026-07-01T16:30:00Z'), 'Jul 1, 2026, 12:30 PM')
        self.assertIsNone(ad.format_airport_time('ZZZ'))


if __name__ == '__main__':
    unittest.main()
