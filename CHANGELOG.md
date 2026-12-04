# Changelog

All notable changes to this project will be documented in this file.

## [3.2.0] - 2026-12-03

Brings the library in line with airport-data-js 4.1.1: the same dataset and the same search, city and time functions.

### Added
- **`search(query, limit=10, scheduled_only=False, types=None, country_code=None, fuzzy=True)`**: unified, ranked search. Exact IATA > ICAO > metro code > exact city > city prefix > name prefix > substring > typo-tolerant match, with major scheduled-service airports first. Case- and accent-insensitive; an exact city match pulls in the rest of the metro area (`search('New York')` returns JFK, EWR and LGA). Results are copies with `score` and `match_type`.
- **`get_airports_by_city(city)`** and **`get_airports_by_city_code(city_code)`**: city and metro-area lookups, major airports first. Former and alternative city names are recognized (Bombay, Peking, Saigon, Kiev, Athens, Roma, München, ...).
- **`get_utc_offset(code, date=None)`**, **`get_local_time(code, date=None)`** and **`format_airport_time(code, date=None, fmt=None)`**: DST-aware time helpers built on `zoneinfo`.
- **`normalize_text(value)`**: the text normalization search uses.
- **City data**: every airport has `city` and `city_code` (IATA metro code such as `NYC`, `LON`), `""` when unknown. 87 US airports have `faa_code`. `find_airports` filters on all three.
- `find_nearby_airports(lat, lon, radius_km, limit=None)` and `get_airports_by_type(airport_type, limit=None)` take an optional `limit`.

### Changed
- **Dataset** updated to airport-data-js 4.1.1: 18,765 airports (was 18,771), with continent fixes, merged duplicates, corrected codes and coordinates. `HBE` no longer exists: Alexandria is `ALY`/`HEAX`. See the airport-data-js changelog for the full list.
- **`find_nearby_airports`** returns copies sorted nearest first, each with a `distance` field (km), and raises `ValueError` for out-of-range coordinates, a non-positive radius or an invalid limit.
- **`get_autocomplete_suggestions`** uses the `search` ranking instead of the first name/IATA substring matches in dataset order. Partial ICAO codes also match.
- **`search_by_name`** is accent-insensitive and needs at least 2 letters or digits; queries over 100 characters raise `ValueError`.
- **Codes are trimmed**: `' LHR '` works everywhere, including validation and `find_airports` code filters, which are also case-insensitive now.
- **Python 3.9+ is required** (for `zoneinfo`). On Windows, `tzdata` is installed as a dependency.

### Fixed
- `find_nearby_airports` and `find_nearest_airport` skipped airports at latitude or longitude 0.
- **Elevation** ([#8](https://github.com/aashishvanand/airport-data-python/issues/8)): `elevation_ft` now comes from OurAirports for every airport it can be matched to (code plus coordinates within 10 km). 5,971 values were corrected (SIN 193068 → 22 ft, EYW 19371 → 3 ft, SLE 4054 → 214 ft, ...) and 3,681 missing values were filled. 3 unmatched airports with impossible values are now `null`. Zhangjiajie (DYG), Mianyang (MIG) and Delingha (HXD) had their runway length stored as elevation, in OurAirports too; they are now 712, 1,703 and 9,380 ft. `scripts/fix_airport_data.py` re-applies the correction.
- **Fuzzy search** matches typos in multi-word airport names: `search('John F Kenedy')` finds JFK and `search('Charles de Gaule')` finds CDG.
- **Time zones on minimal tz databases**: a tz database built without IANA's `backward` file lacks 97 of the dataset's zone names (1,871 airports, including `Europe/Stockholm`, `Europe/Oslo` and `Asia/Kuala_Lumpur`). The time helpers now fall back to the zone IANA links each name to, and also accept a database older than the 2022 `Europe/Kiev` → `Europe/Kyiv` rename. `time_zone` still reports the airport's own zone. The maps in `airports/_tz_data.py` are generated from tzdb 2026f by `scripts/generate_tz_data.py`.
- **Retired spellings**: 59 airports moved to current names (`Europe/Kiev` → `Europe/Kyiv`, `America/Godthab` → `America/Nuuk`), and `get_airports_by_timezone` accepts either spelling.
- **`is_dst` after a permanent offset change**: `get_local_time` reported DST after a zone changed its standard offset for good, e.g. Moscow in December 2014 or Morocco from October 2026. A shift that lasts through the next year now counts as a new standard offset; summer time that is later made permanent (Turkey, July 2016) still counts as DST.
- **Search**: each word of a multi-word query must match a different word of the airport name, so `search('john john kennedy')` no longer returns JFK. `types` filters ignore surrounding whitespace (`' LARGE_AIRPORT '`).
- **Docs**: Python 3.9+ in the prerequisites; where the system has no time zone database (slim or Alpine images), install `tzdata`. The error message says so.

## [3.1.0] - 2026-03-11

### Added
- Comprehensive test coverage for all statistical, bulk, validation, and utility functions (30 new test cases)
- Tests for `get_airport_stats_by_country`, `get_airport_stats_by_continent`, `get_largest_airports_by_continent`
- Tests for `get_multiple_airports`, `calculate_distance_matrix`, `find_nearest_airport`
- Tests for `validate_iata_code`, `validate_icao_code`, `get_airport_count`, `is_airport_operational`

### Fixed
- README data structure now accurately reflects actual field names and types (`elevation_ft`, `utc`, float coordinates, int runway_length, string `"TRUE"`/`"FALSE"` for scheduled_service)
- README error handling section corrected: valid-but-nonexistent codes return empty list, only invalid formats raise `ValueError`
- README changelog section now points to this CHANGELOG.md

### Documentation
- Added `get_airport_by_city_code` to API reference (was implemented but undocumented)
- Added examples for statistics, bulk operations, validation utilities, and nearest airport search
- Aligned README examples with JS library documentation for consistency

## [3.0.0] - 2024-12-01

### Added
- Multiple O(1) lookup indexes for IATA, ICAO, country, continent, city code, and timezone
- Centralized Haversine distance calculations at module level
- Name index for faster `search_by_name` performance

### Changed
- Major performance improvements through pre-built indexes (O(1) vs O(n) lookups)
- Refactored all lookup functions to use index-based retrieval
- Updated GitHub Actions workflow with explicit permissions and pinned dependencies

### Breaking Changes
- Internal data structure changes may affect code that directly accesses module internals

## [2.1.0] - 2024-11-01

### Added
- `get_airport_stats_by_country(country_code)` - Comprehensive country-level airport statistics
- `get_airport_stats_by_continent(continent_code)` - Continent-level statistics with country breakdown
- `get_largest_airports_by_continent(continent_code, limit, sort_by)` - Top airports by runway length or elevation
- `get_multiple_airports(codes)` - Bulk fetch by IATA/ICAO codes
- `calculate_distance_matrix(codes)` - Distance matrix between all pairs of airports
- `find_nearest_airport(lat, lon, filters)` - Find single nearest airport with optional filtering
- `validate_iata_code(code)` / `validate_icao_code(code)` - Code validation utilities
- `is_airport_operational(code)` - Check scheduled service status
- `get_airport_count(filters)` - Efficient filtered counting
- `get_airports_by_timezone(timezone)` - Find airports by timezone
- `get_airport_links(code)` - Get external links (Wikipedia, website, flight tracking)
- `find_airports(filters)` - Advanced multi-criteria filtering
- `get_autocomplete_suggestions(query)` - Autocomplete functionality for search interfaces
- `search_by_name(query)` - Search airports by name
- `find_nearby_airports(lat, lon, radius_km)` - Geographic proximity search
- `calculate_distance(code1, code2)` - Distance calculation between airports
- Enhanced `get_airports_by_type(type)` with convenience search for "airport" type

### Fixed
- `find_airports` now correctly handles boolean filters stored as strings ("TRUE"/"FALSE")

### Improved
- Better error handling and validation with specific error messages
- Improved type filtering with partial matching
- Enhanced geographic calculations using great-circle distance
- Case-insensitive search across all lookup functions

## [2.0.0] - 2024-10-01

### Changed
- Bumped version to 2.0.0 with enhanced package metadata
- Improved CI/CD pipeline
- Enhanced package functionality

## [1.0.0] - 2024-09-01

### Added
- Initial release
- Basic airport lookup by IATA code
- Airport lookup by ICAO code
- Airport lookup by city code
- Airport lookup by country code
- Airport lookup by continent
- Gzipped data for efficient distribution
- Error handling for invalid inputs
