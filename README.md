# Machineuse

[![CI](https://github.com/dotcommoners/machineuse/actions/workflows/ci.yml/badge.svg)](https://github.com/dotcommoners/machineuse/actions/workflows/ci.yml)
[![Coverage](https://codecov.io/gh/dotcommoners/machineuse/branch/main/graph/badge.svg)](https://codecov.io/gh/dotcommoners/machineuse)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Documentation](https://img.shields.io/badge/docs-online-green.svg)](https://docs.dotcommoners.com/machineuse/)
[![Docker](https://img.shields.io/badge/docker-ready-blue.svg)](https://github.com/dotcommoners/machineuse/pkgs/container/machineuse)
[![Website](https://img.shields.io/badge/website-machineuse-6ee7b7.svg)](https://docs.dotcommoners.com/machineuse/)

> **Distributed container management for browser automation at scale** — Create, schedule, and manage isolated browser instances across multiple nodes with intelligent load balancing and snapshot-based dormancy.

> Website: **[docs.dotcommoners.com/machineuse](https://docs.dotcommoners.com/machineuse/)** · Part of **[dotcommoners](https://www.dotcommoners.com)** — open-source infrastructure for the commons.

---

## Features

- **Distributed Architecture** — Horizontally scalable across multiple worker nodes
- **Pure NNG Messaging** — High-performance communication without external brokers
- **Intelligent Scheduling** — Automatic placement based on node capabilities and load
- **Container Isolation** — SystemD-nspawn containers with dedicated resources
- **Real-time Metrics** — Comprehensive monitoring with time-series analytics
- **Snapshot Dormancy** — Resource-efficient pause/resume with filesystem snapshots
- **Auto-healing** — Automatic failure detection and instance migration
- **Flexible Storage** — SQLite for nodes, PostgreSQL option for control plane

## Quick Start

### Using Docker (Recommended)

```bash
# Clone the repository
git clone https://github.com/dotcommoners/machineuse.git
cd machineuse

# Start with Docker Compose
docker-compose up -d

# Check health
curl http://localhost:8000/health
```

### Manual Installation

```bash
# Clone and setup
git clone https://github.com/dotcommoners/machineuse.git
cd machineuse/machineuse-api
poetry install

# Start single-node deployment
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

# Or use Docker Compose for distributed mode
docker-compose -f docker-compose.distributed.yml up -d
```

## Usage

### Python Library

```python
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
status = client.get_cluster_status()
print(f"Cluster utilization: {status['utilization']}%")
```

### CLI

```bash
# Instance management
machineuse-cli create --image ubuntu:22.04    # Create instance
machineuse-cli list --node worker-1           # List instances
machineuse-cli delete <id>                    # Delete instance
machineuse-cli dormant <id>                   # Make dormant
machineuse-cli revive <id>                    # Revive instance

# Cluster management
machineuse-cli nodes list                     # List all nodes
machineuse-cli cluster status                 # Cluster overview
machineuse-cli metrics --node worker-1        # Node metrics
```

### REST API

```bash
# Health check
curl http://localhost:8000/health

# Create instance
curl -X POST http://localhost:8000/v2/instances \
  -H "Content-Type: application/json" \
  -d '{"image": "ubuntu:22.04", "config": {"memory_gb": 2}}'

# List instances
curl http://localhost:8000/v2/instances
```

## Docker Deployment

### Single Node

```bash
docker-compose up -d
```

Services:
- **machineuse-api** — FastAPI server on port 8000
- **postgres** — PostgreSQL database (optional)

### Distributed Mode

```bash
docker-compose -f docker-compose.distributed.yml up -d
```

Services:
- **control-plane** — Central coordinator
- **worker-1, worker-2** — Container execution nodes
- **postgres** — Shared metadata storage

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `MACHINEUSE_CONFIG` | Config file path | `/etc/machineuse/config.json` |
| `MACHINEUSE_LOG_LEVEL` | Log level | `INFO` |
| `MACHINEUSE_DB_URL` | PostgreSQL URL | - |
| `MACHINEUSE_MAX_INSTANCES` | Max containers per node | `50` |

## Documentation

**Full documentation:** [docs.dotcommoners.com/machineuse](https://docs.dotcommoners.com/machineuse)

- [Installation Guide](https://docs.dotcommoners.com/machineuse/getting-started/installation/) — Setup instructions
- [Quick Start](https://docs.dotcommoners.com/machineuse/getting-started/quick-start/) — Get running in 5 minutes
- [API Reference](https://docs.dotcommoners.com/machineuse/user-guide/api-reference/) — REST API documentation
- [CLI Reference](https://docs.dotcommoners.com/machineuse/user-guide/cli-reference/) — Command-line usage
- [Architecture](https://docs.dotcommoners.com/machineuse/architecture/overview/) — System design
- [Deployment](https://docs.dotcommoners.com/machineuse/deployment/docker/) — Production deployment

## Requirements

### Core Dependencies
- Ubuntu/Debian system with systemd-nspawn support
- Python 3.11+ and Poetry
- Root/sudo access for container management

### For Distributed Deployment
- Multiple Linux nodes with network connectivity
- NNG library (`pip install pynng`)
- PostgreSQL for control plane metadata (optional)
- DuckDB for analytics (auto-installed)

## Contributing

We welcome contributions! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

```bash
# Setup development environment
cd machineuse-api
poetry install --with dev

# Run tests
poetry run pytest --cov=machineuse

# Format and lint
poetry run black machineuse/ tests/
poetry run flake8 machineuse/ tests/
```

## About dotcommoners

Machineuse is built by **[dotcommoners](https://www.dotcommoners.com)** — open-source, self-hostable infrastructure for the commons. Explore the rest of the stack:

- **[RevenProx](https://github.com/dotcommoners/revenprox)** — a high-performance Zig SSE proxy for real-time streaming at scale.
- **[All projects &amp; docs](https://www.dotcommoners.com)** · **[Documentation](https://docs.dotcommoners.com/machineuse/)**

Questions or ideas? Reach us at **contact@dotcommoners.com**.

## License

MIT License — see [LICENSE](LICENSE) for details.

---

<p align="center">
  <a href="https://docs.dotcommoners.com/machineuse/">Website</a> •
  <a href="https://docs.dotcommoners.com/machineuse/">Documentation</a> •
  <a href="https://github.com/dotcommoners/machineuse">GitHub</a> •
  <a href="https://github.com/dotcommoners/machineuse/issues">Issues</a> •
  <a href="https://www.dotcommoners.com">dotcommoners</a>
</p>

## Security

Please see [SECURITY.md](SECURITY.md) for the security policy, including which areas are in scope for security reports.

