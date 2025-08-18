"""
Service-layer abstractions.

This package contains modules that provide access to external
resources (like databases or APIs) as well as conversation state
management. These services are designed to be imported by the API
layer to perform the underlying business logic.
"""

from .db import (
    get_db_connection,
    get_all_nutrients,
    get_all_symptom_names_and_ids,
    get_products_by_symptoms,
    get_nutrient_descriptions_by_names,
    get_products_by_nutrient_names,
)
from .claude import invoke_claude
from .redis_client import (
    get_chat_context,
    set_chat_context,
    clear_chat_context,
)

__all__ = [
    "get_db_connection",
    "get_all_nutrients",
    "get_all_symptom_names_and_ids",
    "get_products_by_symptoms",
    "get_nutrient_descriptions_by_names",
    "get_products_by_nutrient_names",
    "invoke_claude",
    "get_chat_context",
    "set_chat_context",
    "clear_chat_context",
]
