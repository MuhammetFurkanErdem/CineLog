"""Centralized FastAPI dependencies package."""
from dependencies.auth import (
    bearer_scheme,
    get_current_user,
    get_current_user_id,
    get_optional_current_user_id,
)

__all__ = [
    "bearer_scheme",
    "get_current_user",
    "get_current_user_id",
    "get_optional_current_user_id",
]
