"""Pydantic models for Machineuse v2.0 API."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, validator

from ..core.storage import InstanceStatus


class InstanceConfig(BaseModel):
    """Configuration for creating a new instance."""

    idle_timeout_minutes: int = Field(
        default=30, ge=5, le=1440, description="Idle timeout in minutes"
    )
    auto_snapshot: bool = Field(default=True, description="Enable automatic snapshotting")
    browser_config: Optional[Dict[str, Any]] = Field(
        default=None, description="Browser-specific configuration"
    )
    container_config: Optional[Dict[str, Any]] = Field(
        default=None, description="Container resource limits"
    )
    tags: Optional[Dict[str, str]] = Field(
        default=None, description="Instance tags for organization"
    )

    @validator("tags")
    def validate_tags(cls, v):
        if v is not None:
            if len(v) > 10:
                raise ValueError("Maximum 10 tags allowed")
            for key, value in v.items():
                if len(key) > 50 or len(value) > 100:
                    raise ValueError("Tag key max 50 chars, value max 100 chars")
        return v


class InstanceCreationRequest(BaseModel):
    """Request model for creating instances."""

    config: InstanceConfig = Field(default_factory=InstanceConfig)
    template_id: Optional[str] = Field(default="default", description="Instance template to use")


class InstanceUrls(BaseModel):
    """URLs for accessing instance services."""

    browser: str = Field(description="Main browser interface URL")
    debug: str = Field(description="Debug/DevTools interface URL")
    stream: str = Field(description="Video stream URL")
    api: str = Field(description="Instance-specific API URL")


class ResourceUsage(BaseModel):
    """Current resource usage for an instance."""

    cpu_percent: float = Field(description="CPU usage percentage")
    memory_mb: float = Field(description="Memory usage in MB")
    disk_mb: float = Field(description="Disk usage in MB")
    network_active: bool = Field(description="Network activity detected")


class RevivalOptions(BaseModel):
    """Options for reviving a dormant instance."""

    quick_start: bool = Field(description="Quick start from snapshot available")
    full_restore: bool = Field(description="Full restore option available")
    estimated_time_seconds: int = Field(description="Estimated revival time")


class InstanceCreationResponse(BaseModel):
    """Response model for instance creation."""

    instance_id: str = Field(description="Unique instance identifier")
    instance_key: str = Field(description="Authentication key for this instance")
    urls: InstanceUrls = Field(description="Access URLs for the instance")
    status: InstanceStatus = Field(description="Current instance status")
    created_at: datetime = Field(description="Instance creation timestamp")
    config: InstanceConfig = Field(description="Instance configuration")


class InstanceStatusResponse(BaseModel):
    """Response model for instance status."""

    instance_id: str = Field(description="Instance identifier")
    status: InstanceStatus = Field(description="Current status")
    uptime_minutes: Optional[int] = Field(description="Minutes since instance became active")
    idle_minutes: int = Field(description="Minutes since last activity")
    last_activity: Optional[datetime] = Field(description="Last activity timestamp")
    resources: Optional[ResourceUsage] = Field(description="Current resource usage")
    urls: InstanceUrls = Field(description="Access URLs")
    config: InstanceConfig = Field(description="Instance configuration")
    revival_options: Optional[RevivalOptions] = Field(description="Revival options if dormant")
    revival_count: int = Field(default=0, description="Number of times instance has been revived")


class RevivalMethod(str, Enum):
    """Revival method enumeration."""

    QUICK_START = "quick_start"
    FULL_RESTORE = "full_restore"


class RevivalRequest(BaseModel):
    """Request model for instance revival."""

    method: RevivalMethod = Field(default=RevivalMethod.QUICK_START)
    wait_for_ready: bool = Field(default=False, description="Wait for instance to be fully ready")


class RevivalResponse(BaseModel):
    """Response model for instance revival."""

    instance_id: str = Field(description="Instance identifier")
    status: InstanceStatus = Field(description="Current status")
    estimated_seconds: int = Field(description="Estimated time to completion")
    urls: InstanceUrls = Field(description="Access URLs (ready when status becomes active)")
    revival_id: str = Field(description="Revival operation identifier")


class SnapshotRequest(BaseModel):
    """Request model for manual snapshot creation."""

    snapshot_type: str = Field(default="manual", description="Type of snapshot")
    description: Optional[str] = Field(description="Description of the snapshot")
    compress: bool = Field(default=True, description="Enable compression")


class SnapshotResponse(BaseModel):
    """Response model for snapshot creation."""

    snapshot_id: str = Field(description="Snapshot identifier")
    instance_id: str = Field(description="Instance identifier")
    snapshot_type: str = Field(description="Type of snapshot")
    created_at: datetime = Field(description="Snapshot creation time")
    size_bytes: int = Field(description="Snapshot size in bytes")
    file_path: str = Field(description="Snapshot file path")


class UsageTimeframe(BaseModel):
    """Time frame for usage queries."""

    from_time: datetime = Field(description="Start time")
    to_time: datetime = Field(description="End time")


class UsageSummary(BaseModel):
    """Usage summary for an instance."""

    total_active_minutes: int = Field(description="Total active time in minutes")
    total_idle_minutes: int = Field(description="Total idle time in minutes")
    cpu_average: float = Field(description="Average CPU usage percentage")
    memory_average_mb: float = Field(description="Average memory usage in MB")
    network_gb: float = Field(description="Total network usage in GB")
    revivals: int = Field(description="Number of revivals in period")


class UsageDataPoint(BaseModel):
    """Single usage data point."""

    timestamp: datetime = Field(description="Data point timestamp")
    cpu_percent: float = Field(description="CPU usage percentage")
    memory_mb: float = Field(description="Memory usage in MB")
    activity: str = Field(description="Activity status")  # active, idle, dormant


class UsageResponse(BaseModel):
    """Response model for usage data."""

    instance_id: str = Field(description="Instance identifier")
    period: UsageTimeframe = Field(description="Time period covered")
    summary: UsageSummary = Field(description="Usage summary")
    timeseries: List[UsageDataPoint] = Field(description="Time series data points")


class SystemSummary(BaseModel):
    """System-wide summary statistics."""

    total_instances: int = Field(description="Total number of instances")
    active_instances: int = Field(description="Currently active instances")
    dormant_instances: int = Field(description="Currently dormant instances")
    system_load: Dict[str, float] = Field(description="System load metrics")
    efficiency: Dict[str, float] = Field(description="Resource efficiency metrics")


class InstanceListResponse(BaseModel):
    """Response model for listing instances."""

    instances: List[InstanceStatusResponse] = Field(description="List of instances")
    total: int = Field(description="Total number of instances")
    page: int = Field(description="Current page number")
    per_page: int = Field(description="Items per page")


class ThresholdUpdate(BaseModel):
    """Request model for updating scaling thresholds."""

    cpu_max: Optional[float] = Field(None, ge=0, le=100, description="Maximum CPU percentage")
    memory_max: Optional[float] = Field(None, ge=0, le=100, description="Maximum memory percentage")
    load_avg_max: Optional[float] = Field(None, ge=0, description="Maximum load average")
    cpu_min: Optional[float] = Field(None, ge=0, le=100, description="Minimum CPU percentage")
    memory_min: Optional[float] = Field(None, ge=0, le=100, description="Minimum memory percentage")
    load_avg_min: Optional[float] = Field(None, ge=0, description="Minimum load average")


class ErrorResponse(BaseModel):
    """Standard error response model."""

    error: str = Field(description="Error type")
    message: str = Field(description="Error message")
    details: Optional[Dict[str, Any]] = Field(description="Additional error details")
    timestamp: datetime = Field(default_factory=datetime.now)


class ActivityEvent(BaseModel):
    """Activity event for tracking."""

    event_type: str = Field(description="Type of activity")
    timestamp: datetime = Field(default_factory=datetime.now)
    details: Optional[Dict[str, Any]] = Field(description="Event details")
    session_id: Optional[str] = Field(description="Session identifier")


class ScalingDecision(BaseModel):
    """Scaling decision information."""

    decision: str = Field(description="Scaling decision")
    reason: str = Field(description="Reason for decision")
    current_instances: int = Field(description="Current instance count")
    recommended_action: Optional[str] = Field(description="Recommended action")
    timestamp: datetime = Field(default_factory=datetime.now)


class HealthCheckResponse(BaseModel):
    """Health check response model."""

    status: str = Field(description="Overall health status")
    instances_count: int = Field(description="Total instances")
    running_instances: int = Field(description="Running instances")
    can_create_instance: bool = Field(description="Can create new instance")
    create_reason: str = Field(description="Reason for create capability")
    system_load: Dict[str, Any] = Field(description="System load information")
    storage_health: Dict[str, Any] = Field(description="Storage provider health")


class SessionInfo(BaseModel):
    """Session information model."""

    session_id: str = Field(description="Session identifier")
    created_at: datetime = Field(description="Session creation time")
    last_seen: datetime = Field(description="Last activity time")
    ip_address: Optional[str] = Field(description="Client IP address")
    user_agent: Optional[str] = Field(description="Client user agent")
    active: bool = Field(description="Session active status")


class InstanceTemplate(BaseModel):
    """Instance template model."""

    template_id: str = Field(description="Template identifier")
    name: str = Field(description="Template name")
    description: str = Field(description="Template description")
    config: InstanceConfig = Field(description="Default configuration")
    created_at: datetime = Field(description="Template creation time")
    is_default: bool = Field(default=False, description="Default template flag")


# Validation helpers
class PaginationParams(BaseModel):
    """Pagination parameters."""

    page: int = Field(default=1, ge=1, description="Page number")
    per_page: int = Field(default=20, ge=1, le=100, description="Items per page")


class FilterParams(BaseModel):
    """Common filter parameters."""

    status: Optional[InstanceStatus] = Field(description="Filter by status")
    created_after: Optional[datetime] = Field(description="Filter by creation date")
    created_before: Optional[datetime] = Field(description="Filter by creation date")
    tags: Optional[Dict[str, str]] = Field(description="Filter by tags")


class SortParams(BaseModel):
    """Sorting parameters."""

    sort_by: str = Field(default="created_at", description="Field to sort by")
    sort_order: str = Field(default="desc", description="Sort order (asc/desc)")

    @validator("sort_order")
    def validate_sort_order(cls, v):
        if v not in ["asc", "desc"]:
            raise ValueError("Sort order must be 'asc' or 'desc'")
        return v


# Request/Response wrapper models
class ApiResponse(BaseModel):
    """Generic API response wrapper."""

    success: bool = Field(description="Request success status")
    data: Optional[Any] = Field(description="Response data")
    error: Optional[ErrorResponse] = Field(description="Error information")
    meta: Optional[Dict[str, Any]] = Field(description="Response metadata")


class BatchOperationRequest(BaseModel):
    """Request model for batch operations."""

    instance_ids: List[str] = Field(description="List of instance IDs")
    operation: str = Field(description="Operation to perform")
    parameters: Optional[Dict[str, Any]] = Field(description="Operation parameters")


class BatchOperationResponse(BaseModel):
    """Response model for batch operations."""

    total: int = Field(description="Total operations attempted")
    successful: int = Field(description="Successful operations")
    failed: int = Field(description="Failed operations")
    results: List[Dict[str, Any]] = Field(description="Individual operation results")


# Webhook models for future integration
class WebhookEvent(BaseModel):
    """Webhook event model."""

    event_type: str = Field(description="Event type")
    instance_id: str = Field(description="Instance identifier")
    timestamp: datetime = Field(default_factory=datetime.now)
    data: Dict[str, Any] = Field(description="Event data")


class WebhookSubscription(BaseModel):
    """Webhook subscription model."""

    url: str = Field(description="Webhook URL")
    events: List[str] = Field(description="Event types to subscribe to")
    secret: Optional[str] = Field(description="Webhook secret for verification")
    active: bool = Field(default=True, description="Subscription active status")
