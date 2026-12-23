"""Tool definitions for LLM tool calling, and a dispatcher that runs them.

``airport_tools`` has the names and JSON Schemas of airport-data-js ``airportTools``
(``data/tools.json``, written by ``scripts/sync_js_tools.py``), so prompts and
transcripts work with either library.
"""

import json
import os
import re
from collections.abc import Callable, Mapping
from copy import deepcopy
from typing import Any, Dict, List, Optional, Tuple

from . import airport_data as _api
from .airport_data import _is_number
from .errors import ValidationError

with open(os.path.join(os.path.dirname(__file__), 'data', 'tools.json'), encoding='utf-8') as _f:
    _TOOLS: List[Dict[str, Any]] = json.load(_f)

#: One ``{"name", "description", "parameters"}`` dict per tool.
airport_tools: List[Dict[str, Any]] = deepcopy(_TOOLS)

_SCHEMAS: Dict[str, Dict[str, Any]] = {tool['name']: tool['parameters'] for tool in _TOOLS}

# Longest string accepted for any argument, whatever its schema says.
_MAX_STRING_LENGTH = 1000


def _local_time(code: str, date: Optional[str] = None) -> Optional[Dict[str, Any]]:
    result = _api.get_local_time(code, date)
    if result is not None:
        del result['local']  # a datetime, which json.dumps rejects; 'iso' has the same value
    return result


# Tool name -> (function, {tool argument: parameter}). Arguments of the tools in
# _FILTER_TOOLS that are not listed here are collected into `filters`.
_DISPATCH: Dict[str, Tuple[Callable[..., Any], Dict[str, str]]] = {
    'getAirportByIata': (_api.get_airport_by_iata, {'iataCode': 'iata_code'}),
    'getAirportByIcao': (_api.get_airport_by_icao, {'icaoCode': 'icao_code'}),
    'getAirportByCountryCode': (_api.get_airport_by_country_code, {'countryCode': 'country_code'}),
    'getAirportByContinent': (_api.get_airport_by_continent, {'continentCode': 'continent_code'}),
    'searchByName': (_api.search_by_name, {'query': 'query'}),
    'findNearbyAirports': (_api.find_nearby_airports,
                           {'lat': 'lat', 'lon': 'lon', 'radiusKm': 'radius_km', 'limit': 'limit'}),
    'getAirportsByType': (_api.get_airports_by_type, {'type': 'airport_type', 'limit': 'limit'}),
    'getAutocompleteSuggestions': (_api.get_autocomplete_suggestions, {'query': 'query'}),
    'calculateDistance': (_api.calculate_distance, {'code1': 'code1', 'code2': 'code2'}),
    'getAirportLinks': (_api.get_airport_links, {'code': 'code'}),
    'getAirportsByTimezone': (_api.get_airports_by_timezone, {'timezone': 'timezone'}),
    'findAirports': (_api.find_airports, {}),
    'getAirportStatsByCountry': (_api.get_airport_stats_by_country, {'countryCode': 'country_code'}),
    'getAirportStatsByContinent': (_api.get_airport_stats_by_continent, {'continentCode': 'continent_code'}),
    'getLargestAirportsByContinent': (_api.get_largest_airports_by_continent,
                                      {'continentCode': 'continent_code', 'limit': 'limit', 'sortBy': 'sort_by'}),
    'getMultipleAirports': (_api.get_multiple_airports, {'codes': 'codes'}),
    'calculateDistanceMatrix': (_api.calculate_distance_matrix, {'codes': 'codes'}),
    'findNearestAirport': (_api.find_nearest_airport, {'lat': 'lat', 'lon': 'lon'}),
    'validateIataCode': (_api.validate_iata_code, {'code': 'code'}),
    'validateIcaoCode': (_api.validate_icao_code, {'code': 'code'}),
    'getAirportCount': (_api.get_airport_count, {}),
    'isAirportOperational': (_api.is_airport_operational, {'code': 'code'}),
    'search': (_api.search, {'query': 'query', 'limit': 'limit', 'scheduledOnly': 'scheduled_only',
                             'types': 'types', 'country_code': 'country_code', 'fuzzy': 'fuzzy'}),
    'getAirportsByCity': (_api.get_airports_by_city, {'city': 'city'}),
    'getAirportsByCityCode': (_api.get_airports_by_city_code, {'cityCode': 'city_code'}),
    'getUtcOffset': (_api.get_utc_offset, {'code': 'code', 'date': 'date'}),
    'getLocalTime': (_local_time, {'code': 'code', 'date': 'date'}),
    'formatAirportTime': (_api.format_airport_time, {'code': 'code', 'date': 'date'}),
}
_FILTER_TOOLS = frozenset(['findAirports', 'findNearestAirport', 'getAirportCount'])


def _type_name(value: Any) -> str:
    """The JSON name of a value's type."""
    if value is None:
        return 'null'
    if isinstance(value, bool):
        return 'boolean'
    if isinstance(value, (int, float)):
        return 'number'
    if isinstance(value, str):
        return 'string'
    if isinstance(value, (list, tuple)):
        return 'array'
    return 'object' if isinstance(value, Mapping) else type(value).__name__


def _check_value(name: str, path: str, value: Any, schema: Dict[str, Any]) -> Any:
    """Returns the value as the library should get it, or raises with the problem."""
    kind = schema['type']
    if kind == 'array':
        if not isinstance(value, (list, tuple)):
            raise ValidationError(f"{path} must be an array, got {_type_name(value)}")
        if len(value) < schema.get('minItems', 0):
            raise ValidationError(f"{path} must have at least {schema['minItems']} item(s)")
        if len(value) > schema.get('maxItems', len(value)):
            raise ValidationError(f"{path} must have at most {schema['maxItems']} item(s)")
        return [_check_value(name, f"{path}[{i}]", item, schema['items']) for i, item in enumerate(value)]

    if kind == 'boolean':
        if not isinstance(value, bool):
            raise ValidationError(f"{path} must be a boolean, got {_type_name(value)}")
        return value

    if kind in ('number', 'integer'):
        if not _is_number(value):
            raise ValidationError(f"{path} must be a finite number, got {_type_name(value)}")
        if kind == 'integer':
            if value != int(value):
                raise ValidationError(f"{path} must be an integer")
            value = int(value)  # JSON has one number type, so 3.0 is an integer
        if value < schema.get('minimum', value):
            raise ValidationError(f"{path} must be >= {schema['minimum']}")
        if value > schema.get('maximum', value):
            raise ValidationError(f"{path} must be <= {schema['maximum']}")
        return value

    if not isinstance(value, str):
        raise ValidationError(f"{path} must be a string, got {_type_name(value)}")
    if len(value) > _MAX_STRING_LENGTH:
        raise ValidationError(f"{path} is longer than {_MAX_STRING_LENGTH} characters")
    if len(value) < schema.get('minLength', 0):
        raise ValidationError(f"{path} must have at least {schema['minLength']} characters")
    if len(value) > schema.get('maxLength', len(value)):
        raise ValidationError(f"{path} must have at most {schema['maxLength']} characters")
    if 'pattern' in schema or 'enum' in schema:
        # The library trims codes and ignores the case of continents and types.
        value = value.strip()
        if name in ('continent', 'continentCode'):
            value = value.upper()
        elif name in ('type', 'types'):
            value = value.lower()
        if 'pattern' in schema and not re.search(schema['pattern'], value):
            raise ValidationError(f"{path} does not match {schema['pattern']}")
        if 'enum' in schema and value not in schema['enum']:
            raise ValidationError(f"{path} must be one of {', '.join(schema['enum'])}")
    return value


def _check_args(schema: Dict[str, Any], args: Any) -> Dict[str, Any]:
    if not isinstance(args, Mapping):
        raise ValidationError(f"arguments must be an object, got {_type_name(args)}")
    properties = schema['properties']
    problems = [f"{key} is required" for key in schema['required'] if key not in args]
    problems += [f"{str(key)[:64]} is not an argument of this tool" for key in args if key not in properties]
    checked = {}
    for key, value in args.items():
        if key in properties:
            try:
                checked[key] = _check_value(key, key, value, properties[key])
            except ValidationError as problem:
                problems.append(str(problem))
    if problems:
        raise ValidationError('; '.join(problems))
    return checked


def execute_tool(name: str, args: Optional[Mapping[str, Any]] = None) -> Any:
    """
    Runs one of ``airport_tools`` with the arguments of an LLM tool call.

    Args:
        name: The tool's name, e.g. 'search'
        args: The arguments as a dictionary, checked against the tool's JSON Schema

    Returns:
        What the library function returns; ``json.dumps`` accepts every result

    Raises:
        ValidationError: If the tool is unknown or the arguments do not match its schema
        AirportNotFoundError: If the function raises it for an unknown code
    """
    if not isinstance(name, str) or name not in _DISPATCH:
        shown = name[:64] if isinstance(name, str) else _type_name(name)
        raise ValidationError(f"Unknown tool: {shown}. Available tools: {', '.join(_DISPATCH)}")
    try:
        checked = _check_args(_SCHEMAS[name], {} if args is None else args)
    except ValidationError as problem:
        raise ValidationError(f"Invalid arguments for {name}: {problem}") from None

    function, parameters = _DISPATCH[name]
    kwargs: Dict[str, Any] = {parameters[key]: value for key, value in checked.items() if key in parameters}
    if name in _FILTER_TOOLS:
        kwargs['filters'] = {key: value for key, value in checked.items() if key not in parameters}
    return function(**kwargs)
