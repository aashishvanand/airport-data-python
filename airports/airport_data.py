import gzip
import json
import os
import math
import re
import unicodedata
from datetime import datetime, timezone as _utc_timezone
from typing import List, Dict, Any, Optional, Union
from collections import defaultdict

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover - Python < 3.9
    ZoneInfo = None
    ZoneInfoNotFoundError = Exception

from ._tz_data import TZ_BACKWARD_LINKS, TZ_RENAMES

# Retired spellings by current name, e.g. 'Europe/Kyiv' -> ['Europe/Kiev'].
_TZ_RETIRED_NAMES: Dict[str, List[str]] = {}
for _retired, _current in TZ_RENAMES.items():
    _TZ_RETIRED_NAMES.setdefault(_current, []).append(_retired)


def _tz_key(name: str) -> str:
    """One key per location, so 'Europe/Kiev' and 'Europe/Kyiv' index together."""
    return TZ_RENAMES.get(name, name)

# Load the gzipped JSON data from the data directory
data_file_path = os.path.join(os.path.dirname(__file__), 'data', 'airports.gz')
with gzip.open(data_file_path, 'rt', encoding='utf-8') as f:
    airports = json.load(f)

# Build O(1) lookup indexes at load time for fast code-based lookups
_iata_index: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
_icao_index: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
_country_index: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
_continent_index: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
_city_code_index: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
_timezone_index: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

# Name index maps lowercase name -> list of airports (handles duplicate names)
airport_name_index: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

for _airport in airports:
    _iata = _airport.get("iata", "")
    if _iata:
        _iata_index[_iata].append(_airport)

    _icao = _airport.get("icao", "")
    if _icao:
        _icao_index[_icao].append(_airport)

    _cc = _airport.get("country_code", "")
    if _cc:
        _country_index[_cc].append(_airport)

    _cont = _airport.get("continent", "")
    if _cont:
        _continent_index[_cont].append(_airport)

    _city = _airport.get("city_code", "")
    if _city:
        _city_code_index[_city].append(_airport)

    _tz = _airport.get("time", "")
    if _tz:
        _timezone_index[_tz_key(_tz)].append(_airport)

    _name = _airport.get("airport", "").lower()
    if _name:
        airport_name_index[_name].append(_airport)



# Compile regex patterns once at module level for better performance
IATA_PATTERN = re.compile(r'^[A-Z]{3}$')
ICAO_PATTERN = re.compile(r'^[A-Z0-9]{4}$')
CITY_CODE_PATTERN = re.compile(r'^[A-Z0-9]+$')
COUNTRY_CODE_PATTERN = re.compile(r'^[A-Z]{2}$')
CONTINENT_CODE_PATTERN = re.compile(r'^[A-Z]{2}$')

# Module-level Haversine helper to avoid redefining in multiple functions
_EARTH_RADIUS_KM = 6371

def _to_rad(value: float) -> float:
    """Convert degrees to radians."""
    return math.radians(value)

def _haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance between two points using the Haversine formula."""
    d_lat = _to_rad(lat2 - lat1)
    d_lon = _to_rad(lon2 - lon1)
    a = (math.sin(d_lat / 2) ** 2 +
         math.cos(_to_rad(lat1)) * math.cos(_to_rad(lat2)) *
         math.sin(d_lon / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return _EARTH_RADIUS_KM * c

def _validate_input(data: str, pattern: re.Pattern, error_message: str) -> str:
    """
    Validates a string against a compiled pattern and returns normalized data.
    
    Args:
        data: The data to validate
        pattern: The compiled regex pattern to test against
        error_message: The error message to raise if validation fails
    
    Returns:
        Normalized (uppercase) data
    
    Raises:
        ValueError: If the data does not match the pattern
    """
    if not isinstance(data, str):
        raise ValueError("Input must be a string")
    
    # Trim and uppercase for consistent validation and lookup
    normalized_data = data.strip().upper()
    
    if not pattern.match(normalized_data):
        raise ValueError(error_message)
    
    return normalized_data

def _get_airport_by_code(code: str) -> Optional[Dict[str, Any]]:
    """
    Helper function to get an airport by either IATA or ICAO code.
    Uses pre-built indexes for O(1) lookup instead of linear scan.
    
    Args:
        code: A 3-letter IATA or 4-character ICAO code
    
    Returns:
        The first matching airport object, or None
    """
    if not isinstance(code, str):
        return None
    
    code = code.strip().upper()
    
    # Check IATA code format (3 uppercase letters) - O(1) index lookup
    if len(code) == 3 and code.isalpha():
        results = _iata_index.get(code)
        return results[0] if results else None
    
    # Check ICAO code format (4 uppercase letters/numbers) - O(1) index lookup
    if len(code) == 4 and code.isalnum():
        results = _icao_index.get(code)
        return results[0] if results else None
    
    return None

def get_airport_by_iata(iata_code: str) -> List[Dict[str, Any]]:
    """
    Finds airports by their 3-letter IATA code.
    
    Args:
        iata_code: The IATA code of the airport to find (e.g., 'AAA' or 'aaa')
    
    Returns:
        A list of matching airport objects. Returns an empty list if no data is found.
    
    Raises:
        ValueError: If the IATA code format is invalid
    """
    normalized_code = _validate_input(
        iata_code, 
        IATA_PATTERN, 
        "Invalid IATA format. Please provide a 3-letter code, e.g., 'AAA'."
    )
    return list(_iata_index.get(normalized_code, []))

def get_airport_by_icao(icao_code: str) -> List[Dict[str, Any]]:
    """
    Finds airports by their 4-character ICAO code.
    
    Args:
        icao_code: The ICAO code of the airport to find (e.g., 'NTGA' or 'ntga')
    
    Returns:
        A list of matching airport objects. Returns an empty list if no data is found.
    
    Raises:
        ValueError: If the ICAO code format is invalid
    """
    normalized_code = _validate_input(
        icao_code, 
        ICAO_PATTERN, 
        "Invalid ICAO format. Please provide a 4-character code, e.g., 'NTGA'."
    )
    return list(_icao_index.get(normalized_code, []))

def get_airport_by_city_code(city_code: str) -> List[Dict[str, Any]]:
    """
    Finds airports by their city code.
    
    Args:
        city_code: The city code to search for. Alphanumeric (e.g., 'NYC' or 'nyc').
    
    Returns:
        A list of matching airport objects. Returns an empty list if no data is found.
    
    Raises:
        ValueError: If the city code format is invalid
    """
    normalized_code = _validate_input(
        city_code, 
        CITY_CODE_PATTERN, 
        "Invalid City Code format. Please provide an alphanumeric code, e.g., 'NYC'."
    )
    return list(_city_code_index.get(normalized_code, []))

def get_airport_by_country_code(country_code: str) -> List[Dict[str, Any]]:
    """
    Finds airports by their 2-letter country code.
    
    Args:
        country_code: The country code to search for (e.g., 'US' or 'us')
    
    Returns:
        A list of matching airport objects. Returns an empty list if no data is found.
    
    Raises:
        ValueError: If the country code format is invalid
    """
    normalized_code = _validate_input(
        country_code, 
        COUNTRY_CODE_PATTERN, 
        "Invalid Country Code format. Please provide a 2-letter code, e.g., 'US'."
    )
    return list(_country_index.get(normalized_code, []))

def get_airport_by_continent(continent_code: str) -> List[Dict[str, Any]]:
    """
    Finds airports by their 2-letter continent code.
    
    Args:
        continent_code: The continent code to search for (e.g., 'AS' for Asia)
    
    Returns:
        A list of matching airport objects. Returns an empty list if no data is found.
    
    Raises:
        ValueError: If the continent code format is invalid
    """
    normalized_code = _validate_input(
        continent_code, 
        CONTINENT_CODE_PATTERN, 
        "Invalid Continent Code format. Please provide a 2-letter code, e.g., 'AS'."
    )
    return list(_continent_index.get(normalized_code, []))

def search_by_name(query: str, max_results: int = 100) -> List[Dict[str, Any]]:
    """
    Searches for airports by their name. Case- and accent-insensitive
    ("Zurich" finds "Zürich"). Exact name matches come first, then partial
    matches in dataset order.
    
    Args:
        query: The name or partial name to search for (e.g., "Heathrow")
        max_results: Maximum number of results to return (default 100)
    
    Returns:
        A list of matching airport objects
    
    Raises:
        ValueError: If the query is longer than 100 characters or has fewer
            than 2 letters or digits
    """
    if not isinstance(query, str):
        raise ValueError("Search query must be a string.")
    if len(query) > 100:
        raise ValueError("Search query must not exceed 100 characters.")
    normalized_query = normalize_text(query)
    if len(normalized_query) < 2:
        raise ValueError("Search query must contain at least 2 letters or digits.")

    keys = _search_keys()
    exact = []
    partial = []
    for i, key in enumerate(keys):
        name = key[0]
        if name == normalized_query:
            exact.append(airports[i])
        elif normalized_query in name:
            partial.append(airports[i])
        if len(exact) >= max_results:
            break
    return (exact + partial)[:max_results]

def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

def _check_limit(limit: Optional[int]) -> None:
    if limit is not None and (not isinstance(limit, int) or isinstance(limit, bool) or limit < 1):
        raise ValueError("Invalid limit. Must be a positive integer.")

def find_nearby_airports(lat: float, lon: float, radius_km: float = 100,
                         limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    Finds airports within a specified radius (in kilometers) of a given latitude and longitude.
    
    Args:
        lat: The latitude of the center point (-90 to 90)
        lon: The longitude of the center point (-180 to 180)
        radius_km: The search radius in kilometers (defaults to 100)
        limit: Optional maximum number of results
    
    Returns:
        Copies of the airports within the radius, nearest first, each with a
        ``distance`` field in kilometers
    
    Raises:
        ValueError: If a coordinate, the radius or the limit is invalid
    """
    if not _is_number(lat) or not -90 <= lat <= 90:
        raise ValueError("Invalid latitude. Must be a finite number between -90 and 90.")
    if not _is_number(lon) or not -180 <= lon <= 180:
        raise ValueError("Invalid longitude. Must be a finite number between -180 and 180.")
    if not _is_number(radius_km) or radius_km <= 0:
        raise ValueError("Invalid radius. Must be a positive finite number in kilometers.")
    _check_limit(limit)

    results = []
    for airport in airports:
        airport_lat = airport.get("latitude")
        airport_lon = airport.get("longitude")
        if airport_lat is None or airport_lon is None:
            continue
        
        try:
            distance = _haversine_distance(lat, lon, float(airport_lat), float(airport_lon))
        except (ValueError, TypeError):
            continue
        if distance <= radius_km:
            result = airport.copy()
            result['distance'] = distance
            results.append(result)
    
    results.sort(key=lambda r: r['distance'])
    return results[:limit] if limit is not None else results

def get_airports_by_type(airport_type: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    Finds airports by their type (e.g., 'large_airport', 'medium_airport', 'small_airport', 'heliport', 'seaplane_base').
    
    Args:
        airport_type: The type of airport to filter by
        limit: Optional maximum number of results
    
    Returns:
        A list of matching airport objects
    
    Raises:
        ValueError: If the type is not a non-empty string
    """
    if not isinstance(airport_type, str) or len(airport_type) == 0:
        raise ValueError("Invalid type provided.")
    _check_limit(limit)
    
    lower_case_type = airport_type.lower()
    results = []
    
    for airport in airports:
        if not airport.get("type"):
            continue
        
        airport_type_lower = airport["type"].lower()
        
        # Exact match first
        if airport_type_lower == lower_case_type:
            results.append(airport)
        # Allow partial matching for convenience (e.g., 'airport' matches 'large_airport')
        elif lower_case_type == 'airport' and 'airport' in airport_type_lower:
            results.append(airport)
        if limit is not None and len(results) >= limit:
            break
    
    return results

def calculate_distance(code1: str, code2: str) -> Optional[float]:
    """
    Calculates the great-circle distance between two airports using their IATA or ICAO codes.
    
    Args:
        code1: The IATA or ICAO code of the first airport
        code2: The IATA or ICAO code of the second airport
    
    Returns:
        The distance in kilometers, or None if an airport is not found
    """
    airport1 = _get_airport_by_code(code1)
    airport2 = _get_airport_by_code(code2)
    
    if not airport1 or not airport2:
        return None
    
    try:
        return _haversine_distance(
            float(airport1["latitude"]), float(airport1["longitude"]),
            float(airport2["latitude"]), float(airport2["longitude"])
        )
    except (ValueError, TypeError, KeyError):
        return None

def get_autocomplete_suggestions(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Provides airports for autocomplete suggestions, using the same ranking as
    :func:`search` without typo tolerance: codes, cities, metro codes and names,
    major airports first. Partial ICAO codes also match ("EGL" suggests EGLL).
    
    Args:
        query: The partial query string from the user
        limit: Maximum number of results to return (defaults to 10)
    
    Returns:
        A list of matching airports. Empty for queries shorter than 2 or
        longer than 100 characters.
    """
    if not isinstance(query, str) or len(query) < 2 or len(query) > 100:
        return []
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        return []
    return [airports[i] for i, _, _ in _ranked_search(query, limit=limit, fuzzy=False)]

_UPPERCASE_FILTER_KEYS = frozenset(['country_code', 'continent', 'iata', 'icao', 'city_code', 'faa_code'])

def find_airports(filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Finds airports that match multiple criteria.
    
    Code filters (``iata``, ``icao``, ``faa_code``, ``city_code``,
    ``country_code``, ``continent``) are trimmed and case-insensitive.
    ``city`` matches the stored city name exactly.
    
    Args:
        filters: A dictionary of filters to apply
    
    Returns:
        A list of matching airports
    """
    normalized_filters = {}
    for key, value in filters.items():
        if isinstance(value, str):
            if key in _UPPERCASE_FILTER_KEYS:
                value = value.strip().upper()
            elif key == 'type':
                value = value.strip().lower()
        normalized_filters[key] = value

    results = []
    
    for airport in airports:
        match = True
        for key, filter_value in normalized_filters.items():
            if key == 'has_scheduled_service':
                # Check if the airport's scheduled_service matches the filter
                scheduled_service = airport.get('scheduled_service')
                
                # Convert string "yes"/"no" to boolean if needed
                if isinstance(scheduled_service, str):
                    actual_value = scheduled_service.upper() == 'TRUE'
                else:
                    actual_value = bool(scheduled_service)
                
                if actual_value != filter_value:
                    match = False
                    break
            
            elif key == 'min_runway_ft':
                try:
                    runway_length = int(airport.get('runway_length', 0))
                    if runway_length < filter_value:
                        match = False
                        break
                except (ValueError, TypeError):
                    match = False
                    break
            
            else:
                # For other filters, do exact match
                if airport.get(key) != filter_value:
                    match = False
                    break
        
        if match:
            results.append(airport)
    
    return results

def get_airports_by_timezone(timezone: str) -> List[Dict[str, Any]]:
    """
    Finds all airports within a specific timezone.
    
    Args:
        timezone: The timezone identifier (e.g., 'Europe/London'). Retired spellings
            match their current name: 'Europe/Kiev' finds airports in 'Europe/Kyiv'.
    
    Returns:
        A list of matching airports
    
    Raises:
        ValueError: If timezone is empty
    """
    if not timezone:
        raise ValueError("Timezone cannot be empty.")
    
    return list(_timezone_index.get(_tz_key(timezone.strip()), []))

def get_airport_links(code: str) -> Optional[Dict[str, Optional[str]]]:
    """
    Gets a map of external links for a given airport.
    
    Args:
        code: The IATA or ICAO code of the airport
    
    Returns:
        A dictionary of links, or None if airport not found
    """
    airport = _get_airport_by_code(code)
    if not airport:
        return None
    
    return {
        'website': airport.get('website'),
        'wikipedia': airport.get('wikipedia'),
        'flightradar24': airport.get('flightradar24_url'),
        'radarbox': airport.get('radarbox_url'),
        'flightaware': airport.get('flightaware_url'),
    }

def get_airport_stats_by_country(country_code: str) -> Dict[str, Any]:
    """
    Gets comprehensive statistics about airports in a specific country.
    
    Args:
        country_code: 2-letter country code
    
    Returns:
        Dictionary containing statistics
    """
    airports_list = get_airport_by_country_code(country_code)
    
    stats = {
        'total': len(airports_list),
        'by_type': {
            'large_airport': 0,
            'medium_airport': 0,
            'small_airport': 0,
            'heliport': 0,
            'seaplane_base': 0,
            'closed': 0,
            'balloonport': 0
        },
        'with_scheduled_service': 0,
        'average_runway_length': 0,
        'average_elevation': 0,
        'timezones': set()
    }
    
    total_runway_length = 0
    runway_count = 0
    total_elevation = 0
    elevation_count = 0
    
    for airport in airports_list:
        # Type stats
        atype = airport.get('type')
        if atype in stats['by_type']:
            stats['by_type'][atype] += 1
            
        # Scheduled service
        scheduled = airport.get('scheduled_service')
        if scheduled == 'TRUE' or scheduled is True:
            stats['with_scheduled_service'] += 1
            
        # Runway length
        try:
            rl = airport.get('runway_length')
            if rl:
                total_runway_length += float(rl)
                runway_count += 1
        except (ValueError, TypeError):
            pass
            
        # Elevation
        try:
            el = airport.get('elevation_ft')
            if el is not None:
                total_elevation += float(el)
                elevation_count += 1
        except (ValueError, TypeError):
            pass
            
        # Timezone
        tz = airport.get('time')
        if tz:
            stats['timezones'].add(tz)
            
    if runway_count > 0:
        stats['average_runway_length'] = total_runway_length / runway_count
        
    if elevation_count > 0:
        stats['average_elevation'] = total_elevation / elevation_count
        
    stats['timezones'] = list(stats['timezones'])
    return stats

def get_airport_stats_by_continent(continent_code: str) -> Dict[str, Any]:
    """
    Gets comprehensive statistics about airports on a specific continent.
    
    Args:
        continent_code: 2-letter continent code
    
    Returns:
        Dictionary containing statistics
    """
    airports_list = get_airport_by_continent(continent_code)
    
    stats = {
        'total': len(airports_list),
        'by_country': {},
        'by_type': {
            'large_airport': 0,
            'medium_airport': 0,
            'small_airport': 0,
            'heliport': 0,
            'seaplane_base': 0,
            'closed': 0,
            'balloonport': 0
        },
        'with_scheduled_service': 0,
        'average_runway_length': 0,
        'average_elevation': 0,
        'timezones': set()
    }
    
    total_runway_length = 0
    runway_count = 0
    total_elevation = 0
    elevation_count = 0
    
    for airport in airports_list:
        # Country stats
        cc = airport.get('country_code')
        if cc:
            stats['by_country'][cc] = stats['by_country'].get(cc, 0) + 1
            
        # Type stats
        atype = airport.get('type')
        if atype in stats['by_type']:
            stats['by_type'][atype] += 1
            
        # Scheduled service
        scheduled = airport.get('scheduled_service')
        if scheduled == 'TRUE' or scheduled is True:
            stats['with_scheduled_service'] += 1
            
        # Runway length
        try:
            rl = airport.get('runway_length')
            if rl:
                total_runway_length += float(rl)
                runway_count += 1
        except (ValueError, TypeError):
            pass
            
        # Elevation
        try:
            el = airport.get('elevation_ft')
            if el is not None:
                total_elevation += float(el)
                elevation_count += 1
        except (ValueError, TypeError):
            pass
            
        # Timezone
        tz = airport.get('time')
        if tz:
            stats['timezones'].add(tz)
            
    if runway_count > 0:
        stats['average_runway_length'] = total_runway_length / runway_count
        
    if elevation_count > 0:
        stats['average_elevation'] = total_elevation / elevation_count
        
    stats['timezones'] = list(stats['timezones'])
    return stats

def get_largest_airports_by_continent(continent_code: str, limit: int = 10, sort_by: str = 'runway') -> List[Dict[str, Any]]:
    """
    Gets the largest airports on a continent by runway length or elevation.
    
    Args:
        continent_code: 2-letter continent code
        limit: Max number of results (default 10)
        sort_by: 'runway' or 'elevation' (default 'runway')
    
    Returns:
        List of airport objects
    """
    airports_list = get_airport_by_continent(continent_code)
    
    def get_sort_key(airport):
        try:
            if sort_by == 'elevation':
                val = airport.get('elevation_ft')
                return float(val) if val is not None else -1
            else: # runway
                val = airport.get('runway_length')
                return float(val) if val else -1
        except (ValueError, TypeError):
            return -1
            
    sorted_airports = sorted(airports_list, key=get_sort_key, reverse=True)
    return sorted_airports[:limit]

def get_multiple_airports(codes: List[str]) -> List[Optional[Dict[str, Any]]]:
    """
    Fetches multiple airports by their IATA or ICAO codes.
    
    Args:
        codes: List of IATA or ICAO codes
    
    Returns:
        List of airport objects (None for codes not found)
    """
    return [_get_airport_by_code(code) for code in codes]

def calculate_distance_matrix(codes: List[str]) -> Dict[str, Any]:
    """
    Calculates distances between all pairs of airports in a list.
    Pre-resolves all airports once to avoid redundant lookups in the inner loop.
    
    Args:
        codes: List of IATA or ICAO codes
    
    Returns:
        Dictionary with airport info and distance matrix
    """
    # Pre-resolve all airports once (O(k) lookups instead of O(k^2))
    resolved = {}
    airport_objs = []
    clean_codes = []
    
    for code in codes:
        ap = _get_airport_by_code(code)
        if ap:
            resolved[code] = ap
            airport_objs.append({
                'code': code,
                'name': ap.get('airport'),
                'iata': ap.get('iata'),
                'icao': ap.get('icao')
            })
            clean_codes.append(code)
    
    # Compute distances using pre-resolved airports directly
    distances = {}
    for code1 in clean_codes:
        distances[code1] = {}
        ap1 = resolved[code1]
        try:
            lat1 = float(ap1["latitude"])
            lon1 = float(ap1["longitude"])
        except (ValueError, TypeError, KeyError):
            for code2 in clean_codes:
                distances[code1][code2] = 0 if code1 == code2 else -1
            continue
        
        for code2 in clean_codes:
            if code1 == code2:
                distances[code1][code2] = 0
            elif code2 in distances and code1 in distances[code2]:
                # Reuse already-computed symmetric distance
                distances[code1][code2] = distances[code2][code1]
            else:
                ap2 = resolved[code2]
                try:
                    dist = _haversine_distance(
                        lat1, lon1,
                        float(ap2["latitude"]), float(ap2["longitude"])
                    )
                    distances[code1][code2] = dist
                except (ValueError, TypeError, KeyError):
                    distances[code1][code2] = -1
                
    return {
        'airports': airport_objs,
        'distances': distances
    }

def find_nearest_airport(lat: float, lon: float, filters: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """
    Finds the single nearest airport to given coordinates, optionally with filters.
    
    Args:
        lat: Latitude
        lon: Longitude
        filters: Optional dictionary of filters
    
    Returns:
        Nearest airport object with 'distance' field, or None
    """
    nearest = None
    min_dist = float('inf')
    
    # Filter candidates first if needed
    candidates = airports
    if filters:
        candidates = find_airports(filters)
        
    for airport in candidates:
        airport_lat = airport.get("latitude")
        airport_lon = airport.get("longitude")
        if airport_lat is None or airport_lon is None:
            continue
            
        try:
            dist = _haversine_distance(lat, lon, float(airport_lat), float(airport_lon))
            
            if dist < min_dist:
                min_dist = dist
                nearest = airport.copy()  # Return copy to avoid modifying original
                nearest['distance'] = round(dist, 2)
                
        except (ValueError, TypeError):
            continue
            
    return nearest

def validate_iata_code(code: str) -> bool:
    """
    Validates if an IATA code exists in the database.
    
    Args:
        code: 3-letter IATA code to validate
        
    Returns:
        True if the code matches the format and exists in the database, False otherwise
    """
    if not isinstance(code, str) or not IATA_PATTERN.match(code.strip().upper()):
        return False
    return _get_airport_by_code(code) is not None

def validate_icao_code(code: str) -> bool:
    """
    Validates if an ICAO code exists in the database.
    
    Args:
        code: 4-character ICAO code to validate
        
    Returns:
        True if the code matches the format and exists in the database, False otherwise
    """
    if not isinstance(code, str) or not ICAO_PATTERN.match(code.strip().upper()):
        return False
    return _get_airport_by_code(code) is not None

def get_airport_count(filters: Optional[Dict[str, Any]] = None) -> int:
    """
    Gets the count of airports matching the given filters.
    
    Args:
        filters: Optional dictionary of filters to apply
        
    Returns:
        Total count of matching airports
    """
    if not filters:
        return len(airports)
    return len(find_airports(filters))

def is_airport_operational(code: str) -> bool:
    """
    Checks if an airport has scheduled commercial service.
    
    Args:
        code: IATA or ICAO code of the airport
        
    Returns:
        True if the airport has scheduled service, False otherwise
    """
    ap = _get_airport_by_code(code)
    if not ap:
        return False
        
    scheduled = ap.get('scheduled_service')
    return scheduled == 'TRUE' or scheduled is True

# ============================================================================
# Ranked search and city lookups
# ============================================================================

_TRANSLITERATIONS = str.maketrans({
    'ø': 'o', 'ł': 'l', 'ß': 'ss', 'đ': 'd', 'æ': 'ae',
    'œ': 'oe', 'ð': 'd', 'þ': 'th', 'ı': 'i',
})
_COMBINING_MARKS = re.compile('[\u0300-\u036f]')
_NON_ALNUM = re.compile(r'[^a-z0-9]+')
_CITY_BASE_SPLIT = re.compile(r'[(,]')
_SEARCH_COUNTRY_PATTERN = re.compile(r'^[A-Za-z]{2}$')


def normalize_text(value: str) -> str:
    """
    Normalizes text the way search matching does: lowercases, strips accents
    ("Zürich" -> "zurich"), folds letters that do not decompose
    ("Tromsø" -> "tromso", "Straße" -> "strasse") and collapses everything
    that is not a-z or 0-9 into single spaces.
    """
    text = value.lower().translate(_TRANSLITERATIONS)
    text = _COMBINING_MARKS.sub('', unicodedata.normalize('NFD', text))
    return _NON_ALNUM.sub(' ', text).strip()


def _city_base(city: str) -> str:
    """Strips qualifiers from a municipality: "Paris (Orly, Val-de-Marne)" -> "Paris"."""
    return _CITY_BASE_SPLIT.split(city, 1)[0].strip()


def _has_scheduled_service(airport: Dict[str, Any]) -> bool:
    value = airport.get('scheduled_service')
    if isinstance(value, str):
        return value.lower() in ('true', 'yes')
    return value is True


def _importance_score(airport: Dict[str, Any]) -> float:
    """Tie-breaker for ranking: large scheduled airports first, then IATA codes, then runway length."""
    score = 15.0 if airport.get('iata') else 0.0
    runway = airport.get('runway_length')
    if _is_number(runway) and runway > 0:
        score += min(runway, 16000) / 1000
    score += {
        'large_airport': 60, 'medium_airport': 30, 'small_airport': 10, 'closed': -100,
    }.get(airport.get('type'), -10)
    if _has_scheduled_service(airport):
        score += 40
    return score


# Built on first use: (name, name_tokens, city, city_base) per airport, aligned with `airports`.
_search_index: Optional[Dict[str, Any]] = None


def _get_search_index() -> Dict[str, Any]:
    global _search_index
    if _search_index is None:
        keys = []
        importance = []
        city_index: Dict[str, List[int]] = defaultdict(list)
        city_code_index: Dict[str, List[int]] = defaultdict(list)
        for i, airport in enumerate(airports):
            name = normalize_text(airport.get('airport') or '')
            city = airport.get('city') or ''
            city_key = normalize_text(city)
            base_key = normalize_text(_city_base(city))
            keys.append((name, name.split(), city_key, base_key))
            importance.append(_importance_score(airport))
            if city:
                for key in dict.fromkeys((city_key, base_key)):
                    if key:
                        city_index[key].append(i)
            if airport.get('city_code'):
                city_code_index[airport['city_code']].append(i)
        _search_index = {
            'keys': keys,
            'importance': importance,
            'city': dict(city_index),
            'city_code': dict(city_code_index),
        }
    return _search_index


def _search_keys() -> List[tuple]:
    return _get_search_index()['keys']


# Former, English and local city names that differ from the stored municipality,
# mapped to IATA city codes. Keys are normalized.
CITY_ALIASES: Dict[str, List[str]] = {
    # Former names
    'bangalore': ['BLR'], 'bombay': ['BOM'], 'madras': ['MAA'], 'calcutta': ['CCU'],
    'poona': ['PNQ'], 'trivandrum': ['TRV'], 'cochin': ['COK'], 'peking': ['BJS'],
    'canton': ['CAN'], 'saigon': ['SGN'], 'rangoon': ['RGN'], 'kiev': ['IEV'],
    'leningrad': ['LED'],
    # English names where the data uses a local or district name
    'delhi': ['DEL'], 'goa': ['GOI', 'GOX'], 'athens': ['ATH'], 'brussels': ['BRU'],
    'taipei': ['TPE'], 'nagoya': ['NGO'], 'macau': ['MFM'], 'macao': ['MFM'],
    'florence': ['FLR'], 'venice': ['VCE'], 'naples': ['NAP'], 'cologne': ['CGN'],
    'saint petersburg': ['LED'], 'st petersburg': ['LED'], 'rio': ['RIO'],
    # Local names where the data uses the English name
    'roma': ['ROM'], 'milano': ['MIL'], 'moskva': ['MOW'], 'wien': ['VIE'],
    'praha': ['PRG'], 'lisboa': ['LIS'], 'geneve': ['GVA'], 'bruxelles': ['BRU'],
    'munchen': ['MUC'], 'koln': ['CGN'],
}


def _prefixes_distinct_words(q_tokens: List[str], name_tokens) -> bool:
    """Whether each query word starts a different name word ("john john" needs two)."""
    if len(q_tokens) > len(name_tokens):
        return False
    owner: Dict[int, int] = {}  # name word index -> query word index

    def place(qi: int, seen: set) -> bool:
        # Augmenting path: take a free name word, or move its current owner elsewhere.
        for ni, name_token in enumerate(name_tokens):
            if ni in seen or not name_token.startswith(q_tokens[qi]):
                continue
            seen.add(ni)
            if ni not in owner or place(owner[ni], seen):
                owner[ni] = qi
                return True
        return False

    return all(place(qi, set()) for qi in range(len(q_tokens)))


def _bounded_edit_distance(a: str, b: str, max_edits: int) -> int:
    """Levenshtein distance of a and b, or max_edits + 1 as soon as it is exceeded."""
    if abs(len(a) - len(b)) > max_edits:
        return max_edits + 1
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        curr = [i] + [0] * len(b)
        ca = a[i - 1]
        for j in range(1, len(b) + 1):
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (ca != b[j - 1]))
        if min(curr) > max_edits:
            return max_edits + 1
        prev = curr
    return prev[len(b)]


def _ranked_search(query: str, limit: int = 10, scheduled_only: bool = False,
                   types: Optional[List[str]] = None, country_code: Optional[str] = None,
                   fuzzy: bool = True) -> List[tuple]:
    """Shared ranking for search() and get_autocomplete_suggestions().
    Returns (index, score, match_type) tuples. country_code must be uppercase."""
    q = normalize_text(query)
    if len(q) < 2:
        return []
    index = _get_search_index()
    keys = index['keys']
    importance = index['importance']
    upper = query.strip().upper()
    q_tokens = q.split(' ')
    max_edits = 2 if len(q) >= 8 else 1 if len(q) >= 4 else 0
    type_filter = {t.strip().lower() for t in types} if types else None
    distance_cache: Dict[str, int] = {}

    def distance(target: str) -> int:
        d = distance_cache.get(target)
        if d is None:
            d = distance_cache[target] = _bounded_edit_distance(q, target, max_edits)
        return d

    token_cache: Dict[tuple, int] = {}

    def token_distance(token: str, target: str) -> int:
        # A query word matches a name word it is a prefix of, or one within its own
        # typo budget (same length thresholds as the whole query).
        key = (token, target)
        d = token_cache.get(key)
        if d is None:
            if target.startswith(token):
                d = 0
            else:
                budget = 2 if len(token) >= 8 else 1 if len(token) >= 4 else 0
                d = _bounded_edit_distance(token, target, budget)
                if d > budget:
                    d = max_edits + 1
            token_cache[key] = d
        return d

    def multi_token_distance(name_tokens) -> int:
        # Every query word must match a different name word; the edits add up and the
        # total must stay within the query's budget ("john f kenedy" -> John F. Kennedy,
        # but not "john john kenedy", which has one "john" too many).
        if len(q_tokens) > len(name_tokens):
            return max_edits + 1
        candidates = []
        for token in q_tokens:
            options = sorted((d, j) for j, n in enumerate(name_tokens)
                             if (d := token_distance(token, n)) <= max_edits)
            if not options:
                return max_edits + 1
            candidates.append(options)
        # Words with the fewest options first, so dead ends are found early.
        order = sorted(range(len(candidates)), key=lambda k: len(candidates[k]))
        best = max_edits + 1
        used = set()

        def assign(pos: int, total: int) -> None:
            nonlocal best
            if total >= best:
                return
            if pos == len(order):
                best = total
                return
            for d, j in candidates[order[pos]]:
                if total + d >= best:
                    break
                if j not in used:
                    used.add(j)
                    assign(pos + 1, total + d)
                    used.discard(j)

        assign(0, 0)
        return best

    def passes(airport: Dict[str, Any]) -> bool:
        if scheduled_only and not _has_scheduled_service(airport):
            return False
        if type_filter is not None and (airport.get('type') or '').lower() not in type_filter:
            return False
        if country_code and airport.get('country_code') != country_code:
            return False
        return True

    matched_city_codes = dict.fromkeys(CITY_ALIASES.get(q, []))
    scored: Dict[int, list] = {}

    for i, airport in enumerate(airports):
        if not passes(airport):
            continue
        name, name_tokens, city, city_base = keys[i]
        iata = airport.get('iata') or ''
        icao = airport.get('icao') or ''
        city_code = airport.get('city_code') or ''
        score = -1.0
        match_type = 'name'

        if iata and iata == upper:
            score, match_type = 10000, 'iata'
        elif icao and icao == upper:
            score, match_type = 9500, 'icao'
        elif city_code and city_code == upper and len(upper) == 3:
            score, match_type = 9000, 'city_code'
        elif city and (city == q or city_base == q):
            score, match_type = 8000, 'city'
            if city_code and airport.get('type') != 'closed':
                matched_city_codes[city_code] = None
        elif city and city.startswith(q):
            score, match_type = 7000, 'city'
        elif name.startswith(q):
            score, match_type = 6500, 'name'
        elif all(any(n.startswith(t) for n in name_tokens) for t in q_tokens) and (
                len(q_tokens) == 1 or _prefixes_distinct_words(q_tokens, name_tokens)):
            score, match_type = 5000, 'name'
        elif q in name:
            score, match_type = 4000, 'name'
        elif city and q in city:
            score, match_type = 4000, 'city'
        elif iata and len(q) == 2 and iata.startswith(upper):
            score, match_type = 3000, 'iata'
        elif icao and len(upper) >= 3 and icao.startswith(upper):
            score, match_type = 3000, 'icao'
        elif fuzzy and max_edits > 0:
            best = distance(city) if city else max_edits + 1
            if best > 0:
                if len(q_tokens) == 1:
                    for token in name_tokens:
                        best = min(best, distance(token))
                        if best <= 1:
                            break
                else:
                    best = min(best, multi_token_distance(name_tokens))
            if best <= max_edits:
                score, match_type = 1000 - best * 200, 'fuzzy'

        if score >= 0:
            scored[i] = [score + importance[i], match_type]

    # Metro expansion: an exact city match ("new york") also pulls in the other airports
    # of that city's IATA metro code (EWR is listed under "Newark" but belongs to NYC).
    for code in matched_city_codes:
        for i in index['city_code'].get(code, []):
            if not passes(airports[i]):
                continue
            score = 8000 + importance[i]
            entry = scored.get(i)
            if entry is None:
                scored[i] = [score, 'city_code']
            elif entry[0] < score:
                entry[0], entry[1] = score, 'city_code'

    ranked = sorted(scored.items(), key=lambda item: (-item[1][0], item[0]))[:limit]
    return [(i, score, match_type) for i, (score, match_type) in ranked]


def search(query: str, limit: int = 10, scheduled_only: bool = False,
           types: Optional[List[str]] = None, country_code: Optional[str] = None,
           fuzzy: bool = True) -> List[Dict[str, Any]]:
    """
    Unified, ranked airport search across codes, cities and names.

    Ranking: exact IATA > exact ICAO > IATA city/metro code ("NYC", "LON") >
    exact city > city prefix > name prefix > name word prefix > substring >
    typo-tolerant match. Within each tier, large airports with scheduled
    service come first. Matching is case- and accent-insensitive ("zurich"
    finds "Zürich"), and common former names are recognized ("Bombay",
    "Peking"). An exact city match also returns the rest of the metro area,
    so ``search("New York")`` includes JFK, EWR and LGA.

    Args:
        query: Search text, at most 100 characters with at least 2 letters or digits
        limit: Maximum number of results, 1-100 (default 10)
        scheduled_only: Only airports with scheduled commercial service
        types: Only these airport types (e.g. ["large_airport"])
        country_code: Only this 2-letter country code (case-insensitive)
        fuzzy: Allow typo-tolerant matches (default True)

    Returns:
        Copies of the matching airports, best first, each with ``score``
        (higher is better) and ``match_type`` ("iata", "icao", "city_code",
        "city", "name" or "fuzzy")

    Raises:
        ValueError: If the query or an option is invalid
    """
    if not isinstance(query, str):
        raise ValueError("Search query must be a string.")
    if len(query) > 100:
        raise ValueError("Search query must not exceed 100 characters.")
    if len(normalize_text(query)) < 2:
        raise ValueError("Search query must contain at least 2 letters or digits.")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
        raise ValueError("Invalid limit. Expected an integer between 1 and 100.")
    if not isinstance(scheduled_only, bool):
        raise ValueError("Invalid scheduled_only. Expected a boolean.")
    if not isinstance(fuzzy, bool):
        raise ValueError("Invalid fuzzy. Expected a boolean.")
    if types is not None:
        if (isinstance(types, str) or not isinstance(types, (list, tuple, set)) or not types
                or any(not isinstance(t, str) or not t.strip() for t in types)):
            raise ValueError("Invalid types. Expected a non-empty list of airport type strings.")
    if country_code is not None:
        trimmed = country_code.strip() if isinstance(country_code, str) else ''
        if not _SEARCH_COUNTRY_PATTERN.match(trimmed):
            raise ValueError("Invalid country_code. Expected a 2-letter country code, e.g. 'GB'.")
        country_code = trimmed.upper()

    results = []
    for i, score, match_type in _ranked_search(query, limit, scheduled_only, types, country_code, fuzzy):
        result = airports[i].copy()
        result['score'] = math.floor(score * 100 + 0.5) / 100
        result['match_type'] = match_type
        results.append(result)
    return results


def _sorted_by_importance(indices: List[int]) -> List[Dict[str, Any]]:
    importance = _get_search_index()['importance']
    return [airports[i] for i in sorted(indices, key=lambda i: -importance[i])]


def get_airports_by_city(city: str) -> List[Dict[str, Any]]:
    """
    Finds airports serving a city: a case- and accent-insensitive exact match
    on the city name, major scheduled-service airports first. Common former
    and alternative names are recognized ("Bombay", "Peking", "Athens", "Roma").

    Some airports list the municipality they are in rather than the metro area
    they serve (EWR is "Newark"); use :func:`get_airports_by_city_code` for
    metro areas.

    Args:
        city: City name (e.g. "London", "São Paulo", "sao paulo")

    Returns:
        A list of matching airports (empty if none)

    Raises:
        ValueError: If the city is not a non-empty string
    """
    if not isinstance(city, str) or not normalize_text(city):
        raise ValueError("City must be a non-empty string.")
    key = normalize_text(city)
    index = _get_search_index()
    indices = dict.fromkeys(index['city'].get(key, []))
    for code in CITY_ALIASES.get(key, []):
        indices.update(dict.fromkeys(index['city_code'].get(code, [])))
    return _sorted_by_importance(list(indices))


def get_airports_by_city_code(city_code: str) -> List[Dict[str, Any]]:
    """
    Finds all airports sharing an IATA city/metro code ("NYC" -> JFK, EWR,
    LGA, ...; "LON" -> LHR, LGW, STN, ...), major airports first.

    Args:
        city_code: 3-letter IATA city code (case-insensitive)

    Returns:
        A list of matching airports (empty if none)

    Raises:
        ValueError: If the code format is invalid
    """
    code = _validate_input(
        city_code,
        IATA_PATTERN,
        "Invalid city code format. Please provide a 3-letter code, e.g., 'NYC'."
    )
    return _sorted_by_importance(_get_search_index()['city_code'].get(code, []))


# ============================================================================
# Time zone and local time
# ============================================================================

_MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
           'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')


def _to_utc_datetime(date: Any) -> datetime:
    """Converts None (now), a datetime, an ISO 8601 string or a Unix timestamp (seconds)."""
    if date is None:
        return datetime.now(_utc_timezone.utc)
    if isinstance(date, datetime):
        return date.replace(tzinfo=_utc_timezone.utc) if date.tzinfo is None else date
    if isinstance(date, str):
        text = date.strip()
        if text.endswith(('Z', 'z')):
            text = text[:-1] + '+00:00'
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            raise ValueError("Invalid date. Provide a datetime, an ISO 8601 string or a Unix timestamp.")
        return parsed.replace(tzinfo=_utc_timezone.utc) if parsed.tzinfo is None else parsed
    if _is_number(date):
        try:
            return datetime.fromtimestamp(date, _utc_timezone.utc)
        except (OverflowError, OSError, ValueError):
            raise ValueError("Invalid date. Timestamp is out of range.")
    raise ValueError("Invalid date. Provide a datetime, an ISO 8601 string or a Unix timestamp.")


def _zone_candidates(name: str) -> List[str]:
    """Names to try for a stored zone, best first.

    1. The current name, then its retired spellings: tz databases before 2022b only
       know 'Europe/Kiev', later ones built without 'backward' only 'Europe/Kyiv'.
    2. The zone each of those links to in 'backward', for databases built without it,
       where even current names like 'Europe/Stockholm' (-> 'Europe/Berlin') are missing.
    """
    current = _tz_key(name)
    names = [current, *_TZ_RETIRED_NAMES.get(current, []), name]
    names += [TZ_BACKWARD_LINKS[n] for n in names if n in TZ_BACKWARD_LINKS]
    return list(dict.fromkeys(names))


def _load_zone(name: str):
    for candidate in _zone_candidates(name):
        try:
            return ZoneInfo(candidate)
        except (ZoneInfoNotFoundError, ValueError):
            continue
    return None


def _get_airport_zone(code: str):
    """(stored zone name, ZoneInfo) for an airport, or None if it is not found."""
    airport = _get_airport_by_code(code)
    if not airport or not airport.get('time'):
        return None
    if ZoneInfo is None:  # pragma: no cover
        raise RuntimeError("Time zone helpers require Python 3.9+ (zoneinfo).")
    zone = _load_zone(airport['time'])
    if zone is None:
        raise ValueError(
            f"Unknown time zone '{airport['time']}' for airport {code}. "
            "No IANA time zone database was found: run 'pip install tzdata'."
        )
    return airport['time'], zone


def _get_zone(code: str):
    found = _get_airport_zone(code)
    return found and found[1]


def _offset_minutes(local: datetime) -> int:
    return round(local.utcoffset().total_seconds() / 60)


def _year_offsets(zone, year: int) -> tuple:
    """UTC offsets (minutes) on 1 January and 1 July of a year."""
    return tuple(_offset_minutes(datetime(year, month, 1, tzinfo=_utc_timezone.utc).astimezone(zone))
                 for month in (1, 7))


def _is_dst(local: datetime, zone, offset: int) -> bool:
    """Whether ``local`` is shifted from its zone's standard offset.

    The standard offset is the lower of the January/July offsets, which works in both
    hemispheres and counts a temporary backward shift (Morocco's Ramadan change, a
    negative DST) as DST, like airport-data-js.

    A permanent change of the standard offset is not DST. When the new offset holds all
    of the next year: a backward change is the new standard (Moscow, October 2014;
    Morocco, October 2026); a forward one asks the zone's DST flag, which tells a DST
    period that was later made permanent (Turkey, summer 2016) from a new standard
    (Turkey, after September 2016). The flag is only read for forward shifts because
    zones with negative DST (Europe/Dublin, Africa/Casablanca) set it differently
    depending on how the tz database was compiled.
    """
    standard = min(_year_offsets(zone, local.year))
    if offset == standard:
        return False
    if local.year < 9999 and _year_offsets(zone, local.year + 1) == (offset, offset):
        return offset > standard and bool(local.dst())
    return True


def _format_offset(minutes: int) -> str:
    sign = '-' if minutes < 0 else '+'
    minutes = abs(minutes)
    return f"{sign}{minutes // 60:02d}:{minutes % 60:02d}"


def get_utc_offset(code: str, date: Any = None) -> Optional[float]:
    """
    Gets an airport's real UTC offset at a given moment, accounting for
    daylight saving time. Prefer this over the static ``utc`` field, which is
    a July snapshot.

    Args:
        code: IATA or ICAO code
        date: The instant to evaluate: a datetime (naive means UTC), an ISO 8601
            string, or a Unix timestamp in seconds. Defaults to now.

    Returns:
        Offset in hours (e.g. -5.0, 5.5), or None if the airport is not found

    Raises:
        ValueError: If the date is invalid
    """
    zone = _get_zone(code)
    if zone is None:
        return None
    return _offset_minutes(_to_utc_datetime(date).astimezone(zone)) / 60


def get_local_time(code: str, date: Any = None) -> Optional[Dict[str, Any]]:
    """
    Gets the local date and time at an airport, accounting for daylight saving time.

    Args:
        code: IATA or ICAO code
        date: The instant to convert (see :func:`get_utc_offset`). Defaults to now.

    Returns:
        A dict with ``time_zone``, ``iso`` ("2026-07-01T13:00:00+01:00"),
        ``date`` ("YYYY-MM-DD"), ``time`` ("HH:MM:SS"), ``utc_offset`` (hours),
        ``utc_offset_string`` ("+01:00"), ``is_dst`` and ``local`` (an aware
        datetime), or None if the airport is not found

    Raises:
        ValueError: If the date is invalid
    """
    found = _get_airport_zone(code)
    if found is None:
        return None
    zone_name, zone = found
    local = _to_utc_datetime(date).astimezone(zone)
    offset = _offset_minutes(local)

    date_str = f"{local.year:04d}-{local.month:02d}-{local.day:02d}"
    time_str = f"{local.hour:02d}:{local.minute:02d}:{local.second:02d}"
    offset_str = _format_offset(offset)
    return {
        'time_zone': zone_name,
        'iso': f"{date_str}T{time_str}{offset_str}",
        'date': date_str,
        'time': time_str,
        'utc_offset': offset / 60,
        'utc_offset_string': offset_str,
        'is_dst': _is_dst(local, zone, offset),
        'local': local,
    }


def format_airport_time(code: str, date: Any = None, fmt: Optional[str] = None) -> Optional[str]:
    """
    Formats an instant in an airport's local time.

    Args:
        code: IATA or ICAO code
        date: The instant to format (see :func:`get_utc_offset`). Defaults to now.
        fmt: A ``strftime`` format string. Defaults to an English medium date and
            short time, e.g. "Nov 10, 2026, 9:00 AM".

    Returns:
        The formatted string, or None if the airport is not found

    Raises:
        ValueError: If the date is invalid
    """
    zone = _get_zone(code)
    if zone is None:
        return None
    local = _to_utc_datetime(date).astimezone(zone)
    if fmt is not None:
        if not isinstance(fmt, str):
            raise ValueError("Invalid format. Expected a strftime format string.")
        return local.strftime(fmt)
    hour = local.hour % 12 or 12
    period = 'AM' if local.hour < 12 else 'PM'
    return f"{_MONTHS[local.month - 1]} {local.day}, {local.year}, {hour}:{local.minute:02d} {period}"
