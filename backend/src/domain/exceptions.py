"""Pure domain exception hierarchy (framework and cloud agnostic)."""

from __future__ import annotations


class DomainError(Exception):
    """Base class for all business domain errors."""


class DomainValidationError(DomainError):
    """Raised when business or economic invariants are violated."""


class ProductNotFoundError(DomainError):
    """Raised when a requested bakery product does not exist in the catalog."""


class DecisionNotFoundError(DomainError):
    """Raised when a persisted decision ID cannot be located."""


class DecisionAlreadyClosedError(DomainError):
    """Raised when attempting to record actual sales on an already closed decision."""


class InferenceUnavailableError(DomainError):
    """Raised when demand quantile inference fails or returns invalid data."""
