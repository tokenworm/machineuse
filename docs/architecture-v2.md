# Machineuse Architecture v2.0

## Overview

Machineuse v2.0 provides a complete browser-as-a-service platform with intelligent lifecycle management, key-based access control, and dual storage architecture for operational and analytics data.

## Core Concepts

### Instance Lifecycle

```
Create → Active → Idle Detection → Snapshot/Shutdown → Dormant → Revival → Active
```

1. **Active**: Instance running and accessible
2. **Idle**: No activity detected for X minutes
3. **Dormant**: Instance stopped/snapshotted to save resources
4. **Revival**: User-triggered restoration from dormant state

### Access Control

Each instance is secured with:
- **Instance Key**: Unique authentication token for API access
- **Access URLs**: Set of endpoints for different services
- **Session Management**: Activity tracking for idle detection

## User Experience Flow

### 1. Instance Creation

```bash
# User creates instance
POST /instances
{
  "config": {
    "idle_timeout_minutes": 30,
    "auto_snapshot": true,
    "browser_options": {...}
  }
}

# Response includes access credentials
{
  "instance_id": "inst_abc123",
  "instance_key": "key_xyz789",
  "urls": {
    "browser": "https://abc123.browseruse.com/",
    "debug": "https://abc123.browseruse.com/debug/",
    "stream": "https://abc123.browseruse.com/stream",
    "api": "https://abc123.browseruse.com/api/"
  },
  "status": "creating",
  "created_at": "2025-09-22T10:30:00Z"
}
```

### 2. Instance Access

```bash
# Access browser interface
curl -H "Authorization: Bearer key_xyz789" \
  https://abc123.browseruse.com/

# Get instance status
curl -H "Authorization: Bearer key_xyz789" \
  https://api.browseruse.com/instances/inst_abc123/status

{
  "instance_id": "inst_abc123",
  "status": "active",
  "last_activity": "2025-09-22T10:45:00Z",
  "idle_minutes": 2,
  "idle_threshold": 30,
  "urls": {...},
  "resources": {
    "cpu_percent": 15.2,
    "memory_mb": 512,
    "disk_mb": 1024
  }
}
```

### 3. Idle Detection & Management

```bash
# Status after idle period
GET /instances/inst_abc123/status

{
  "instance_id": "inst_abc123",
  "status": "dormant",
  "dormant_since": "2025-09-22T11:15:00Z",
  "idle_minutes": 45,
  "snapshot_available": true,
  "revival_options": {
    "quick_start": true,
    "estimated_time_seconds": 15
  }
}
```

### 4. Instance Revival

```bash
# User requests revival
POST /instances/inst_abc123/revive
Authorization: Bearer key_xyz789

{
  "method": "quick_start"  # or "full_restore"
}

# Response
{
  "instance_id": "inst_abc123",
  "status": "reviving",
  "estimated_completion": "2025-09-22T11:30:15Z",
  "urls": {...}  # Same URLs, ready when status becomes "active"
}
```

## Storage Architecture

### Dual Storage Strategy

```
┌─────────────────┐    ┌─────────────────┐
│   SQLite DB     │    │   DuckDB        │
│ (Operational)   │    │  (Analytics)    │
├─────────────────┤    ├─────────────────┤
│ • Instances     │    │ • Metrics       │
│ • Access Keys   │    │ • Usage Stats   │
│ • Configurations│    │ • Performance   │
│ • Sessions      │    │ • Scaling Data  │
│ • Snapshots     │    │ • Billing Data  │
└─────────────────┘    └─────────────────┘
```

### Storage Provider Interface

```python
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any

class StorageProvider(ABC):
    """Abstract storage provider interface."""

    @abstractmethod
    async def create_instance(self, instance_data: Dict) -> str:
        """Create instance record, return instance_id."""
        pass

    @abstractmethod
    async def get_instance(self, instance_id: str) -> Optional[Dict]:
        """Get instance by ID."""
        pass

    @abstractmethod
    async def update_instance(self, instance_id: str, updates: Dict) -> bool:
        """Update instance data."""
        pass

    @abstractmethod
    async def list_instances(self, filters: Dict = None) -> List[Dict]:
        """List instances with optional filtering."""
        pass

    @abstractmethod
    async def delete_instance(self, instance_id: str) -> bool:
        """Delete instance record."""
        pass

# SQLite Implementation
class SQLiteStorageProvider(StorageProvider):
    """SQLite-based storage provider."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_database()

# Future providers
class PostgreSQLStorageProvider(StorageProvider): ...
class MongoDBStorageProvider(StorageProvider): ...
class RedisStorageProvider(StorageProvider): ...
```

## Database Schemas

### SQLite (Operational Data)

```sql
-- Core instance data
CREATE TABLE instances (
    instance_id TEXT PRIMARY KEY,
    instance_key TEXT UNIQUE NOT NULL,
    subdomain TEXT UNIQUE NOT NULL,
    status TEXT NOT NULL,  -- creating, active, idle, dormant, failed
    created_at TIMESTAMP NOT NULL,
    last_activity TIMESTAMP,
    idle_timeout_minutes INTEGER DEFAULT 30,
    auto_snapshot BOOLEAN DEFAULT true,
    container_name TEXT,
    ports JSON,  -- {debug: 9222, stream: 5000, http: 8080}
    config JSON,  -- Browser and container configuration
    snapshot_path TEXT,
    revival_count INTEGER DEFAULT 0
);

-- Access and session management
CREATE TABLE access_sessions (
    session_id TEXT PRIMARY KEY,
    instance_id TEXT REFERENCES instances(instance_id),
    instance_key TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL,
    last_seen TIMESTAMP NOT NULL,
    ip_address TEXT,
    user_agent TEXT,
    active BOOLEAN DEFAULT true
);

-- Instance snapshots
CREATE TABLE snapshots (
    snapshot_id TEXT PRIMARY KEY,
    instance_id TEXT REFERENCES instances(instance_id),
    snapshot_type TEXT,  -- manual, auto_idle, scheduled
    created_at TIMESTAMP NOT NULL,
    file_path TEXT NOT NULL,
    size_bytes INTEGER,
    metadata JSON
);

-- Configuration templates
CREATE TABLE instance_templates (
    template_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    config JSON NOT NULL,
    created_at TIMESTAMP NOT NULL,
    is_default BOOLEAN DEFAULT false
);
```

### DuckDB (Analytics Data)

```sql
-- Usage metrics (extends existing system_metrics)
CREATE TABLE instance_usage (
    timestamp TIMESTAMP,
    instance_id TEXT,
    cpu_percent DOUBLE,
    memory_mb DOUBLE,
    network_bytes_in BIGINT,
    network_bytes_out BIGINT,
    browser_tabs INTEGER,
    active_connections INTEGER
);

-- Activity tracking
CREATE TABLE instance_activity (
    timestamp TIMESTAMP,
    instance_id TEXT,
    activity_type TEXT,  -- page_load, click, scroll, idle_start, idle_end
    details JSON,
    session_id TEXT
);

-- Billing and usage aggregation
CREATE TABLE usage_summaries (
    date DATE,
    instance_id TEXT,
    total_active_minutes INTEGER,
    total_idle_minutes INTEGER,
    cpu_hours DOUBLE,
    memory_mb_hours DOUBLE,
    network_gb DOUBLE,
    revival_count INTEGER,
    PRIMARY KEY (date, instance_id)
);

-- Performance analytics
CREATE TABLE performance_metrics (
    timestamp TIMESTAMP,
    instance_id TEXT,
    metric_type TEXT,  -- page_load_time, response_time, error_rate
    value DOUBLE,
    details JSON
);
```

## API Specification

### Instance Management

#### Create Instance
```http
POST /instances
Content-Type: application/json
Authorization: Bearer <user_token>

{
  "template_id": "default",
  "config": {
    "idle_timeout_minutes": 30,
    "auto_snapshot": true,
    "browser_config": {
      "headless": false,
      "viewport": {"width": 1920, "height": 1080}
    }
  },
  "tags": {"project": "demo", "env": "dev"}
}
```

#### Get Instance Status
```http
GET /instances/{instance_id}/status
Authorization: Bearer <instance_key>

Response:
{
  "instance_id": "inst_abc123",
  "status": "active",
  "uptime_minutes": 45,
  "idle_minutes": 5,
  "last_activity": "2025-09-22T10:45:00Z",
  "resources": {
    "cpu_percent": 15.2,
    "memory_mb": 512,
    "network_active": true
  },
  "urls": {
    "browser": "https://abc123.browseruse.com/",
    "debug": "https://abc123.browseruse.com/debug/",
    "stream": "https://abc123.browseruse.com/stream"
  },
  "config": {
    "idle_timeout_minutes": 30,
    "auto_snapshot": true
  }
}
```

#### Revive Dormant Instance
```http
POST /instances/{instance_id}/revive
Authorization: Bearer <instance_key>

{
  "method": "quick_start",  # or "full_restore"
  "wait_for_ready": true
}

Response:
{
  "instance_id": "inst_abc123",
  "status": "reviving",
  "estimated_seconds": 15,
  "urls": {...},
  "revival_id": "rev_xyz123"
}
```

#### Manual Snapshot
```http
POST /instances/{instance_id}/snapshot
Authorization: Bearer <instance_key>

{
  "type": "manual",
  "description": "Before major update"
}
```

### Analytics and Monitoring

#### Instance Usage
```http
GET /instances/{instance_id}/usage
Authorization: Bearer <instance_key>

Query Parameters:
- from: ISO timestamp
- to: ISO timestamp
- granularity: hour|day|week

Response:
{
  "instance_id": "inst_abc123",
  "period": {
    "from": "2025-09-22T00:00:00Z",
    "to": "2025-09-22T23:59:59Z"
  },
  "summary": {
    "total_active_minutes": 180,
    "total_idle_minutes": 45,
    "cpu_average": 25.5,
    "memory_average_mb": 512,
    "revivals": 2
  },
  "timeseries": [
    {
      "timestamp": "2025-09-22T10:00:00Z",
      "cpu_percent": 20.5,
      "memory_mb": 480,
      "activity": "active"
    }
  ]
}
```

#### System-wide Analytics
```http
GET /analytics/summary
Authorization: Bearer <admin_token>

Response:
{
  "total_instances": 150,
  "active_instances": 45,
  "dormant_instances": 105,
  "system_load": {
    "cpu_average": 35.2,
    "memory_usage_gb": 12.5,
    "available_capacity": 85
  },
  "efficiency": {
    "resource_utilization": 0.65,
    "idle_optimization": 0.82,
    "revival_success_rate": 0.98
  }
}
```

## Implementation Components

### 1. Instance Lifecycle Manager

```python
class InstanceLifecycleManager:
    """Manages instance lifecycle from creation to dormancy."""

    async def create_instance(self, config: Dict) -> InstanceCreationResult:
        """Create new instance with authentication."""

    async def monitor_activity(self, instance_id: str) -> ActivityStatus:
        """Track instance activity for idle detection."""

    async def handle_idle_instance(self, instance_id: str) -> IdleAction:
        """Process idle instance (snapshot/shutdown)."""

    async def revive_instance(self, instance_id: str, method: str) -> RevivalResult:
        """Restore dormant instance to active state."""
```

### 2. Storage Management

```python
class StorageManager:
    """Coordinates between operational and analytics storage."""

    def __init__(self,
                 operational_provider: StorageProvider,
                 analytics_provider: AnalyticsProvider):
        self.operational = operational_provider
        self.analytics = analytics_provider

    async def create_instance(self, data: Dict) -> str:
        """Create instance in operational storage."""

    async def log_analytics_event(self, event: AnalyticsEvent):
        """Log event to analytics storage."""
```

### 3. Activity Monitoring

```python
class ActivityMonitor:
    """Monitors instance activity for idle detection."""

    async def track_request(self, instance_id: str, request_info: Dict):
        """Track incoming request activity."""

    async def track_browser_activity(self, instance_id: str, activity: Dict):
        """Track browser-level activity (tabs, interactions)."""

    async def get_idle_instances(self) -> List[str]:
        """Find instances that have exceeded idle timeout."""
```

### 4. Snapshot Management

```python
class SnapshotManager:
    """Handles instance snapshotting and restoration."""

    async def create_snapshot(self, instance_id: str,
                             snapshot_type: str) -> SnapshotResult:
        """Create instance snapshot."""

    async def restore_from_snapshot(self, instance_id: str,
                                   snapshot_id: str) -> RestorationResult:
        """Restore instance from snapshot."""

    async def cleanup_old_snapshots(self, retention_days: int):
        """Remove old snapshots based on retention policy."""
```

## Configuration

### Instance Configuration Schema

```yaml
# instance_config.yaml
default_template:
  idle_timeout_minutes: 30
  auto_snapshot: true
  max_revivals_per_day: 10

  browser_config:
    headless: false
    viewport:
      width: 1920
      height: 1080
    user_agent: "Custom Browser Agent"

  container_config:
    memory_limit_mb: 2048
    cpu_limit_percent: 50
    disk_limit_mb: 5120

  networking:
    enable_debug_port: true
    enable_stream_port: true
    enable_vnc: false

storage_config:
  operational:
    provider: "sqlite"
    path: "/var/lib/machineuse/instances.db"
    backup_enabled: true

  analytics:
    provider: "duckdb"
    path: "/var/lib/machineuse/analytics.db"
    retention_days: 90

  snapshots:
    storage_path: "/var/lib/machineuse/snapshots"
    compression: true
    max_size_mb: 1024

monitoring_config:
  activity_check_interval_seconds: 30
  idle_check_interval_seconds: 300
  resource_collection_interval_seconds: 60
  cleanup_interval_hours: 24
```

## Implementation Plan

### Phase 1: Core Infrastructure
1. **Storage Provider Interface** - Abstract storage layer
2. **SQLite Operational Storage** - Instance data and sessions
3. **Instance Key Authentication** - Secure access control
4. **Basic Lifecycle Management** - Create, read, update, delete

### Phase 2: Activity Monitoring
1. **Activity Tracking** - Monitor requests and browser events
2. **Idle Detection** - Identify inactive instances
3. **Analytics Integration** - DuckDB usage tracking
4. **Status API Endpoints** - Real-time instance status

### Phase 3: Snapshot & Revival
1. **Snapshot System** - Create/restore instance snapshots
2. **Dormancy Management** - Graceful shutdown of idle instances
3. **Revival System** - Quick restore from snapshots
4. **Storage Optimization** - Efficient snapshot storage

### Phase 4: Advanced Features
1. **Multiple Storage Providers** - PostgreSQL, MongoDB support
2. **Advanced Analytics** - Usage patterns, billing integration
3. **Auto-scaling** - Dynamic instance management
4. **Monitoring Dashboard** - Web UI for system overview

## Benefits

### Resource Efficiency
- **Automatic Idle Management** - Reduces resource waste
- **Smart Snapshots** - Quick revival without full restart
- **Capacity Optimization** - Better resource utilization

### User Experience
- **Persistent Sessions** - Seamless revival of dormant instances
- **Secure Access** - Key-based authentication per instance
- **Transparent Operations** - Users don't need to manage lifecycle

### Operational Excellence
- **Comprehensive Analytics** - Usage patterns and performance insights
- **Flexible Storage** - Multiple backend options
- **Monitoring Integration** - Full system observability

This architecture provides a production-ready browser-as-a-service platform with intelligent resource management and comprehensive observability.