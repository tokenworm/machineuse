#!/bin/bash
# Machineuse Control Plane Startup Script

set -e

# Default configuration
CONFIG_FILE="${MACHINEUSE_CONFIG:-/etc/machineuse/control-plane.json}"
DATA_DIR="${MACHINEUSE_DATA_DIR:-/var/lib/machineuse}"
LOG_LEVEL="${MACHINEUSE_LOG_LEVEL:-INFO}"
NODE_ID="${MACHINEUSE_NODE_ID:-$(hostname)-control}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log() {
    echo -e "${BLUE}[$(date '+%Y-%m-%d %H:%M:%S')]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1" >&2
}

warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

check_dependencies() {
    log "Checking dependencies..."

    # Check if Python and poetry are available
    if ! command -v python3 &> /dev/null; then
        error "Python 3 is required but not installed"
        exit 1
    fi

    if ! command -v poetry &> /dev/null; then
        error "Poetry is required but not installed"
        exit 1
    fi

    # Check if systemd-nspawn is available (for container management)
    if ! command -v systemd-nspawn &> /dev/null; then
        warn "systemd-nspawn not found - container creation will be limited"
    fi

    # Check if machinectl is available
    if ! command -v machinectl &> /dev/null; then
        warn "machinectl not found - container management will be limited"
    fi

    success "Dependencies check completed"
}

setup_directories() {
    log "Setting up directories..."

    # Create data directories
    sudo mkdir -p "$DATA_DIR"
    sudo mkdir -p "$DATA_DIR/containers"
    sudo mkdir -p "$DATA_DIR/snapshots"
    sudo mkdir -p "$DATA_DIR/logs"
    sudo mkdir -p "/etc/machineuse"

    # Set appropriate permissions
    sudo chown -R $USER:$USER "$DATA_DIR"
    sudo chmod -R 755 "$DATA_DIR"

    success "Directories created"
}

create_config() {
    if [ ! -f "$CONFIG_FILE" ]; then
        log "Creating control plane configuration..."

        # Use the CLI to create configuration
        poetry run machineuse-cli config init control_plane -o "$CONFIG_FILE.tmp"

        # Update configuration with environment-specific values
        cat > "$CONFIG_FILE" << EOF
{
  "deployment_mode": "control_plane",
  "node_id": "$NODE_ID",
  "log_level": "$LOG_LEVEL",
  "data_dir": "$DATA_DIR",
  "storage": {
    "backend": "postgresql",
    "connection_string": "${MACHINEUSE_DB_URL:-postgresql://machineuse:password@localhost/machineuse}",
    "distributed": true,
    "max_connections": 20,
    "connection_timeout": 30
  },
  "analytics": {
    "backend": "postgresql",
    "connection_string": "${MACHINEUSE_DB_URL:-postgresql://machineuse:password@localhost/machineuse}",
    "retention_days": 30,
    "collection_interval": 60,
    "batch_size": 100
  },
  "messaging": {
    "control_plane_address": "tcp://0.0.0.0:5555",
    "worker_heartbeat_interval": 30,
    "worker_timeout": 120,
    "message_timeout": 5000,
    "max_retries": 3
  },
  "containers": {
    "base_path": "$DATA_DIR/containers",
    "max_instances_per_node": 100,
    "default_cpu_cores": 2,
    "default_memory_mb": 2048,
    "default_disk_mb": 20480,
    "snapshot_compression": "gzip",
    "snapshot_compression_level": 6
  },
  "scheduling": {
    "cpu_weight": 0.3,
    "memory_weight": 0.4,
    "disk_weight": 0.2,
    "network_weight": 0.1,
    "rebalance_threshold": 20,
    "reserve_cpu_percent": 10,
    "reserve_memory_percent": 15
  },
  "monitoring": {
    "metrics_enabled": true,
    "health_check_interval": 60,
    "alert_thresholds": {
      "cpu_warning": 80.0,
      "cpu_critical": 95.0,
      "memory_warning": 85.0,
      "memory_critical": 95.0,
      "disk_warning": 80.0,
      "disk_critical": 90.0
    }
  },
  "api": {
    "host": "0.0.0.0",
    "port": 8000,
    "debug": false,
    "cors_enabled": true,
    "cors_origins": ["*"],
    "auth_enabled": false
  }
}
EOF

        rm -f "$CONFIG_FILE.tmp"
        success "Configuration created at $CONFIG_FILE"
    else
        log "Using existing configuration at $CONFIG_FILE"
    fi
}

validate_config() {
    log "Validating configuration..."

    if poetry run machineuse-cli config validate "$CONFIG_FILE"; then
        success "Configuration is valid"
    else
        error "Configuration validation failed"
        exit 1
    fi
}

start_control_plane() {
    log "Starting Machineuse Control Plane..."
    log "Node ID: $NODE_ID"
    log "Config: $CONFIG_FILE"
    log "Data Directory: $DATA_DIR"
    log "Log Level: $LOG_LEVEL"

    # Start the control plane
    exec poetry run python3 -m machineuse.nodes.control_plane --config "$CONFIG_FILE"
}

# Main execution
main() {
    log "Starting Machineuse Control Plane"
    log "================================"

    check_dependencies
    setup_directories
    create_config
    validate_config
    start_control_plane
}

# Handle signals
trap 'echo "Shutting down..."; exit 0' SIGTERM SIGINT

# Show usage
if [ "$1" = "--help" ] || [ "$1" = "-h" ]; then
    cat << EOF
Machineuse Control Plane Startup Script

Usage: $0 [options]

Environment Variables:
  MACHINEUSE_CONFIG     - Configuration file path (default: /etc/machineuse/control-plane.json)
  MACHINEUSE_DATA_DIR   - Data directory (default: /var/lib/machineuse)
  MACHINEUSE_LOG_LEVEL  - Log level (default: INFO)
  MACHINEUSE_NODE_ID    - Node identifier (default: hostname-control)
  MACHINEUSE_DB_URL     - Database connection string

Options:
  -h, --help           Show this help message

Examples:
  # Start with defaults
  sudo ./start-control-plane.sh

  # Start with custom data directory
  MACHINEUSE_DATA_DIR=/opt/machineuse sudo ./start-control-plane.sh

  # Start with custom database
  MACHINEUSE_DB_URL=postgresql://user:pass@dbhost/machineuse sudo ./start-control-plane.sh
EOF
    exit 0
fi

# Run main function
main "$@"