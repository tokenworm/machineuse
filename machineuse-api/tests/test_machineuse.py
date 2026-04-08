"""Test suite for machineuse package."""

import pytest
from machineuse import __version__


def test_version():
    """Test that the version is defined."""
    assert __version__ == "0.1.0"