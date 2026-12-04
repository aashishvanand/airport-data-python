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

    def test_no_impossible_elevations(self):
        # Daocheng Yading (14,472 ft) is the highest airport in the world.
        for airport in ad.airports:
            elevation = airport.get('elevation_ft')
            if elevation is not None:
                self.assertLessEqual(elevation, 14600, airport['icao'])
                self.assertGreaterEqual(elevation, -1500, airport['icao'])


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

    def test_fuzzy_off(self):
        self.assertEqual(ad.search('John F Kenedy', fuzzy=False), [])


class TestLegacyTimezones(unittest.TestCase):
    def test_dataset_uses_current_names(self):
        legacy = {a['time'] for a in ad.airports} & set(ad.LEGACY_TIMEZONES)
        self.assertEqual(legacy, set())

    def test_legacy_name_resolved_without_backward_aliases(self):
        if ad.ZoneInfo is None:
            self.skipTest('zoneinfo unavailable')
        real_zone_info = ad.ZoneInfo

        def strict_zone_info(key):
            # Simulate a tz database without the backward-compatible aliases.
            if key in ad.LEGACY_TIMEZONES:
                raise ad.ZoneInfoNotFoundError(key)
            return real_zone_info(key)

        airport = dict(ad.get_airport_by_iata('KBP')[0], time='Europe/Kiev')
        with mock.patch.object(ad, '_get_airport_by_code', return_value=airport), \
                mock.patch.object(ad, 'ZoneInfo', strict_zone_info):
            self.assertEqual(str(ad._get_zone('KBP')), 'Europe/Kyiv')


if __name__ == '__main__':
    unittest.main()
