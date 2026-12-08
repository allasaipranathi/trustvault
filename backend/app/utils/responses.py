"""Standardized JSON API response helpers for TRUSTVAULT endpoints."""

from typing import Any

from flask import Response, jsonify


def success_response(
    message: str,
    data: Any = None,
    status_code: int = 200,
) -> tuple[Response, int]:
    """Return a consistent JSON success envelope."""
    payload: dict[str, Any] = {
        "status": "success",
        "message": message,
    }
    if data is not None:
        payload["data"] = data
    return jsonify(payload), status_code


def error_response(
    message: str,
    status_code: int = 400,
    code: str | None = None,
    errors: Any = None,
) -> tuple[Response, int]:
    """Return a consistent JSON error envelope without exposing internal details."""
    payload: dict[str, Any] = {
        "status": "error",
        "message": message,
    }
    if code:
        payload["code"] = code
    if errors is not None:
        payload["errors"] = errors
    return jsonify(payload), status_code
