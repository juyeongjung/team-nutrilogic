"""
Data models for request and response payloads.

This subpackage defines Pydantic models used to validate and
serialize data exchanged through the API. Currently it exposes a
single request model (:class:`ChatRequest`) for the chat endpoints.
"""

from .request_models import ChatRequest  # noqa: F401  # re-export for convenience
