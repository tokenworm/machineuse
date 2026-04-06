# Scheduling & Load Balancing

## 🎯 Overview

Machineuse v2.0 features an intelligent scheduling system that automatically places container instances on the most suitable nodes based on resource availability, node capabilities, and load balancing requirements.

## 🤖 Scheduling Architecture

### **Core Components**

```python
from machineuse.scheduling import LoadBalancer, InstanceScheduler
from machineuse.core.storage import DistributedStorageProvider

# Initialize scheduling components
storage = DistributedStorageProvider("postgresql://localhost/machineuse")
load_balancer = LoadBalancer(storage)
scheduler = InstanceScheduler(storage, load_balancer)

# Schedule instance to optimal node
selected_node = await scheduler.schedule_instance(
    image="ubuntu:22.04",
    config={"cpu_cores": 2, "memory_gb": 4, "disk_gb": 20}
)
```

### **Decision Flow**
```
Instance Request
       │
       ▼
Parse Requirements
       │
       ▼
Get Healthy Nodes
       │
       ▼
Calculate Node Scores
       │
       ▼
Apply Affinity Rules
       │
       ▼
Select Best Node
       │
       ▼
Return Selection
```

## ⚖️ Load Balancing Algorithm

### **Weighted Scoring System**
The load balancer calculates a suitability score for each node:

```python
def calculate_node_score(node, requirements):
    # Resource availability scores (0-100)
    cpu_score = 100 - node.cpu_percent
    memory_score = 100 - node.memory_percent
    disk_score = 100 - node.disk_percent

    # Weighted combination
    weighted_score = (
        cpu_score * 0.3 +      # CPU weight
        memory_score * 0.4 +   # Memory weight (highest)
        disk_score * 0.2 +     # Disk weight
        network_score * 0.1    # Network weight
    )

    # Apply bonuses and penalties
    final_score = weighted_score + affinity_bonus - overload_penalty
    return max(0.0, min(100.0, final_score))
```

### **Resource Weights**
- **Memory (40%)**: Primary constraint for containers
- **CPU (30%)**: Important for processing workloads
- **Disk (20%)**: Storage requirements and I/O
- **Network (10%)**: Bandwidth and connectivity

## 📋 Requirements Matching

### **Resource Requirements**
```python
# Example instance requirements
requirements = {
    "image": "ubuntu:22.04",
    "cpu_cores": 2,           # Minimum CPU cores
    "memory_gb": 4,           # Required memory in GB
    "disk_gb": 20,            # Storage space needed
    "network": "bridge",      # Network mode
    "required_features": [    # Node capabilities needed
        "snapshots",
        "networking",
        "file_sharing"
    ]
}
```

### **Node Capabilities**
```python
# Node reports its capabilities
node_capabilities = {
    "cpu_cores": 8,
    "memory_total_gb": 32.0,
    "disk_total_gb": 500.0,
    "supported_images": [
        "ubuntu", "debian", "alpine", "centos"
    ],
    "container_runtime": "systemd-nspawn",
    "features": [
        "snapshots", "networking", "file_sharing",
        "gpu_access", "privileged_containers"
    ]
}
```

### **Compatibility Check**
```python
def meets_requirements(node, requirements):
    # Check CPU cores
    if requirements.get("cpu_cores", 0) > node.capabilities["cpu_cores"]:
        return False

    # Check memory
    if requirements.get("memory_gb", 0) > node.capabilities["memory_total_gb"]:
        return False

    # Check image support
    required_image = requirements["image"]
    supported = any(
        required_image.startswith(img)
        for img in node.capabilities["supported_images"]
    )
    if not supported:
        return False

    # Check required features
    required_features = set(requirements.get("required_features", []))
    supported_features = set(node.capabilities.get("features", []))
    if not required_features.issubset(supported_features):
        return False

    return True
```

## 🎯 Affinity & Anti-Affinity

### **Node Affinity**
```python
# Prefer specific nodes or zones
requirements = {
    "image": "ubuntu:22.04",
    "preferred_node": "worker-gpu-1",      # Specific node preference
    "preferred_zone": "us-west-2a",        # Zone affinity
    "avoid_nodes": ["worker-maintenance"]   # Anti-affinity
}

# Affinity bonus calculation
def calculate_affinity_bonus(node, requirements):
    bonus = 0.0

    # Preferred node bonus
    if node.node_id == requirements.get("preferred_node"):
        bonus += 20.0

    # Zone affinity
    if node.zone == requirements.get("preferred_zone"):
        bonus += 10.0

    # Image locality (cached images)
    if has_cached_image(node, requirements["image"]):
        bonus += 5.0

    return bonus
```

### **Load Distribution**
```python
# Avoid overloaded nodes
def calculate_overload_penalty(node_load):
    penalty = 0.0

    # CPU overload penalty
    if node_load["cpu_percent"] > 80:
        penalty += (node_load["cpu_percent"] - 80) * 2

    # Memory overload penalty
    if node_load["memory_percent"] > 85:
        penalty += (node_load["memory_percent"] - 85) * 3

    # Instance count penalty
    if node_load["utilization"] > 90:
        penalty += (node_load["utilization"] - 90) * 2

    return penalty
```

## 🔄 Cluster Rebalancing

### **Automatic Rebalancing**
The scheduler continuously monitors cluster balance and suggests optimizations:

```python
# Get rebalancing recommendations
balance_result = await load_balancer.balance_cluster()

print(f"Cluster utilization: {balance_result['cluster_avg_utilization']}%")
print(f"Suggested migrations: {balance_result['suggested_migrations']}")

for migration in balance_result['migrations']:
    print(f"Move {migration['instance_id']} from "
          f"{migration['from_node']} to {migration['to_node']}")
```

### **Migration Triggers**
- **Overloaded nodes**: > 20% above cluster average
- **Underloaded nodes**: > 20% below cluster average
- **Node failures**: Automatic failover to healthy nodes
- **Maintenance**: Planned node evacuation

### **Example Rebalancing Output**
```json
{
  "status": "completed",
  "cluster_avg_utilization": 65.2,
  "overloaded_nodes": 1,
  "underloaded_nodes": 2,
  "suggested_migrations": 3,
  "migrations": [
    {
      "instance_id": "inst_001",
      "from_node": "worker-1",
      "to_node": "worker-3",
      "reason": "load_balancing",
      "priority": "low"
    }
  ]
}
```

## 📊 Scheduling Metrics

### **Performance Tracking**
```python
# Get scheduling efficiency metrics
metrics = await scheduler.get_scheduling_metrics()

print(f"Total instances: {metrics['total_instances']}")
print(f"Healthy nodes: {metrics['healthy_nodes']}")
print(f"Scheduling efficiency: {metrics['scheduling_efficiency']}%")

# Node utilization statistics
print(f"Min utilization: {metrics['utilization_stats']['min']}%")
print(f"Max utilization: {metrics['utilization_stats']['max']}%")
print(f"Average utilization: {metrics['utilization_stats']['avg']}%")
```

### **Placement Efficiency**
Efficiency is calculated based on utilization balance:
- **100%**: Perfect load distribution across all nodes
- **80-99%**: Good balance with minor variations
- **60-79%**: Acceptable balance, some optimization needed
- **<60%**: Poor balance, rebalancing recommended

## 🔧 Configuration

### **Scheduler Settings**
```python
# Load balancer weights
load_balancer.weights = {
    "cpu": 0.3,      # CPU weight
    "memory": 0.4,   # Memory weight
    "disk": 0.2,     # Disk weight
    "network": 0.1   # Network weight
}

# Scheduling constraints
scheduler_config = {
    "max_instances_per_node": 50,
    "reserve_cpu_percent": 10,     # Reserve 10% CPU
    "reserve_memory_percent": 15,  # Reserve 15% memory
    "placement_retries": 3,
    "rebalance_threshold": 20      # % difference for rebalancing
}
```

### **Health Check Thresholds**
```python
health_thresholds = {
    "cpu_critical": 90,      # CPU % considered critical
    "memory_critical": 95,   # Memory % considered critical
    "disk_critical": 85,     # Disk % considered critical
    "load_avg_critical": 4,  # Load average threshold
    "heartbeat_timeout": 120 # Seconds before marking offline
}
```

## 🚨 Failure Handling

### **Node Failure Detection**
```python
async def handle_node_failure(node_id):
    # Get instances on failed node
    failed_instances = await storage.list_node_instances(node_id)

    # Find alternative nodes for each instance
    for instance in failed_instances:
        alternative_node = await scheduler.find_alternative_node(
            instance.instance_id,
            excluded_nodes=[node_id]
        )

        if alternative_node:
            # Migrate instance to new node
            await storage.reassign_instance(
                instance.instance_id,
                alternative_node
            )
            logger.info(f"Migrated {instance.instance_id} to {alternative_node}")
```

### **Graceful Degradation**
- **Partial failures**: Continue scheduling on healthy nodes
- **Split brain**: Prefer larger cluster partition
- **Network partitions**: Maintain local operations where possible
- **Resource exhaustion**: Queue requests until capacity available

## 📈 Advanced Features

### **Predictive Scheduling**
```python
# Consider future resource needs
def predict_resource_usage(instance_config, historical_data):
    # Machine learning model to predict actual resource usage
    predicted_cpu = model.predict_cpu(instance_config)
    predicted_memory = model.predict_memory(instance_config)

    return {
        "predicted_cpu": predicted_cpu,
        "predicted_memory": predicted_memory,
        "confidence": model.confidence_score()
    }
```

### **Cost-Based Scheduling**
```python
# Include cost considerations
node_costs = {
    "worker-gpu-1": {"cost_per_hour": 2.50, "performance_multiplier": 4.0},
    "worker-cpu-1": {"cost_per_hour": 0.50, "performance_multiplier": 1.0}
}

# Schedule based on cost-performance ratio
def calculate_cost_efficiency(node, requirements):
    performance = node.performance_multiplier
    cost = node.cost_per_hour
    return performance / cost
```

### **Custom Schedulers**
```python
# Implement custom scheduling logic
class CustomScheduler(InstanceScheduler):
    async def schedule_instance(self, image, config, preferred_node=None):
        # Custom logic here
        nodes = await self.get_candidate_nodes(config)
        selected = self.custom_selection_algorithm(nodes, config)
        return selected.node_id
```

This intelligent scheduling system ensures optimal resource utilization, fault tolerance, and performance across the entire Machineuse cluster while maintaining simplicity and extensibility for custom use cases.