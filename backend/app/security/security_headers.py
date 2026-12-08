"""HTTP security headers and Content Security Policy middleware."""

from flask import Flask, current_app, request


def build_content_security_policy(cors_origins: list[str] | None = None) -> str:
    """Build a strict CSP compatible with the React + Vite frontend and Google Fonts."""
    connect_sources = ["'self'"]
    for origin in cors_origins or []:
        cleaned = origin.strip().rstrip("/")
        if cleaned and cleaned != "*" and cleaned not in connect_sources:
            connect_sources.append(cleaned)

    directives = [
        "default-src 'self'",
        "base-uri 'self'",
        "object-src 'none'",
        "frame-ancestors 'none'",
        "form-action 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com data:",
        "img-src 'self' data: blob:",
        "frame-src 'self' blob:",
        f"connect-src {' '.join(connect_sources)}",
    ]
    return "; ".join(directives)


def register_security_headers(app: Flask) -> None:
    """Attach defensive HTTP security headers to every Flask response."""

    @app.after_request
    def _apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=()",
        )
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-site")

        if "Content-Security-Policy" not in response.headers:
            response.headers["Content-Security-Policy"] = build_content_security_policy(
                current_app.config.get("CORS_ORIGINS", [])
            )

        if request.path.startswith("/api/"):
            response.headers.setdefault(
                "Cache-Control",
                "no-store, no-cache, must-revalidate, max-age=0",
            )
            response.headers.setdefault("Pragma", "no-cache")

        if request.is_secure or (
            current_app.config.get("SESSION_COOKIE_SECURE")
            and not current_app.debug
            and not current_app.testing
        ):
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )

        return response


__all__ = ["build_content_security_policy", "register_security_headers"]
