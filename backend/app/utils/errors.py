"""Centralized Flask HTTP and unhandled exception handlers."""

from flask import Flask
from werkzeug.exceptions import HTTPException

from app.utils.responses import error_response


def register_error_handlers(app: Flask) -> None:
    """Register JSON error handlers so API routes never leak HTML tracebacks."""

    @app.errorhandler(400)
    def handle_bad_request(error: HTTPException):
        return error_response(
            message=error.description or "Bad request",
            status_code=400,
            code="BAD_REQUEST",
        )

    @app.errorhandler(404)
    def handle_not_found(_error: HTTPException):
        return error_response(
            message="Requested endpoint was not found",
            status_code=404,
            code="NOT_FOUND",
        )

    @app.errorhandler(405)
    def handle_method_not_allowed(_error: HTTPException):
        return error_response(
            message="HTTP method not allowed for this endpoint",
            status_code=405,
            code="METHOD_NOT_ALLOWED",
        )

    @app.errorhandler(413)
    def handle_payload_too_large(_error: HTTPException):
        return error_response(
            message="Uploaded file exceeds the maximum allowed size limit of 10 MiB.",
            status_code=413,
            code="FILE_TOO_LARGE",
        )

    @app.errorhandler(HTTPException)
    def handle_http_exception(error: HTTPException):
        return error_response(
            message=error.description or "Request error",
            status_code=error.code or 500,
            code="HTTP_ERROR",
        )

    @app.errorhandler(Exception)
    def handle_unexpected_exception(error: Exception):
        app.logger.exception("Unhandled backend exception: %s", error)
        return error_response(
            message="An internal server error occurred",
            status_code=500,
            code="INTERNAL_SERVER_ERROR",
        )
