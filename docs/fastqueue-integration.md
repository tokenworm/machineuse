# FastQueue Integration for Machineuse v2.0

## 🎯 Overview

Successfully integrated your FastQueue system into Machineuse v2.0, transforming it from a synchronous container management system into a scalable, asynchronous Browser-as-a-Service platform with distributed task processing.

## 🏗 Architecture Integration

### **Brokerless Task Distribution**
```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   API Server    │    │  Queue Manager  │    │   FastQueue     │
│   (FastAPI)     │───►│   (Machineuse)  │───►│   (Workers)     │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│ HTTP Responses  │    │ Task Lifecycle  │    │ Container Ops   │
│ (Queued/Direct) │    │   Management    │    │  (systemd-nspawn)│
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

### **Task Priority System**
- **CRITICAL**: Instance revival (user waiting)
- **HIGH**: Instance creation, deletion
- **NORMAL**: Snapshots, batch operations, health checks
- **LOW**: Cleanup, monitoring, analytics

## 📁 Implementation Structure

```
machineuse/
├── queue/
│   ├── __init__.py         # Queue module exports
│   ├── manager.py          # QueueManager with FastQueue integration
│   └── tasks.py            # Task definitions with @task decorators
├── api/
│   ├── v2_server.py        # Original synchronous v2.0 API
│   └── v2_queue_server.py  # New queue-enabled API
└── core/
    └── [existing modules]   # Storage, auth, lifecycle, etc.

scripts/
└── start_v2_with_queue.sh  # Startup script with queue support

tests/
└── test_queue_integration.py  # Queue integration tests
```

## 🔄 Task Definitions

### **Core Instance Operations**
```python
@task
async def create_instance_task(request_data: Dict[str, Any]) -> Dict[str, Any]:
    """Create a new browser instance with full container setup."""

@task
async def revive_instance_task(instance_id: str, revival_data: Dict[str, Any]) -> Dict[str, Any]:
    """Revive dormant instance from snapshot or full restore."""

@task
async def create_snapshot_task(instance_id: str, snapshot_data: Dict[str, Any]) -> Dict[str, Any]:
    """Create compressed snapshot of instance filesystem."""
```

### **Background Operations**
```python
@task
async def monitor_instance_resources_task(instance_id: str) -> Dict[str, Any]:
    """Monitor CPU, memory, network activity for idle detection."""

@task
async def cleanup_old_data_task(days: int = 30) -> Dict[str, Any]:
    """Clean up old snapshots, activity data, failed instances."""

@task
async def batch_operation_task(instance_ids: list, operation: str) -> Dict[str, Any]:
    """Perform operations on multiple instances efficiently."""
```

## 🚀 API Integration

### **Queue-Enabled Endpoints**
All v2.0 endpoints now support optional queueing:

```http
POST /v2/instances?use_queue=true
{
  "config": {
    "idle_timeout_minutes": 30,
    "auto_snapshot": true
  }
}
```

**Response Modes:**
```json
// Queued execution
{
  "status": "queued",
  "task_id": "create-abc123",
  "message": "Instance creation queued successfully",
  "queued": true
}

// Direct execution (fallback)
{
  "status": "completed",
  "result": {"instance_id": "inst_xyz789"},
  "queued": false,
  "fallback": true
}
```

### **Queue Management Endpoints**
```http
GET /v2/queue/status          # Queue system health
GET /v2/queue/tasks/{task_id} # Task status tracking
POST /v2/batch/operations     # Batch instance operations
```

## ⚡ Performance Benefits

### **Scalability Improvements**
- **Concurrent Processing**: Multiple instances can be created simultaneously
- **Background Operations**: Snapshots, cleanup don't block user requests
- **Worker Scaling**: Add more workers dynamically for increased throughput
- **Fault Tolerance**: Failed tasks retry automatically on other workers

### **Resource Efficiency**
```python
# Before: Synchronous blocking
response = await lifecycle_manager.create_instance(request)  # 30-60 seconds

# After: Asynchronous queuing
task_result = await queue_manager.queue_instance_creation(request)  # < 1 second
# Instance created in background by workers
```

## 🛠 Deployment Configuration

### **Environment Variables**
```bash
# Queue system configuration
export QUEUE_DISCOVERY_ADDRESS="tcp://127.0.0.1:6001"
export QUEUE_WORKER_ID="machineuse-api-worker"

# Enable additional workers for scaling
export START_ADDITIONAL_WORKERS="true"
export ADDITIONAL_WORKERS="3"
```

### **Multi-Worker Setup**
```bash
# Start main API server with embedded worker
./scripts/start_v2_with_queue.sh

# Start additional workers (optional)
fastqueue worker --worker-id worker-2 --task-modules machineuse.queue.tasks
fastqueue worker --worker-id worker-3 --task-modules machineuse.queue.tasks
```

## 🔄 Task Lifecycle Management

### **Automatic Background Tasks**
The queue manager runs continuous background operations:

```python
# Resource monitoring every 30 seconds
async def _resource_monitoring_loop(self):
    active_instances = await self.storage_provider.list_instances({"status": "active"})
    for instance in active_instances:
        await self.client.delay("monitor_instance_resources_task", instance.instance_id)

# Cleanup every hour
async def _cleanup_loop(self):
    await self.client.delay("cleanup_old_data_task", 30, priority=TaskPriority.LOW)

# Health checks every 5 minutes
async def _health_check_loop(self):
    await self.client.delay("system_health_check_task", priority=TaskPriority.NORMAL)
```

### **Error Handling & Retries**
```python
# FastQueue provides built-in retry logic
client = Client(
    timeout=300,     # 5 minutes for long operations
    retries=3        # Automatic retry on failure
)
```

## 🧪 Testing & Validation

### **Queue Integration Tests**
```bash
# Run queue-specific tests
pytest tests/test_queue_integration.py -v

# Test complete lifecycle with queue
pytest tests/test_queue_integration.py::TestQueueIntegrationFlow -v
```

### **Load Testing Example**
```python
# Create 100 instances concurrently using queue
tasks = []
for i in range(100):
    task = await queue_manager.queue_instance_creation(
        InstanceCreationRequest(config=InstanceConfig())
    )
    tasks.append(task)

# All queued instantly, workers process in background
```

## 📊 Monitoring & Observability

### **Queue Statistics**
```http
GET /v2/queue/status
```
```json
{
  "status": "available",
  "statistics": {
    "worker_id": "machineuse-api-worker",
    "worker_address": "tcp://127.0.0.1:6127",
    "client_connected": true,
    "worker_running": true,
    "background_tasks": 3,
    "running": true
  }
}
```

### **Health Check Enhancement**
```json
{
  "status": "healthy",
  "instances_count": 15,
  "running_instances": 8,
  "storage_health": {
    "queue_stats": {
      "worker_running": true,
      "background_tasks": 3
    }
  }
}
```

## 🔧 Integration Benefits

### **For Users**
- **Instant API responses** - No waiting for container creation
- **Better reliability** - Automatic retries on failures
- **Batch operations** - Manage multiple instances efficiently
- **Real-time progress** - Track task status via API

### **For Operations**
- **Horizontal scaling** - Add workers without downtime
- **Resource optimization** - Background tasks don't compete with user requests
- **Fault tolerance** - Workers can fail without affecting others
- **Load distribution** - Tasks spread across available workers

### **For Development**
- **Clean separation** - Queue logic isolated in dedicated modules
- **Easy testing** - Mock FastQueue components for unit tests
- **Flexible deployment** - Choose synchronous or asynchronous execution
- **Future-proof** - Easy to add new task types

## 🚀 Next Steps

### **Immediate Benefits**
1. **Deploy with queue support** using `start_v2_with_queue.sh`
2. **Scale workers** based on load requirements
3. **Monitor queue health** via new endpoints
4. **Batch operations** for managing multiple instances

### **Future Enhancements**
1. **Task persistence** - Store task state for restart recovery
2. **Priority tuning** - Adjust based on production usage patterns
3. **Metrics integration** - Detailed queue performance monitoring
4. **Advanced scheduling** - Cron-like scheduled tasks

## ✅ Implementation Complete

FastQueue integration transforms Machineuse v2.0 into a truly scalable Browser-as-a-Service platform:

- ✅ **Brokerless architecture** - No Redis/RabbitMQ dependency
- ✅ **Priority-based processing** - Critical tasks execute first
- ✅ **Automatic worker discovery** - Scale horizontally without configuration
- ✅ **Background task automation** - Monitoring, cleanup, health checks
- ✅ **Graceful fallback** - Direct execution when queue unavailable
- ✅ **Comprehensive testing** - Queue-specific test coverage
- ✅ **Production-ready deployment** - Startup scripts and configuration

The integration maintains full backward compatibility while adding powerful distributed processing capabilities! 🎉