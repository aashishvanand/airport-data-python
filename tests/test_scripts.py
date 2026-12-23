"""The maintenance scripts that CI and the release workflow rely on."""

import copy
import importlib.util
import json
import unittest
from pathlib import Path

import airports
from airports import airport_data as ad

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestDataset(unittest.TestCase):
    def test_json_and_gz_hold_the_same_data(self):
        source = json.loads((ROOT / 'airports' / 'data' / 'airports.json').read_text(encoding='utf-8'))
        self.assertTrue(source == ad.airports, 'run python scripts/generate_airports_gz.py')

    def test_validator_reports_problems(self):
        validate = load('validate_dataset')
        sin, lhr = (copy.deepcopy(ad.get_airport_by_iata(c)[0]) for c in ('SIN', 'LHR'))
        zones = {'Asia/Singapore', 'Europe/London', 'Europe/Kiev'}
        self.assertEqual(validate.find_problems([sin, lhr], zones), [])
        # A valid name that databases built without 'backward' leave out
        self.assertEqual(validate.find_problems([{**sin, 'time': 'America/Yellowknife'}], zones), [])
        for field, value in {'iata': 'S1N', 'icao': None, 'latitude': 91, 'longitude': '1', 'continent': 'XX',
                             'type': 'x', 'scheduled_service': True, 'elevation_ft': 14601, 'runway_length': -10,
                             'time': 'Europe/Kiev', 'website': 'ftp://x', 'city': None, 'faa_code': 'x'}.items():
            problems = validate.find_problems([{**sin, field: value}, lhr], zones)
            self.assertEqual(len(problems), 1, (field, problems))
            self.assertIn(f'invalid {field}', problems[0])
        heliport = {**sin, 'type': 'heliport', 'runway_length': 60}
        self.assertEqual(validate.find_problems([heliport], zones), [])
        self.assertEqual(len(validate.find_problems([{**heliport, 'type': 'small_airport'}], zones)), 1)
        self.assertEqual(len(validate.find_problems([{**sin, 'country_code': 'NL'}], zones)), 1)
        self.assertEqual(len(validate.find_problems([sin, sin], zones)), 3)  # iata, icao and position

    def test_overrides_are_applied(self):
        fix = load('fix_airport_data')
        for icao, (elevation, _source) in fix.ELEVATION_OVERRIDES.items():
            self.assertEqual(ad.get_airport_by_icao(icao)[0]['elevation_ft'], elevation, icao)
        for field, overrides in (('city', fix.CITY_OVERRIDES), ('runway_length', fix.RUNWAY_OVERRIDES)):
            for icao, value in overrides.items():
                self.assertEqual(ad.get_airport_by_icao(icao)[0][field], value, icao)
            broken = [{'icao': icao, field: 'x'} for icao in overrides]
            self.assertEqual(fix.apply_overrides(broken, field, overrides), len(overrides))
            self.assertEqual([a[field] for a in broken], list(overrides.values()))


class TestCompareWithJs(unittest.TestCase):
    def test_report(self):
        compare = load('compare_js_data')
        ours = [{'iata': 'AAA', 'city': 'x'}, {'iata': 'BBB', 'city': 'y'}]
        self.assertFalse(any(compare.compare(ours, ours)))
        difference = compare.compare(ours, [{'iata': 'AAA', 'city': 'a|b'}, {'iata': 'CCC'}])
        self.assertEqual(difference, (['CCC'], ['BBB'], [('AAA', 'city', 'x', 'a|b')]))
        self.assertIn('| AAA | city | "x" | "a\\|b" |', compare.report(*difference))


class TestChangelog(unittest.TestCase):
    def test_current_version_has_release_notes(self):
        changelog = load('changelog_section')
        text = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
        notes = changelog.section(text, airports.__version__)
        self.assertTrue(notes)
        self.assertNotIn('\n## [', notes)
        self.assertEqual(changelog.section(text, '0.0.0'), '')


if __name__ == '__main__':
    unittest.main()
