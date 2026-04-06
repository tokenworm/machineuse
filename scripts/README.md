# Machineuse Startup Scripts

This directory contains startup scripts for deploying Machineuse in different modes.

## Scripts

### 📦 Installation

- **`install.sh`** - Main installation script for setting up Machineuse
  ```bash
  sudo ./install.sh --mode single_node
  sudo ./install.sh --mode control_plane
  sudo ./install.sh --mode worker_node
  ```

### 🚀 Startup Scripts

- **`start-single-node.sh`** - Single node deployment (API + containers)
- **`start-control-plane.sh`** - Control plane for distributed deployment
- **`start-worker-node.sh`** - Worker node for distributed deployment

## Quick Start

### Single Node Deployment

For development or small deployments:

```bash
# Install and start
sudo ./install.sh --mode single_node
sudo systemctl enable machineuse
sudo systemctl start machineuse

# Check status
curl http://localhost:8000/health
```

### Distributed Deployment

#### Control Plane Setup

```bash
# On control plane server
sudo ./install.sh --mode control_plane

# Configure database connection
sudo nano /etc/machineuse/control-plane.json

# Start service
sudo systemctl enable machineuse-control
sudo systemctl start machineuse-control
```

#### Worker Node Setup

```bash
# On each worker node
sudo ./install.sh --mode worker_node

# Configure control plane address
sudo nano /etc/machineuse/worker-node.json

# Start service
sudo systemctl enable machineuse-worker
sudo systemctl start machineuse-worker
```

## Environment Variables

### Common Variables

- `MACHINEUSE_CONFIG` - Configuration file path
- `MACHINEUSE_DATA_DIR` - Data directory (default: `/var/lib/machineuse`)
- `MACHINEUSE_LOG_LEVEL` - Log level (INFO, DEBUG, etc.)
- `MACHINEUSE_NODE_ID` - Unique node identifier

### Single Node Variables

- `MACHINEUSE_MAX_INSTANCES` - Maximum container instances (default: 20)
- `MACHINEUSE_DEBUG` - Enable debug mode

### Distributed Variables

- `MACHINEUSE_CONTROL_PLANE` - Control plane address for worker nodes
- `MACHINEUSE_DB_URL` - Database connection string for control plane

## Service Management

### Check Status
```bash
# Single node
sudo systemctl status machineuse

# Control plane
sudo systemctl status machineuse-control

# Worker node
sudo systemctl status machineuse-worker
```

### View Logs
```bash
# All Machineuse services
sudo journalctl -u machineuse* -f

# Specific service
sudo journalctl -u machineuse -f
```

### Restart Services
```bash
sudo systemctl restart machineuse
sudo systemctl restart machineuse-control
sudo systemctl restart machineuse-worker
```

## Configuration Files

Configuration files are created automatically during installation:

- **Single Node**: `/etc/machineuse/single-node.json`
- **Control Plane**: `/etc/machineuse/control-plane.json`
- **Worker Node**: `/etc/machineuse/worker-node.json`

## Dependencies

The installation script automatically installs:

- Python 3.11+
- Poetry (Python package manager)
- systemd-container (for container management)
- debootstrap (for Ubuntu container creation)
- PostgreSQL client libraries (for distributed mode)

## Troubleshooting

### Common Issues

1. **Permission Errors**
   ```bash
   # Ensure proper ownership
   sudo chown -R machineuse:machineuse /var/lib/machineuse
   ```

2. **Container Creation Fails**
   ```bash
   # Check if systemd-nspawn is available
   systemd-nspawn --version

   # Install if missing
   sudo apt install systemd-container
   ```

3. **Worker Node Can't Connect**
   ```bash
   # Test control plane connectivity
   nc -zv control-plane-host 5555

   # Check configuration
   sudo machineuse-cli config show -f /etc/machineuse/worker-node.json
   ```

### Log Locations

- **Service Logs**: `journalctl -u machineuse*`
- **Application Logs**: `/var/lib/machineuse/logs/`
- **Container Logs**: `/var/lib/machineuse/containers/*/`

### Health Checks

```bash
# API health check
curl http://localhost:8000/health

# Configuration validation
sudo machineuse-cli config validate /etc/machineuse/single-node.json

# Container runtime health
sudo machineuse-cli health container-runtime
```

## Development

For development, you can run scripts directly without installation:

```bash
# Set environment variables
export MACHINEUSE_DATA_DIR=/tmp/machineuse
export MACHINEUSE_LOG_LEVEL=DEBUG

# Run directly
./start-single-node.sh
```

## Security Considerations

- Scripts require root privileges for container management
- Configure firewall rules for distributed deployments
- Use TLS for production control plane communications
- Regularly update container base images
- Monitor resource usage and set appropriate limits