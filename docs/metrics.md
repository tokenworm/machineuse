# Metrics & Monitoring

## 📊 Overview

Machineuse v2.0 features a comprehensive metrics and monitoring system that provides real-time visibility into cluster performance, resource utilization, and system health across all nodes.

## 🏗️ Metrics Architecture

### **Components**
```python
from machineuse.core.metrics import MetricsCollector, MetricsAggregator
from machineuse.core.storage import AnalyticsProvider

# Node-level metrics collection
collector = MetricsCollector("worker-1", analytics_provider)

# Cluster-level aggregation
aggregator = MetricsAggregator(analytics_provider)

# Collect and store metrics
metrics = await collector.collect_system_metrics()
await collector.store_metrics(metrics)
```

### **Data Flow**
```
Worker Nodes          Control Plane         Analytics Storage
     │                       │                      │
     ▼                       ▼                      ▼
┌─────────────┐      ┌─────────────┐       ┌─────────────┐
│ Metrics     │─────▶│ Aggregator  │──────▶│ DuckDB/     │
│ Collector   │      │ (Control    │       │ PostgreSQL  │
└─────────────┘      │ Plane)      │       └─────────────┘
     │               └─────────────┘              │
     │                       │                   │
     ▼                       ▼                   ▼
┌─────────────┐      ┌─────────────┐       ┌─────────────┐
│ Local       │      │ Cluster     │       │ Time Series │
│ SQLite      │      │ Analytics   │       │ Queries     │
└─────────────┘      └─────────────┘       └─────────────┘
```

## 📈 Metric Types

### **System Metrics**
Collected every 60 seconds from each worker node:

```python
system_metrics = {
    "cpu": {
        "value": 25.3,           # CPU usage percentage
        "metadata": {"cores": 8, "load_avg": 1.2}
    },
    "memory": {
        "value": 65.8,           # Memory usage percentage
        "metadata": {
            "total_gb": 32.0,
            "available_gb": 10.9,
            "cached_gb": 8.2
        }
    },
    "disk": {
        "value": 42.1,           # Disk usage percentage
        "metadata": {
            "total_gb": 500.0,
            "free_gb": 289.5,
            "io_read_mb_s": 15.2,
            "io_write_mb_s": 8.7
        }
    },
    "network": {
        "rx_bytes": 1048576000,  # Bytes received
        "tx_bytes": 524288000,   # Bytes transmitted
        "metadata": {
            "interface": "eth0",
            "speed_mbps": 1000
        }
    }
}
```

### **Instance Metrics**
Per-container resource usage:

```python
instance_metrics = {
    "inst_001": {
        "cpu_percent": 15.0,
        "memory_mb": 512.0,
        "network_rx_bytes": 1024000,
        "network_tx_bytes": 2048000,
        "disk_read_bytes": 4096000,
        "disk_write_bytes": 8192000,
        "processes": 25,
        "uptime_seconds": 3600
    }
}
```

### **Cluster Metrics**
Aggregated across all nodes:

```python
cluster_metrics = {
    "total_nodes": 3,
    "healthy_nodes": 3,
    "total_instances": 15,
    "cluster_cpu_avg": 45.2,
    "cluster_memory_avg": 62.8,
    "cluster_utilization": 75.0,
    "instance_distribution": {
        "worker-1": 6,
        "worker-2": 5,
        "worker-3": 4
    }
}
```

## 📊 Metrics Collection

### **System Metrics Collection**
```python
async def collect_system_metrics(self):
    timestamp = datetime.now()
    metrics = []

    # CPU metrics
    cpu_percent = psutil.cpu_percent(interval=1)
    metrics.append(MetricsData(
        node_id=self.node_id,
        instance_id=None,
        timestamp=timestamp,
        metric_type="cpu",
        value=cpu_percent,
        metadata={"unit": "percent"}
    ))

    # Memory metrics
    memory = psutil.virtual_memory()
    metrics.append(MetricsData(
        node_id=self.node_id,
        instance_id=None,
        timestamp=timestamp,
        metric_type="memory",
        value=memory.percent,
        metadata={
            "total_gb": memory.total / (1024**3),
            "available_gb": memory.available / (1024**3)
        }
    ))

    return metrics
```

### **Custom Metrics**
```python
# Define custom metrics
custom_metrics = [
    {
        "type": "application_latency",
        "value_source": "http",
        "url": "http://localhost:8080/metrics/latency",
        "metadata": {"unit": "ms", "service": "web_app"}
    },
    {
        "type": "queue_depth",
        "value_source": "command",
        "command": "rabbitmqctl list_queues | wc -l",
        "metadata": {"unit": "count", "queue": "tasks"}
    }
]

# Collect custom metrics
metrics = await collector.collect_custom_metrics(custom_metrics)
```

## 📈 Analytics & Aggregation

### **Time Series Queries**
```python
from machineuse.core.storage.base import MetricsQuery

# Query recent CPU metrics
query = MetricsQuery(
    node_id="worker-1",
    metric_types=["cpu", "memory"],
    start_time=datetime.now() - timedelta(hours=24),
    end_time=datetime.now()
)

metrics = await analytics_provider.query_metrics(query)
```

### **Aggregated Summaries**
```python
# Get node summary for last 24 hours
summary = await aggregator.get_node_summary("worker-1", hours=24)

print(f"CPU - Min: {summary['metrics']['cpu']['min']}%")
print(f"CPU - Max: {summary['metrics']['cpu']['max']}%")
print(f"CPU - Avg: {summary['metrics']['cpu']['mean']}%")
print(f"Memory - Latest: {summary['metrics']['memory']['latest']}%")
```

### **Cluster Analytics**
```python
# Cluster-wide summary
cluster_summary = await aggregator.get_cluster_summary(hours=24)

print(f"Total nodes: {cluster_summary['node_count']}")
print(f"Average CPU: {cluster_summary['cluster_summary']['cpu']['cluster_mean']}%")
print(f"Node CPU range: {cluster_summary['cluster_summary']['cpu']['node_averages']}")
```

## 🎯 Performance Insights

### **Top Resource Consumers**
```python
# Find instances using most CPU
top_cpu = await aggregator.get_top_consumers("cpu", limit=10, hours=24)

for consumer in top_cpu:
    print(f"{consumer['id']}: {consumer['average']:.1f}% CPU")
    print(f"  Node: {consumer['node_id']}")
    print(f"  Max: {consumer['max']:.1f}%")
```

### **Time Series Analysis**
```python
# Get time series data for dashboard
time_series = await aggregator.get_time_series(
    node_id="worker-1",
    metric_types=["cpu", "memory"],
    hours=12,
    resolution_minutes=5
)

# Returns data points every 5 minutes for 12 hours
for point in time_series["time_series"]:
    print(f"{point['timestamp']}: CPU {point.get('cpu', 0):.1f}%, Memory {point.get('memory', 0):.1f}%")
```

## 🚨 Monitoring & Alerting

### **Health Checks**
```python
# Node health monitoring
async def monitor_node_health():
    nodes = await storage.list_nodes()

    for node in nodes:
        # Check last heartbeat
        if node.last_heartbeat < datetime.now() - timedelta(minutes=5):
            alert(f"Node {node.node_id} missed heartbeat")

        # Check resource usage
        if node.current_load.get("cpu_percent", 0) > 90:
            alert(f"High CPU on {node.node_id}: {node.current_load['cpu_percent']}%")

        if node.current_load.get("memory_percent", 0) > 95:
            alert(f"High memory on {node.node_id}: {node.current_load['memory_percent']}%")
```

### **Threshold-Based Alerts**
```python
alert_thresholds = {
    "cpu_warning": 80,      # CPU > 80%
    "cpu_critical": 95,     # CPU > 95%
    "memory_warning": 85,   # Memory > 85%
    "memory_critical": 95,  # Memory > 95%
    "disk_warning": 80,     # Disk > 80%
    "disk_critical": 90,    # Disk > 90%
    "instance_limit": 50    # Instances per node
}

async def check_thresholds():
    recent_metrics = await collector.get_recent_metrics(minutes=5)

    for metric in recent_metrics:
        threshold_key = f"{metric.metric_type}_warning"
        if metric.value > alert_thresholds.get(threshold_key, 100):
            send_alert(
                severity="warning",
                message=f"{metric.metric_type} at {metric.value}% on {metric.node_id}",
                metric=metric
            )
```

### **Predictive Alerts**
```python
# Trend analysis for predictive alerting
async def predict_resource_exhaustion():
    # Get 6 hours of CPU data
    cpu_history = await aggregator.get_time_series(
        metric_types=["cpu"],
        hours=6,
        resolution_minutes=10
    )

    # Simple linear trend analysis
    cpu_values = [point.get("cpu", 0) for point in cpu_history["time_series"]]

    if len(cpu_values) >= 10:
        trend = calculate_trend(cpu_values)

        # Predict when CPU will hit 95%
        if trend > 0:
            time_to_critical = (95 - cpu_values[-1]) / trend
            if time_to_critical < 60:  # Less than 1 hour
                alert(f"CPU predicted to hit 95% in {time_to_critical:.0f} minutes")
```

## 📊 Dashboard Integration

### **REST API Endpoints**
```python
# Metrics API endpoints
@app.get("/metrics/nodes/{node_id}")
async def get_node_metrics(node_id: str, hours: int = 24):
    return await aggregator.get_node_summary(node_id, hours)

@app.get("/metrics/cluster")
async def get_cluster_metrics(hours: int = 24):
    return await aggregator.get_cluster_summary(hours)

@app.get("/metrics/instances/{instance_id}")
async def get_instance_metrics(instance_id: str, hours: int = 24):
    return await aggregator.get_instance_metrics_summary(instance_id, hours)

@app.get("/metrics/time-series")
async def get_time_series(
    node_id: str = None,
    metrics: str = "cpu,memory",
    hours: int = 12,
    resolution: int = 5
):
    return await aggregator.get_time_series(
        node_id=node_id,
        metric_types=metrics.split(","),
        hours=hours,
        resolution_minutes=resolution
    )
```

### **Grafana Integration**
```python
# Export metrics for Grafana
async def export_to_grafana():
    # Get all recent metrics
    metrics = await analytics_provider.query_metrics(MetricsQuery(
        start_time=datetime.now() - timedelta(hours=1)
    ))

    # Convert to Grafana format
    grafana_data = []
    for metric in metrics:
        grafana_data.append({
            "target": f"{metric.node_id}.{metric.metric_type}",
            "datapoints": [
                [metric.value, int(metric.timestamp.timestamp() * 1000)]
            ]
        })

    return grafana_data
```

## 🔧 Configuration

### **Collection Settings**
```python
metrics_config = {
    "collection_interval": 60,        # Seconds between collections
    "batch_size": 100,               # Metrics per batch to analytics
    "retention_days": 30,            # How long to keep detailed metrics
    "aggregation_intervals": [       # Pre-computed aggregations
        "1hour", "1day", "1week"
    ],
    "storage_backend": "duckdb",     # Analytics storage backend
    "compression": True,             # Compress stored metrics
    "custom_metrics_enabled": True   # Allow custom metric collection
}
```

### **Alert Configuration**
```python
alert_config = {
    "smtp_server": "smtp.example.com",
    "smtp_port": 587,
    "smtp_user": "alerts@example.com",
    "smtp_password": "password",
    "alert_recipients": [
        "admin@example.com",
        "devops@example.com"
    ],
    "alert_cooldown": 300,           # 5 minutes between same alerts
    "severity_levels": {
        "info": {"color": "green"},
        "warning": {"color": "yellow"},
        "critical": {"color": "red"}
    }
}
```

## 📈 Performance Metrics

### **System Performance**
```python
performance_metrics = {
    "collection_overhead": {
        "cpu_usage": "< 1% per node",
        "memory_usage": "< 50MB per node",
        "disk_io": "< 1MB/s writes"
    },
    "storage_efficiency": {
        "compression_ratio": "8:1 average",
        "query_performance": "< 100ms for 24h data",
        "retention_cost": "~1GB per node per month"
    },
    "network_impact": {
        "heartbeat_traffic": "~1KB every 30s",
        "metrics_traffic": "~10KB every 60s",
        "alert_traffic": "~1KB per alert"
    }
}
```

### **Monitoring Best Practices**

#### **Resource Planning**
```python
# Calculate monitoring resource requirements
def calculate_monitoring_overhead(nodes, instances_per_node, retention_days):
    daily_metrics_per_node = (
        24 * 60 * 6 +           # System metrics (every 10s, 6 types)
        instances_per_node * 24 * 60 * 4  # Instance metrics (every 60s, 4 types)
    )

    total_daily_metrics = nodes * daily_metrics_per_node
    storage_mb_per_day = total_daily_metrics * 0.1  # ~100 bytes per metric

    return {
        "daily_metrics": total_daily_metrics,
        "daily_storage_mb": storage_mb_per_day,
        "total_storage_gb": storage_mb_per_day * retention_days / 1024,
        "recommended_storage": storage_mb_per_day * retention_days * 2 / 1024  # 2x buffer
    }
```

#### **Monitoring Dashboard**
```python
# Key metrics to display on dashboard
dashboard_metrics = {
    "cluster_overview": [
        "total_nodes", "healthy_nodes", "total_instances",
        "cluster_cpu_avg", "cluster_memory_avg", "cluster_utilization"
    ],
    "node_details": [
        "cpu_percent", "memory_percent", "disk_percent",
        "instance_count", "last_heartbeat", "status"
    ],
    "instance_performance": [
        "cpu_usage", "memory_usage", "network_io",
        "disk_io", "uptime", "response_time"
    ],
    "system_health": [
        "active_alerts", "recent_failures", "performance_trends",
        "capacity_forecast", "sla_compliance"
    ]
}
```

This comprehensive metrics and monitoring system provides the visibility needed to operate a distributed Machineuse cluster efficiently, with proactive alerting and detailed performance insights for optimal resource management.