# Quick Start Guide

Get Machineuse running in under 5 minutes.

## Prerequisites

- Docker and Docker Compose installed
- `curl` for testing

## Step 1: Start the Service

```bash
# Clone the repository
git clone https://github.com/dotcommoners/machineuse.git
cd machineuse

# Start with Docker Compose
docker-compose up -d
```

## Step 2: Verify Health

```bash
curl http://localhost:8000/health
```

Expected response:

```json
{
  "status": "healthy",
  "instances_count": 0,
  "running_instances": 0
}
```

## Step 3: Create an Instance

Using curl:

```bash
curl -X POST http://localhost:8000/v2/instances \
  -H "Content-Type: application/json" \
  -d '{"image": "ubuntu:22.04", "config": {"memory_gb": 2}}'
```

Or using the CLI:

```bash
machineuse-cli create --image ubuntu:22.04
```

Response:

```json
{
  "id": "abc123def456",
  "status": "creating",
  "subdomain": "a1b2c3d4",
  "debug_port": 9222,
  "stream_port": 5000
}
```

## Step 4: List Instances

```bash
# Using curl
curl http://localhost:8000/v2/instances

# Using CLI
machineuse-cli list
```

## Step 5: Access Your Instance

Once the instance is running:

- **Browser Debug**: `http://localhost:9222`
- **Video Stream**: `http://localhost:5000`

## Step 6: Delete Instance

```bash
# Using curl
curl -X DELETE http://localhost:8000/v2/instances/abc123def456

# Using CLI
machineuse-cli delete abc123def456
```

## Using the Python Client

```python
from machineuse.client import ClusterManager

# Connect to the API
client = ClusterManager("http://localhost:8000")

# Create an instance
instance = client.create_instance(
    image="ubuntu:22.04",
    config={"memory_gb": 2, "cpu_cores": 2}
)
print(f"Created: {instance.id}")

# List all instances
for inst in client.list_instances():
    print(f"{inst.id}: {inst.status}")

# Delete the instance
client.delete_instance(instance.id)
```

## Common Operations

### Make Instance Dormant

Save resources by making an idle instance dormant:

```bash
machineuse-cli dormant abc123def456
```

### Revive Dormant Instance

Restore a dormant instance:

```bash
machineuse-cli revive abc123def456
```

### View Metrics

```bash
machineuse-cli metrics --node worker-1
```

## Next Steps

- [Configuration](configuration.md) — Customize your deployment
- [CLI Reference](../user-guide/cli-reference.md) — Full CLI documentation
- [API Reference](../user-guide/api-reference.md) — REST API documentation
- [Distributed Deployment](../deployment/distributed.md) — Scale across multiple nodes
