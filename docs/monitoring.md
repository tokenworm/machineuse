# Load Monitoring and Scaling

## Overview

Machineuse includes intelligent load monitoring and scaling capabilities powered by DuckDB time series storage. The system continuously monitors system resources and makes informed decisions about when to allow new container instances or recommend scaling operations.

## Architecture

### Components

1. **SystemMonitor** - Collects and stores system metrics
2. **LoadAwareInstanceManager** - Makes scaling decisions based on metrics
3. **DuckDB Time Series Database** - Stores historical metrics data
4. **REST API Endpoints** - Provides monitoring data access

### Data Flow

```
System Resources → SystemMonitor → DuckDB → LoadAwareInstanceManager → API Decisions
```

## System Metrics Collection

### Collected Metrics

The system continuously collects the following metrics every 30 seconds:

- **CPU Usage** - Current CPU percentage
- **Memory Usage** - Memory percentage and available GB
- **Disk Usage** - Disk percentage and free GB
- **Load Average** - 1m, 5m, and 15m load averages
- **Network I/O** - Bytes sent and received
- **Active Containers** - Number of running container instances

### Metric Storage

```python
from machineuse.core.monitoring import SystemMonitor

# Initialize monitor
monitor = SystemMonitor("/var/lib/container-manager/metrics.db")

# Collect current metrics
metrics = monitor.collect_metrics(active_containers=3)

# Store in time series database
monitor.store_metrics(metrics)
```

## Load Thresholds

### Default Thresholds

```python
class LoadThresholds:
    cpu_max: float = 80.0      # Max CPU % before blocking new instances
    memory_max: float = 85.0   # Max memory % before blocking new instances
    load_avg_max: float = 4.0  # Max load average before blocking
    cpu_min: float = 30.0      # Min CPU % to allow new instances
    memory_min: float = 40.0   # Min memory % to allow new instances
    load_avg_min: float = 1.0  # Min load average to allow new instances
```

### Configuring Thresholds

```bash
# Update thresholds via API
curl -X PUT http://localhost:8000/scaling/thresholds \
  -H "Content-Type: application/json" \
  -d '{
    "cpu_max": 85.0,
    "memory_max": 90.0,
    "load_avg_max": 6.0
  }'
```

## Scaling Decisions

### Decision Types

1. **scale_up** - System can handle more instances
2. **scale_down** - System is underutilized, can reduce instances
3. **at_capacity** - System at maximum capacity
4. **optimal** - System resources within optimal range
5. **no_action** - Scaling cooldown active

### Decision Logic

```python
from machineuse.core.monitoring import LoadAwareInstanceManager

manager = LoadAwareInstanceManager(system_monitor)

# Evaluate scaling for current instance count
decision, reason, data = await manager.evaluate_scaling(current_instances=3)

print(f"Decision: {decision}")
print(f"Reason: {reason}")
print(f"Current metrics: {data['current_metrics']}")
```

### Scaling Cooldown

- **Cooldown Period**: 5 minutes between scaling actions
- **Purpose**: Prevent rapid scaling oscillations
- **Override**: Manual scaling evaluations bypass cooldown

## API Endpoints

### Current Metrics

```bash
# Get current system metrics
curl http://localhost:8000/metrics

# Response includes:
{
  "current_metrics": {
    "timestamp": "2025-09-22T10:30:00",
    "cpu_percent": 45.5,
    "memory_percent": 60.2,
    "load_avg_1m": 1.2,
    "active_containers": 2
  },
  "recent_average": {
    "avg_cpu": 44.0,
    "avg_memory": 58.5,
    "sample_count": 10
  },
  "can_create_instance": [true, "System resources available"]
}
```

### Historical Data

```bash
# Get recent metrics (last 30 minutes)
curl http://localhost:8000/metrics/recent?minutes=30

# Get scaling decision history
curl http://localhost:8000/scaling/history?hours=24
```

### Manual Scaling Evaluation

```bash
# Trigger manual scaling evaluation
curl -X POST http://localhost:8000/scaling/evaluate

# Response:
{
  "decision": "optimal",
  "reason": "System resources within optimal range",
  "current_instances": 2,
  "evaluation_data": {
    "current_metrics": {...},
    "can_create": true,
    "should_scale_down": false
  }
}
```

## Database Schema

### System Metrics Table

```sql
CREATE TABLE system_metrics (
    timestamp TIMESTAMP PRIMARY KEY,
    cpu_percent DOUBLE,
    memory_percent DOUBLE,
    memory_available_gb DOUBLE,
    disk_percent DOUBLE,
    disk_free_gb DOUBLE,
    load_avg_1m DOUBLE,
    load_avg_5m DOUBLE,
    load_avg_15m DOUBLE,
    network_bytes_sent BIGINT,
    network_bytes_recv BIGINT,
    active_containers INTEGER
);
```

### Container Events Table

```sql
CREATE TABLE container_events (
    timestamp TIMESTAMP,
    event_type VARCHAR,    -- 'created', 'deleted', 'failed'
    container_id VARCHAR,
    details JSON
);
```

### Scaling Decisions Table

```sql
CREATE TABLE scaling_decisions (
    timestamp TIMESTAMP,
    decision VARCHAR,      -- 'scale_up', 'scale_down', 'optimal', etc.
    reason VARCHAR,
    metrics JSON,
    containers_before INTEGER,
    containers_after INTEGER
);
```

## Monitoring Dashboard Data

### Real-time Metrics Query

```python
import pandas as pd
from machineuse.core.monitoring import SystemMonitor

monitor = SystemMonitor()

# Get recent data
df = monitor.get_recent_metrics(minutes=60)

# Calculate moving averages
df['cpu_ma'] = df['cpu_percent'].rolling(window=5).mean()
df['memory_ma'] = df['memory_percent'].rolling(window=5).mean()

# Plot CPU usage over time
import matplotlib.pyplot as plt
plt.plot(df['timestamp'], df['cpu_percent'])
plt.title('CPU Usage Over Time')
plt.show()
```

### Scaling Decision Analysis

```python
# Get scaling history
history_df = monitor.get_scaling_history(hours=24)

# Analyze scaling patterns
scaling_counts = history_df['decision'].value_counts()
print("Scaling decisions in last 24h:")
print(scaling_counts)

# Find peak load times
peak_times = df[df['cpu_percent'] > 80]['timestamp']
print(f"Peak load times: {peak_times.tolist()}")
```

## Integration with Container Management

### Automatic Load Checking

When creating new instances, the system automatically checks load:

```python
# This happens automatically in the API
@app.post("/instances")
async def create_instance():
    # Check if system can handle new instance
    can_create, reason = system_monitor.can_create_instance()
    if not can_create:
        raise HTTPException(status_code=429, detail=f"Cannot create instance: {reason}")

    # Proceed with instance creation...
```

### Event Logging

All container lifecycle events are logged:

```python
# Instance creation
load_aware_manager.log_instance_created(instance_id, {
    "subdomain": subdomain,
    "ports": {"debug": 9222, "stream": 5000}
})

# Instance deletion
load_aware_manager.log_instance_deleted(instance_id, {
    "reason": "user_requested"
})
```

## Performance Considerations

### Database Optimization

- **Indexes**: Automatic indexes on timestamp columns
- **Cleanup**: Automatic cleanup of data older than 7 days
- **Partitioning**: Consider partitioning for high-volume deployments

### Memory Usage

- **DuckDB**: In-process database with low memory footprint
- **Metrics Storage**: ~1KB per metric sample
- **Retention**: Default 7-day retention keeps database size manageable

### Query Performance

```python
# Efficient queries with time bounds
df = monitor.get_recent_metrics(minutes=30)  # Fast

# Avoid full table scans
df = monitor.get_recent_metrics(minutes=10080)  # 7 days - slower
```

## Advanced Configuration

### Custom Thresholds per Environment

```python
# Production thresholds (conservative)
production_thresholds = LoadThresholds(
    cpu_max=75.0,
    memory_max=80.0,
    load_avg_max=3.0
)

# Development thresholds (permissive)
dev_thresholds = LoadThresholds(
    cpu_max=90.0,
    memory_max=95.0,
    load_avg_max=8.0
)
```

### External Monitoring Integration

```python
# Export metrics to external systems
def export_metrics_to_prometheus():
    metrics = monitor.collect_metrics()
    # Send to Prometheus pushgateway

def export_metrics_to_datadog():
    df = monitor.get_recent_metrics(minutes=5)
    # Send to DataDog API
```

## Troubleshooting

### Common Issues

1. **Database Permission Errors**
   ```bash
   # Ensure directory permissions
   sudo mkdir -p /var/lib/container-manager
   sudo chown $USER:$USER /var/lib/container-manager
   ```

2. **High CPU False Positives**
   ```python
   # Check if psutil is reading correctly
   import psutil
   print(f"CPU: {psutil.cpu_percent(interval=1)}")
   ```

3. **Memory Calculation Issues**
   ```python
   # Verify memory calculations
   import psutil
   mem = psutil.virtual_memory()
   print(f"Available: {mem.available / (1024**3):.1f}GB")
   ```

### Debug Logging

```python
import logging
logging.basicConfig(level=logging.DEBUG)

# Monitor operations will now log detailed information
monitor.collect_metrics()
```

### Manual Database Queries

```python
import duckdb

with duckdb.connect("/var/lib/container-manager/metrics.db") as conn:
    # Check recent high CPU usage
    result = conn.execute("""
        SELECT timestamp, cpu_percent, memory_percent, active_containers
        FROM system_metrics
        WHERE cpu_percent > 80 AND timestamp > NOW() - INTERVAL 1 HOUR
        ORDER BY timestamp DESC
    """).fetchall()

    for row in result:
        print(f"{row[0]}: CPU {row[1]}%, Memory {row[2]}%, Containers {row[3]}")
```

This monitoring system provides comprehensive insights into system performance and enables intelligent scaling decisions based on real-time and historical data.