"""Pytest configuration and shared fixtures."""

import pytest
import asyncio
from unittest.mock import patch
from datetime import datetime

# Configure asyncio for testing - using pytest-asyncio event_loop_policy


@pytest.fixture(autouse=True)
def reset_manager():
    """Reset the manager state before each test."""
    from machineuse.api.server import manager
    manager.instances = {}


@pytest.fixture
def mock_subprocess():
    """Mock subprocess operations."""
    with patch('subprocess.run') as mock_run:
        mock_run.return_value.returncode = 0
        yield mock_run


@pytest.fixture
def mock_filesystem():
    """Mock filesystem operations."""
    with patch('pathlib.Path.exists') as mock_exists, \
         patch('pathlib.Path.mkdir') as mock_mkdir, \
         patch('pathlib.Path.unlink') as mock_unlink:

        mock_exists.return_value = True
        yield {
            'exists': mock_exists,
            'mkdir': mock_mkdir,
            'unlink': mock_unlink
        }


@pytest.fixture
def sample_instance_data():
    """Sample instance data for testing."""
    return {
        "id": "test123abc456",
        "name": "wayland-chromium-test123abc456",
        "subdomain": "testdom1",
        "debug_port": 9222,
        "stream_port": 5000,
        "http_port": 8080,
        "created_at": datetime.now(),
        "status": "running",
        "pid": 12345,
        "cpu_percent": 2.5,
        "memory_mb": 256.0
    }


@pytest.fixture
def sample_health_data():
    """Sample health check data."""
    return {
        "status": "healthy",
        "instances_count": 2,
        "running_instances": 1
    }


# Pytest configuration
pytest_plugins = []


def pytest_configure(config):
    """Configure pytest with custom markers."""
    config.addinivalue_line(
        "markers", "integration: marks tests as integration tests (may require system resources)"
    )
    config.addinivalue_line(
        "markers", "slow: marks tests as slow running"
    )
    config.addinivalue_line(
        "markers", "requires_root: marks tests that require root privileges"
    )


def pytest_collection_modifyitems(config, items):
    """Modify test collection to add markers based on test names."""
    for item in items:
        # Mark integration tests
        if "integration" in item.nodeid.lower():
            item.add_marker(pytest.mark.integration)

        # Mark slow tests
        if "slow" in item.nodeid.lower() or "load" in item.nodeid.lower():
            item.add_marker(pytest.mark.slow)

        # Mark tests requiring root
        if "root" in item.nodeid.lower() or "container" in item.nodeid.lower():
            if not any(mark.name == "requires_root" for mark in item.iter_markers()):
                item.add_marker(pytest.mark.requires_root)