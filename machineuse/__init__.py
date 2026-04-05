"""Machineuse - Container management for isolated browser instances."""

__version__ = "0.1.0"
__author__ = "Dipankar Sarkar"
__email__ = "me@dipankar.name"

# Import main classes for easy access
from .client.manager import ContainerManager
from .api.server import app as api_app

__all__ = ["ContainerManager", "api_app"]