"""Validation and small request helpers used by all API modules."""
from __future__ import annotations

import re
from datetime import date, datetime

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ValidationError(Exception):
    """Raised when client input is invalid; rendered as HTTP 400."""


def require_json() -> dict:
    from flask import request

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ValidationError("Send a JSON object in the request body.")
    return payload


def clean_text(value, field: str, *, required: bool = False, max_len: int = 5000) -> str | None:
    if value is None:
        if required:
            raise ValidationError(f"{field} is required.")
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be text.")
    value = value.strip()
    if required and not value:
        raise ValidationError(f"{field} is required.")
    if len(value) > max_len:
        raise ValidationError(f"{field} must be at most {max_len} characters.")
    return value


def parse_int(value, field: str, *, required: bool = False, minimum: int | None = None,
              maximum: int | None = None) -> int | None:
    if value in (None, ""):
        if required:
            raise ValidationError(f"{field} is required.")
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field} must be a whole number.") from None
    if minimum is not None and parsed < minimum:
        raise ValidationError(f"{field} must be at least {minimum}.")
    if maximum is not None and parsed > maximum:
        raise ValidationError(f"{field} must be at most {maximum}.")
    return parsed


def parse_float(value, field: str, *, required: bool = False, minimum: float | None = None,
                maximum: float | None = None) -> float | None:
    if value in (None, ""):
        if required:
            raise ValidationError(f"{field} is required.")
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field} must be a number.") from None
    if minimum is not None and parsed < minimum:
        raise ValidationError(f"{field} must be at least {minimum}.")
    if maximum is not None and parsed > maximum:
        raise ValidationError(f"{field} must be at most {maximum}.")
    return parsed


def parse_date(value, field: str, *, required: bool = False) -> date | None:
    if value in (None, ""):
        if required:
            raise ValidationError(f"{field} is required.")
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except ValueError:
        raise ValidationError(f"{field} must use the YYYY-MM-DD format.") from None


def one_of(value, options, field: str, *, required: bool = False, default=None):
    if value in (None, ""):
        if required:
            raise ValidationError(f"{field} is required.")
        return default
    if value not in options:
        raise ValidationError(f"{field} must be one of: {', '.join(sorted(options))}.")
    return value


def validate_email(value) -> str:
    email = (clean_text(value, "Email", required=True, max_len=190) or "").lower()
    if not EMAIL_RE.match(email):
        raise ValidationError("Enter a valid email address.")
    return email


def validate_password(value) -> str:
    password = clean_text(value, "Password", required=True, max_len=200) or ""
    if len(password) < 8:
        raise ValidationError("Password must be at least 8 characters.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValidationError("Password must contain at least one letter and one number.")
    return password


def parse_sort(value: str | None, allowed: dict[str, tuple[str, str]], default: str) -> tuple[str, str]:
    """Map a client sort key to a trusted SQL column + direction.

    `allowed` contains SQL fragments defined in code, never client input.
    Prefixing the key with "-" flips the default direction.
    """
    key = value or default
    direction = None
    if key.startswith("-"):
        direction = "DESC"
        key = key[1:]
    elif key.startswith("+"):
        direction = "ASC"
        key = key[1:]
    if key not in allowed:
        raise ValidationError("Unknown sort option.")
    column, default_direction = allowed[key]
    return column, direction or default_direction
