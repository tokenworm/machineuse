"""Tests for Machineuse v2.0 API endpoints."""

import pytest
import asyncio
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from httpx import AsyncClient

# Import the app and dependencies
from machineuse.api.v2_server import app
from machineuse.core.storage import StorageProviderFactory, InstanceData, InstanceStatus
from machineuse.core.auth import InstanceKeyManager


@pytest.fixture
async def test_app():
    """Create test app with mocked dependencies."""
    # Mock global components
    with patch('machineuse.api.v2_server.storage_provider') as mock_storage, \
         patch('machineuse.api.v2_server.auth_manager') as mock_auth, \
         patch('machineuse.api.v2_server.activity_monitor') as mock_activity, \
         patch('machineuse.api.v2_server.snapshot_manager') as mock_snapshot, \
         patch('machineuse.api.v2_server.lifecycle_manager') as mock_lifecycle:

        # Setup mock storage
        mock_storage.initialize = AsyncMock()
        mock_storage.close = AsyncMock()
        mock_storage.health_check = AsyncMock(return_value={"status": "healthy"})

        # Setup mock lifecycle manager
        mock_lifecycle.get_system_statistics = AsyncMock(return_value={
            "total_instances": 5,
            "instance_counts": {"active": 3, "dormant": 2},
            "system_load": {"cpu_percent": 45.0, "memory_percent": 60.0, "disk_percent": 30.0}
        })

        # Create test instance data
        test_instance = InstanceData(
            instance_id="test-instance-123",
            instance_key="mkey_test_key_data",
            subdomain="test-sub",
            status=InstanceStatus.ACTIVE,
            created_at=datetime.now(),
            last_activity=datetime.now(),
            container_name="test-container",
            ports={"browser": 8080, "debug": 9222, "api": 8081},
            config={"idle_timeout_minutes": 30, "auto_snapshot": True},
            revival_count=0
        )

        mock_storage.get_instance = AsyncMock(return_value=test_instance)

        # Setup mock auth manager
        mock_auth.authenticate_instance_key = AsyncMock(return_value=test_instance)

        # Setup mock activity monitor
        mock_activity.record_activity = AsyncMock()
        mock_activity.get_instance_activity_summary = AsyncMock(return_value={
            "instance_id": "test-instance-123",
            "resource_usage": {"avg_cpu": 25.0, "avg_memory": 512.0, "total_samples": 100},
            "activity_events": {"api_access": {"count": 10}}
        })

        yield app


class TestPublicEndpoints:
    """Test public API endpoints that don't require authentication."""

    @pytest.mark.asyncio
    async def test_health_check(self, test_app):
        """Test health check endpoint."""
        async with AsyncClient(app=test_app, base_url="http://test") as client:
            response = await client.get("/v2/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "instances_count" in data
        assert "running_instances" in data
        assert "can_create_instance" in data
        assert "system_load" in data

    @pytest.mark.asyncio
    async def test_create_instance(self, test_app):
        """Test instance creation endpoint."""
        with patch('machineuse.api.v2_server.lifecycle_manager') as mock_lifecycle:
            # Mock the create_instance response
            from machineuse.models.v2 import InstanceCreationResponse, InstanceUrls, InstanceConfig

            mock_response = InstanceCreationResponse(
                instance_id="new-instance-456",
                instance_key="mkey_new_instance_key",
                urls=InstanceUrls(
                    browser="http://test-sub.localhost",
                    debug="http://test-sub.localhost/debug",
                    stream="http://test-sub.localhost/stream",
                    api="http://test-sub.localhost/api"
                ),
                status=InstanceStatus.ACTIVE,
                created_at=datetime.now(),
                config=InstanceConfig()
            )

            mock_lifecycle.create_instance = AsyncMock(return_value=mock_response)

            async with AsyncClient(app=test_app, base_url="http://test") as client:
                response = await client.post("/v2/instances", json={
                    "config": {
                        "idle_timeout_minutes": 45,
                        "auto_snapshot": True
                    }
                })

            assert response.status_code == 200
            data = response.json()
            assert data["instance_id"] == "new-instance-456"
            assert data["instance_key"].startswith("mkey_")
            assert data["status"] == "active"
            assert "urls" in data

    @pytest.mark.asyncio
    async def test_create_instance_validation_error(self, test_app):
        """Test instance creation with invalid data."""
        async with AsyncClient(app=test_app, base_url="http://test") as client:
            response = await client.post("/v2/instances", json={
                "config": {
                    "idle_timeout_minutes": -5,  # Invalid: negative value
                    "auto_snapshot": "not_a_boolean"  # Invalid: wrong type
                }
            })

        assert response.status_code == 422  # Validation error


class TestAuthenticatedEndpoints:
    """Test endpoints that require instance key authentication."""

    @pytest.fixture
    def auth_headers(self):
        """Create auth headers for testing."""
        return {"Authorization": "Bearer mkey_test_key_data"}

    @pytest.mark.asyncio
    async def test_get_instance_status(self, test_app, auth_headers):
        """Test getting instance status."""
        async with AsyncClient(app=test_app, base_url="http://test") as client:
            response = await client.get(
                "/v2/instances/test-instance-123/status",
                headers=auth_headers
            )

        assert response.status_code == 200
        data = response.json()
        assert data["instance_id"] == "test-instance-123"
        assert data["status"] == "active"
        assert "urls" in data
        assert "config" in data

    @pytest.mark.asyncio
    async def test_get_instance_status_unauthorized(self, test_app):
        """Test getting instance status without authentication."""
        async with AsyncClient(app=test_app, base_url="http://test") as client:
            response = await client.get("/v2/instances/test-instance-123/status")

        assert response.status_code == 403  # No Authorization header

    @pytest.mark.asyncio
    async def test_get_instance_status_wrong_instance(self, test_app, auth_headers):
        """Test accessing different instance with auth key."""
        async with AsyncClient(app=test_app, base_url="http://test") as client:
            response = await client.get(
                "/v2/instances/different-instance-456/status",
                headers=auth_headers
            )

        assert response.status_code == 403  # Wrong instance

    @pytest.mark.asyncio
    async def test_revive_instance(self, test_app, auth_headers):
        """Test instance revival."""
        with patch('machineuse.api.v2_server.lifecycle_manager') as mock_lifecycle:
            from machineuse.models.v2 import RevivalResponse, InstanceUrls

            mock_response = RevivalResponse(
                instance_id="test-instance-123",
                status=InstanceStatus.REVIVING,
                estimated_seconds=30,
                urls=InstanceUrls(
                    browser="http://test-sub.localhost",
                    debug="http://test-sub.localhost/debug",
                    stream="http://test-sub.localhost/stream",
                    api="http://test-sub.localhost/api"
                ),
                revival_id="rev_abc123"
            )

            mock_lifecycle.revive_instance = AsyncMock(return_value=mock_response)

            async with AsyncClient(app=test_app, base_url="http://test") as client:
                response = await client.post(
                    "/v2/instances/test-instance-123/revive",
                    headers=auth_headers,
                    json={
                        "method": "quick_start",
                        "wait_for_ready": False
                    }
                )

            assert response.status_code == 200
            data = response.json()
            assert data["instance_id"] == "test-instance-123"
            assert data["status"] == "reviving"
            assert data["estimated_seconds"] == 30

    @pytest.mark.asyncio
    async def test_create_snapshot(self, test_app, auth_headers):
        """Test manual snapshot creation."""
        with patch('machineuse.api.v2_server.snapshot_manager') as mock_snapshot:
            from machineuse.models.v2 import SnapshotResponse

            mock_response = SnapshotResponse(
                snapshot_id="snap_test_123",
                instance_id="test-instance-123",
                snapshot_type="manual",
                created_at=datetime.now(),
                size_bytes=1024000,
                file_path="/snapshots/snap_test_123.tar.gz"
            )

            mock_snapshot.create_manual_snapshot = AsyncMock(return_value=mock_response)

            async with AsyncClient(app=test_app, base_url="http://test") as client:
                response = await client.post(
                    "/v2/instances/test-instance-123/snapshots",
                    headers=auth_headers,
                    json={
                        "snapshot_type": "manual",
                        "description": "Test snapshot",
                        "compress": True
                    }
                )

            assert response.status_code == 200
            data = response.json()
            assert data["snapshot_id"] == "snap_test_123"
            assert data["instance_id"] == "test-instance-123"
            assert data["size_bytes"] == 1024000

    @pytest.mark.asyncio
    async def test_get_instance_usage(self, test_app, auth_headers):
        """Test getting instance usage analytics."""
        async with AsyncClient(app=test_app, base_url="http://test") as client:
            response = await client.get(
                "/v2/instances/test-instance-123/usage?hours=24",
                headers=auth_headers
            )

        assert response.status_code == 200
        data = response.json()
        assert data["instance_id"] == "test-instance-123"
        assert "period" in data
        assert "summary" in data
        assert "timeseries" in data

    @pytest.mark.asyncio
    async def test_delete_instance(self, test_app, auth_headers):
        """Test instance deletion."""
        with patch('machineuse.api.v2_server.lifecycle_manager') as mock_lifecycle:
            mock_lifecycle.delete_instance = AsyncMock(return_value=True)

            async with AsyncClient(app=test_app, base_url="http://test") as client:
                response = await client.delete(
                    "/v2/instances/test-instance-123",
                    headers=auth_headers
                )

            assert response.status_code == 200
            data = response.json()
            assert data["message"] == "Instance deleted successfully"


class TestAdminEndpoints:
    """Test admin endpoints (would need additional auth in production)."""

    @pytest.mark.asyncio
    async def test_list_all_instances(self, test_app):
        """Test listing all instances (admin endpoint)."""
        with patch('machineuse.api.v2_server.storage_provider') as mock_storage:
            mock_instances = [
                InstanceData(
                    instance_id=f"admin-test-{i}",
                    instance_key=f"key-{i}",
                    subdomain=f"sub-{i}",
                    status=InstanceStatus.ACTIVE,
                    created_at=datetime.now(),
                    config={"idle_timeout_minutes": 30},
                    revival_count=0
                ) for i in range(3)
            ]

            mock_storage.list_instances = AsyncMock(return_value=mock_instances)
            mock_storage.count_instances = AsyncMock(return_value=3)

            async with AsyncClient(app=test_app, base_url="http://test") as client:
                response = await client.get("/v2/admin/instances")

            assert response.status_code == 200
            data = response.json()
            assert data["total"] == 3
            assert len(data["instances"]) == 3
            assert data["page"] == 1
            assert data["per_page"] == 20

    @pytest.mark.asyncio
    async def test_list_instances_with_pagination(self, test_app):
        """Test listing instances with pagination."""
        with patch('machineuse.api.v2_server.storage_provider') as mock_storage:
            mock_storage.list_instances = AsyncMock(return_value=[])
            mock_storage.count_instances = AsyncMock(return_value=50)

            async with AsyncClient(app=test_app, base_url="http://test") as client:
                response = await client.get("/v2/admin/instances?page=2&per_page=10")

            assert response.status_code == 200
            data = response.json()
            assert data["page"] == 2
            assert data["per_page"] == 10
            assert data["total"] == 50

    @pytest.mark.asyncio
    async def test_get_system_summary(self, test_app):
        """Test getting system summary."""
        async with AsyncClient(app=test_app, base_url="http://test") as client:
            response = await client.get("/v2/admin/system/summary")

        assert response.status_code == 200
        data = response.json()
        assert data["total_instances"] == 5
        assert data["active_instances"] == 3
        assert data["dormant_instances"] == 2
        assert "system_load" in data
        assert "efficiency" in data


class TestErrorHandling:
    """Test error handling and edge cases."""

    @pytest.mark.asyncio
    async def test_instance_not_found(self, test_app):
        """Test handling of non-existent instance."""
        with patch('machineuse.api.v2_server.storage_provider') as mock_storage:
            mock_storage.get_instance = AsyncMock(return_value=None)

            async with AsyncClient(app=test_app, base_url="http://test") as client:
                response = await client.get(
                    "/v2/instances/nonexistent/status",
                    headers={"Authorization": "Bearer mkey_test_key"}
                )

            assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_invalid_authentication(self, test_app):
        """Test handling of invalid authentication."""
        with patch('machineuse.api.v2_server.auth_manager') as mock_auth:
            mock_auth.authenticate_instance_key = AsyncMock(
                side_effect=Exception("Invalid key")
            )

            async with AsyncClient(app=test_app, base_url="http://test") as client:
                response = await client.get(
                    "/v2/instances/test-instance/status",
                    headers={"Authorization": "Bearer invalid_key"}
                )

            assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_rate_limiting(self, test_app):
        """Test rate limiting functionality."""
        with patch('machineuse.api.v2_server.rate_limiter') as mock_rate_limiter:
            mock_rate_limiter.is_rate_limited = MagicMock(return_value=True)

            async with AsyncClient(app=test_app, base_url="http://test") as client:
                response = await client.post("/v2/instances", json={
                    "config": {"idle_timeout_minutes": 30}
                })

            assert response.status_code == 429

    @pytest.mark.asyncio
    async def test_server_error_handling(self, test_app):
        """Test handling of server errors."""
        with patch('machineuse.api.v2_server.lifecycle_manager') as mock_lifecycle:
            mock_lifecycle.get_system_statistics = AsyncMock(
                side_effect=Exception("Database connection failed")
            )

            async with AsyncClient(app=test_app, base_url="http://test") as client:
                response = await client.get("/v2/health")

            # Should still return a response but with unhealthy status
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "unhealthy"


class TestSecurityHeaders:
    """Test security headers and CORS."""

    @pytest.mark.asyncio
    async def test_security_headers_present(self, test_app):
        """Test that security headers are added to responses."""
        async with AsyncClient(app=test_app, base_url="http://test") as client:
            response = await client.get("/v2/health")

        # Check for security headers
        assert "X-Content-Type-Options" in response.headers
        assert "X-Frame-Options" in response.headers
        assert "X-XSS-Protection" in response.headers
        assert "Strict-Transport-Security" in response.headers

        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"

    @pytest.mark.asyncio
    async def test_cors_headers(self, test_app):
        """Test CORS headers are present."""
        async with AsyncClient(app=test_app, base_url="http://test") as client:
            response = await client.options("/v2/health")

        # CORS headers should be present
        assert "access-control-allow-origin" in response.headers


if __name__ == "__main__":
    pytest.main([__file__, "-v"])