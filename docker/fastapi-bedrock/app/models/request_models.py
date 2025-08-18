"""
Pydantic request models for API endpoints.

Each model defined here represents the shape of data expected by the API
handlers. Pydantic handles validation and serialization automatically. As
additional endpoints are added, corresponding models should be created or
extended as appropriate.
"""

from pydantic import BaseModel


class ChatRequest(BaseModel):
    """Simple request model containing a single chat message.

    Attributes
    ----------
    message: str
    # Optional identifier for the user or session.  When provided, this value
    # will be used as the key for storing and retrieving chat context from
    # Redis.  If omitted, a default value will be used.  This allows clients
    # to maintain separate conversations for different users or sessions.
    user_id: str | None = None
        The raw text of the user's message. Trailing and leading whitespace
        should be stripped by the handler before further processing.
    """

    message: str
