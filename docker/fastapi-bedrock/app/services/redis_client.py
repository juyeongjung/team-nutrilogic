"""
Redis client utilities for managing conversation context.

This module encapsulates interaction with Redis to persist short‑lived
conversation state between requests.  If the ``redis`` package is not
available at runtime or connection parameters are missing, a simple
in‑memory fallback implementation is provided to ensure the application
remains functional for testing and development.

The implementation is adapted from a more robust reference example.  It
adds support for TTL (time‑to‑live) handling in the fallback store,
optional batch operations via a pipeline, and convenience helpers for
updating and retrieving individual keys within a stored context.  Logging
is used throughout to aid in diagnosing configuration or runtime issues.
"""

import json
import logging
import os
import time
from typing import Any, Dict, List, Optional, Tuple

try:
    # Attempt to import the redis client library.  This is the only required
    # dependency for connecting to a Redis server.  Additional optional
    # classes such as Retry and ExponentialBackoff may not exist in older
    # versions of the redis package.  We treat their absence as non-fatal.
    import redis  # type: ignore[import]
    REDIS_AVAILABLE = True
    # Try to import retry/backoff helpers.  If unavailable, fall back to None.
    try:
        from redis.retry import Retry  # type: ignore[attr-defined]
        from redis.backoff import ExponentialBackoff  # type: ignore[attr-defined]
    except Exception:
        Retry = None  # type: ignore[assignment]
        ExponentialBackoff = None  # type: ignore[assignment]
except ModuleNotFoundError:
    redis = None  # type: ignore[assignment]
    REDIS_AVAILABLE = False
    Retry = None  # type: ignore[assignment]
    ExponentialBackoff = None  # type: ignore[assignment]

try:
    from dotenv import load_dotenv  # type: ignore[import]
except ModuleNotFoundError:
    # Provide a no‑op fallback when python‑dotenv is not installed.
    def load_dotenv(*args, **kwargs):  # type: ignore[return‑type]
        return False


# Configure a module‑level logger.
logger = logging.getLogger(__name__)

# Load environment variables from a .env file if present.  This allows
# developers to configure Redis credentials locally without embedding
# secrets into source code.
load_dotenv()


class _DummyRedis:
    """A very simple in‑memory fallback when the redis package is unavailable.

    The fallback store maintains a dictionary of key/value pairs with
    associated expiration timestamps.  When the maximum number of keys
    is exceeded, the least recently set key is evicted.  A fake pipeline
    implementation is also provided so that code written for Redis can
    operate transparently in this mode.
    """

    def __init__(self, max_size: int = 1000) -> None:
        self._store: Dict[str, Tuple[str, float]] = {}
        self._max_size = max_size
        logger.info("Running in in‑memory Redis fallback mode")

    def setex(self, key: str, ttl: int, value: str) -> None:
        """Store a value with a TTL.

        The TTL is expressed in seconds.  When the store exceeds ``max_size``
        entries, the oldest entry is evicted (LRU behaviour).  Expired
        entries are lazily removed when accessed.
        """
        # Evict the oldest item if we exceed the maximum size.
        if len(self._store) >= self._max_size:
            oldest_key = min(self._store.keys(), key=lambda k: self._store[k][1])
            del self._store[oldest_key]
        expire_time = time.time() + ttl
        self._store[key] = (value, expire_time)

    def get(self, key: str) -> Optional[str]:
        """Retrieve a value by key, returning None if not present or expired."""
        entry = self._store.get(key)
        if not entry:
            return None
        value, expire_time = entry
        if time.time() > expire_time:
            # Remove expired entry and return None
            del self._store[key]
            return None
        return value

    def delete(self, key: str) -> None:
        """Remove a key from the store if present."""
        self._store.pop(key, None)

    def ping(self) -> bool:
        """Always return True to simulate a live Redis connection."""
        return True

    def pipeline(self) -> "_DummyPipeline":  # type: ignore[return‑type]
        """Return a new pipeline instance for batch operations."""
        return _DummyPipeline(self)

    def info(self) -> Dict[str, Any]:
        """Return minimal statistics about the in‑memory store."""
        return {
            "connected_clients": 1,
            "used_memory_human": f"{len(self._store)} items",
            "keyspace_hits": 0,
            "keyspace_misses": 0,
            "mode": "fallback",
        }


class _DummyPipeline:
    """A simple pipeline for the dummy in‑memory Redis implementation."""

    def __init__(self, client: _DummyRedis) -> None:
        self._client = client
        self._commands: List[Tuple[str, str, int, str]] = []

    def setex(self, key: str, ttl: int, value: str) -> "_DummyPipeline":  # type: ignore[return‑type]
        self._commands.append(("setex", key, ttl, value))
        return self

    def execute(self) -> None:
        for cmd, key, ttl, value in self._commands:
            if cmd == "setex":
                self._client.setex(key, ttl, value)
        self._commands.clear()


def validate_redis_config() -> bool:
    """Check whether the environment is properly configured for Redis."""
    if not REDIS_AVAILABLE:
        logger.warning("redis package is not installed; falling back to in‑memory store")
        return False
    # Require at least the host to be set when using a real Redis server.
    if not os.getenv("REDIS_HOST"):
        logger.warning("REDIS_HOST is not configured; using fallback store")
        return False
    return True


def create_redis_client():
    """Initialise a Redis client or fallback store based on configuration."""
    if not validate_redis_config():
        return _DummyRedis()
    try:
        # Build keyword arguments for the Redis client.  Some parameters such
        # as ``retry_on_error`` and ``retry`` are only available when the
        # corresponding helper classes could be imported.  Passing None to
        # these parameters is not allowed, so we include them conditionally.
        kwargs = {
            "host": os.getenv("REDIS_HOST", "localhost"),
            "port": int(os.getenv("REDIS_PORT", 6379)),
            "db": int(os.getenv("REDIS_DB", 0)),
            "password": os.getenv("REDIS_PASSWORD"),
            "decode_responses": True,
            "socket_connect_timeout": 5,
            "socket_timeout": 5,
            "health_check_interval": 30,
        }
        # Configure retry behaviour when supported.  ``Retry`` and
        # ``ExponentialBackoff`` are optional imports; include them only if
        # both are defined.  ``retry_on_error`` always refers to Connection
        # and Timeout errors.
        if Retry is not None and ExponentialBackoff is not None:
            kwargs["retry_on_error"] = [redis.ConnectionError, redis.TimeoutError]
            kwargs["retry"] = Retry(ExponentialBackoff(), retries=3)
        client = redis.Redis(**kwargs)
        # Verify connectivity
        client.ping()
        logger.info("Connected to Redis successfully")
        return client
    except Exception as e:
        logger.error(f"Redis connection failed: {e}; using fallback store")
        return _DummyRedis()


# Initialise a global client at import time.  Modules importing this file
# will use the same client instance.
redis_client = create_redis_client()


def get_redis_client():
    """Return the current Redis client, reconnecting if necessary."""
    global redis_client
    try:
        # Ensure the client is still responsive; in fallback mode, ping always returns True.
        if hasattr(redis_client, 'ping'):
            redis_client.ping()
        return redis_client
    except Exception as exc:
        logger.warning(f"Redis ping failed: {exc}; switching to fallback store")
        redis_client = _DummyRedis()
        return redis_client


def set_chat_context(user_id: str, context: Dict[str, Any], ttl: int = 180) -> bool:
    """Store conversation context for a user with an optional time‑to‑live.

    Args:
        user_id: Unique identifier for the user.
        context: Arbitrary JSON‑serialisable context data.
        ttl: Expiration time in seconds (default 3 minutes).

    Returns:
        bool: True if the operation succeeded, False otherwise.
    """
    try:
        key = f"chat_context:{user_id}"
        client = get_redis_client()
        serialized_context = json.dumps(context, default=str, ensure_ascii=False)
        client.setex(key, ttl, serialized_context)
        logger.debug(f"Saved chat context for {user_id}")
        return True
    except Exception as e:
        logger.error(f"Failed to save chat context for {user_id}: {e}")
        return False


def get_chat_context(user_id: str) -> Dict[str, Any]:
    """Retrieve conversation context for a given user ID.

    Returns an empty dictionary when no context exists, the stored data
    cannot be parsed as JSON, or an error occurs.
    """
    try:
        key = f"chat_context:{user_id}"
        client = get_redis_client()
        data = client.get(key)
        if not data:
            return {}
        try:
            context = json.loads(data)
            logger.debug(f"Loaded chat context for {user_id}")
            return context
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse chat context for {user_id}: {e}; clearing context")
            clear_chat_context(user_id)
            return {}
    except Exception as e:
        logger.error(f"Error retrieving chat context for {user_id}: {e}")
        return {}


def clear_chat_context(user_id: str) -> bool:
    """Delete conversation context for the specified user ID.

    Returns True on success, False otherwise.
    """
    try:
        key = f"chat_context:{user_id}"
        client = get_redis_client()
        client.delete(key)
        logger.debug(f"Cleared chat context for {user_id}")
        return True
    except Exception as e:
        logger.error(f"Failed to clear chat context for {user_id}: {e}")
        return False


# Additional convenience functions for batch operations and key updates.  These
# helpers mirror the behaviour of the reference implementation and can be
# utilised by API endpoints as needed.

def set_multiple_contexts(contexts: Dict[str, Dict[str, Any]], ttl: int = 180) -> int:
    """Store multiple user contexts in a single operation.

    Args:
        contexts: A mapping from user_id to context data.
        ttl: Expiration time in seconds for all entries.

    Returns:
        int: The number of contexts successfully saved.
    """
    if not contexts:
        return 0
    try:
        client = get_redis_client()
        # Use pipeline when available (real Redis or dummy pipeline) to perform batch writes.
        pipe = client.pipeline()
        for user_id, ctx in contexts.items():
            key = f"chat_context:{user_id}"
            serialized = json.dumps(ctx, default=str, ensure_ascii=False)
            pipe.setex(key, ttl, serialized)
        pipe.execute()
        logger.info(f"Batch saved {len(contexts)} chat contexts")
        return len(contexts)
    except Exception as e:
        logger.error(f"Batch save failed: {e}; falling back to individual writes")
        success = 0
        for uid, ctx in contexts.items():
            if set_chat_context(uid, ctx, ttl):
                success += 1
        return success


def get_multiple_contexts(user_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    """Retrieve multiple user contexts in a single call.

    Args:
        user_ids: List of user identifiers.

    Returns:
        Dict[str, Dict[str, Any]]: Mapping from user_id to context data.
    """
    result: Dict[str, Dict[str, Any]] = {}
    for user_id in user_ids:
        ctx = get_chat_context(user_id)
        if ctx:
            result[user_id] = ctx
    return result


def update_chat_context(user_id: str, updates: Dict[str, Any], ttl: int = 180) -> bool:
    """Merge updates into an existing context, creating it if necessary."""
    ctx = get_chat_context(user_id)
    ctx.update(updates)
    return set_chat_context(user_id, ctx, ttl)


def get_context_value(user_id: str, key: str, default: Any = None) -> Any:
    """Convenience accessor to retrieve a specific value from a user's context."""
    ctx = get_chat_context(user_id)
    return ctx.get(key, default)


def set_context_value(user_id: str, key: str, value: Any, ttl: int = 180) -> bool:
    """Set a single key/value in a user's context, preserving other data."""
    return update_chat_context(user_id, {key: value}, ttl)


def get_redis_stats() -> Dict[str, Any]:
    """Return basic statistics about the current Redis client."""
    try:
        client = get_redis_client()
        info = client.info() if hasattr(client, 'info') else {}
        return {
            "status": "connected" if REDIS_AVAILABLE and not isinstance(client, _DummyRedis) else "fallback",
            "connected_clients": info.get("connected_clients", 1),
            "used_memory_human": info.get("used_memory_human", "N/A"),
            "keyspace_hits": info.get("keyspace_hits", 0),
            "keyspace_misses": info.get("keyspace_misses", 0),
            "mode": info.get("mode", "redis" if REDIS_AVAILABLE and not isinstance(client, _DummyRedis) else "fallback"),
        }
    except Exception as e:
        logger.error(f"Failed to retrieve Redis stats: {e}")
        return {"status": "error", "error": str(e)}


def health_check() -> bool:
    """Return True if the Redis client is responsive (fallback is considered healthy)."""
    try:
        client = get_redis_client()
        return client.ping()
    except Exception:
        return False