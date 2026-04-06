# Machineuse v2.0 - Distributed Architecture

## 🎯 Overview

Machineuse v2.0 is a distributed container management system built with pure NNG messaging for horizontal scalability, intelligent scheduling, and efficient resource management. The architecture eliminates external dependencies like FastQueue in favor of native NNG communication patterns.

## 🏗️ System Architecture

### **Distributed NNG-Based Design**
```
┌─────────────────────────────────────────────────────────────────┐
│                        Control Plane                           │
│                                                                 │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐            │
│  │ NNG Server  │  │ Scheduler   │  │ Analytics   │            │
│  │ (REQ/REP)   │  │ Load Bal.   │  │ Aggregator  │            │
│  └─────────────┘  └─────────────┘  └─────────────┘            │
│         │                 │                 │                  │
└─────────┼─────────────────┼─────────────────┼──────────────────┘
          │                 │                 │
     NNG Network (tcp://)   │                 │
          │                 │                 │
┌─────────┼─────────────────┼─────────────────┼──────────────────┐
│         │                 │                 │                  │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐            │
│  │ NNG Client  │  │ Container   │  │ Metrics     │            │
│  │ Node Agent  │  │ Manager     │  │ Collector   │            │
│  └─────────────┘  └─────────────┘  └─────────────┘            │
│                          Worker Node 1                        │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                       Worker Node 2                            │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐            │
│  │ NNG Client  │  │ Container   │  │ Metrics     │            │
│  │ Node Agent  │  │ Manager     │  │ Collector   │            │
│  └─────────────┘  └─────────────┘  └─────────────┘            │
└─────────────────────────────────────────────────────────────────┘
```

## 🔗 NNG Communication Patterns

### **1. REQ/REP Pattern**
- **Purpose**: Request-response communication between nodes
- **Usage**: Instance creation, status queries, node registration
- **Examples**:
  ```python
  # Control plane receives instance creation request
  request = await client.send_request(
      endpoint="/instances/create",
      data={"image": "ubuntu:22.04", "config": {...}}
  )
  ```

### **2. PUB/SUB Pattern**
- **Purpose**: Event broadcasting across the cluster
- **Usage**: Instance lifecycle events, node status changes
- **Examples**:
  ```python
  # Node publishes instance started event
  await client.publish_event(
      topic="instance.started",
      data={"instance_id": "inst_001", "node_id": "worker-1"}
  )
  ```

### **3. PUSH/PULL Pattern**
- **Purpose**: Work distribution and load balancing
- **Usage**: Distributing scheduled work to available nodes
- **Examples**:
  ```python
  # Control plane pushes work to worker nodes
  await client.push_work({
      "action": "create_instance",
      "instance_id": "inst_001",
      "config": {...}
  })
  ```

## 🧠 Core Components

### **Control Plane Node**
**Responsibilities:**
- Cluster coordination and metadata management
- Instance scheduling and placement decisions
- Node health monitoring and failure handling
- Metrics aggregation and analytics
- Load balancing across worker nodes

**Key Features:**
- **Intelligent Scheduling**: Places instances on optimal nodes based on:
  - Resource availability (CPU, memory, disk)
  - Node capabilities and constraints
  - Load balancing and affinity rules
- **Auto-healing**: Detects node failures and migrates instances
- **Analytics**: Aggregates metrics for cluster-wide insights

### **Worker Node Agent**
**Responsibilities:**
- Container lifecycle management (create, start, stop, delete)
- Heartbeat reporting to control plane
- Local metrics collection and reporting
- Snapshot management for dormancy/revival
- Direct container execution via systemd-nspawn

**Key Features:**
- **Container Runtime**: SystemD-nspawn for secure isolation
- **Snapshot System**: Filesystem-based dormancy for resource efficiency
- **Health Monitoring**: Continuous system and instance monitoring
- **Auto-registration**: Self-registers with control plane on startup

## 📊 Storage Architecture

### **Flexible Storage Abstraction**
```python
# Single-node deployment (SQLite)
storage = StorageFactory.create_worker_storage(
    node_id="worker-1",
    data_dir="/var/lib/machineuse"
)

# Distributed deployment (PostgreSQL)
storage = StorageFactory.create_control_plane_storage({
    "type": "postgresql",
    "connection_string": "postgresql://localhost/machineuse"
})
```

### **Storage Providers**
- **StorageProvider**: Basic CRUD operations for single-node
- **DistributedStorageProvider**: Extended with node management
- **AnalyticsProvider**: Time-series metrics and aggregation

## 🤖 Intelligent Scheduling

### **Load Balancer**
Selects optimal nodes based on weighted scoring:
```python
score = (
    cpu_score * 0.3 +
    memory_score * 0.4 +
    disk_score * 0.2 +
    network_score * 0.1
) + affinity_bonus - overload_penalty
```

### **Scheduler Features**
- **Resource Requirements**: CPU, memory, disk, image support
- **Node Affinity**: Preferred zones, cached images
- **Load Balancing**: Automatic rebalancing suggestions
- **Failure Recovery**: Alternative node selection for migrations

## ⚡ Snapshot-Based Dormancy

### **Dormancy Process**
1. Create filesystem snapshot (tar.gz)
2. Stop container gracefully
3. Update instance status to DORMANT
4. Free system resources

### **Revival Process**
1. Restore filesystem from snapshot
2. Start container runtime
3. Update instance status to RUNNING
4. Resume normal operations

### **Benefits**
- **Resource Efficiency**: Free CPU/memory when not needed
- **Fast Recovery**: Restore from snapshot vs. cold start
- **State Preservation**: Maintain exact filesystem state

## 📈 Metrics & Analytics

### **Real-time Metrics Collection**
- **System Metrics**: CPU, memory, disk, network usage
- **Instance Metrics**: Per-container resource consumption
- **Cluster Metrics**: Cross-node aggregation and trends

### **Analytics Features**
- **Time-series Storage**: DuckDB for high-performance analytics
- **Aggregation**: Hourly, daily cluster summaries
- **Performance Tracking**: Instance placement efficiency
- **Alerting**: Automatic threshold-based notifications

## 🔄 Message Flow Examples

### **Instance Creation Flow**
```
1. Client → Control Plane: POST /instances/create
2. Control Plane → Scheduler: Find optimal node
3. Control Plane → Worker Node: Create instance request
4. Worker Node → Container Manager: Execute creation
5. Worker Node → Control Plane: Creation complete event
6. Control Plane → Client: Instance details response
```

### **Node Failure Recovery**
```
1. Control Plane: Detect node offline (missed heartbeats)
2. Control Plane: Mark node as offline
3. Control Plane: Get instances assigned to failed node
4. Control Plane → Scheduler: Find alternative nodes
5. Control Plane → New Nodes: Migrate instances
6. Control Plane: Update instance assignments
```

## 🚀 Deployment Modes

### **Single Node Mode**
- Control plane and worker combined in one process
- SQLite for local storage
- Ideal for development and small deployments

### **Distributed Mode**
- Separate control plane process
- Multiple worker nodes across machines
- PostgreSQL for shared metadata
- Horizontal scalability

## 🔒 Security Considerations

### **Network Security**
- NNG TCP connections with optional TLS
- Node authentication via shared keys
- Network segmentation for worker nodes

### **Container Isolation**
- SystemD-nspawn namespace isolation
- Resource limits (CPU, memory, disk)
- Filesystem boundaries and permissions

### **Access Control**
- Instance access keys for authentication
- Node-level permissions and capabilities
- Audit logging for all operations

This architecture provides the foundation for a highly scalable, fault-tolerant container management system that can efficiently manage thousands of instances across multiple nodes while maintaining simplicity and performance.