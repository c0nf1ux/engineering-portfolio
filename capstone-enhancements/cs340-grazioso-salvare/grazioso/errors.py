"""Errors raised by the package, so callers can tell failures apart from empty results."""


class ShelterError(Exception):
    """Base class for every error this package raises."""


class ConfigError(ShelterError):
    """A required setting is missing or unusable."""


class InvalidInputError(ShelterError):
    """A query, document or file was rejected before it reached the database."""


class DatabaseOperationError(ShelterError):
    """The database could not complete an operation."""
