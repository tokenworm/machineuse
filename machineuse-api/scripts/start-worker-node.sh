#!/bin/bash
# Machineuse Worker Node Startup Script

set -e

# Default configuration
CONFIG_FILE="${MACHINEUSE_CONFIG:-/etc/machineuse/worker-node.json}"
DATA_DIR="${MACHINEUSE_DATA_DIR:-/var/lib/machineuse}"
LOG_LEVEL="${MACHINEUSE_LOG_LEVEL:-INFO}"
NODE_ID="${MACHINEUSE_NODE_ID:-$(hostname)-worker}"
CONTROL_PLANE="${MACHINEUSE_CONTROL_PLANE:-tcp://127.0.0.1:5555}"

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

    # Check if systemd-nspawn is available (required for container management)
    if ! command -v systemd-nspawn &> /dev/null; then
        error "systemd-nspawn is required but not installed"
        error "Please install systemd-container package"
        exit 1
    fi

    # Check if machinectl is available
    if ! command -v machinectl &> /dev/null; then
        error "machinectl is required but not installed"
        error "Please install systemd package"
        exit 1
    fi

    # Check if debootstrap is available (recommended for container creation)
    if ! command -v debootstrap &> /dev/null; then
        warn "debootstrap not found - will use fallback container creation"
        warn "Install debootstrap for better container support"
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
        log "Creating worker node configuration..."

        # Use the CLI to create configuration
        poetry run machineuse-cli config init worker_node -o "$CONFIG_FILE.tmp"

        # Update configuration with environment-specific values
        cat > "$CONFIG_FILE" << EOF
{
  "deployment_mode": "worker_node",
  "node_id": "$NODE_ID",
  "log_level": "$LOG_LEVEL",
  "data_dir": "$DATA_DIR",
  "storage": {
    "backend": "sqlite",
    "connection_string": "sqlite:///$DATA_DIR/worker.db",
    "distributed": false,
    "max_connections": 10,
    "connection_timeout": 30
  },
  "analytics": {
    "backend": "duckdb",
    "connection_string": "$DATA_DIR/analytics.duckdb",
    "retention_days": 7,
    "collection_interval": 60,
    "batch_size": 50
  },
  "messaging": {
    "control_plane_address": "$CONTROL_PLANE",
    "worker_heartbeat_interval": 30,
    "worker_timeout": 120,
    "message_timeout": 5000,
    "max_retries": 3
  },
  "containers": {
    "base_path": "$DATA_DIR/containers",
    "max_instances_per_node": ${MACHINEUSE_MAX_INSTANCES:-50},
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
    "port": 8001,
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

test_control_plane_connection() {
    log "Testing control plane connection..."

    # Extract host and port from control plane address
    CONTROL_HOST=$(echo "$CONTROL_PLANE" | sed 's/tcp:\/\///' | cut -d':' -f1)
    CONTROL_PORT=$(echo "$CONTROL_PLANE" | sed 's/tcp:\/\///' | cut -d':' -f2)

    if command -v nc &> /dev/null; then
        if nc -z "$CONTROL_HOST" "$CONTROL_PORT" 2>/dev/null; then
            success "Control plane is reachable at $CONTROL_PLANE"
        else
            warn "Control plane not reachable at $CONTROL_PLANE"
            warn "Worker will attempt to connect during startup"
        fi
    else
        warn "netcat not available - skipping connection test"
    fi
}

setup_systemd_service() {
    if [ "$EUID" -eq 0 ]; then
        log "Setting up systemd service..."

        cat > /etc/systemd/system/machineuse-worker.service << EOF
[Unit]
Description=Machineuse Worker Node
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=$(pwd)
Environment=MACHINEUSE_CONFIG=$CONFIG_FILE
Environment=MACHINEUSE_DATA_DIR=$DATA_DIR
Environment=MACHINEUSE_LOG_LEVEL=$LOG_LEVEL
Environment=MACHINEUSE_NODE_ID=$NODE_ID
Environment=MACHINEUSE_CONTROL_PLANE=$CONTROL_PLANE
ExecStart=$(pwd)/start-worker-node.sh --no-setup
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

        systemctl daemon-reload
        success "Systemd service created. Use 'systemctl enable machineuse-worker' to enable auto-start"
    fi
}

start_worker_node() {
    log "Starting Machineuse Worker Node..."
    log "Node ID: $NODE_ID"
    log "Config: $CONFIG_FILE"
    log "Data Directory: $DATA_DIR"
    log "Control Plane: $CONTROL_PLANE"
    log "Log Level: $LOG_LEVEL"

    # Start the worker node
    exec poetry run python3 -m machineuse.nodes.agent --config "$CONFIG_FILE"
}

# Main execution
main() {
    log "Starting Machineuse Worker Node"
    log "==============================="

    # Skip setup if --no-setup flag is provided (for systemd service)
    if [ "$1" != "--no-setup" ]; then
        check_dependencies
        setup_directories
        create_config
        validate_config
        test_control_plane_connection
        setup_systemd_service
    fi

    start_worker_node
}

# Handle signals
trap 'echo "Shutting down..."; exit 0' SIGTERM SIGINT

# Show usage
if [ "$1" = "--help" ] || [ "$1" = "-h" ]; then
    cat << EOF
Machineuse Worker Node Startup Script

Usage: $0 [options]

Environment Variables:
  MACHINEUSE_CONFIG        - Configuration file path (default: /etc/machineuse/worker-node.json)
  MACHINEUSE_DATA_DIR      - Data directory (default: /var/lib/machineuse)
  MACHINEUSE_LOG_LEVEL     - Log level (default: INFO)
  MACHINEUSE_NODE_ID       - Node identifier (default: hostname-worker)
  MACHINEUSE_CONTROL_PLANE - Control plane address (default: tcp://127.0.0.1:5555)
  MACHINEUSE_MAX_INSTANCES - Maximum instances per node (default: 50)

Options:
  -h, --help           Show this help message
  --no-setup           Skip setup (used by systemd service)

Examples:
  # Start with defaults
  sudo ./start-worker-node.sh

  # Start with custom control plane
  MACHINEUSE_CONTROL_PLANE=tcp://control.example.com:5555 sudo ./start-worker-node.sh

  # Start with custom instance limit
  MACHINEUSE_MAX_INSTANCES=100 sudo ./start-worker-node.sh

  # Install as systemd service
  sudo ./start-worker-node.sh
  sudo systemctl enable machineuse-worker
  sudo systemctl start machineuse-worker
EOF
    exit 0
fi

# Run main function
main "$@"