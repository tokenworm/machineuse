# Machineuse v3.0 - Distributed Architecture Proposal

## 🎯 Overview

Evolution of Machineuse v2.0 from a single-node queue-based system to a horizontally scalable, distributed Browser-as-a-Service platform using NNG communication between control plane and worker nodes.

## 🏗 Architectural Transformation

### **Current State (v2.0)**
```
Single Node Architecture:
┌─────────────────────────────────────────────────────────┐
│                 Single Machine                          │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐     │
│  │   Web API   │  │ FastQueue   │  │ Containers  │     │
│  │  (FastAPI)  │──│  (Tasks)    │──│(systemd-ns) │     │
│  └─────────────┘  └─────────────┘  └─────────────┘     │
└─────────────────────────────────────────────────────────┘
```

### **Target State (v3.0)**
```
Distributed Control Plane + Worker Nodes:
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│ Control Plane   │    │   Worker Node   │    │   Worker Node   │
│   (Metadata)    │────│      (Core)     │    │      (Core)     │
│                 │    │                 │    │                 │
│ ┌─────────────┐ │    │ ┌─────────────┐ │    │ ┌─────────────┐ │
│ │   Web API   │ │    │ │ Node Agent  │ │    │ │ Node Agent  │ │
│ │  Metadata   │ │    │ │ Containers  │ │    │ │ Containers  │ │
│ │  Scheduler  │ │────│ │ FastQueue   │ │    │ │ FastQueue   │ │
│ └─────────────┘ │    │ └─────────────┘ │    │ └─────────────┘ │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## 🎯 Component Responsibilities

### **Control Plane (Metadata Management)**
**Primary Functions:**
- ✅ **Instance metadata** (instance IDs, keys, node assignments)
- ✅ **Node registration** and health monitoring
- ✅ **Scheduling decisions** (which node gets new instances)
- ✅ **API gateway** (public-facing FastAPI)
- ✅ **Global state coordination**

**Storage Components:**
- **Metadata Database**: Instance assignments, node states, global configuration
- **Analytics Aggregation**: Cross-node usage data collection
- **Configuration Management**: Global settings, node policies

**Services:**
```python
class ControlPlane:
    def __init__(self, external_db_url):
        self.metadata_db = MetadataDB(external_db_url)  # PostgreSQL cluster
        self.node_registry = NodeRegistry()
        self.scheduler = ResourceAwareScheduler()
        self.api_gateway = FastAPI()
        self.nng_coordinator = NNGCoordinator()
```

### **Worker Node (Core Execution)**
**Primary Functions:**
- ✅ **Container management** (systemd-nspawn operations)
- ✅ **Local FastQueue worker** (task execution)
- ✅ **Node agent** (communicates with control plane)
- ✅ **Resource monitoring** (CPU, memory, container health)
- ✅ **Local snapshot management**
- ✅ **Heartbeat/health reporting**

**Services:**
```python
class WorkerNode:
    def __init__(self, control_plane_address, node_id):
        self.node_agent = NodeAgent(control_plane_address, node_id)
        self.container_manager = ContainerManager()
        self.fastqueue_worker = FastQueueWorker()
        self.resource_monitor = ResourceMonitor()
        self.snapshot_manager = LocalSnapshotManager()
```

## 🔄 NNG Communication Patterns

### **Hybrid Communication Strategy**

**1. REQ/REP Pattern - Direct Operations**
```python
# Control Plane → Worker Node (synchronous operations)
- create_instance(config) → instance_created(details)
- get_instance_status(id) → status_response(data)
- delete_instance(id) → deletion_confirmed()
- node_health_check() → health_report(metrics)
```

**2. PUB/SUB Pattern - Broadcasting**
```python
# Control Plane → All Workers (broadcast messages)
- config_update(new_settings)
- shutdown_signal(graceful_timeout)
- policy_change(updated_policies)
- global_maintenance_mode(enabled/disabled)
```

**3. PUSH/PULL Pattern - Task Distribution**
```python
# Integrated with FastQueue for work distribution
- background_cleanup_tasks
- resource_monitoring_tasks
- snapshot_creation_tasks
- analytics_collection_tasks
```

**4. PAIR Pattern - Dedicated Channels**
```python
# Control Plane ↔ Worker Node (dedicated per-node communication)
- persistent_node_connection(node_id)
- streaming_metrics(continuous_data)
- real_time_status_updates
```

### **Message Protocol Design**
```python
# Standard NNG Message Format
{
    "type": "create_instance",
    "request_id": "req_abc123",
    "node_id": "worker_node_01",
    "timestamp": "2024-01-01T00:00:00Z",
    "payload": {
        "instance_config": {...},
        "scheduling_hints": {...}
    },
    "response_address": "tcp://control-plane:5555",
    "timeout_seconds": 300
}
```

## 📊 Scheduling Strategy Options

### **Option A: Round-Robin Scheduling**
```python
class RoundRobinScheduler:
    def select_node(self, available_nodes):
        return available_nodes[self.current_index % len(available_nodes)]
```
**Pros:** Simple, even distribution
**Cons:** Ignores resource utilization

### **Option B: Resource-Based Scheduling**
```python
class ResourceAwareScheduler:
    def select_node(self, available_nodes, instance_requirements):
        suitable_nodes = [n for n in available_nodes
                         if n.can_accommodate(instance_requirements)]
        return min(suitable_nodes, key=lambda n: n.current_load_score())
```
**Pros:** Optimal resource utilization
**Cons:** More complex, requires real-time metrics

### **Option C: Affinity-Based Scheduling**
```python
class AffinityScheduler:
    def select_node(self, available_nodes, user_context):
        # Place user's instances on same node for better performance
        user_nodes = self.get_user_existing_nodes(user_context.user_id)
        if user_nodes and user_nodes[0].has_capacity():
            return user_nodes[0]
        return self.fallback_scheduler.select_node(available_nodes)
```
**Pros:** Better performance for related instances
**Cons:** Can lead to uneven distribution

### **Option D: Hybrid Scheduling (Recommended)**
```python
class HybridScheduler:
    def select_node(self, available_nodes, context):
        # 1. Filter by resource requirements
        capable_nodes = self.filter_by_capacity(available_nodes, context.requirements)

        # 2. Apply affinity preferences if beneficial
        if context.affinity_hints:
            preferred_nodes = self.apply_affinity(capable_nodes, context.affinity_hints)
            if preferred_nodes:
                capable_nodes = preferred_nodes

        # 3. Select by load balancing
        return min(capable_nodes, key=lambda n: n.load_score())
```

## 🔄 Data Flow Designs

### **Instance Creation Flow**
```
1. User → Control Plane API: POST /v3/instances
   └─ Authentication & validation

2. Control Plane → Scheduler: Find optimal node
   └─ Resource requirements analysis
   └─ Node capacity evaluation
   └─ Affinity considerations

3. Control Plane → Selected Node: NNG REQ/REP
   └─ Message: create_instance(config)
   └─ Timeout: 300 seconds

4. Node → Container Manager: systemd-nspawn setup
   └─ Container creation
   └─ Network configuration
   └─ Resource allocation

5. Node → Control Plane: NNG Response
   └─ Instance details (ID, ports, status)
   └─ Node assignment confirmation

6. Control Plane → Metadata DB: Store assignment
   └─ Instance → Node mapping
   └─ Global state update

7. Control Plane → User: HTTP Response
   └─ Instance URLs and encrypted key
   └─ Node assignment (optional)
```

### **Instance Access Flow**
```
1. User → Control Plane API: GET /v3/instances/{id}/status
   └─ Instance key authentication

2. Control Plane → Metadata DB: Node lookup
   └─ Query: which node has instance {id}?
   └─ Response: node_worker_03

3. Control Plane → Node: NNG REQ/REP
   └─ Message: get_instance_status(id)
   └─ Real-time status request

4. Node → Container Manager: Status check
   └─ Container health
   └─ Resource usage
   └─ Activity metrics

5. Node → Control Plane: NNG Response
   └─ Current status data
   └─ Performance metrics

6. Control Plane → User: HTTP Response
   └─ Aggregated status
   └─ URLs and access info
```

### **Node Health Monitoring Flow**
```
1. Worker Nodes → Control Plane: Heartbeat (every 30s)
   └─ NNG PUB/SUB pattern
   └─ Resource metrics
   └─ Container counts
   └─ Error reports

2. Control Plane → Health Monitor: Process metrics
   └─ Update node status
   └─ Check thresholds
   └─ Detect failures

3. Control Plane → Scheduler: Update node weights
   └─ Available capacity
   └─ Performance scores
   └─ Health status

4. Control Plane → Metadata DB: Store node state
   └─ Historical metrics
   └─ Availability tracking
```

## 🏛 Architecture Decision Points

### **A. Control Plane Design Options**

**Option 1: Lightweight Coordinator (Recommended)**
```python
class ControlPlane:
    """Thin layer that coordinates but doesn't store state."""
    def __init__(self, external_db_url):
        self.metadata_db = PostgreSQLCluster(external_db_url)
        self.node_registry = NodeRegistry()
        self.scheduler = HybridScheduler()
        self.api_gateway = FastAPI()
```
**Pros:** Simple scaling, external DB expertise, stateless control plane
**Cons:** Network dependency, external DB operational complexity

**Option 2: Embedded State with Replication**
```python
class ControlPlane:
    """Control plane with embedded SQLite + replication."""
    def __init__(self):
        self.local_db = ReplicatedSQLite()
        self.node_registry = NodeRegistry()
        self.consensus = RaftConsensus()
```
**Pros:** Self-contained, no external dependencies
**Cons:** Complex replication, consensus protocols, operational overhead

### **B. Worker Node Agent Design**

```python
class NodeAgent:
    """Runs on each worker node, manages local operations."""

    def __init__(self, control_plane_address, node_id):
        self.control_plane = NNGClient(control_plane_address)
        self.node_id = node_id
        self.container_manager = SystemdNspawnManager()
        self.fastqueue_worker = FastQueueWorker(
            task_modules=["machineuse.core.tasks"]
        )
        self.resource_monitor = ResourceMonitor()
        self.heartbeat_interval = 30  # seconds

    async def start(self):
        """Start all node services."""
        await self.register_with_control_plane()
        await self.start_heartbeat_loop()
        await self.start_task_processing()

    async def register_with_control_plane(self):
        """Initial registration and capability announcement."""
        registration = {
            "node_id": self.node_id,
            "capabilities": {
                "max_containers": 50,
                "cpu_cores": psutil.cpu_count(),
                "memory_gb": psutil.virtual_memory().total // (1024**3),
                "storage_gb": shutil.disk_usage("/").total // (1024**3)
            },
            "endpoints": {
                "nng_address": f"tcp://{self.get_local_ip()}:6000",
                "fastqueue_discovery": f"tcp://{self.get_local_ip()}:6001"
            }
        }

        response = await self.control_plane.request("register_node", registration)
        self.node_token = response["node_token"]

    async def handle_create_instance(self, request):
        """Create instance locally and report back."""
        try:
            # Create via existing lifecycle manager
            instance_data = await self.container_manager.create_instance(
                request["instance_config"]
            )

            return {
                "success": True,
                "instance_data": instance_data,
                "node_assignment": self.node_id
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "node_id": self.node_id
            }
```

### **C. Network Communication Protocol**

**Message Types:**
```python
# Control Plane → Worker Node
CONTROL_TO_WORKER_MESSAGES = {
    "create_instance": "Create new browser instance",
    "delete_instance": "Remove instance and cleanup",
    "get_instance_status": "Return current instance state",
    "health_check": "Node health and capacity report",
    "update_config": "Apply new configuration",
    "graceful_shutdown": "Prepare for node shutdown"
}

# Worker Node → Control Plane
WORKER_TO_CONTROL_MESSAGES = {
    "register_node": "Initial node registration",
    "heartbeat": "Periodic health and metrics",
    "instance_created": "Instance creation completed",
    "instance_failed": "Instance creation/operation failed",
    "resource_alert": "Resource threshold exceeded",
    "shutdown_complete": "Node shutdown finished"
}

# Broadcast Messages (Control Plane → All Workers)
BROADCAST_MESSAGES = {
    "config_update": "Global configuration change",
    "maintenance_mode": "Enter/exit maintenance mode",
    "shutdown_signal": "Cluster shutdown initiated"
}
```

## 🚀 Implementation Phases

### **Phase 1: Core Split & Communication**
**Objective:** Separate control plane from worker node execution

**Deliverables:**
1. **Extract core components** from current v2.0
   - Move container management to worker node
   - Keep API and metadata in control plane

2. **Implement NodeAgent** class
   - Basic NNG communication
   - Container management delegation
   - Resource monitoring

3. **Design NNG protocol**
   - Message formats and types
   - Request/response patterns
   - Error handling

4. **Basic control plane coordinator**
   - Node registration
   - Simple scheduling (round-robin)
   - Instance assignment tracking

**Timeline:** 2-3 weeks
**Success Criteria:** Single control plane + single worker node operational

### **Phase 2: Distributed Metadata & Multi-Node**
**Objective:** Support multiple worker nodes with proper metadata management

**Deliverables:**
1. **Control plane metadata management**
   - PostgreSQL integration
   - Instance → Node mapping
   - Global configuration store

2. **Node registry and discovery**
   - Dynamic node registration
   - Capability advertisement
   - Health monitoring

3. **Multi-node instance assignment**
   - Resource-aware scheduling
   - Load balancing algorithms
   - Node failure detection

**Timeline:** 3-4 weeks
**Success Criteria:** Control plane + 3 worker nodes, automatic scheduling

### **Phase 3: Advanced Scheduling & Monitoring**
**Objective:** Production-ready scheduling and observability

**Deliverables:**
1. **Hybrid scheduling strategy**
   - Resource-based placement
   - Affinity considerations
   - Performance optimization

2. **Comprehensive monitoring**
   - Real-time metrics collection
   - Cross-node analytics
   - Performance dashboards

3. **Fault tolerance**
   - Node failure handling
   - Instance migration (if needed)
   - Graceful degradation

**Timeline:** 4-5 weeks
**Success Criteria:** Production-ready cluster management

### **Phase 4: High Availability & Advanced Features**
**Objective:** Enterprise-grade reliability and scaling

**Deliverables:**
1. **Control plane HA** (optional)
   - Multiple control plane instances
   - Leader election
   - State synchronization

2. **Advanced features**
   - Instance migration between nodes
   - Rolling updates
   - Cluster auto-scaling

3. **Security hardening**
   - mTLS between components
   - Authentication and authorization
   - Network policies

**Timeline:** 5-6 weeks
**Success Criteria:** Highly available, secure, auto-scaling cluster

## 💭 Key Design Questions

### **1. Deployment Model**
**Question:** Do you envision Docker containers for nodes, or bare metal/VMs?

**Options:**
- **Bare Metal/VMs:** Better performance, systemd-nspawn native support
- **Docker Containers:** Easier deployment, orchestration with Kubernetes
- **Hybrid:** Control plane in containers, workers on VMs

### **2. Network Topology**
**Question:** Should nodes discover each other, or only communicate through control plane?

**Options:**
- **Hub-and-spoke:** All communication via control plane (simpler)
- **Mesh:** Nodes can communicate directly (better performance)
- **Hybrid:** Control via hub, data via direct connections

### **3. Instance Migration**
**Question:** Important for v1, or can we start with "instances stick to nodes"?

**Considerations:**
- **Sticky instances:** Simpler, but node failures lose instances
- **Migration support:** Complex but better reliability
- **Snapshot-based recovery:** Middle ground - restore on different node

### **4. Control Plane Scaling**
**Question:** Single control plane initially, or plan for HA from start?

**Recommendations:**
- **Start simple:** Single control plane with external DB
- **Plan for HA:** Design with multiple control planes in mind
- **External state:** Use PostgreSQL cluster for metadata

### **5. Storage Strategy**
**Question:** External PostgreSQL for metadata, or start with SQLite + replication?

**Recommendations:**
- **External PostgreSQL:** Better for production, proven scalability
- **SQLite + replication:** Simpler deployment, more complex consensus
- **Hybrid approach:** SQLite for development, PostgreSQL for production

### **6. Security Model**
**Question:** mTLS between components, or start with simple TCP?

**Phase approach:**
- **Phase 1-2:** Simple TCP for development
- **Phase 3:** Add authentication tokens
- **Phase 4:** Full mTLS implementation

## ✅ Expected Benefits

### **Horizontal Scalability**
- **Add worker nodes** without API downtime
- **Scale compute capacity** independently from control plane
- **Geographic distribution** of worker nodes possible

### **Resource Efficiency**
- **Smart scheduling** based on real-time resource usage
- **Load balancing** across available nodes
- **Resource isolation** between different workloads

### **Fault Tolerance**
- **Node failures** don't affect control plane or other nodes
- **Graceful degradation** when nodes become unavailable
- **Quick recovery** through snapshot restoration

### **Operational Benefits**
- **Clean separation** between control and execution
- **Independent scaling** of different components
- **Easier maintenance** and updates per component
- **Better observability** with centralized monitoring

This distributed architecture would transform Machineuse into a truly enterprise-grade Browser-as-a-Service platform capable of managing hundreds of worker nodes and thousands of browser instances across multiple data centers.

## 📋 Next Steps

1. **Review and approve** this architectural proposal
2. **Finalize design decisions** for Phase 1 implementation
3. **Set up development environment** for distributed testing
4. **Begin Phase 1 implementation** with core component separation

Would you like to proceed with Phase 1 implementation, or should we refine any aspects of this distributed architecture design?