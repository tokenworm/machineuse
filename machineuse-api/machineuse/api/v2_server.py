"""Machineuse v2.0 FastAPI server - Queue-Only Architecture."""

import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Path, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError

from ..core.activity import ActivityMonitor, ActivityType, create_activity_monitor
from ..core.auth import (
    AuthenticationManager,
    InstanceKeyManager,
    RateLimiter,
    SecurityHeaders,
    create_auth_manager,
)
from ..core.config import cors_origins_from_env
from ..core.lifecycle import InstanceLifecycleManager, create_lifecycle_manager
from ..core.snapshots import SnapshotManager, create_snapshot_manager
from ..core.storage import InstanceStatus, StorageProviderFactory
from ..models.v2 import (
    ApiResponse,
    BatchOperationRequest,
    BatchOperationResponse,
    ErrorResponse,
    FilterParams,
    HealthCheckResponse,
    InstanceCreationRequest,
    InstanceCreationResponse,
    InstanceListResponse,
    InstanceStatusResponse,
    PaginationParams,
    RevivalRequest,
    RevivalResponse,
    SnapshotRequest,
    SnapshotResponse,
    SortParams,
    SystemSummary,
    ThresholdUpdate,
    UsageResponse,
    UsageTimeframe,
)
from ..queue.manager import QueueManager, create_queue_manager

# Global components - initialized during startup
storage_provider = None
auth_manager: AuthenticationManager = None
activity_monitor: ActivityMonitor = None
snapshot_manager: SnapshotManager = None
lifecycle_manager: InstanceLifecycleManager = None
queue_manager: QueueManager = None
rate_limiter = RateLimiter()
security = HTTPBearer()


class V2Dependencies:
    """Dependency injection for v2.0 queue-only API."""

    @staticmethod
    async def get_client_ip(x_forwarded_for: Optional[str] = Header(None),
                          x_real_ip: Optional[str] = Header(None)) -> str:
        """Extract client IP address."""
        return x_forwarded_for or x_real_ip or "unknown"

    @staticmethod
    async def check_rate_limit(client_ip: str = Depends(get_client_ip)):
        """Check rate limiting for authentication attempts."""
        if rate_limiter.is_rate_limited(client_ip):
            raise HTTPException(
                status_code=429,
                detail="Too many authentication attempts. Please try again later."
            )

    @staticmethod
    async def authenticate_instance_key(
        credentials: HTTPAuthorizationCredentials = Depends(security),
        client_ip: str = Depends(get_client_ip)
    ) -> Tuple[str, str]:  # Returns (instance_id, instance_key)
        """Authenticate instance key from Bearer token."""
        try:
            instance_key = credentials.credentials

            # Record authentication attempt
            rate_limiter.record_attempt(client_ip)

            # Authenticate
            instance = await auth_manager.authenticate_instance_key(instance_key)

            # Reset rate limit on successful auth
            rate_limiter.reset_attempts(client_ip)

            # Record activity
            await activity_monitor.record_activity(
                instance.instance_id,
                ActivityType.API_ACCESS,
                1.0,
                {"endpoint": "auth", "ip": client_ip}
            )

            return instance.instance_id, instance_key

        except Exception as e:
            raise HTTPException(
                status_code=401,
                detail=f"Invalid instance key: {str(e)}"
            )

    @staticmethod
    async def ensure_queue_available():
        """Ensure queue system is available."""
        if not queue_manager or not queue_manager._running:
            raise HTTPException(
                status_code=503,
                detail="Queue system unavailable. All operations require the task queue."
            )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan and initialize components."""
    global storage_provider, auth_manager, activity_monitor, snapshot_manager, lifecycle_manager, queue_manager

    try:
        # Initialize storage
        database_url = os.getenv("DATABASE_URL", "/var/lib/machineuse/machineuse.db")
        storage_provider = StorageProviderFactory.create_provider("sqlite", database_path=database_url)
        await storage_provider.initialize()

        # Initialize authentication
        secret_key = os.getenv("SECRET_KEY")
        if not secret_key:
            raise ValueError("SECRET_KEY environment variable is required")

        key_manager = InstanceKeyManager(secret_key.encode())
        auth_manager = AuthenticationManager(storage_provider, key_manager)

        # Initialize activity monitoring
        duckdb_path = os.getenv("ANALYTICS_DB_PATH", "/var/lib/machineuse/analytics.db")
        activity_monitor = await create_activity_monitor(storage_provider, duckdb_path)

        # Initialize snapshot management
        snapshots_dir = os.getenv("SNAPSHOTS_DIR", "/var/lib/machineuse/snapshots")
        snapshot_manager = await create_snapshot_manager(storage_provider, snapshots_dir)

        # Initialize lifecycle management
        base_domain = os.getenv("BASE_DOMAIN", "localhost")
        lifecycle_manager = await create_lifecycle_manager(
            storage_provider, key_manager, activity_monitor, snapshot_manager, base_domain
        )

        # Initialize queue manager (MANDATORY)
        worker_id = os.getenv("QUEUE_WORKER_ID", f"machineuse-api-{os.getpid()}")
        discovery_address = os.getenv("QUEUE_DISCOVERY_ADDRESS", "tcp://127.0.0.1:6001")

        queue_manager = await create_queue_manager(
            storage_provider,
            key_manager,
            activity_monitor,
            snapshot_manager,
            lifecycle_manager,
            worker_id,
            discovery_address
        )

        print("✅ Machineuse v2.0 initialized with mandatory queue system")

        yield

    except Exception as e:
        print(f"❌ Failed to initialize Machineuse v2.0: {e}")
        raise

    finally:
        # Cleanup
        try:
            if queue_manager:
                await queue_manager.shutdown()
            if activity_monitor:
                await activity_monitor.close()
            if storage_provider:
                await storage_provider.close()
            print("🔄 Machineuse v2.0 shutdown complete")
        except Exception as e:
            print(f"⚠️ Error during cleanup: {e}")


# Create FastAPI app
app = FastAPI(
    title="Machineuse v2.0 - Queue-Only Architecture",
    description="Browser-as-a-Service platform with mandatory FastQueue task processing",
    version="2.0.0",
    lifespan=lifespan
)

# CORS: same-origin only unless MACHINEUSE_CORS_ORIGINS lists origins. The API
# authenticates with bearer tokens in headers, so credentials are not allowed.
_cors_origins = cors_origins_from_env()
if _cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.middleware("http")
async def add_security_headers(request, call_next):
    """Add security headers to all responses."""
    response = await call_next(request)
    for header, value in SecurityHeaders.get_security_headers().items():
        response.headers[header] = value
    return response


@app.middleware("http")
async def ensure_queue_middleware(request, call_next):
    """Ensure queue is available for all requests."""
    # Skip queue check for health and docs endpoints
    if request.url.path in ["/v2/health", "/docs", "/openapi.json", "/redoc"]:
        return await call_next(request)

    if not queue_manager or not queue_manager._running:
        return HTTPException(
            status_code=503,
            detail="Service unavailable: Queue system is not running"
        ).response()

    return await call_next(request)


# Public endpoints (no authentication required)

@app.post("/v2/instances")
async def create_instance(
    request: InstanceCreationRequest,
    client_ip: str = Depends(V2Dependencies.get_client_ip),
    _: None = Depends(V2Dependencies.ensure_queue_available)
):
    """Create a new browser instance via queue."""
    try:
        # Check rate limiting
        if rate_limiter.is_rate_limited(client_ip):
            raise HTTPException(status_code=429, detail="Rate limit exceeded")

        rate_limiter.record_attempt(client_ip)

        # Queue the instance creation
        task_result = await queue_manager.queue_instance_creation(request)

        # Reset rate limit on success
        rate_limiter.reset_attempts(client_ip)

        if task_result.status == "success":
            return {
                "task_id": task_result.task_id,
                "status": "queued",
                "message": "Instance creation queued successfully",
                "estimated_completion": "30-60 seconds",
                "check_status": f"/v2/tasks/{task_result.task_id}"
            }
        else:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to queue instance creation: {task_result.error}"
            )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create instance: {str(e)}")


@app.get("/v2/health", response_model=HealthCheckResponse)
async def health_check():
    """System health check."""
    try:
        # Check queue system first
        queue_healthy = queue_manager and queue_manager._running

        if not queue_healthy:
            return HealthCheckResponse(
                status="unhealthy",
                instances_count=0,
                running_instances=0,
                can_create_instance=False,
                create_reason="Queue system unavailable",
                system_load={},
                storage_health={"queue_status": "unavailable"}
            )

        # Get system statistics
        stats = await lifecycle_manager.get_system_statistics()

        # Check storage health
        storage_health = await storage_provider.health_check()

        # Get queue statistics
        queue_stats = await queue_manager.get_queue_statistics()

        return HealthCheckResponse(
            status="healthy",
            instances_count=stats["total_instances"],
            running_instances=stats["instance_counts"].get("active", 0),
            can_create_instance=stats["system_load"]["cpu_percent"] < 80,
            create_reason="System resources available" if stats["system_load"]["cpu_percent"] < 80 else "High system load",
            system_load=stats["system_load"],
            storage_health={
                **storage_health,
                "queue_status": "healthy",
                "queue_stats": queue_stats
            }
        )

    except Exception as e:
        return HealthCheckResponse(
            status="unhealthy",
            instances_count=0,
            running_instances=0,
            can_create_instance=False,
            create_reason=f"System error: {str(e)}",
            system_load={},
            storage_health={"error": str(e)}
        )


# Instance-specific endpoints (require authentication)

@app.get("/v2/instances/{instance_id}/status", response_model=InstanceStatusResponse)
async def get_instance_status(
    instance_id: str = Path(...),
    auth_data: Tuple[str, str] = Depends(V2Dependencies.authenticate_instance_key)
):
    """Get instance status (synchronous read operation)."""
    authenticated_instance_id, instance_key = auth_data

    if authenticated_instance_id != instance_id:
        raise HTTPException(status_code=403, detail="Access denied to this instance")

    try:
        instance = await storage_provider.get_instance(instance_id)
        if not instance:
            raise HTTPException(status_code=404, detail="Instance not found")

        # Calculate uptime and idle time
        uptime_minutes = None
        idle_minutes = 0

        if instance.last_activity:
            idle_minutes = int((datetime.now() - instance.last_activity).total_seconds() / 60)

        if instance.status == InstanceStatus.ACTIVE and instance.created_at:
            uptime_minutes = int((datetime.now() - instance.created_at).total_seconds() / 60)

        # Get current resource usage if active
        resources = None
        if instance.status == InstanceStatus.ACTIVE and instance.container_name:
            from ..core.activity import ContainerMonitor
            monitor = ContainerMonitor()
            _, resources = await monitor.is_container_active(instance.container_name, {})

        # Get revival options if dormant
        revival_options = None
        if instance.status == InstanceStatus.DORMANT:
            from ..models.v2 import RevivalOptions
            revival_options = RevivalOptions(
                quick_start=bool(instance.snapshot_path),
                full_restore=True,
                estimated_time_seconds=15 if instance.snapshot_path else 60
            )

        # Create URLs
        from ..models.v2 import InstanceUrls
        urls = InstanceUrls(
            browser=f"http://{instance.subdomain}.{os.getenv('BASE_DOMAIN', 'localhost')}",
            debug=f"http://{instance.subdomain}.{os.getenv('BASE_DOMAIN', 'localhost')}/debug",
            stream=f"http://{instance.subdomain}.{os.getenv('BASE_DOMAIN', 'localhost')}/stream",
            api=f"http://{instance.subdomain}.{os.getenv('BASE_DOMAIN', 'localhost')}/api"
        )

        return InstanceStatusResponse(
            instance_id=instance.instance_id,
            status=instance.status,
            uptime_minutes=uptime_minutes,
            idle_minutes=idle_minutes,
            last_activity=instance.last_activity,
            resources=resources,
            urls=urls,
            config=instance.config,
            revival_options=revival_options,
            revival_count=instance.revival_count
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get instance status: {str(e)}")


@app.post("/v2/instances/{instance_id}/revive")
async def revive_instance(
    instance_id: str = Path(...),
    request: RevivalRequest,
    auth_data: Tuple[str, str] = Depends(V2Dependencies.authenticate_instance_key),
    _: None = Depends(V2Dependencies.ensure_queue_available)
):
    """Revive a dormant instance via queue."""
    authenticated_instance_id, instance_key = auth_data

    if authenticated_instance_id != instance_id:
        raise HTTPException(status_code=403, detail="Access denied to this instance")

    try:
        # Queue the revival (CRITICAL priority)
        task_result = await queue_manager.queue_instance_revival(instance_id, request)

        if task_result.status == "success":
            return {
                "task_id": task_result.task_id,
                "status": "queued",
                "message": "Instance revival queued with critical priority",
                "estimated_completion": "15-60 seconds",
                "check_status": f"/v2/tasks/{task_result.task_id}"
            }
        else:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to queue revival: {task_result.error}"
            )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to revive instance: {str(e)}")


@app.post("/v2/instances/{instance_id}/snapshots")
async def create_snapshot(
    instance_id: str = Path(...),
    request: SnapshotRequest,
    auth_data: Tuple[str, str] = Depends(V2Dependencies.authenticate_instance_key),
    _: None = Depends(V2Dependencies.ensure_queue_available)
):
    """Create a manual snapshot via queue."""
    authenticated_instance_id, instance_key = auth_data

    if authenticated_instance_id != instance_id:
        raise HTTPException(status_code=403, detail="Access denied to this instance")

    try:
        # Queue the snapshot creation
        task_result = await queue_manager.queue_snapshot_creation(instance_id, request)

        if task_result.status == "success":
            return {
                "task_id": task_result.task_id,
                "status": "queued",
                "message": "Snapshot creation queued successfully",
                "estimated_completion": "60-180 seconds",
                "check_status": f"/v2/tasks/{task_result.task_id}"
            }
        else:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to queue snapshot creation: {task_result.error}"
            )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create snapshot: {str(e)}")


@app.delete("/v2/instances/{instance_id}")
async def delete_instance(
    instance_id: str = Path(...),
    auth_data: Tuple[str, str] = Depends(V2Dependencies.authenticate_instance_key),
    _: None = Depends(V2Dependencies.ensure_queue_available)
):
    """Delete an instance via queue."""
    authenticated_instance_id, instance_key = auth_data

    if authenticated_instance_id != instance_id:
        raise HTTPException(status_code=403, detail="Access denied to this instance")

    try:
        # Queue the deletion
        task_result = await queue_manager.queue_instance_deletion(instance_id)

        if task_result.status == "success":
            return {
                "task_id": task_result.task_id,
                "status": "queued",
                "message": "Instance deletion queued successfully",
                "estimated_completion": "30-90 seconds",
                "check_status": f"/v2/tasks/{task_result.task_id}"
            }
        else:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to queue deletion: {task_result.error}"
            )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete instance: {str(e)}")


# Batch operations

@app.post("/v2/batch/operations")
async def batch_operation(
    request: BatchOperationRequest,
    _: None = Depends(V2Dependencies.ensure_queue_available)
):
    """Perform batch operations via queue."""
    try:
        # Queue the batch operation
        task_result = await queue_manager.queue_batch_operation(request)

        if task_result.status == "success":
            return {
                "task_id": task_result.task_id,
                "status": "queued",
                "message": f"Batch {request.operation} queued for {len(request.instance_ids)} instances",
                "estimated_completion": f"{len(request.instance_ids) * 30}-{len(request.instance_ids) * 60} seconds",
                "check_status": f"/v2/tasks/{task_result.task_id}"
            }
        else:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to queue batch operation: {task_result.error}"
            )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to execute batch operation: {str(e)}")


# Queue management endpoints

@app.get("/v2/tasks/{task_id}")
async def get_task_status(task_id: str):
    """Get status of a queued task."""
    try:
        status = await queue_manager.get_task_status(task_id)
        return status or {
            "task_id": task_id,
            "status": "unknown",
            "error": "Task not found or status unavailable"
        }
    except Exception as e:
        return {
            "task_id": task_id,
            "status": "error",
            "error": str(e)
        }


@app.get("/v2/queue/status")
async def get_queue_status():
    """Get queue system status."""
    try:
        if queue_manager:
            stats = await queue_manager.get_queue_statistics()
            return {
                "status": "healthy",
                "message": "Queue system operational",
                "statistics": stats
            }
        else:
            return {
                "status": "unavailable",
                "message": "Queue manager not initialized",
                "error": "Service requires queue system"
            }
    except Exception as e:
        return {
            "status": "error",
            "message": "Queue system error",
            "error": str(e)
        }


# Admin endpoints (synchronous reads only)

@app.get("/v2/admin/instances", response_model=InstanceListResponse)
async def list_all_instances(
    pagination: PaginationParams = Depends(),
    filters: FilterParams = Depends(),
    sort: SortParams = Depends()
):
    """List all instances (admin endpoint - read only)."""
    try:
        # Apply filters
        filter_dict = {}
        if filters.status:
            filter_dict["status"] = filters.status.value
        if filters.created_after:
            filter_dict["created_after"] = filters.created_after
        if filters.created_before:
            filter_dict["created_before"] = filters.created_before

        # Get instances
        instances = await storage_provider.list_instances(
            filters=filter_dict,
            limit=pagination.per_page,
            offset=(pagination.page - 1) * pagination.per_page
        )

        total = await storage_provider.count_instances(filter_dict)

        # Convert to response format
        instance_responses = []
        for instance in instances:
            instance_responses.append(InstanceStatusResponse(
                instance_id=instance.instance_id,
                status=instance.status,
                uptime_minutes=None,
                idle_minutes=0,
                last_activity=instance.last_activity,
                resources=None,
                urls=None,  # Admin view doesn't need URLs
                config=instance.config,
                revival_options=None,
                revival_count=instance.revival_count
            ))

        return InstanceListResponse(
            instances=instance_responses,
            total=total,
            page=pagination.page,
            per_page=pagination.per_page
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list instances: {str(e)}")


@app.get("/v2/admin/system/summary", response_model=SystemSummary)
async def get_system_summary():
    """Get system-wide summary (admin endpoint - read only)."""
    try:
        stats = await lifecycle_manager.get_system_statistics()

        return SystemSummary(
            total_instances=stats["total_instances"],
            active_instances=stats["instance_counts"].get("active", 0),
            dormant_instances=stats["instance_counts"].get("dormant", 0),
            system_load=stats["system_load"],
            efficiency={"storage_efficiency": 0.8, "cpu_efficiency": 0.75}  # Placeholder
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get system summary: {str(e)}")


# Error handlers

@app.exception_handler(ValidationError)
async def validation_exception_handler(request, exc):
    """Handle Pydantic validation errors."""
    return ErrorResponse(
        error="validation_error",
        message="Invalid request data",
        details={"errors": exc.errors()},
        timestamp=datetime.now()
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    """Handle HTTP exceptions."""
    return ErrorResponse(
        error="http_error",
        message=exc.detail,
        details={"status_code": exc.status_code},
        timestamp=datetime.now()
    )


def run_v2_server(host: str = "0.0.0.0", port: int = 8000):
    """Run the v2.0 FastAPI server (queue-only)."""
    import uvicorn
    uvicorn.run("machineuse.api.v2_server:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    run_v2_server()