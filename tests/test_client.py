"""Test suite for the client library."""

import pytest
import requests
from unittest.mock import patch, MagicMock
from machineuse.client.manager import ContainerManager, ContainerInstance


@pytest.fixture
def client_manager():
    """Create a ContainerManager client for testing."""
    return ContainerManager(base_url="http://localhost:8000")


@pytest.fixture
def sample_response_data():
    """Sample response data for API calls."""
    return {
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
    }


class TestContainerManager:
    """Test the ContainerManager client."""

    def test_init_default_url(self):
        """Test initialization with default URL."""
        client = ContainerManager()
        assert client.base_url == "http://localhost:8000"

    def test_init_custom_url(self):
        """Test initialization with custom URL."""
        client = ContainerManager("http://example.com:9000")
        assert client.base_url == "http://example.com:9000"

    def test_init_url_stripping(self):
        """Test URL trailing slash removal."""
        client = ContainerManager("http://example.com:9000/")
        assert client.base_url == "http://example.com:9000"


class TestCreateInstance:
    """Test instance creation via client."""

    @patch('requests.post')
    def test_create_instance_success(self, mock_post, client_manager, sample_response_data):
        """Test successful instance creation."""
        mock_response = MagicMock()
        mock_response.json.return_value = sample_response_data
        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response

        instance = client_manager.create_instance()

        assert isinstance(instance, ContainerInstance)
        assert instance.id == "test123"
        assert instance.status == "running"
        assert instance.debug_port == 9222
        mock_post.assert_called_once_with("http://localhost:8000/instances")

    @patch('requests.post')
    def test_create_instance_http_error(self, mock_post, client_manager):
        """Test instance creation with HTTP error."""
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = requests.HTTPError("500 Server Error")
        mock_post.return_value = mock_response

        with pytest.raises(requests.HTTPError):
            client_manager.create_instance()


class TestListInstances:
    """Test instance listing via client."""

    @patch('requests.get')
    def test_list_instances_success(self, mock_get, client_manager, sample_response_data):
        """Test successful instance listing."""
        mock_response = MagicMock()
        mock_response.json.return_value = [sample_response_data]
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        instances = client_manager.list_instances()

        assert len(instances) == 1
        assert isinstance(instances[0], ContainerInstance)
        assert instances[0].id == "test123"
        mock_get.assert_called_once_with("http://localhost:8000/instances")

    @patch('requests.get')
    def test_list_instances_empty(self, mock_get, client_manager):
        """Test listing when no instances exist."""
        mock_response = MagicMock()
        mock_response.json.return_value = []
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        instances = client_manager.list_instances()

        assert len(instances) == 0
        assert isinstance(instances, list)

    @patch('requests.get')
    def test_list_instances_http_error(self, mock_get, client_manager):
        """Test instance listing with HTTP error."""
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = requests.HTTPError("404 Not Found")
        mock_get.return_value = mock_response

        with pytest.raises(requests.HTTPError):
            client_manager.list_instances()


class TestGetInstance:
    """Test getting specific instance via client."""

    @patch('requests.get')
    def test_get_instance_success(self, mock_get, client_manager, sample_response_data):
        """Test successful instance retrieval."""
        mock_response = MagicMock()
        mock_response.json.return_value = sample_response_data
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        instance = client_manager.get_instance("test123")

        assert isinstance(instance, ContainerInstance)
        assert instance.id == "test123"
        assert instance.status == "running"
        mock_get.assert_called_once_with("http://localhost:8000/instances/test123")

    @patch('requests.get')
    def test_get_instance_not_found(self, mock_get, client_manager):
        """Test getting non-existent instance."""
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = requests.HTTPError("404 Not Found")
        mock_get.return_value = mock_response

        with pytest.raises(requests.HTTPError):
            client_manager.get_instance("nonexistent")


class TestDeleteInstance:
    """Test instance deletion via client."""

    @patch('requests.delete')
    def test_delete_instance_success(self, mock_delete, client_manager):
        """Test successful instance deletion."""
        mock_response = MagicMock()
        mock_response.json.return_value = {"message": "Instance deleted successfully"}
        mock_response.raise_for_status.return_value = None
        mock_delete.return_value = mock_response

        result = client_manager.delete_instance("test123")

        assert result["message"] == "Instance deleted successfully"
        mock_delete.assert_called_once_with("http://localhost:8000/instances/test123")

    @patch('requests.delete')
    def test_delete_instance_not_found(self, mock_delete, client_manager):
        """Test deleting non-existent instance."""
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = requests.HTTPError("404 Not Found")
        mock_delete.return_value = mock_response

        with pytest.raises(requests.HTTPError):
            client_manager.delete_instance("nonexistent")


class TestHealthCheck:
    """Test health check via client."""

    @patch('requests.get')
    def test_health_check_success(self, mock_get, client_manager):
        """Test successful health check."""
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "status": "healthy",
            "instances_count": 2,
            "running_instances": 1
        }
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        result = client_manager.health_check()

        assert result["status"] == "healthy"
        assert result["instances_count"] == 2
        assert result["running_instances"] == 1
        mock_get.assert_called_once_with("http://localhost:8000/health")

    @patch('requests.get')
    def test_health_check_failure(self, mock_get, client_manager):
        """Test health check with service down."""
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = requests.ConnectionError("Connection refused")
        mock_get.return_value = mock_response

        with pytest.raises(requests.ConnectionError):
            client_manager.health_check()


class TestContainerInstance:
    """Test the ContainerInstance dataclass."""

    def test_container_instance_creation(self, sample_response_data):
        """Test creating a ContainerInstance from data."""
        instance = ContainerInstance(**sample_response_data)

        assert instance.id == "test123"
        assert instance.name == "wayland-chromium-test123"
        assert instance.subdomain == "testdom1"
        assert instance.debug_port == 9222
        assert instance.stream_port == 5000
        assert instance.http_port == 8080
        assert instance.status == "running"
        assert instance.pid == 12345
        assert instance.cpu_percent == 2.5
        assert instance.memory_mb == 256.0

    def test_container_instance_defaults(self):
        """Test ContainerInstance with minimal data."""
        minimal_data = {
            "id": "test123",
            "name": "test-name",
            "subdomain": "test-sub",
            "debug_port": 9222,
            "stream_port": 5000,
            "http_port": 8080,
            "created_at": "2025-09-22T10:30:00",
            "status": "running"
        }

        instance = ContainerInstance(**minimal_data)

        assert instance.pid is None
        assert instance.cpu_percent == 0.0
        assert instance.memory_mb == 0.0