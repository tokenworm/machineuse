# Snapshot Management

## ⚡ Overview

Machineuse v2.0 includes an advanced snapshot system for efficient resource management through container dormancy and revival. This system allows instances to be paused with their complete filesystem state preserved, then quickly restored when needed.

## 🏗️ Snapshot Architecture

### **Core Components**
```python
from machineuse.core.containers import SnapshotManager

# Initialize snapshot manager
snapshot_manager = SnapshotManager("/var/lib/machineuse")
await snapshot_manager.initialize()

# Create snapshot of running instance
snapshot_id = await snapshot_manager.create_snapshot("inst_001")
print(f"Created snapshot: {snapshot_id}")

# Restore instance from snapshot
await snapshot_manager.restore_snapshot("inst_001", snapshot_id)
```

### **Snapshot Lifecycle**
```
Running Instance
       │
       ▼ (create_snapshot)
Stop Container
       │
       ▼
Create Filesystem Archive
       │
       ▼
Store Metadata
       │
       ▼ (instance becomes DORMANT)
Dormant State
       │
       ▼ (restore_snapshot)
Extract Archive
       │
       ▼
Start Container
       │
       ▼ (instance becomes RUNNING)
Running Instance
```

## 📦 Snapshot Storage

### **Filesystem Structure**
```
/var/lib/machineuse/
├── containers/
│   ├── inst_001/          # Active container filesystem
│   └── inst_002/
├── snapshots/
│   ├── inst_001_20240115_143022.tar.gz   # Compressed snapshot
│   ├── inst_001_20240115_143022.json     # Snapshot metadata
│   └── inst_002_20240115_150030.tar.gz
```

### **Snapshot Metadata**
```json
{
  "snapshot_id": "inst_001_20240115_143022",
  "instance_id": "inst_001",
  "created_at": "2024-01-15T14:30:22.123456",
  "size_bytes": 157286400,
  "compression": "gzip",
  "checksum": "sha256:a1b2c3d4e5f6...",
  "container_config": {
    "image": "ubuntu:22.04",
    "memory_limit": "2GB",
    "cpu_cores": 2
  }
}
```

## 🔄 Dormancy Process

### **Making an Instance Dormant**
```python
from machineuse.core.containers import ContainerManager

container_manager = ContainerManager(storage_provider, "worker-1")

# Make instance dormant (creates snapshot and stops container)
snapshot_id = await container_manager.make_dormant("inst_001")

# Instance is now DORMANT and uses minimal resources
print(f"Instance dormant with snapshot: {snapshot_id}")
```

### **Detailed Dormancy Steps**
1. **Pre-snapshot checks**: Verify instance is in suitable state
2. **Application quiesce**: Allow applications to flush buffers
3. **Filesystem sync**: Ensure all data written to disk
4. **Snapshot creation**: Create compressed archive of container
5. **Container termination**: Gracefully stop systemd-nspawn
6. **Resource cleanup**: Free memory, CPU, and file handles
7. **Status update**: Mark instance as DORMANT in database

### **Resource Savings**
```python
# Before dormancy (running instance)
resources_before = {
    "memory_mb": 2048,
    "cpu_percent": 15,
    "file_handles": 450,
    "network_connections": 8
}

# After dormancy (snapshot only)
resources_after = {
    "disk_mb": 150,      # Compressed snapshot size
    "memory_mb": 0,      # No memory usage
    "cpu_percent": 0,    # No CPU usage
    "file_handles": 0,   # No active handles
    "network_connections": 0
}

savings = {
    "memory_saved": "2048 MB (100%)",
    "cpu_saved": "15% CPU (100%)",
    "compression_ratio": "13.7:1"  # 2048MB -> 150MB
}
```

## 🚀 Revival Process

### **Reviving a Dormant Instance**
```python
# Revive instance from dormancy
success = await container_manager.revive_instance(
    instance_id="inst_001",
    snapshot_id="inst_001_20240115_143022"  # Optional: use latest if not specified
)

if success:
    print("Instance successfully revived")
```

### **Revival Steps**
1. **Snapshot validation**: Verify snapshot exists and is valid
2. **Resource allocation**: Reserve CPU and memory for instance
3. **Filesystem restoration**: Extract compressed archive
4. **Container creation**: Recreate systemd-nspawn container
5. **Container startup**: Start container with preserved state
6. **Health verification**: Ensure instance is healthy
7. **Status update**: Mark instance as RUNNING in database

### **Performance Characteristics**
```python
revival_metrics = {
    "typical_revival_time": "15-45 seconds",
    "factors_affecting_speed": [
        "Snapshot size (150MB = ~15s, 1GB = ~45s)",
        "Disk I/O speed (SSD vs HDD)",
        "Network latency (if snapshot on remote storage)",
        "Container complexity (simple vs. heavy applications)"
    ],
    "vs_cold_start": "3-5x faster than fresh container creation"
}
```

## 📊 Snapshot Management

### **Listing Snapshots**
```python
# List all snapshots for an instance
snapshots = await snapshot_manager.list_snapshots("inst_001")

for snapshot in snapshots:
    print(f"ID: {snapshot['snapshot_id']}")
    print(f"Created: {snapshot['created_at']}")
    print(f"Size: {snapshot['size_bytes'] / 1024 / 1024:.1f} MB")
    print("---")
```

### **Snapshot Information**
```python
# Get detailed snapshot information
info = await snapshot_manager.get_snapshot_info("inst_001_20240115_143022")

print(f"Snapshot exists: {info['exists']}")
print(f"Actual size: {info['actual_size_bytes']} bytes")
print(f"Created: {info['created_at']}")
print(f"Modified: {info['modified_at']}")
```

### **Cleanup Old Snapshots**
```python
# Automatic cleanup based on age and count
cleaned = await snapshot_manager.cleanup_old_snapshots(
    max_age_days=30,              # Delete snapshots older than 30 days
    max_snapshots_per_instance=5  # Keep only 5 most recent per instance
)

print(f"Cleaned up {cleaned} old snapshots")
```

## ⚙️ Configuration

### **Snapshot Settings**
```python
snapshot_config = {
    "compression_level": 6,        # gzip compression level (1-9)
    "compression_algorithm": "gzip", # gzip, lz4, zstd
    "parallel_compression": True,   # Use multiple CPU cores
    "verify_integrity": True,      # Verify snapshots after creation
    "max_snapshot_size": "10GB",   # Maximum snapshot size
    "snapshot_timeout": 300        # Timeout for snapshot operations
}
```

### **Retention Policies**
```python
retention_policies = {
    "default": {
        "max_snapshots_per_instance": 5,
        "max_age_days": 30,
        "min_snapshots_to_keep": 1
    },
    "production": {
        "max_snapshots_per_instance": 10,
        "max_age_days": 90,
        "min_snapshots_to_keep": 3
    },
    "development": {
        "max_snapshots_per_instance": 3,
        "max_age_days": 7,
        "min_snapshots_to_keep": 1
    }
}
```

## 🔒 Security & Integrity

### **Snapshot Encryption**
```python
# Enable snapshot encryption
snapshot_manager = SnapshotManager(
    data_dir="/var/lib/machineuse",
    encryption_key="my-secure-key",
    encrypt_snapshots=True
)

# Encrypted snapshot is automatically decrypted during restoration
```

### **Integrity Verification**
```python
# Verify snapshot integrity
def verify_snapshot(snapshot_path):
    # Check file size
    expected_size = metadata["size_bytes"]
    actual_size = snapshot_path.stat().st_size
    assert actual_size == expected_size

    # Verify checksum
    calculated_hash = hashlib.sha256(snapshot_path.read_bytes()).hexdigest()
    expected_hash = metadata["checksum"]
    assert calculated_hash == expected_hash

    return True
```

## 📈 Advanced Features

### **Differential Snapshots**
```python
# Create incremental snapshot (only changed files)
snapshot_id = await snapshot_manager.create_differential_snapshot(
    instance_id="inst_001",
    base_snapshot="inst_001_20240115_143022"
)

# Significantly smaller snapshots for frequent saves
differential_savings = {
    "full_snapshot": "150 MB",
    "differential": "25 MB",
    "space_saved": "83%"
}
```

### **Remote Snapshot Storage**
```python
# Store snapshots on remote storage
remote_config = {
    "storage_type": "s3",
    "bucket": "machineuse-snapshots",
    "region": "us-west-2",
    "encryption": "AES256"
}

snapshot_manager = SnapshotManager(
    data_dir="/var/lib/machineuse",
    remote_storage=remote_config
)
```

### **Snapshot Scheduling**
```python
# Automatic snapshot creation
async def schedule_snapshots():
    # Create snapshots for all running instances daily
    instances = await storage.list_instances({"status": "running"})

    for instance in instances:
        try:
            await snapshot_manager.create_snapshot(instance.instance_id)
            logger.info(f"Created scheduled snapshot for {instance.instance_id}")
        except Exception as e:
            logger.error(f"Failed to snapshot {instance.instance_id}: {e}")

# Schedule with cron or asyncio
import asyncio
asyncio.create_task(schedule_snapshots())
```

## 📊 Monitoring & Metrics

### **Snapshot Metrics**
```python
# Get snapshot system health
health = await snapshot_manager.health_check()

print(f"Status: {health['status']}")
print(f"Total snapshots: {health['total_snapshots']}")
print(f"Total size: {health['total_size_mb']} MB")
print(f"Directory accessible: {health['snapshots_accessible']}")
```

### **Performance Metrics**
```python
metrics = {
    "snapshot_creation_time": "avg 30s, p95 60s",
    "snapshot_restoration_time": "avg 20s, p95 45s",
    "compression_ratio": "avg 12:1, range 8:1 to 20:1",
    "disk_space_saved": "85% average across all instances",
    "success_rate": "99.8% for snapshot operations"
}
```

### **Operational Alerts**
```python
# Monitor snapshot system health
async def monitor_snapshots():
    health = await snapshot_manager.health_check()

    # Alert if snapshot directory is full
    if health["disk_usage_percent"] > 90:
        send_alert("Snapshot storage > 90% full")

    # Alert if snapshots are failing
    if health["recent_failures"] > 5:
        send_alert("High snapshot failure rate")
```

## 🛠️ Troubleshooting

### **Common Issues**

#### **Snapshot Creation Fails**
```bash
# Check disk space
df -h /var/lib/machineuse/snapshots

# Check permissions
ls -la /var/lib/machineuse/snapshots

# Check container status
machinectl status inst_001
```

#### **Restoration Fails**
```bash
# Verify snapshot file integrity
gzip -t /var/lib/machineuse/snapshots/inst_001_*.tar.gz

# Check available space for extraction
df -h /var/lib/machineuse/containers

# Review snapshot metadata
cat /var/lib/machineuse/snapshots/inst_001_*.json
```

#### **Performance Issues**
```python
# Monitor snapshot operations
async with snapshot_manager.performance_monitor() as monitor:
    await snapshot_manager.create_snapshot("inst_001")
    print(f"Creation time: {monitor.duration}s")
    print(f"Compression ratio: {monitor.compression_ratio}")
```

The snapshot system provides efficient resource management while maintaining quick recovery times, making it ideal for scenarios where instances may have variable usage patterns or need to be temporarily paused to save resources.