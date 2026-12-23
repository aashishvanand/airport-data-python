"""LLM tool definitions and execute_tool (issue #21)."""

import inspect
import json
import unittest
import unittest.mock

from airports import AirportNotFoundError, ValidationError, airport_tools, execute_tool, tools
from airports import airport_data as ad

VALID_CALLS = {
    'getAirportByIata': {'iataCode': 'lhr'},
    'getAirportByIcao': {'icaoCode': 'EGLL'},
    'getAirportByCountryCode': {'countryCode': 'SG'},
    'getAirportByContinent': {'continentCode': ' an '},
    'searchByName': {'query': 'Heathrow'},
    'findNearbyAirports': {'lat': 51.5, 'lon': -0.1, 'radiusKm': 30, 'limit': 2},
    'getAirportsByType': {'type': 'Heliport', 'limit': 3},
    'getAutocompleteSuggestions': {'query': 'Lon'},
    'calculateDistance': {'code1': 'LHR', 'code2': 'JFK'},
    'getAirportLinks': {'code': 'SIN'},
    'getAirportsByTimezone': {'timezone': 'Asia/Singapore'},
    'findAirports': {'country_code': 'GB', 'type': 'large_airport', 'has_scheduled_service': True},
    'getAirportStatsByCountry': {'countryCode': 'SG'},
    'getAirportStatsByContinent': {'continentCode': 'EU'},
    'getLargestAirportsByContinent': {'continentCode': 'AS', 'limit': 3, 'sortBy': 'elevation'},
    'getMultipleAirports': {'codes': ['SIN', 'XYZ']},
    'calculateDistanceMatrix': {'codes': ['SIN', 'LHR']},
    'findNearestAirport': {'lat': 40.7, 'lon': -74, 'type': 'large_airport'},
    'validateIataCode': {'code': 'SIN'},
    'validateIcaoCode': {'code': 'WSSS'},
    'getAirportCount': {'country_code': 'US'},
    'isAirportOperational': {'code': 'SIN'},
    'search': {'query': 'new york', 'limit': 3, 'scheduledOnly': True, 'types': ['large_airport'],
               'country_code': 'us', 'fuzzy': False},
    'getAirportsByCity': {'city': 'London'},
    'getAirportsByCityCode': {'cityCode': 'NYC'},
    'getUtcOffset': {'code': 'JFK', 'date': '2026-07-01T12:00:00Z'},
    'getLocalTime': {'code': 'JFK', 'date': '2026-07-01T12:00:00Z'},
    'formatAirportTime': {'code': 'NRT', 'date': '2026-11-10T00:00:00Z'},
}


class TestDefinitions(unittest.TestCase):
    def test_every_tool_and_argument_resolves(self):
        self.assertEqual([t['name'] for t in airport_tools], list(tools._DISPATCH))
        for tool in airport_tools:
            function, parameters = tools._DISPATCH[tool['name']]
            schema = tool['parameters']
            self.assertIs(schema['additionalProperties'], False)
            self.assertLessEqual(set(parameters.values()), set(inspect.signature(function).parameters), tool['name'])
            rest = set(schema['properties']) - set(parameters)
            if tool['name'] in tools._FILTER_TOOLS:
                self.assertLessEqual(rest, set(ad._FILTER_KEYS))
            else:
                self.assertEqual(rest, set(), tool['name'])

    def test_every_tool_runs_and_returns_json(self):
        self.assertEqual(set(VALID_CALLS), {t['name'] for t in airport_tools})
        for name, args in VALID_CALLS.items():
            with self.subTest(name):
                result = execute_tool(name, args)
                self.assertNotIn(result, (None, []))
                json.dumps(result, allow_nan=False)


class TestExecuteTool(unittest.TestCase):
    def test_arguments_reach_the_function(self):
        self.assertEqual(execute_tool('findNearbyAirports', VALID_CALLS['findNearbyAirports']),
                         ad.find_nearby_airports(51.5, -0.1, 30, 2))
        self.assertEqual(execute_tool('findNearestAirport', VALID_CALLS['findNearestAirport']),
                         ad.find_nearest_airport(40.7, -74, {'type': 'large_airport'}))
        self.assertEqual([a['iata'] for a in execute_tool('search', VALID_CALLS['search'])], ['JFK', 'EWR', 'LGA'])
        self.assertEqual(execute_tool('getAirportCount'), len(ad.airports))
        self.assertEqual(len(execute_tool('search', {'query': 'london', 'limit': 3.0})), 3)

    def test_unknown_tools(self):
        for name in ('nope', '__class__', 'constructor', 'get_airport_by_iata', '', None, 5, ['search']):
            with self.assertRaisesRegex(ValidationError, 'Unknown tool', msg=repr(name)):
                execute_tool(name, {})

    def test_invalid_arguments(self):
        cases = [
            ('search', {'query': 'a'}), ('search', {'query': 'a' * 101}), ('search', {}),
            ('search', {'query': 'paris', 'limit': 1.5}), ('search', {'query': 'paris', 'limit': 101}),
            ('search', {'query': 'paris', 'limit': True}), ('search', {'query': 'paris', 'limit': None}),
            ('search', {'query': 'paris', 'types': []}), ('search', {'query': 'paris', 'types': ['zeppelin']}),
            ('search', {'query': 'paris', 'types': 'large_airport'}), ('search', {'query': 'paris', 'fuzzy': 'no'}),
            ('search', {'query': 'paris', 'nope': 1}), ('search', ['paris']),
            ('findNearbyAirports', {'lat': 91, 'lon': 0}), ('findNearbyAirports', {'lat': '1', 'lon': 0}),
            ('findNearbyAirports', {'lat': float('nan'), 'lon': 0}),
            ('findAirports', {'type': 'unknown'}), ('findAirports', {'continent': 'XX'}),
            ('getAirportByIata', {'iataCode': 'LHRX'}), ('getAirportByIata', {'iataCode': 'LH\nR'}),
            ('getMultipleAirports', {'codes': ['SIN', 5]}), ('getMultipleAirports', {'codes': ['SIN'] * 501}),
            ('calculateDistanceMatrix', {'codes': ['SIN']}), ('getAirportLinks', {'code': 'A' * 1001}),
        ]
        for name, args in cases:
            with self.assertRaisesRegex(ValidationError, f'^Invalid arguments for {name}: ', msg=str(args)[:80]):
                execute_tool(name, args)

    def test_all_problems_are_reported(self):
        with self.assertRaises(ValidationError) as caught:
            execute_tool('findNearbyAirports', {'lat': 91, 'limit': 0, 'x': 1})
        self.assertEqual(str(caught.exception), 'Invalid arguments for findNearbyAirports: lon is required; '
                                                'x is not an argument of this tool; lat must be <= 90; limit must be >= 1')

    def test_dates_out_of_range_in_local_time(self):
        for name in ('getUtcOffset', 'getLocalTime', 'formatAirportTime'):
            for code, date in (('JFK', '0001-01-01T00:00:00Z'), ('NRT', '9999-12-31T23:00:00Z')):
                with self.assertRaises(ValidationError, msg=(name, code)):
                    execute_tool(name, {'code': code, 'date': date})
            for code, date in (('JFK', '0001-06-01T00:00:00Z'), ('JFK', '9999-12-31T23:00:00Z')):
                self.assertIsNotNone(execute_tool(name, {'code': code, 'date': date}))

    def test_library_errors_pass_through(self):
        with self.assertRaises(AirportNotFoundError):
            execute_tool('isAirportOperational', {'code': 'ZZZ'})

    def test_changing_the_definitions_does_not_weaken_the_checks(self):
        limit = next(t for t in airport_tools if t['name'] == 'search')['parameters']['properties']['limit']
        with unittest.mock.patch.dict(limit, maximum=10 ** 6), self.assertRaises(ValidationError):
            execute_tool('search', {'query': 'paris', 'limit': 101})


if __name__ == '__main__':
    unittest.main()
