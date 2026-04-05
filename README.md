# Machineuse

Machineuse is a container management system that creates and manages isolated Wayland/Chromium browser instances. Each instance runs in its own systemd-nspawn container with dedicated resources and is accessible via dynamically generated subdomains.

## Features

- Create isolated browser instances with dedicated resources
- Automatic Nginx configuration for subdomain routing
- REST API for programmatic container management
- CLI tool for easy container management
- Real-time resource monitoring (CPU, memory)
- Video streaming of browser sessions via GStreamer

## Installation

### System Requirements

- Ubuntu/Debian-based system
- systemd-nspawn support
- Python 3.11+
- Poetry for dependency management

### Installation Steps

1. Clone the repository:
   ```bash
   git clone https://github.com/your-username/machineuse.git
   cd machineuse
   ```

2. Install dependencies:
   ```bash
   poetry install
   ```

3. Setup the system:
   ```bash
   # Run as root or with sudo
   ./scripts/deploy.sh
   ```

## Usage

### As a Library

```python
from machineuse.client import ContainerManager

# Create a client
client = ContainerManager(base_url="http://localhost:8000")

# Create a new instance
instance = client.create_instance()
print(f"Created instance: {instance.id}")

# List all instances
instances = client.list_instances()
for instance in instances:
    print(f"Instance {instance.id}: {instance.status}")

# Delete an instance
client.delete_instance(instance.id)
```

### CLI

```bash
# Create a new instance
machineuse-cli create

# List all instances
machineuse-cli list

# Delete an instance
machineuse-cli delete <instance_id>

# Health check
machineuse-cli health

# Specify custom API URL
machineuse-cli --url http://your-server:8000 list
```

## API Endpoints

- `POST /instances` - Create a new container instance
- `GET /instances` - List all container instances
- `GET /instances/{instance_id}` - Get details of a specific instance
- `DELETE /instances/{instance_id}` - Delete a container instance
- `GET /health` - Health check endpoint

## Architecture

The system consists of:

1. **Container Manager Service**: A FastAPI service that manages container lifecycle
2. **Base Container Template**: A pre-configured Ubuntu container used as a template
3. **Nginx Reverse Proxy**: Routes requests to appropriate container instances
4. **CLI Tool**: Command-line interface for managing containers

For detailed architecture information, see [architecture.md](architecture.md).

## Development

### Setting up Development Environment

1. Install Poetry:
   ```bash
   curl -sSL https://install.python-poetry.org | python3 -
   ```

2. Install dependencies:
   ```bash
   poetry install
   ```

3. Activate the virtual environment:
   ```bash
   poetry shell
   ```

### Running Tests

```bash
poetry run pytest
```

## Building and Publishing

To build the package for PyPI:

```bash
poetry build
```

To publish to PyPI:

```bash
poetry publish
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Commit your changes
4. Push to the branch
5. Create a Pull Request

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.