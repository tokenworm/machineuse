"""Regression tests for PostgreSQL configuration validation."""

from pathlib import Path

import pytest

from machineuse.core.config import AnalyticsBackend, MachineUseConfig, StorageBackend


@pytest.fixture
def config(tmp_path: Path) -> MachineUseConfig:
    """Use temporary paths so validation never creates system directories."""
    config = MachineUseConfig(data_dir=str(tmp_path / "data"))
    config.containers.base_path = str(tmp_path / "containers")
    return config


@pytest.mark.parametrize("dsn", ["postgres://u@h/db", "postgresql://u@h/db"])
def test_postgres_schemes_are_accepted(config: MachineUseConfig, dsn: str) -> None:
    config.storage.backend = StorageBackend.POSTGRESQL
    config.analytics.backend = AnalyticsBackend.POSTGRESQL
    config.storage.connection_string = dsn
    config.analytics.connection_string = dsn

    assert config.validate() == []


@pytest.mark.parametrize("dsn", [":memory:", "mysql://u@h/db"])
def test_invalid_storage_dsn(config: MachineUseConfig, dsn: str) -> None:
    config.storage.backend = StorageBackend.POSTGRESQL
    config.storage.connection_string = dsn

    assert config.validate() == ["PostgreSQL backend requires valid connection string"]


@pytest.mark.parametrize("dsn", [":memory:", "mysql://u@h/db"])
def test_invalid_analytics_dsn(config: MachineUseConfig, dsn: str) -> None:
    config.analytics.backend = AnalyticsBackend.POSTGRESQL
    config.analytics.connection_string = dsn

    assert config.validate() == [
        "PostgreSQL analytics backend requires valid connection string"
    ]


def test_non_postgres_backends_keep_existing_behavior(config: MachineUseConfig) -> None:
    assert config.validate() == []
