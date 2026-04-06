"""Test suite for the API server."""

import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient
import json
from datetime import datetime

from machineuse.api.server import app, manager, ContainerInstance


@pytest.fixture
def client():
    """Create a test client for the FastAPI app."""
    return TestClient(app)


@pytest.fixture
def sample_instance():
    """Create a sample container instance for testing."""
    return ContainerInstance(
        id="test123",
        name="wayland-chromium-test123",
        subdomain="testdom1",
        debug_port=9222,
        stream_port=5000,
        http_port=8080,
        created_at=datetime.now(),
        status="running",
        pid=12345,
        cpu_percent=2.5,
        memory_mb=256.0
    )


class TestHealthEndpoint:
    """Test the health check endpoint."""

    def test_health_check_empty(self, client):
        """Test health check with no instances."""
        manager.instances = {}
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["instances_count"] == 0
        assert data["running_instances"] == 0

    def test_health_check_with_instances(self, client, sample_instance):
        """Test health check with running instances."""
        manager.instances = {"test123": sample_instance}
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["instances_count"] == 1
        assert data["running_instances"] == 1


class TestInstancesEndpoint:
    """Test the instances endpoints."""

    def test_list_instances_empty(self, client):
        """Test listing instances when none exist."""
        manager.instances = {}
        response = client.get("/instances")
        assert response.status_code == 200
        assert response.json() == []

    def test_list_instances_with_data(self, client, sample_instance):
        """Test listing instances with data."""
        manager.instances = {"test123": sample_instance}
        response = client.get("/instances")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == "test123"
        assert data[0]["status"] == "running"

    def test_get_instance_not_found(self, client):
        """Test getting a non-existent instance."""
        manager.instances = {}
        response = client.get("/instances/nonexistent")
        assert response.status_code == 404
        assert "Instance not found" in response.json()["detail"]

    def test_get_instance_success(self, client, sample_instance):
        """Test getting an existing instance."""
        manager.instances = {"test123": sample_instance}
        response = client.get("/instances/test123")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == "test123"
        assert data["status"] == "running"


class TestCreateInstance:
    """Test instance creation."""

    @patch('machineuse.api.server.manager.create_nginx_config')
    @patch('machineuse.api.server.manager.start_container')
    @patch('machineuse.api.server.manager.save_instances')
    def test_create_instance_success(self, mock_save, mock_start, mock_nginx, client):
        """Test successful instance creation."""
        mock_nginx.return_value = AsyncMock()
        mock_start.return_value = AsyncMock()
        mock_save.return_value = AsyncMock()

        # Mock the start_container to set the instance status
        async def mock_start_container(instance):
            instance.status = "running"
            instance.pid = 12345
            return MagicMock()

        mock_start.side_effect = mock_start_container

        manager.instances = {}
        response = client.post("/instances")
        assert response.status_code == 200

        data = response.json()
        assert "id" in data
        assert data["status"] == "running"
        assert data["debug_port"] >= 9222
        assert data["stream_port"] >= 5000
        assert data["http_port"] >= 8080
        assert len(data["subdomain"]) == 8

    @patch('machineuse.api.server.manager.create_nginx_config')
    @patch('machineuse.api.server.manager.save_instances')
    def test_create_instance_nginx_failure(self, mock_save, mock_nginx, client):
        """Test instance creation with nginx configuration failure."""
        mock_nginx.side_effect = Exception("Nginx config failed")
        mock_save.return_value = AsyncMock()

        manager.instances = {}
        response = client.post("/instances")
        assert response.status_code == 500
        assert "Failed to create instance" in response.json()["detail"]


class TestDeleteInstance:
    """Test instance deletion."""

    @patch('subprocess.run')
    @patch('pathlib.Path.exists')
    @patch('pathlib.Path.unlink')
    @patch('machineuse.api.server.manager.save_instances')
    def test_delete_instance_success(self, mock_save, mock_unlink, mock_exists, mock_subprocess, client, sample_instance):
        """Test successful instance deletion."""
        mock_exists.return_value = True
        mock_save.return_value = AsyncMock()

        manager.instances = {"test123": sample_instance}
        response = client.delete("/instances/test123")
        assert response.status_code == 200
        assert "Instance deleted successfully" in response.json()["message"]
        assert "test123" not in manager.instances

    def test_delete_instance_not_found(self, client):
        """Test deleting a non-existent instance."""
        manager.instances = {}
        response = client.delete("/instances/nonexistent")
        assert response.status_code == 404
        assert "Instance not found" in response.json()["detail"]

    @patch('subprocess.run')
    @patch('machineuse.api.server.manager.save_instances')
    def test_delete_instance_failure(self, mock_save, mock_subprocess, client, sample_instance):
        """Test instance deletion failure."""
        mock_subprocess.side_effect = Exception("Failed to stop container")
        mock_save.return_value = AsyncMock()

        manager.instances = {"test123": sample_instance}
        response = client.delete("/instances/test123")
        assert response.status_code == 500
        assert "Failed to delete instance" in response.json()["detail"]


class TestInstanceManager:
    """Test the InstanceManager class."""

    def test_generate_subdomain(self):
        """Test subdomain generation."""
        subdomain = manager.generate_subdomain()
        assert len(subdomain) == 8
        assert subdomain.isalnum()
        assert subdomain.islower()

    def test_get_available_ports_empty(self):
        """Test port allocation with no existing instances."""
        manager.instances = {}
        debug_port, stream_port, http_port = manager.get_available_ports()
        assert debug_port == 9222
        assert stream_port == 5000
        assert http_port == 8080

    def test_get_available_ports_with_existing(self, sample_instance):
        """Test port allocation with existing instances."""
        manager.instances = {"test123": sample_instance}
        debug_port, stream_port, http_port = manager.get_available_ports()
        assert debug_port == 9223  # Next available
        assert stream_port == 5001  # Next available
        assert http_port == 8081   # Next available

    @pytest.mark.asyncio
    @patch('aiofiles.open')
    @patch('pathlib.Path.exists')
    async def test_load_instances(self, mock_exists, mock_open):
        """Test loading instances from file."""
        mock_exists.return_value = True
        mock_file = AsyncMock()
        mock_file.read.return_value = json.dumps([{
            "id": "test123",
            "name": "wayland-chromium-test123",
            "subdomain": "testdom1",
            "debug_port": 9222,
            "stream_port": 5000,
            "http_port": 8080,
            "created_at": "2025-09-22T10:30:00",
            "status": "running",
            "pid": 12345,
            "cpu_percent": 2.5,
            "memory_mb": 256.0
        }])
        mock_open.return_value.__aenter__.return_value = mock_file

        await manager.load_instances()
        assert "test123" in manager.instances
        assert manager.instances["test123"].status == "running"

    @pytest.mark.asyncio
    @patch('aiofiles.open')
    @patch('pathlib.Path.mkdir')
    async def test_save_instances(self, mock_mkdir, mock_open, sample_instance):
        """Test saving instances to file."""
        mock_file = AsyncMock()
        mock_open.return_value.__aenter__.return_value = mock_file

        manager.instances = {"test123": sample_instance}
        await manager.save_instances()

        # Verify file was written
        mock_file.write.assert_called_once()
        written_data = mock_file.write.call_args[0][0]
        data = json.loads(written_data)
        assert len(data) == 1
        assert data[0]["id"] == "test123"