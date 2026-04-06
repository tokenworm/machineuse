#!/bin/bash
# Machineuse Installation Script

set -e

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

# Default values
INSTALL_DIR="/opt/machineuse"
DATA_DIR="/var/lib/machineuse"
DEPLOYMENT_MODE="single_node"
SKIP_DEPS=false
CREATE_USER=true

show_usage() {
    cat << EOF
Machineuse Installation Script

Usage: $0 [options]

Options:
  -m, --mode MODE          Deployment mode: single_node, control_plane, worker_node (default: single_node)
  -d, --install-dir DIR    Installation directory (default: /opt/machineuse)
  -D, --data-dir DIR       Data directory (default: /var/lib/machineuse)
  --skip-deps              Skip dependency installation
  --no-user                Don't create machineuse user
  -h, --help              Show this help message

Examples:
  # Install single node
  sudo ./install.sh

  # Install control plane
  sudo ./install.sh --mode control_plane

  # Install worker node
  sudo ./install.sh --mode worker_node

  # Custom installation directory
  sudo ./install.sh --install-dir /usr/local/machineuse
EOF
}

parse_args() {
    while [[ $# -gt 0 ]]; do
        case $1 in
            -m|--mode)
                DEPLOYMENT_MODE="$2"
                shift 2
                ;;
            -d|--install-dir)
                INSTALL_DIR="$2"
                shift 2
                ;;
            -D|--data-dir)
                DATA_DIR="$2"
                shift 2
                ;;
            --skip-deps)
                SKIP_DEPS=true
                shift
                ;;
            --no-user)
                CREATE_USER=false
                shift
                ;;
            -h|--help)
                show_usage
                exit 0
                ;;
            *)
                error "Unknown option: $1"
                show_usage
                exit 1
                ;;
        esac
    done

    # Validate deployment mode
    if [[ "$DEPLOYMENT_MODE" != "single_node" && "$DEPLOYMENT_MODE" != "control_plane" && "$DEPLOYMENT_MODE" != "worker_node" ]]; then
        error "Invalid deployment mode: $DEPLOYMENT_MODE"
        exit 1
    fi
}

check_prerequisites() {
    log "Checking prerequisites..."

    # Check if running as root
    if [ "$EUID" -ne 0 ]; then
        error "This script must be run as root"
        exit 1
    fi

    # Check OS
    if [ ! -f /etc/os-release ]; then
        error "Cannot determine OS version"
        exit 1
    fi

    . /etc/os-release
    log "Detected OS: $PRETTY_NAME"

    # Check if systemd is available
    if ! command -v systemctl &> /dev/null; then
        error "systemd is required but not available"
        exit 1
    fi

    success "Prerequisites check passed"
}

install_dependencies() {
    if [ "$SKIP_DEPS" = true ]; then
        log "Skipping dependency installation"
        return
    fi

    log "Installing dependencies..."

    # Update package lists
    if command -v apt-get &> /dev/null; then
        apt-get update

        # Install base dependencies
        apt-get install -y \
            python3 \
            python3-pip \
            python3-venv \
            curl \
            wget \
            git \
            sudo \
            systemd \
            systemd-container \
            debootstrap \
            netcat-openbsd

        # Install Poetry
        if ! command -v poetry &> /dev/null; then
            curl -sSL https://install.python-poetry.org | python3 -
            export PATH="/root/.local/bin:$PATH"
        fi

    elif command -v yum &> /dev/null; then
        yum update -y

        # Install base dependencies
        yum install -y \
            python3 \
            python3-pip \
            curl \
            wget \
            git \
            sudo \
            systemd \
            systemd-container \
            debootstrap \
            nc

        # Install Poetry
        if ! command -v poetry &> /dev/null; then
            curl -sSL https://install.python-poetry.org | python3 -
            export PATH="/root/.local/bin:$PATH"
        fi

    else
        error "Unsupported package manager. Please install dependencies manually."
        exit 1
    fi

    success "Dependencies installed"
}

create_user() {
    if [ "$CREATE_USER" = false ]; then
        log "Skipping user creation"
        return
    fi

    log "Creating machineuse user..."

    # Create machineuse user if it doesn't exist
    if ! id "machineuse" &>/dev/null; then
        useradd -r -s /bin/bash -d /opt/machineuse -m machineuse
        success "Created machineuse user"
    else
        log "machineuse user already exists"
    fi

    # Add machineuse user to necessary groups
    usermod -a -G systemd-journal machineuse

    if [ "$DEPLOYMENT_MODE" = "worker_node" ] || [ "$DEPLOYMENT_MODE" = "single_node" ]; then
        # Worker nodes need access to container management
        usermod -a -G systemd-machine machineuse 2>/dev/null || true
    fi
}

setup_directories() {
    log "Setting up directories..."

    # Create installation directory
    mkdir -p "$INSTALL_DIR"

    # Create data directories
    mkdir -p "$DATA_DIR"
    mkdir -p "$DATA_DIR/containers"
    mkdir -p "$DATA_DIR/snapshots"
    mkdir -p "$DATA_DIR/logs"
    mkdir -p "/etc/machineuse"

    # Set ownership
    chown -R machineuse:machineuse "$INSTALL_DIR"
    chown -R machineuse:machineuse "$DATA_DIR"

    # Set permissions
    chmod -R 755 "$INSTALL_DIR"
    chmod -R 755 "$DATA_DIR"

    success "Directories created"
}

install_machineuse() {
    log "Installing Machineuse..."

    # Copy source code to installation directory
    cp -r . "$INSTALL_DIR/"

    # Set ownership
    chown -R machineuse:machineuse "$INSTALL_DIR"

    # Install Python dependencies
    cd "$INSTALL_DIR"
    sudo -u machineuse poetry install --only=main

    success "Machineuse installed"
}

setup_startup_scripts() {
    log "Setting up startup scripts..."

    # Copy startup scripts
    cp scripts/*.sh /usr/local/bin/
    chmod +x /usr/local/bin/start-*.sh

    # Update script paths to use installation directory
    sed -i "s|$(pwd)|$INSTALL_DIR|g" /usr/local/bin/start-*.sh

    success "Startup scripts installed"
}

configure_systemd() {
    log "Configuring systemd services..."

    case "$DEPLOYMENT_MODE" in
        "single_node")
            cat > /etc/systemd/system/machineuse.service << EOF
[Unit]
Description=Machineuse Single Node
After=network.target

[Service]
Type=simple
User=machineuse
WorkingDirectory=$INSTALL_DIR
Environment=MACHINEUSE_DATA_DIR=$DATA_DIR
ExecStart=/usr/local/bin/start-single-node.sh --no-setup
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF
            ;;
        "control_plane")
            cat > /etc/systemd/system/machineuse-control.service << EOF
[Unit]
Description=Machineuse Control Plane
After=network.target

[Service]
Type=simple
User=machineuse
WorkingDirectory=$INSTALL_DIR
Environment=MACHINEUSE_DATA_DIR=$DATA_DIR
ExecStart=/usr/local/bin/start-control-plane.sh --no-setup
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF
            ;;
        "worker_node")
            cat > /etc/systemd/system/machineuse-worker.service << EOF
[Unit]
Description=Machineuse Worker Node
After=network.target

[Service]
Type=simple
User=machineuse
WorkingDirectory=$INSTALL_DIR
Environment=MACHINEUSE_DATA_DIR=$DATA_DIR
ExecStart=/usr/local/bin/start-worker-node.sh --no-setup
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF
            ;;
    esac

    systemctl daemon-reload
    success "Systemd service configured"
}

show_completion_message() {
    log "Installation completed successfully!"
    echo
    success "Machineuse has been installed in $DEPLOYMENT_MODE mode"
    echo
    echo "Next steps:"
    echo
    case "$DEPLOYMENT_MODE" in
        "single_node")
            echo "1. Start the service:"
            echo "   systemctl enable machineuse"
            echo "   systemctl start machineuse"
            echo
            echo "2. Check status:"
            echo "   systemctl status machineuse"
            echo
            echo "3. Access the API:"
            echo "   curl http://localhost:8000/health"
            echo
            echo "4. View logs:"
            echo "   journalctl -u machineuse -f"
            ;;
        "control_plane")
            echo "1. Configure database connection in /etc/machineuse/control-plane.json"
            echo
            echo "2. Start the service:"
            echo "   systemctl enable machineuse-control"
            echo "   systemctl start machineuse-control"
            echo
            echo "3. Check status:"
            echo "   systemctl status machineuse-control"
            ;;
        "worker_node")
            echo "1. Configure control plane address in /etc/machineuse/worker-node.json"
            echo
            echo "2. Start the service:"
            echo "   systemctl enable machineuse-worker"
            echo "   systemctl start machineuse-worker"
            echo
            echo "3. Check status:"
            echo "   systemctl status machineuse-worker"
            ;;
    esac
    echo
    echo "Configuration files: /etc/machineuse/"
    echo "Data directory: $DATA_DIR"
    echo "Installation directory: $INSTALL_DIR"
    echo "Logs: journalctl -u machineuse* -f"
}

main() {
    parse_args "$@"

    log "Starting Machineuse installation"
    log "================================"
    log "Deployment mode: $DEPLOYMENT_MODE"
    log "Installation directory: $INSTALL_DIR"
    log "Data directory: $DATA_DIR"
    echo

    check_prerequisites
    install_dependencies
    create_user
    setup_directories
    install_machineuse
    setup_startup_scripts
    configure_systemd
    show_completion_message
}

main "$@"