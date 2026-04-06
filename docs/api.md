# API Documentation

## Base URL

```
http://localhost:8000
```

## Authentication

Currently, the API does not require authentication. This should be implemented for production use.

## Endpoints

### Health Check

**GET** `/health`

Check the health status of the container manager service.

**Response:**
```json
{
  "status": "healthy",
  "instances_count": 3,
  "running_instances": 2
}
```

### Create Instance

**POST** `/instances`

Create a new container instance with an isolated browser environment.

**Response:**
```json
{
  "id": "abc123def456",
  "name": "wayland-chromium-abc123def456",
  "subdomain": "a1b2c3d4",
  "debug_port": 9222,
  "stream_port": 5000,
  "http_port": 8080,
  "created_at": "2025-09-22T10:30:00",
  "status": "running",
  "pid": 12345,
  "cpu_percent": 2.5,
  "memory_mb": 256.0
}
```

### List Instances

**GET** `/instances`

List all container instances.

**Response:**
```json
[
  {
    "id": "abc123def456",
    "name": "wayland-chromium-abc123def456",
    "subdomain": "a1b2c3d4",
    "debug_port": 9222,
    "stream_port": 5000,
    "http_port": 8080,
    "created_at": "2025-09-22T10:30:00",
    "status": "running",
    "pid": 12345,
    "cpu_percent": 2.5,
    "memory_mb": 256.0
  }
]
```

### Get Instance

**GET** `/instances/{instance_id}`

Get details of a specific instance.

**Parameters:**
- `instance_id` (string): The ID of the instance

**Response:**
```json
{
  "id": "abc123def456",
  "name": "wayland-chromium-abc123def456",
  "subdomain": "a1b2c3d4",
  "debug_port": 9222,
  "stream_port": 5000,
  "http_port": 8080,
  "created_at": "2025-09-22T10:30:00",
  "status": "running",
  "pid": 12345,
  "cpu_percent": 2.5,
  "memory_mb": 256.0
}
```

### Delete Instance

**DELETE** `/instances/{instance_id}`

Stop and delete a container instance.

**Parameters:**
- `instance_id` (string): The ID of the instance to delete

**Response:**
```json
{
  "message": "Instance deleted successfully"
}
```

## Instance Access

Once an instance is created, it can be accessed via:

### Browser Debug Interface
```
http://{subdomain}.example.com/debug/
```

### Video Stream
```
http://{subdomain}.example.com/stream
```

### HTTP Proxy
```
http://{subdomain}.example.com/
```

## Instance Status

Possible status values:
- `creating`: Instance is being created
- `running`: Instance is running normally
- `failed`: Instance creation or operation failed
- `stopped`: Instance has stopped

## Error Responses

All error responses follow this format:

```json
{
  "detail": "Error message description"
}
```

Common HTTP status codes:
- `400`: Bad Request - Invalid parameters
- `404`: Not Found - Instance not found
- `500`: Internal Server Error - Server-side error

## Rate Limiting

Currently no rate limiting is implemented. This should be added for production use.

## Python Client Example

```python
from machineuse.client import ContainerManager

# Create client
client = ContainerManager(base_url="http://localhost:8000")

# Create instance
instance = client.create_instance()
print(f"Instance created: {instance.id}")
print(f"Access at: http://{instance.subdomain}.example.com/")

# List instances
instances = client.list_instances()
for inst in instances:
    print(f"{inst.id}: {inst.status}")

# Delete instance
client.delete_instance(instance.id)
```