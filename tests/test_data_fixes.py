"""Regression tests for issue #8 (elevation) and the PR #12 review findings."""

import unittest
from unittest import mock

from airports import airport_data as ad


class TestElevation(unittest.TestCase):
    def test_reported_airports(self):
        # Issue #8: these were 193068, 200715 and 290700.
        expected = {'SIN': 22, 'SFO': 13, 'LAX': 125, 'EYW': 3, 'BOO': 42, 'SLE': 214}
        for code, elevation in expected.items():
            self.assertEqual(ad.get_airport_by_iata(code)[0]['elevation_ft'], elevation, code)

    def test_high_airports_kept(self):
        self.assertEqual(ad.get_airport_by_iata('DCY')[0]['elevation_ft'], 14472)
        self.assertEqual(ad.get_airport_by_iata('LPB')[0]['elevation_ft'], 13355)

    def test_runway_lengths_not_stored_as_elevation(self):
        # OurAirports holds the runway length for these (2,600 m, 2,400 m, 3,000 m).
        expected = {'DYG': 712, 'MIG': 1703, 'HXD': 9380}
        for code, elevation in expected.items():
            self.assertEqual(ad.get_airport_by_iata(code)[0]['elevation_ft'], elevation, code)

    def test_elevations_stored_in_metres(self):
        # Issue #19: OurAirports has metres for CML, CQW and HTT, and a wrong value for PZI.
        expected = {'CML': 780, 'CQW': 5730, 'HTT': 9662, 'PZI': 6483}
        for code, elevation in expected.items():
            self.assertEqual(ad.get_airport_by_iata(code)[0]['elevation_ft'], elevation, code)

    def test_no_impossible_elevations(self):
        # Daocheng Yading (14,472 ft) is the highest airport in the world.
        for airport in ad.airports:
            elevation = airport.get('elevation_ft')
            if elevation is not None:
                self.assertLessEqual(elevation, 14600, airport['icao'])
                self.assertGreaterEqual(elevation, -1500, airport['icao'])


class TestSync420(unittest.TestCase):
    """Corrections that came with the airport-data-js 4.2.0 dataset."""

    def test_runway_lengths(self):
        # IST was in metres, BUF cut short, and VLC and MLA are wrong in OurAirports.
        expected = {'IST': 13451, 'BUF': 8829, 'VLC': 10548, 'MLA': 11627}
        for code, length in expected.items():
            self.assertEqual(ad.get_airport_by_iata(code)[0]['runway_length'], length, code)

    def test_new_airport_and_station_codes(self):
        self.assertEqual(ad.get_airport_by_iata('ZZH')[0]['icao'], 'ZSZF')
        # Dutch stations had the ICAO codes of unrelated airports.
        station = ad.get_airport_by_iata('QYZ')[0]
        self.assertEqual((station['icao'], station['elevation_ft']), ('', None))
        self.assertEqual(ad.get_airport_by_iata('BSZ')[0]['city_code'], 'BSZ')


class TestCities(unittest.TestCase):
    def test_corrected_names(self):
        # Issue #19: these were 'Nha Trang/nha Trang aiurportCam Ranh' and 'Enegu'.
        for code, city in {'CXR': 'Nha Trang', 'ENU': 'Enugu'}.items():
            self.assertEqual(ad.get_airport_by_iata(code)[0]['city'], city)
            self.assertIn(code, [a['iata'] for a in ad.get_airports_by_city(city)])


class TestFuzzyMultiWordNames(unittest.TestCase):
    def test_typo_in_multiword_name(self):
        self.assertEqual(ad.search('John F Kenedy')[0]['iata'], 'JFK')
        self.assertEqual(ad.search('john kenedy')[0]['iata'], 'JFK')
        self.assertEqual(ad.search('Charles de Gaule')[0]['iata'], 'CDG')

    def test_every_word_must_match(self):
        self.assertEqual(ad.search('Kenedy Zzzzzzzz'), [])

    def test_each_word_matches_a_distinct_name_word(self):
        # JFK's name has one "john", so a repeated word must not reuse it.
        self.assertNotIn('JFK', [a['iata'] for a in ad.search('john john kenedy', limit=50)])
        self.assertEqual(ad.search('kenedy john')[0]['iata'], 'JFK')
        # A name match closer than the city match decides the score: "sa josee" is
        # 2 edits from the city "San Jose" but 1 from the name words "San" + "Jose".
        self.assertEqual(ad.search('sa josee')[0]['iata'], 'SJC')

    def test_fuzzy_off(self):
        self.assertEqual(ad.search('John F Kenedy', fuzzy=False), [])


def strict_zone_info(missing):
    """A ZoneInfo that behaves like a tz database lacking the given names."""
    real = ad.ZoneInfo

    def zone_info(key):
        if key in missing:
            raise ad.ZoneInfoNotFoundError(key)
        return real(key)
    return zone_info


@unittest.skipIf(ad.ZoneInfo is None, 'zoneinfo unavailable')
class TestTimezones(unittest.TestCase):
    def test_dataset_uses_current_spellings(self):
        retired = {a['time'] for a in ad.airports} & set(ad.TZ_RENAMES)
        self.assertEqual(retired, set())

    def test_merged_zones_keep_their_own_name(self):
        yzf = ad.get_airport_by_iata('YZF')[0]
        self.assertEqual(yzf['time'], 'America/Yellowknife')

    def test_database_without_backward(self):
        # Built with `make BACKWARD=`: every link in 'backward' is missing, including
        # current names of merged zones (Europe/Stockholm -> Europe/Berlin).
        missing = set(ad.TZ_BACKWARD_LINKS)
        with mock.patch.object(ad, 'ZoneInfo', strict_zone_info(missing)):
            self.assertEqual(ad._get_zone('ARN').key, 'Europe/Berlin')
            self.assertEqual(ad._get_zone('YZF').key, 'America/Edmonton')
            self.assertEqual(ad._get_zone('KBP').key, 'Europe/Kyiv')
            # The reported zone stays the airport's own.
            self.assertEqual(ad.get_local_time('ARN')['time_zone'], 'Europe/Stockholm')
            # Every airport in the dataset still resolves.
            for airport in ad.airports:
                if airport.get('time'):
                    self.assertIsNotNone(ad._load_zone(airport['time']), airport['time'])

    def test_database_before_kyiv_rename(self):
        # tzdb 2022a and earlier know only 'Europe/Kiev'. Simulated entirely, because the
        # host may lack 'Europe/Kiev' itself (Ubuntu 23.10+ ships it in tzdata-legacy).
        real = ad.ZoneInfo
        requested = []

        def old_database(key):
            requested.append(key)
            if key != 'Europe/Kiev':
                raise ad.ZoneInfoNotFoundError(key)
            return real('Europe/Helsinki')  # any real zone stands in for the old file

        with mock.patch.object(ad, 'ZoneInfo', old_database):
            self.assertIsNotNone(ad._get_zone('KBP'))
            self.assertEqual(requested, ['Europe/Kyiv', 'Europe/Kiev'])
            self.assertEqual(ad.get_local_time('KBP')['time_zone'], 'Europe/Kyiv')

    def test_lookup_by_retired_spelling(self):
        kyiv = ad.get_airports_by_timezone('Europe/Kyiv')
        self.assertIn('KBP', [a['iata'] for a in kyiv])
        self.assertEqual(ad.get_airports_by_timezone('Europe/Kiev'), kyiv)
        self.assertEqual(ad.get_airports_by_timezone('America/Godthab'),
                         ad.get_airports_by_timezone('America/Nuuk'))
        self.assertIn('YZF', [a['iata'] for a in ad.get_airports_by_timezone('America/Yellowknife')])



class TestSearchFilters(unittest.TestCase):
    def test_exact_prefixes_need_distinct_name_words(self):
        self.assertEqual(ad.search('john john kennedy'), [])
        self.assertEqual(ad.search('kennedy john')[0]['iata'], 'JFK')

    def test_type_filter_ignores_surrounding_whitespace(self):
        padded = ad.search('london', types=[' LARGE_AIRPORT '])
        self.assertEqual(padded, ad.search('london', types=['large_airport']))
        self.assertIn('LHR', [a['iata'] for a in padded])


@unittest.skipIf(ad.ZoneInfo is None, 'zoneinfo unavailable')
class TestDstFlag(unittest.TestCase):
    def assert_dst(self, code, instant, expected):
        self.assertEqual(ad.get_local_time(code, instant)['is_dst'], expected, (code, instant))

    def test_permanent_offset_change_is_not_dst(self):
        # Moscow: permanent UTC+4 from March 2011, permanent UTC+3 from October 2014.
        self.assert_dst('SVO', '2010-07-01T12:00:00Z', True)
        self.assert_dst('SVO', '2011-06-01T12:00:00Z', False)
        self.assert_dst('SVO', '2014-12-01T12:00:00Z', False)

    def test_dst_later_made_permanent(self):
        # Turkey kept summer time in September 2016 and made it its standard time.
        self.assert_dst('IST', '2016-07-01T12:00:00Z', True)
        self.assert_dst('IST', '2016-11-01T12:00:00Z', False)

    def test_seasonal_dst(self):
        self.assert_dst('DUB', '2026-07-01T12:00:00Z', True)
        self.assert_dst('DUB', '2026-01-15T12:00:00Z', False)
        self.assert_dst('SYD', '2026-01-15T00:00:00Z', True)
        self.assert_dst('SYD', '2026-07-15T00:00:00Z', False)

if __name__ == '__main__':
    unittest.main()
