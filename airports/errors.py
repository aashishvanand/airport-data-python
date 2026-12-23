"""Errors raised by the library.

Every class extends ``ValueError``, so ``except ValueError`` keeps working.
"""

from typing import Iterable, List


class AirportDataError(ValueError):
    """Base class of the library's errors. ``code`` stays the same when messages are reworded."""

    code = 'AIRPORT_DATA_ERROR'


class ValidationError(AirportDataError):
    """An argument has the wrong type or format, or is out of range."""

    code = 'INVALID_ARGUMENT'


class AirportNotFoundError(AirportDataError):
    """No airport matches the code, country or continent that was asked for."""

    code = 'AIRPORT_NOT_FOUND'

    def __init__(self, message: str, codes: Iterable[str] = ()):
        super().__init__(message)
        #: The codes that did not match.
        self.codes: List[str] = list(codes)
