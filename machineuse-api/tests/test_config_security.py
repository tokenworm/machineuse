"""Session secret handling and CORS defaults in the configuration."""

import json
import os
import stat

import pytest

from machineuse.core.config import (
    APIConfig,
    MachineUseConfig,
    cors_origins_from_env,
    parse_cors_origins,
)


def test_session_secret_is_not_written_to_config(tmp_path):
    config = MachineUseConfig()
    config.api.session_secret = "super-secret-value"
    path = tmp_path / "config.json"
    config.to_file(path)

    text = path.read_text()
    assert "super-secret-value" not in text
    assert "session_secret" not in json.loads(text)["api"]


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_config_file_is_private(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{}")
    os.chmod(path, 0o644)
    MachineUseConfig().to_file(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_session_secret_from_env(monkeypatch):
    monkeypatch.setenv("MACHINEUSE_SESSION_SECRET", "from-env")
    assert APIConfig(session_secret="legacy").resolve_session_secret() == "from-env"
    assert MachineUseConfig.from_env().api.resolve_session_secret() == "from-env"


def test_session_secret_from_file(tmp_path, monkeypatch):
    monkeypatch.delenv("MACHINEUSE_SESSION_SECRET", raising=False)
    secret_file = tmp_path / "secret"
    secret_file.write_text("from-file\n")
    os.chmod(secret_file, 0o600)
    api = APIConfig(session_secret_file=str(secret_file))
    assert api.resolve_session_secret() == "from-file"


def test_session_secret_file_round_trips_by_path(tmp_path, monkeypatch):
    monkeypatch.delenv("MACHINEUSE_SESSION_SECRET", raising=False)
    secret_file = tmp_path / "secret"
    secret_file.write_text("abc")
    config = MachineUseConfig()
    config.api.session_secret_file = str(secret_file)
    path = tmp_path / "config.json"
    config.to_file(path)
    loaded = MachineUseConfig.from_file(path)
    assert loaded.api.session_secret_file == str(secret_file)
    assert loaded.api.resolve_session_secret() == "abc"


def test_legacy_session_secret_still_loads(tmp_path, monkeypatch):
    monkeypatch.delenv("MACHINEUSE_SESSION_SECRET", raising=False)
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"api": {"session_secret": "old"}}))
    assert MachineUseConfig.from_file(path).api.resolve_session_secret() == "old"


def test_cors_defaults_to_same_origin(monkeypatch):
    monkeypatch.delenv("MACHINEUSE_CORS_ORIGINS", raising=False)
    assert APIConfig().cors_origins == []
    assert cors_origins_from_env() == []
    assert MachineUseConfig.from_env().api.cors_origins == []


def test_cors_origins_explicit_list(monkeypatch):
    assert parse_cors_origins("https://a.example, *, https://b.example") == [
        "https://a.example",
        "https://b.example",
    ]
    assert parse_cors_origins("*") == []
    monkeypatch.setenv("MACHINEUSE_CORS_ORIGINS", "https://app.example")
    assert cors_origins_from_env() == ["https://app.example"]
