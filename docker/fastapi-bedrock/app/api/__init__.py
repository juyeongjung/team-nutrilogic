"""
API routing package.

This subpackage groups together all API route definitions and
registers them with FastAPI. See :mod:`app.api.endpoints` for the
specific endpoint implementations.
"""

from .endpoints import router  # noqa: F401  # re-export the router for app.main
