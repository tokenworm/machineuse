"""Storage providers for Machineuse v2.0."""

from ..core.storage import StorageProviderFactory
from .sqlite_provider import SQLiteStorageProvider

# Register available providers
StorageProviderFactory.register_provider("sqlite", SQLiteStorageProvider)

__all__ = ["SQLiteStorageProvider", "StorageProviderFactory"]
