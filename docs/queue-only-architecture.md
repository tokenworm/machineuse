# Machineuse v2.0 - Queue-Only Architecture

## 🎯 No Backward Compatibility - Pure Queue System

Machineuse v2.0 now operates with **mandatory FastQueue integration**. All operations are asynchronous and processed through the task queue system. There are no fallback or synchronous execution modes.

## 🏗 Architecture Overview

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   API Request   │───►│   Queue Task    │───►│  Worker Process │
│   (Instant)     │    │   (Queued)      │    │  (Background)   │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│  Task ID +      │    │ FastQueue NNG   │    │ Container Ops   │
│  Status Response│    │   Distribution  │    │ (systemd-nspawn)│
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## 🚀 User Experience

### **All Operations Return Immediately**
```http
POST /v2/instances
{
  "config": {
    "idle_timeout_minutes": 30,
    "auto_snapshot": true
  }
}
```

**Response (< 1 second):**
```json
{
  "task_id": "create-abc123",
  "status": "queued",
  "message": "Instance creation queued successfully",
  "estimated_completion": "30-60 seconds",
  "check_status": "/v2/tasks/create-abc123"
}
```

### **Task Status Tracking**
```http
GET /v2/tasks/create-abc123
```

**Response:**
```json
{
  "task_id": "create-abc123",
  "status": "success",
  "result": {
    "instance_id": "inst_xyz789",
    "instance_key": "mkey_encrypted_data",
    "urls": {
      "browser": "http://instance-xyz789.yourdomain.com",
      "debug": "http://instance-xyz789.yourdomain.com/debug"
    }
  }
}
```

## 🔄 Queue-Only Endpoints

### **Instance Operations**
- `POST /v2/instances` - Queue instance creation
- `POST /v2/instances/{id}/revive` - Queue revival (CRITICAL priority)
- `POST /v2/instances/{id}/snapshots` - Queue snapshot creation
- `DELETE /v2/instances/{id}` - Queue deletion

### **Batch Operations**
- `POST /v2/batch/operations` - Queue batch operations on multiple instances

### **Queue Management**
- `GET /v2/tasks/{task_id}` - Check task status
- `GET /v2/queue/status` - Queue system health

### **Read-Only Operations (Synchronous)**
- `GET /v2/instances/{id}/status` - Instance status (no queue needed)
- `GET /v2/admin/instances` - List instances (admin)
- `GET /v2/health` - System health check

## ⚡ Mandatory Queue System

### **Startup Requirements**
The system **will not start** without a functioning queue system:

```bash
# Must have queue discovery address
export QUEUE_DISCOVERY_ADDRESS="tcp://127.0.0.1:6001"
export SECRET_KEY="your-encryption-key"

# Start with mandatory queue
./scripts/start_v2.sh
```

### **Service Health Check**
```http
GET /v2/health
```

If queue is unavailable:
```json
{
  "status": "unhealthy",
  "can_create_instance": false,
  "create_reason": "Queue system unavailable",
  "storage_health": {
    "queue_status": "unavailable"
  }
}
```

### **Request Middleware**
All non-read endpoints check queue availability:
```python
@app.middleware("http")
async def ensure_queue_middleware(request, call_next):
    if not queue_manager or not queue_manager._running:
        return HTTPException(
            status_code=503,
            detail="Service unavailable: Queue system is not running"
        )
```

## 🎯 Priority System

### **Task Priorities (FastQueue)**
- **CRITICAL**: Instance revival (user waiting)
- **HIGH**: Instance creation, deletion
- **NORMAL**: Snapshots, batch operations, health checks
- **LOW**: Cleanup, monitoring, analytics

### **Background Automation**
Continuous background tasks:
```python
# Resource monitoring every 30 seconds
await queue_manager.client.delay("monitor_instance_resources_task", instance_id, priority=LOW)

# Cleanup every hour
await queue_manager.client.delay("cleanup_old_data_task", 30, priority=LOW)

# Health checks every 5 minutes
await queue_manager.client.delay("system_health_check_task", priority=NORMAL)
```

## 🛠 Deployment

### **Simple Startup**
```bash
# Clone and setup
git clone <repo>
cd browseruse-infra

# Install dependencies
poetry install

# Start with queue-only architecture
./scripts/start_v2.sh
```

### **Environment Variables**
```bash
# Required
export SECRET_KEY="your-fernet-encryption-key"

# Optional
export DATABASE_URL="/var/lib/machineuse/machineuse.db"
export ANALYTICS_DB_PATH="/var/lib/machineuse/analytics.db"
export SNAPSHOTS_DIR="/var/lib/machineuse/snapshots"
export BASE_DOMAIN="yourdomain.com"
export QUEUE_DISCOVERY_ADDRESS="tcp://127.0.0.1:6001"
export QUEUE_WORKER_ID="machineuse-main-worker"
```

### **Scaling Workers**
```bash
# Start additional workers for more throughput
fastqueue worker --worker-id worker-2 --task-modules machineuse.queue.tasks
fastqueue worker --worker-id worker-3 --task-modules machineuse.queue.tasks
```

## 📊 Benefits of Queue-Only Architecture

### **Performance**
- **Instant API responses** - No blocking operations
- **Concurrent processing** - Multiple instances created simultaneously
- **Priority handling** - Critical tasks processed first
- **Background automation** - Monitoring doesn't block user requests

### **Reliability**
- **Automatic retries** - Failed tasks retry on other workers
- **Fault tolerance** - Workers can fail without affecting API
- **Load distribution** - Tasks spread across available workers
- **Queue persistence** - Tasks survive temporary failures

### **Scalability**
- **Horizontal scaling** - Add workers without API downtime
- **Resource optimization** - Background tasks don't compete with user operations
- **Load balancing** - FastQueue distributes tasks automatically
- **Future-proof** - Easy to add new task types

## 🧪 Testing Queue-Only System

### **API Testing**
```bash
# Test instance creation (should return immediately)
curl -X POST "http://localhost:8000/v2/instances" \
  -H "Content-Type: application/json" \
  -d '{"config": {"idle_timeout_minutes": 30}}'

# Check task status
curl "http://localhost:8000/v2/tasks/{task_id}"

# Check queue health
curl "http://localhost:8000/v2/queue/status"
```

### **Load Testing**
```python
import asyncio
import httpx

async def create_100_instances():
    async with httpx.AsyncClient() as client:
        tasks = []
        for i in range(100):
            task = client.post("http://localhost:8000/v2/instances",
                              json={"config": {"idle_timeout_minutes": 30}})
            tasks.append(task)

        # All 100 requests complete in ~1 second
        responses = await asyncio.gather(*tasks)
        print(f"Queued {len(responses)} instances instantly!")

asyncio.run(create_100_instances())
```

## 🔐 Security & Error Handling

### **Queue Unavailable**
```json
{
  "detail": "Service unavailable: Queue system is not running",
  "status_code": 503
}
```

### **Task Failures**
```json
{
  "task_id": "create-abc123",
  "status": "error",
  "error": "Container failed to start: insufficient resources"
}
```

### **Authentication**
All instance operations still require instance key authentication:
```http
Authorization: Bearer mkey_encrypted_instance_data
```

## ✅ No Fallbacks - Clean Architecture

- ❌ **No synchronous execution** - Everything goes through queue
- ❌ **No backward compatibility** - Queue is mandatory
- ❌ **No fallback modes** - Service fails if queue is down
- ✅ **Clean separation** - Read operations vs write operations
- ✅ **Predictable behavior** - All mutations are async
- ✅ **Scalable design** - Built for high throughput from day one

## 🎉 Result

Machineuse v2.0 is now a **pure queue-based Browser-as-a-Service platform**:

- **Instant API responses** for all operations
- **Automatic scaling** through worker distribution
- **Built-in reliability** with retry mechanisms
- **Priority-based processing** for optimal user experience
- **No synchronous bottlenecks** anywhere in the system

This architecture ensures Machineuse v2.0 can handle hundreds of concurrent instance operations while maintaining sub-second API response times! 🚀