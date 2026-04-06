# Implementation Plan: Machineuse v2.0

## Overview

This document outlines the implementation plan for transforming Machineuse into a complete browser-as-a-service platform with intelligent lifecycle management, dual storage architecture, and key-based access control.

## Current State Assessment

### What We Have
- ✅ Basic container management with systemd-nspawn
- ✅ FastAPI server with instance CRUD operations
- ✅ DuckDB monitoring and metrics collection
- ✅ Comprehensive testing framework
- ✅ CLI and client libraries
- ✅ Nginx reverse proxy configuration

### What Needs to Change
- 🔄 **Storage Architecture**: Add SQLite for operational data, keep DuckDB for analytics
- 🔄 **Authentication**: Implement instance key-based access control
- 🔄 **Lifecycle Management**: Add idle detection, snapshotting, and revival
- 🔄 **API Design**: Restructure endpoints for new user experience
- 🔄 **Activity Monitoring**: Track user interactions for idle detection

## Implementation Phases

## Phase 1: Storage Foundation (Week 1-2)

### 1.1 Storage Provider Interface

**Goal**: Create abstraction layer for multiple storage backends

```python
# New file: machineuse/core/storage.py
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any

class StorageProvider(ABC):
    """Abstract storage provider interface."""

    @abstractmethod
    async def create_instance(self, instance_data: Dict) -> str:
        pass

    @abstractmethod
    async def get_instance(self, instance_id: str) -> Optional[Dict]:
        pass

    @abstractmethod
    async def update_instance(self, instance_id: str, updates: Dict) -> bool:
        pass

    @abstractmethod
    async def list_instances(self, filters: Dict = None) -> List[Dict]:
        pass

    @abstractmethod
    async def delete_instance(self, instance_id: str) -> bool:
        pass
```

**Files to Create**:
- `machineuse/core/storage.py` - Abstract interface
- `machineuse/storage/sqlite_provider.py` - SQLite implementation
- `machineuse/storage/__init__.py` - Provider factory

**Files to Modify**:
- `pyproject.toml` - Add aiosqlite dependency
- `machineuse/api/server.py` - Replace direct database calls

### 1.2 SQLite Operational Storage

**Goal**: Implement SQLite provider for operational data

```python
# machineuse/storage/sqlite_provider.py
import aiosqlite
import json
from datetime import datetime
from typing import Dict, List, Optional

class SQLiteStorageProvider(StorageProvider):
    def __init__(self, db_path: str):
        self.db_path = db_path

    async def _init_database(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS instances (
                    instance_id TEXT PRIMARY KEY,
                    instance_key TEXT UNIQUE NOT NULL,
                    subdomain TEXT UNIQUE NOT NULL,
                    status TEXT NOT NULL,
                    created_at TIMESTAMP NOT NULL,
                    last_activity TIMESTAMP,
                    idle_timeout_minutes INTEGER DEFAULT 30,
                    auto_snapshot BOOLEAN DEFAULT 1,
                    container_name TEXT,
                    ports TEXT,  -- JSON
                    config TEXT,  -- JSON
                    snapshot_path TEXT,
                    revival_count INTEGER DEFAULT 0
                )
            """)
```

**Dependencies to Add**:
```toml
# pyproject.toml
aiosqlite = "^0.20.0"
cryptography = "^42.0.0"  # For secure key generation
```

### 1.3 Instance Key Authentication

**Goal**: Implement secure key-based authentication

```python
# machineuse/core/auth.py
import secrets
from cryptography.fernet import Fernet
from typing import Optional

class InstanceKeyManager:
    def __init__(self, secret_key: bytes):
        self.cipher = Fernet(secret_key)

    def generate_instance_key(self, instance_id: str) -> str:
        """Generate secure instance key."""
        key_data = {
            "instance_id": instance_id,
            "created_at": datetime.now().isoformat(),
            "nonce": secrets.token_hex(16)
        }
        encrypted = self.cipher.encrypt(json.dumps(key_data).encode())
        return f"key_{encrypted.decode()}"

    def validate_instance_key(self, key: str, instance_id: str) -> bool:
        """Validate instance key for specific instance."""
        # Implementation details...
```

**Files to Create**:
- `machineuse/core/auth.py` - Key management
- `machineuse/middleware/auth.py` - FastAPI authentication middleware

## Phase 2: API Restructuring (Week 3-4)

### 2.1 New API Endpoints

**Goal**: Implement new API structure with key-based authentication

```python
# machineuse/api/v2/instances.py
from fastapi import APIRouter, Depends, HTTPException
from machineuse.core.auth import validate_instance_key

router = APIRouter(prefix="/instances")

@router.post("/", response_model=InstanceCreationResponse)
async def create_instance(
    config: InstanceConfig,
    current_user: dict = Depends(get_current_user)
):
    """Create new instance with access credentials."""
    pass

@router.get("/{instance_id}/status")
async def get_instance_status(
    instance_id: str,
    instance_key: str = Depends(validate_instance_key)
):
    """Get instance status with revival options."""
    pass

@router.post("/{instance_id}/revive")
async def revive_instance(
    instance_id: str,
    revival_config: RevivalConfig,
    instance_key: str = Depends(validate_instance_key)
):
    """Revive dormant instance."""
    pass
```

**New Response Models**:
```python
# machineuse/models/v2.py
from pydantic import BaseModel
from typing import Dict, List, Optional

class InstanceCreationResponse(BaseModel):
    instance_id: str
    instance_key: str
    urls: Dict[str, str]
    status: str
    created_at: str

class InstanceStatus(BaseModel):
    instance_id: str
    status: str  # active, idle, dormant, failed
    last_activity: Optional[str]
    idle_minutes: int
    resources: ResourceUsage
    revival_options: Optional[RevivalOptions]
```

### 2.2 Activity Monitoring System

**Goal**: Track instance activity for idle detection

```python
# machineuse/core/activity.py
import asyncio
from datetime import datetime, timedelta
from typing import Dict, Set

class ActivityMonitor:
    def __init__(self, storage_provider: StorageProvider):
        self.storage = storage_provider
        self.active_instances: Set[str] = set()
        self.last_activity: Dict[str, datetime] = {}

    async def track_request(self, instance_id: str, request_info: Dict):
        """Track incoming request as activity."""
        self.last_activity[instance_id] = datetime.now()
        self.active_instances.add(instance_id)

        # Update database
        await self.storage.update_instance(instance_id, {
            "last_activity": datetime.now()
        })

    async def find_idle_instances(self, idle_threshold_minutes: int = 30) -> List[str]:
        """Find instances that have been idle."""
        threshold = datetime.now() - timedelta(minutes=idle_threshold_minutes)
        idle_instances = []

        for instance_id, last_seen in self.last_activity.items():
            if last_seen < threshold:
                idle_instances.append(instance_id)

        return idle_instances
```

**Files to Create**:
- `machineuse/core/activity.py` - Activity monitoring
- `machineuse/middleware/activity.py` - Request tracking middleware

## Phase 3: Lifecycle Management (Week 5-6)

### 3.1 Instance Snapshotting

**Goal**: Implement instance snapshot and restore functionality

```python
# machineuse/core/snapshots.py
import asyncio
import subprocess
from pathlib import Path
from typing import Optional

class SnapshotManager:
    def __init__(self, snapshot_base_path: str = "/var/lib/machineuse/snapshots"):
        self.base_path = Path(snapshot_base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)

    async def create_snapshot(self, instance_id: str, container_name: str) -> str:
        """Create filesystem snapshot of container."""
        snapshot_id = f"snap_{instance_id}_{int(datetime.now().timestamp())}"
        snapshot_path = self.base_path / snapshot_id

        # Stop container gracefully
        await self._stop_container(container_name)

        # Create snapshot using systemd-nspawn/btrfs/etc
        cmd = [
            "sudo", "tar", "-czf", str(snapshot_path) + ".tar.gz",
            "-C", f"/var/lib/machines/{container_name}",
            "."
        ]

        process = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )

        await process.communicate()

        if process.returncode == 0:
            return snapshot_id
        else:
            raise Exception(f"Snapshot creation failed for {instance_id}")

    async def restore_snapshot(self, instance_id: str, snapshot_id: str) -> bool:
        """Restore instance from snapshot."""
        # Implementation for restoring from snapshot
        pass
```

### 3.2 Dormancy Management

**Goal**: Automatically manage idle instances

```python
# machineuse/core/lifecycle.py
import asyncio
from datetime import datetime, timedelta
from enum import Enum

class InstanceStatus(Enum):
    CREATING = "creating"
    ACTIVE = "active"
    IDLE = "idle"
    DORMANT = "dormant"
    FAILED = "failed"

class LifecycleManager:
    def __init__(self,
                 storage_provider: StorageProvider,
                 snapshot_manager: SnapshotManager,
                 activity_monitor: ActivityMonitor):
        self.storage = storage_provider
        self.snapshots = snapshot_manager
        self.activity = activity_monitor

    async def process_idle_instances(self):
        """Background task to handle idle instances."""
        while True:
            try:
                idle_instances = await self.activity.find_idle_instances()

                for instance_id in idle_instances:
                    instance = await self.storage.get_instance(instance_id)
                    if instance and instance["auto_snapshot"]:
                        await self._make_dormant(instance_id, instance)

            except Exception as e:
                logger.error(f"Error processing idle instances: {e}")

            await asyncio.sleep(300)  # Check every 5 minutes

    async def _make_dormant(self, instance_id: str, instance: Dict):
        """Convert active instance to dormant state."""
        # Create snapshot
        snapshot_id = await self.snapshots.create_snapshot(
            instance_id, instance["container_name"]
        )

        # Update instance status
        await self.storage.update_instance(instance_id, {
            "status": InstanceStatus.DORMANT.value,
            "snapshot_path": snapshot_id,
            "dormant_since": datetime.now()
        })

        # Clean up running container resources
        await self._cleanup_container_resources(instance["container_name"])
```

### 3.3 Revival System

**Goal**: Quick restoration of dormant instances

```python
# Extension of LifecycleManager
async def revive_instance(self, instance_id: str, method: str = "quick_start") -> Dict:
    """Revive dormant instance."""
    instance = await self.storage.get_instance(instance_id)

    if not instance or instance["status"] != InstanceStatus.DORMANT.value:
        raise ValueError("Instance not in dormant state")

    if method == "quick_start" and instance["snapshot_path"]:
        # Restore from snapshot
        success = await self.snapshots.restore_snapshot(
            instance_id, instance["snapshot_path"]
        )

        if success:
            # Restart container
            await self._start_container(instance["container_name"])

            # Update status
            await self.storage.update_instance(instance_id, {
                "status": InstanceStatus.ACTIVE.value,
                "revival_count": instance["revival_count"] + 1,
                "last_activity": datetime.now()
            })

            return {
                "instance_id": instance_id,
                "status": "reviving",
                "estimated_seconds": 15
            }

    raise Exception("Revival failed")
```

## Phase 4: Integration & Testing (Week 7-8)

### 4.1 Update Existing Code

**Files to Modify**:

1. **machineuse/api/server.py**:
   ```python
   # Replace current instance management with new storage provider
   from machineuse.core.storage import StorageProviderFactory
   from machineuse.core.lifecycle import LifecycleManager
   from machineuse.core.activity import ActivityMonitor

   # Initialize new components
   storage_provider = StorageProviderFactory.create("sqlite")
   activity_monitor = ActivityMonitor(storage_provider)
   lifecycle_manager = LifecycleManager(storage_provider, snapshot_manager, activity_monitor)
   ```

2. **machineuse/models/__init__.py**:
   ```python
   # Update existing models to include new fields
   class ContainerInstance(BaseModel):
       instance_id: str
       instance_key: str
       subdomain: str
       status: str  # Update enum values
       idle_timeout_minutes: int = 30
       auto_snapshot: bool = True
       revival_count: int = 0
       last_activity: Optional[datetime]
       # ... existing fields
   ```

### 4.2 New Test Suite

**Test Files to Create**:
- `tests/test_storage_providers.py` - Storage provider tests
- `tests/test_activity_monitoring.py` - Activity tracking tests
- `tests/test_snapshots.py` - Snapshot/restore tests
- `tests/test_lifecycle.py` - Lifecycle management tests
- `tests/test_auth.py` - Authentication tests

**Example Test**:
```python
# tests/test_lifecycle.py
import pytest
from machineuse.core.lifecycle import LifecycleManager, InstanceStatus

@pytest.mark.asyncio
async def test_idle_detection_and_dormancy():
    # Setup
    lifecycle_manager = LifecycleManager(mock_storage, mock_snapshots, mock_activity)

    # Create active instance
    instance_id = await lifecycle_manager.create_instance({...})

    # Simulate idle period
    await asyncio.sleep(1)  # Simulate time passage

    # Process idle instances
    await lifecycle_manager.process_idle_instances()

    # Verify dormant state
    instance = await lifecycle_manager.storage.get_instance(instance_id)
    assert instance["status"] == InstanceStatus.DORMANT.value
    assert instance["snapshot_path"] is not None
```

### 4.3 Migration Scripts

**Goal**: Migrate existing data to new schema

```python
# scripts/migrate_v1_to_v2.py
import asyncio
import json
from pathlib import Path

async def migrate_instances():
    """Migrate existing instance data to v2 schema."""

    # Read existing instances.json
    old_data_path = Path("/var/lib/container-manager/instances.json")
    if old_data_path.exists():
        with open(old_data_path) as f:
            old_instances = json.load(f)

    # Initialize new storage
    from machineuse.storage.sqlite_provider import SQLiteStorageProvider
    storage = SQLiteStorageProvider("/var/lib/machineuse/instances.db")

    # Migrate each instance
    for old_instance in old_instances:
        new_instance_data = {
            "instance_id": old_instance["id"],
            "instance_key": generate_instance_key(old_instance["id"]),
            "subdomain": old_instance["subdomain"],
            "status": "active",  # Assume all existing instances are active
            "created_at": old_instance["created_at"],
            "idle_timeout_minutes": 30,
            "auto_snapshot": True,
            "container_name": old_instance["name"],
            "ports": json.dumps({
                "debug": old_instance["debug_port"],
                "stream": old_instance["stream_port"],
                "http": old_instance["http_port"]
            }),
            "config": json.dumps({}),
            "revival_count": 0
        }

        await storage.create_instance(new_instance_data)

    print(f"Migrated {len(old_instances)} instances to v2 schema")

if __name__ == "__main__":
    asyncio.run(migrate_instances())
```

## Phase 5: Documentation & Deployment (Week 9-10)

### 5.1 Update Documentation

**Files to Update**:
- `docs/api.md` - New API endpoints and authentication
- `docs/architecture.md` - Updated with v2 architecture
- `docs/installation.md` - Migration instructions
- `docs/monitoring.md` - Analytics and lifecycle monitoring
- `README.md` - Updated feature list and usage examples

### 5.2 Deployment Considerations

**New Configuration Requirements**:
```yaml
# config/v2.yaml
storage:
  operational:
    provider: "sqlite"
    database_url: "/var/lib/machineuse/instances.db"
    backup_enabled: true

  analytics:
    provider: "duckdb"
    database_url: "/var/lib/machineuse/analytics.db"
    retention_days: 90

authentication:
  secret_key: "${MACHINEUSE_SECRET_KEY}"
  instance_key_ttl_days: 365

lifecycle:
  default_idle_timeout_minutes: 30
  snapshot_enabled: true
  snapshot_path: "/var/lib/machineuse/snapshots"
  cleanup_interval_hours: 24

monitoring:
  activity_check_interval: 30
  idle_check_interval: 300
  resource_collection_interval: 60
```

**Environment Variables**:
```bash
# .env
MACHINEUSE_SECRET_KEY=your-secret-key-here
MACHINEUSE_CONFIG_PATH=/etc/machineuse/config.yaml
MACHINEUSE_STORAGE_PATH=/var/lib/machineuse
MACHINEUSE_LOG_LEVEL=INFO
```

## Implementation Timeline

### Week 1-2: Storage Foundation
- [ ] Create storage provider interface
- [ ] Implement SQLite provider
- [ ] Add instance key authentication
- [ ] Update dependencies and configuration

### Week 3-4: API Restructuring
- [ ] Design new API endpoints
- [ ] Implement authentication middleware
- [ ] Create new response models
- [ ] Add activity monitoring

### Week 5-6: Lifecycle Management
- [ ] Build snapshot system
- [ ] Implement dormancy management
- [ ] Create revival functionality
- [ ] Add background lifecycle tasks

### Week 7-8: Integration & Testing
- [ ] Update existing codebase
- [ ] Create comprehensive test suite
- [ ] Build migration scripts
- [ ] Performance testing and optimization

### Week 9-10: Documentation & Deployment
- [ ] Update all documentation
- [ ] Create deployment guides
- [ ] Prepare release artifacts
- [ ] Production readiness testing

## Success Metrics

### Technical Metrics
- **Test Coverage**: Maintain >85% code coverage
- **API Response Time**: <200ms for status checks
- **Revival Time**: <30 seconds for snapshot restore
- **Resource Efficiency**: >50% reduction in idle resource usage

### User Experience Metrics
- **Session Persistence**: 99%+ successful revivals
- **Transparent Operation**: Users unaware of dormancy/revival
- **Security**: Zero authentication bypass incidents
- **Reliability**: 99.9% instance availability

### Operational Metrics
- **Storage Efficiency**: Snapshot compression >70%
- **Monitoring Coverage**: 100% instance lifecycle visibility
- **Migration Success**: Zero data loss during v1→v2 migration
- **Documentation Quality**: All features documented with examples

This implementation plan provides a structured approach to transforming Machineuse into a production-ready browser-as-a-service platform with intelligent resource management and comprehensive user experience.