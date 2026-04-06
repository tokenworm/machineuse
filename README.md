# Machineuse v2.0

Machineuse is a distributed container management system that creates and manages isolated browser instances across multiple nodes. Built with pure NNG messaging, it provides horizontal scalability, intelligent load balancing, and efficient resource management through snapshot-based dormancy.

## Features

- 🏗️ **Distributed Architecture** - Horizontally scalable across multiple worker nodes
- 🔗 **Pure NNG Messaging** - High-performance communication without external brokers
- 🤖 **Intelligent Scheduling** - Automatic placement based on node capabilities and load
- 🔒 **Container Isolation** - SystemD-nspawn containers with dedicated resources
- 📊 **Real-time Metrics** - Comprehensive monitoring with time-series analytics
- ⚡ **Snapshot Dormancy** - Resource-efficient pause/resume with filesystem snapshots
- 🔄 **Auto-healing** - Automatic failure detection and instance migration
- 🎯 **Flexible Storage** - SQLite for nodes, PostgreSQL option for control plane

## Quick Start

### Single Node Deployment
```bash
# Clone and setup
git clone https://github.com/your-username/machineuse.git
cd machineuse
poetry install

# Start worker node (includes control plane)
python -m machineuse.nodes.agent worker-1 --control-plane

# Create your first instance
machineuse-cli create --image ubuntu:22.04
```

### Distributed Deployment
```bash
# Start control plane
python -m machineuse.nodes.control_plane --bind tcp://*:5000

# Start worker nodes (on different machines)
python -m machineuse.nodes.agent worker-1 tcp://control-plane:5000
python -m machineuse.nodes.agent worker-2 tcp://control-plane:5000

# Create distributed instance
machineuse-cli create --image ubuntu:22.04 --node-preference worker-2
```

## Usage Examples

### Python Library
```python
from machineuse.nodes import WorkerNodeAgent, ControlPlaneNode
from machineuse.client import ClusterManager

# Connect to distributed cluster
client = ClusterManager("tcp://control-plane:5000")

# Create instance with scheduling
instance = client.create_instance(
    image="ubuntu:22.04",
    config={"memory_gb": 4, "cpu_cores": 2}
)
print(f"Instance {instance.id} scheduled on {instance.node_id}")

# Monitor cluster
cluster_status = client.get_cluster_status()
print(f"Cluster utilization: {cluster_status['utilization']}%")
```

### CLI
```bash
# Instance management
machineuse-cli create --image ubuntu:22.04        # Create instance
machineuse-cli list --node worker-1               # List instances on node
machineuse-cli delete <id>                        # Delete instance
machineuse-cli dormant <id>                       # Make instance dormant
machineuse-cli revive <id>                        # Revive dormant instance

# Cluster management
machineuse-cli nodes list                         # List all nodes
machineuse-cli cluster status                     # Cluster overview
machineuse-cli metrics --node worker-1            # Node metrics
```

### NNG Messaging API
```python
from machineuse.core.messaging import MessagingClient

# Direct NNG communication
client = MessagingClient("my-client")
await client.connect_request_socket("tcp://worker-1:5555")

# Send requests
response = await client.send_request(
    endpoint="/instances/create",
    data={"image": "ubuntu:22.04", "config": {}}
)
```

### Testing
```bash
# Run comprehensive tests
poetry run pytest --cov=machineuse

# Run system integration tests
./scripts/test_system.py

# Run load testing
./scripts/test_system.py --stress
```

## Documentation

- 📖 [Installation Guide](docs/installation.md) - Single-node and distributed setup
- 🏗️ [Distributed Architecture](docs/distributed-architecture.md) - NNG-based system design
- 🔌 [NNG Messaging](docs/nng-messaging.md) - Communication protocols and patterns
- 🤖 [Scheduling & Load Balancing](docs/scheduling.md) - Intelligent instance placement
- 📊 [Metrics & Monitoring](docs/metrics.md) - Real-time analytics and health checks
- ⚡ [Snapshot Management](docs/snapshots.md) - Dormancy and revival system
- 🖥️ [CLI Reference](docs/cli.md) - Command-line interface guide
- 🧪 [Testing Guide](docs/testing.md) - Testing distributed systems
- 👨‍💻 [Development](docs/development.md) - Contributing and development setup

## Requirements

### Core Dependencies
- Ubuntu/Debian system with systemd-nspawn support
- Python 3.11+ and Poetry
- Root/sudo access for container management

### For Distributed Deployment
- Multiple Linux nodes with network connectivity
- NNG library (`pip install pynng`)
- Optional: PostgreSQL for control plane metadata
- Optional: DuckDB for analytics (auto-installed)

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass: `poetry run pytest`
5. Submit a pull request

See [Development Guide](docs/development.md) for detailed instructions.

## License

MIT License - see [LICENSE](LICENSE) for details.