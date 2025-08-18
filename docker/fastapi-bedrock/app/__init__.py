"""
Initialize the ``app`` package.

This package contains all of the modules needed for the FastAPI
application, organized into subpackages for API routing, data models,
services (e.g., database access, external integrations) and
utility functions. Importing this module sets up the package
namespace so that other modules can refer to ``app`` as a proper
package.
"""

# Re-export commonly used symbols at the package level for convenience.

from .models import ChatRequest  # noqa: F401  # re-export for convenience
