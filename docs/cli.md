# CLI Documentation

## Installation

The CLI tool is automatically installed during system setup and available as `machineuse-cli`.

## Usage

```bash
machineuse-cli [--url URL] COMMAND [ARGS...]
```

### Global Options

- `--url URL`: Base URL of the Container Manager API (default: http://localhost:8000)

## Commands

### create

Create a new container instance.

```bash
machineuse-cli create
```

**Example output:**
```
Created instance: abc123def456
Debug URL: http://a1b2c3d4.example.com/debug/
Stream URL: http://a1b2c3d4.example.com/stream
Debug Port: 9222
Stream Port: 5000
```

### list

List all container instances.

```bash
machineuse-cli list
```

**Example output:**
```
ID           Status     Debug Port   Stream Port  Subdomain
----------------------------------------------------------------------
abc123def456 running    9222         5000         a1b2c3d4
def456ghi789 running    9223         5001         e5f6g7h8
```

### delete

Delete a container instance.

```bash
machineuse-cli delete INSTANCE_ID
```

**Arguments:**
- `INSTANCE_ID`: The ID of the instance to delete

**Example:**
```bash
machineuse-cli delete abc123def456
```

**Example output:**
```
Deleted instance: abc123def456
Instance deleted successfully
```

### health

Check the health of the container manager service.

```bash
machineuse-cli health
```

**Example output:**
```
Status: healthy
Instances: 2
Running: 2
```

## Examples

### Using a Remote Server

```bash
# Connect to a remote container manager
machineuse-cli --url http://server.example.com:8000 list
```

### Basic Workflow

```bash
# Check service health
machineuse-cli health

# Create a new instance
machineuse-cli create

# List all instances
machineuse-cli list

# Delete an instance (use ID from list output)
machineuse-cli delete abc123def456
```

## Error Handling

The CLI tool exits with status code 1 on errors and prints error messages to stderr.

Common errors:
- **Connection refused**: Container manager service is not running
- **Instance not found**: Invalid instance ID provided
- **Permission denied**: Insufficient privileges for container operations

## Configuration

Currently, configuration is limited to the `--url` parameter. Future versions may support configuration files.

## Integration

The CLI can be used in scripts and automation:

```bash
#!/bin/bash

# Create instance and capture output
OUTPUT=$(machineuse-cli create)
INSTANCE_ID=$(echo "$OUTPUT" | grep "Created instance:" | cut -d' ' -f3)

# Use the instance
echo "Instance $INSTANCE_ID is ready"

# Clean up
machineuse-cli delete "$INSTANCE_ID"
```