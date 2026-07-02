"""Machineuse - Container management for isolated browser instances."""

__version__ = "0.1.0"
__author__ = "dotcommoners"
__email__ = "contact@dotcommoners.com"

# Import main classes for easy access
try:
    from .client.manager import ContainerManager
except ImportError:
    ContainerManager = None

# Optional API import (may fail if dependencies not installed)
try:
    from .api.server import app as api_app
except ImportError:
    api_app = None

__all__ = ["ContainerManager", "api_app"]
