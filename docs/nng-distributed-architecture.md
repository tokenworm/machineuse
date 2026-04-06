# Machineuse v3.0 - Pure NNG Distributed Architecture

## 🎯 Simplified Architecture Goals

**Key Changes from v2.0:**
- ❌ **Remove FastQueue dependency** - Use pure NNG for all communication
- ✅ **Flexible storage abstraction** - SQLite OR PostgreSQL via unified interface
- ✅ **Local node storage** - SQLite + DuckDB with abstractions
- ✅ **Single or multi-node deployment** - Same codebase scales from 1→N nodes
- ✅ **Pure NNG messaging** - All inter-component communication

## 🏗 Simplified Architecture

### **Single Node Mode (Development/Small Scale)**
```
┌─────────────────────────────────────────────────────────┐
│                 Single Node                             │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐     │
│  │ Control API │  │ NNG Worker  │  │ Containers  │     │
│  │(Storage: PG)│──│(Storage: SQ)│──│(systemd-ns) │     │
│  └─────────────┘  └─────────────┘  └─────────────┘     │
│         │                  │               │          │
│         │     ┌─────────────┐               │          │
│         └─────│ NNG LoopBack│───────────────┘          │
│               └─────────────┘                          │
└─────────────────────────────────────────────────────────┘
```

### **Multi-Node Mode (Production/Scale)**
```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│ Control Plane   │    │  Worker Node 1  │    │  Worker Node 2  │
│                 │    │                 │    │                 │
│ ┌─────────────┐ │    │ ┌─────────────┐ │    │ ┌─────────────┐ │
│ │   Web API   │ │    │ │ Node Agent  │ │    │ │ Node Agent  │ │
│ │  Scheduler  │ │────│ │ Containers  │ │    │ │ Containers  │ │
│ │Storage: PG/SQ│ │    │ │Storage: SQ  │ │    │ │Storage: SQ  │ │
│ └─────────────┘ │    │ └─────────────┘ │    │ └─────────────┘ │
│                 │    │                 │    │                 │
│  NNG Patterns   │    │  NNG Patterns   │    │  NNG Patterns   │
│  REQ/REP, PUB   │    │  REP, SUB, PULL │    │  REP, SUB, PULL │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## 🔄 NNG Communication Patterns

### **Pattern 1: REQ/REP (Control ↔ Worker)**
```python
# Control Plane sends commands to specific workers
control_socket = nng.Req0()
control_socket.send(json.dumps({
    "type": "create_instance",
    "instance_config": {...},
    "node_id": "worker_001"
}))

response = json.loads(control_socket.recv())
# {"success": True, "instance_id": "inst_123", "urls": {...}}
```

### **Pattern 2: PUB/SUB (Control → All Workers)**
```python
# Control Plane broadcasts to all workers
pub_socket = nng.Pub0()
pub_socket.send(json.dumps({
    "type": "config_update",
    "new_config": {...},
    "apply_time": "2024-01-01T00:00:00Z"
}))

# Workers subscribe and receive
sub_socket = nng.Sub0()
sub_socket.subscribe("")  # Subscribe to all topics
message = json.loads(sub_socket.recv())
```

### **Pattern 3: PUSH/PULL (Work Distribution)**
```python
# Control Plane pushes work to available workers
push_socket = nng.Push0()
push_socket.send(json.dumps({
    "type": "background_task",
    "task": "cleanup_old_snapshots",
    "parameters": {...}
}))

# Workers pull work when available
pull_socket = nng.Pull0()
work = json.loads(pull_socket.recv())
```

## 💾 Flexible Storage Architecture

### **Storage Abstraction Layer**
```python
class StorageProvider(ABC):
    """Universal storage interface for both control plane and workers."""

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize storage (create tables, etc.)"""

    @abstractmethod
    async def store_instance(self, instance: InstanceData) -> str:
        """Store instance metadata"""

    @abstractmethod
    async def get_instance(self, instance_id: str) -> Optional[InstanceData]:
        """Retrieve instance by ID"""

    @abstractmethod
    async def list_instances(self, filters: Dict = None) -> List[InstanceData]:
        """List instances with optional filtering"""

class AnalyticsProvider(ABC):
    """Analytics storage for time-series data."""

    @abstractmethod
    async def record_metrics(self, metrics: MetricsData) -> None:
        """Store performance/usage metrics"""

    @abstractmethod
    async def query_metrics(self, query: MetricsQuery) -> List[MetricsData]:
        """Query metrics with time range and filters"""
```

### **Storage Implementations**

**Control Plane Storage (PostgreSQL/SQLite):**
```python
class ControlPlaneStorage:
    def __init__(self, storage_type: str, connection_string: str):
        if storage_type == "postgresql":
            self.primary = PostgreSQLProvider(connection_string)
        elif storage_type == "sqlite":
            self.primary = SQLiteProvider(connection_string)
        else:
            raise ValueError(f"Unsupported storage type: {storage_type}")

        # Analytics always uses DuckDB for control plane
        self.analytics = DuckDBProvider(f"{connection_string}_analytics.db")
```

**Worker Node Storage (Always SQLite + DuckDB):**
```python
class WorkerNodeStorage:
    def __init__(self, node_id: str, data_dir: str = "/var/lib/machineuse"):
        # Local SQLite for operational data
        self.primary = SQLiteProvider(f"{data_dir}/{node_id}.db")

        # Local DuckDB for analytics/metrics
        self.analytics = DuckDBProvider(f"{data_dir}/{node_id}_analytics.db")

        # Node-specific configuration
        self.node_id = node_id
        self.data_dir = Path(data_dir)
```

### **Unified Storage Factory**
```python
class StorageFactory:
    @staticmethod
    def create_control_plane_storage(config: Dict) -> ControlPlaneStorage:
        """Create storage for control plane based on config."""
        storage_type = config.get("type", "sqlite")
        connection_string = config.get("connection_string")
        return ControlPlaneStorage(storage_type, connection_string)

    @staticmethod
    def create_worker_storage(node_id: str, data_dir: str) -> WorkerNodeStorage:
        """Create storage for worker node (always SQLite + DuckDB)."""
        return WorkerNodeStorage(node_id, data_dir)
```

## 🚀 Deployment Flexibility

### **Single Node Deployment**
```python
class SingleNodeMachineuse:
    """Run control plane and worker in same process."""

    def __init__(self, config: Dict):
        # Use loopback NNG for internal communication
        self.nng_address = "inproc://machineuse-internal"

        # Storage can be SQLite or PostgreSQL
        self.storage = StorageFactory.create_control_plane_storage(config["storage"])

        # Both control and worker components
        self.control_plane = ControlPlane(self.storage, self.nng_address)
        self.worker_node = WorkerNode("local", self.nng_address)

    async def start(self):
        """Start both components in single process."""
        await self.control_plane.start()
        await self.worker_node.start()

        # Internal NNG communication
        await self.setup_internal_communication()
```

### **Multi-Node Deployment**
```python
class DistributedMachineuse:
    """Separate control plane and worker processes."""

    # Control Plane Process
    class ControlPlane:
        def __init__(self, config: Dict):
            self.storage = StorageFactory.create_control_plane_storage(config["storage"])
            self.nng_address = config["nng_bind_address"]  # "tcp://*:5555"
            self.scheduler = NodeScheduler()

    # Worker Node Process
    class WorkerNode:
        def __init__(self, node_id: str, control_plane_address: str):
            self.storage = StorageFactory.create_worker_storage(node_id, "/var/lib/machineuse")
            self.control_plane_address = control_plane_address  # "tcp://control:5555"
            self.node_agent = NodeAgent(node_id)
```

## 🔧 Implementation Components

### **1. NNG Communication Layer**
```python
class NNGCommunication:
    """Pure NNG messaging without FastQueue."""

    def __init__(self):
        self.sockets = {}
        self.patterns = {
            "req_rep": self.setup_req_rep,
            "pub_sub": self.setup_pub_sub,
            "push_pull": self.setup_push_pull
        }

    async def setup_req_rep(self, address: str, is_server: bool):
        """Setup REQ/REP pattern for direct communication."""
        if is_server:
            socket = nng.Rep0()
            socket.listen(address)
        else:
            socket = nng.Req0()
            socket.dial(address)
        return socket

    async def send_request(self, socket, message: Dict) -> Dict:
        """Send request and wait for response."""
        socket.send(json.dumps(message).encode())
        response = socket.recv()
        return json.loads(response.decode())

    async def handle_requests(self, socket, handler_func):
        """Handle incoming requests continuously."""
        while True:
            try:
                message = json.loads(socket.recv().decode())
                response = await handler_func(message)
                socket.send(json.dumps(response).encode())
            except Exception as e:
                error_response = {"error": str(e), "success": False}
                socket.send(json.dumps(error_response).encode())
```

### **2. Node Agent (Worker Side)**
```python
class NodeAgent:
    """Runs on worker nodes, handles NNG communication with control plane."""

    def __init__(self, node_id: str, control_plane_address: str):
        self.node_id = node_id
        self.control_plane_address = control_plane_address
        self.storage = StorageFactory.create_worker_storage(node_id, "/var/lib/machineuse")
        self.nng = NNGCommunication()
        self.container_manager = ContainerManager()

    async def start(self):
        """Start node agent and register with control plane."""
        # Setup NNG communication
        self.req_socket = await self.nng.setup_req_rep(self.control_plane_address, is_server=False)
        self.sub_socket = await self.nng.setup_pub_sub(self.control_plane_address.replace(":5555", ":5556"), is_server=False)

        # Register with control plane
        await self.register_node()

        # Start request handling loop
        asyncio.create_task(self.handle_control_requests())

        # Start heartbeat
        asyncio.create_task(self.heartbeat_loop())

    async def register_node(self):
        """Register this node with control plane."""
        registration = {
            "type": "register_node",
            "node_id": self.node_id,
            "capabilities": await self.get_node_capabilities(),
            "address": f"tcp://{self.get_local_ip()}:6000"
        }

        response = await self.nng.send_request(self.req_socket, registration)
        if response.get("success"):
            print(f"✅ Node {self.node_id} registered successfully")
        else:
            raise Exception(f"Failed to register node: {response.get('error')}")

    async def handle_create_instance(self, request: Dict) -> Dict:
        """Handle instance creation request from control plane."""
        try:
            instance_config = request["instance_config"]

            # Create instance using existing v2.0 components
            instance_data = await self.container_manager.create_instance(instance_config)

            # Store locally
            await self.storage.primary.store_instance(instance_data)

            return {
                "success": True,
                "instance_id": instance_data.instance_id,
                "node_id": self.node_id,
                "urls": self.generate_instance_urls(instance_data)
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "node_id": self.node_id
            }
```

### **3. Control Plane Coordinator**
```python
class ControlPlaneCoordinator:
    """Manages global state and coordinates worker nodes via NNG."""

    def __init__(self, config: Dict):
        self.storage = StorageFactory.create_control_plane_storage(config["storage"])
        self.nng = NNGCommunication()
        self.scheduler = ResourceAwareScheduler()
        self.node_registry = {}

    async def start(self):
        """Start control plane services."""
        # Setup NNG server sockets
        self.rep_socket = await self.nng.setup_req_rep("tcp://*:5555", is_server=True)
        self.pub_socket = await self.nng.setup_pub_sub("tcp://*:5556", is_server=True)

        # Start request handling
        asyncio.create_task(self.nng.handle_requests(self.rep_socket, self.handle_worker_request))

        # Start periodic tasks
        asyncio.create_task(self.health_monitor_loop())

    async def handle_worker_request(self, message: Dict) -> Dict:
        """Handle requests from worker nodes."""
        message_type = message.get("type")

        if message_type == "register_node":
            return await self.handle_node_registration(message)
        elif message_type == "heartbeat":
            return await self.handle_node_heartbeat(message)
        elif message_type == "instance_created":
            return await self.handle_instance_created(message)
        else:
            return {"success": False, "error": f"Unknown message type: {message_type}"}

    async def create_instance_api(self, request: InstanceCreationRequest) -> Dict:
        """API endpoint for instance creation."""
        # Select node using scheduler
        available_nodes = [node for node in self.node_registry.values() if node["healthy"]]
        if not available_nodes:
            raise HTTPException(status_code=503, detail="No healthy nodes available")

        selected_node = self.scheduler.select_node(available_nodes, request)

        # Send creation request to selected node via NNG
        node_request = {
            "type": "create_instance",
            "instance_config": request.dict(),
            "request_id": f"req_{secrets.token_hex(8)}"
        }

        # Get node's NNG address and send request
        node_address = selected_node["address"]
        node_socket = await self.nng.setup_req_rep(node_address, is_server=False)

        response = await self.nng.send_request(node_socket, node_request)

        if response["success"]:
            # Store instance assignment in control plane storage
            await self.storage.primary.store_instance_assignment(
                response["instance_id"],
                selected_node["node_id"]
            )

        return response
```

## 📦 Package Structure Refactor

```
machineuse/
├── core/
│   ├── storage/
│   │   ├── __init__.py
│   │   ├── base.py              # Abstract storage interfaces
│   │   ├── sqlite_provider.py   # SQLite implementation
│   │   ├── postgresql_provider.py # PostgreSQL implementation
│   │   ├── duckdb_provider.py   # DuckDB analytics
│   │   └── factory.py           # Storage factory
│   ├── nng/
│   │   ├── __init__.py
│   │   ├── communication.py     # NNG patterns and messaging
│   │   ├── protocols.py         # Message protocols
│   │   └── utils.py             # NNG utilities
│   ├── containers/
│   │   ├── __init__.py
│   │   ├── manager.py           # Container lifecycle management
│   │   ├── snapshots.py         # Snapshot management
│   │   └── monitoring.py        # Resource monitoring
│   └── [existing modules...]
├── control_plane/
│   ├── __init__.py
│   ├── coordinator.py           # Main control plane logic
│   ├── scheduler.py             # Node selection and load balancing
│   ├── api.py                   # FastAPI web interface
│   └── registry.py              # Node registry management
├── worker/
│   ├── __init__.py
│   ├── agent.py                 # Node agent
│   ├── handlers.py              # Request handlers
│   └── supervisor.py            # Local process management
├── deployment/
│   ├── __init__.py
│   ├── single_node.py           # Single node deployment
│   ├── distributed.py          # Multi-node deployment
│   └── config.py                # Configuration management
└── cli/
    ├── __init__.py
    ├── control_plane.py         # Control plane CLI
    ├── worker.py                # Worker node CLI
    └── single_node.py           # Single node CLI
```

## 🎯 Benefits of This Architecture

### **Simplified Dependencies**
- ❌ **No FastQueue** - One less dependency to manage
- ✅ **Pure NNG** - Direct, efficient communication
- ✅ **Flexible storage** - Use what you have (SQLite/PostgreSQL)

### **Deployment Flexibility**
- 🔄 **Same codebase** for single node and multi-node
- 🚀 **Easy scaling** from development to production
- 🔧 **Simple configuration** switches between modes

### **Performance Benefits**
- ⚡ **Direct NNG messaging** - No message broker overhead
- 💾 **Local storage** on workers - Fast data access
- 🎯 **Targeted communication** - Only send messages where needed

### **Operational Simplicity**
- 📦 **Fewer moving parts** - No separate queue system
- 🔍 **Clear communication paths** - Direct node-to-control messaging
- 🛠 **Easy debugging** - NNG message tracing

## 📋 Next Steps

1. **Remove FastQueue dependencies** from current v2.0
2. **Implement NNG communication layer**
3. **Create flexible storage abstraction**
4. **Build node agent for worker communication**
5. **Implement control plane coordinator**

This architecture gives you a clean, scalable system that can run as a single process for development or scale to hundreds of nodes for production - all with the same codebase and pure NNG communication! 🚀