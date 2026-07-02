# machineuse

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Website](https://img.shields.io/badge/website-machineuse-6ee7b7.svg)](https://docs.dotcommoners.com/machineuse/)

> **Distributed container management for browser automation at scale.** The core Python package and control plane for [Machineuse](https://github.com/dotcommoners/machineuse) — create, schedule, and manage isolated browser instances across many nodes, with brokerless NNG messaging, load-aware scheduling, and snapshot-based dormancy.

Part of **[dotcommoners](https://www.dotcommoners.com)** — open-source infrastructure for the commons.

## What's in this package

This is `machineuse-api`, the FastAPI-based control plane, node agent, scheduler, and command-line interface for the Machineuse cluster:

- **REST API** — a FastAPI service for creating and managing browser instances, nodes, and snapshots.
- **Node agent & control plane** — brokerless NNG messaging between control plane and workers.
- **`machineuse-cli`** — the command-line client (entry point: `machineuse.cli.main`).
- **Scheduler** — capability- and load-aware placement of instances across the fleet.

## Install

```bash
# From source (Poetry)
cd machineuse-api
poetry install

# Run the control plane
python -m machineuse.nodes.control_plane --bind tcp://*:5000

# Run a worker node
python -m machineuse.nodes.agent worker-1 tcp://control-plane:5000
```

## Quick usage

```python
from machineuse.client import ClusterManager

client = ClusterManager("tcp://control-plane:5000")
instance = client.create_instance(image="ubuntu:22.04", config={"memory_gb": 4, "cpu_cores": 2})
print(f"Instance {instance.id} scheduled on {instance.node_id}")
```

```bash
# CLI
machineuse-cli create --image ubuntu:22.04
machineuse-cli list --node worker-1
machineuse-cli cluster status
```

## Documentation

- **Guide & API reference:** https://docs.dotcommoners.com/machineuse/
- **Source & full README:** https://github.com/dotcommoners/machineuse
- **Contact:** contact@dotcommoners.com

## License

MIT License — see [LICENSE](../LICENSE) for details.
