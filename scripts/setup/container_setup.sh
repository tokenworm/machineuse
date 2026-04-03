#!/bin/bash
# setup-container.sh - Sets up base container for Wayland/Chromium
# This script creates a base container that will be used as a template
# for multiple container instances managed by the container manager.

set -e

# Source cleanup functions
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/functions/cleanup.sh"

CONTAINER_BASE_NAME="wayland-chromium"
CONTAINER_PATH="/var/lib/machines/${CONTAINER_BASE_NAME}-base"
LOCK_FILE="$CONTAINER_PATH/.setup_complete"
IMAGE_URL="https://mirror.citrahost.com/ubuntu-cloud-images/jammy/current/jammy-server-cloudimg-amd64-root.tar.xz"
TEMP_DIR="/tmp/container-setup"
DOWNLOAD_FILE="$TEMP_DIR/ubuntu-image.tar.xz"

# Check if container is already set up
if [ -f "$LOCK_FILE" ]; then
    echo "Base container already set up at $CONTAINER_PATH"
    echo "This base container will be used as a template for multiple instances."
    echo "To force rebuild, remove the lock file: sudo rm $LOCK_FILE"
    exit 0
fi

# Clean up any existing container
cleanup_container "$CONTAINER_BASE_NAME" "$CONTAINER_PATH"

# Create container directory with proper permissions
echo "Creating base container directory..."
sudo mkdir -p "$CONTAINER_PATH"
sudo chmod 755 "$CONTAINER_PATH"

# Create temporary directory for downloads
mkdir -p "$TEMP_DIR"

# Install aria2 if not present
if ! command -v aria2c &> /dev/null; then
    echo "Installing aria2 for multipart downloads..."
    if command -v apt-get &> /dev/null; then
        sudo apt-get update && sudo apt-get install -y aria2
    elif command -v brew &> /dev/null; then
        brew install aria2
    else
        echo "Error: Could not install aria2. Please install it manually."
        exit 1
    fi
fi

# Download image using aria2 with multiple connections
echo "Downloading pre-built Ubuntu image using multipart download..."
aria2c \
    --max-connection-per-server=16 \
    --split=16 \
    --min-split-size=1M \
    --dir="$TEMP_DIR" \
    --out="$(basename "$DOWNLOAD_FILE")" \
    --allow-overwrite=true \
    --auto-file-renaming=false \
    "$IMAGE_URL"

# Verify download
if [ ! -f "$DOWNLOAD_FILE" ]; then
    echo "Error: Download failed"
    exit 1
fi

# Extract the downloaded image
echo "Extracting downloaded image..."
sudo tar -xf "$DOWNLOAD_FILE" -C "$CONTAINER_PATH"

# Clean up temporary files
rm -rf "$TEMP_DIR"

# Configure container
echo "Configuring container..."
echo "Starting container configuration - this may take several minutes..."
echo "Progress will be shown below:"
echo "----------------------------------------"

# Copy configuration files to container
sudo cp "${SCRIPT_DIR}/config/container_config.sh" "$CONTAINER_PATH/container_config.sh"
sudo cp "${SCRIPT_DIR}/services/start-session.sh" "$CONTAINER_PATH/usr/local/bin/start-session.sh"
sudo cp "${SCRIPT_DIR}/services/browser-session.service" "$CONTAINER_PATH/etc/systemd/system/browser-session.service"

# Make scripts executable
sudo chmod +x "$CONTAINER_PATH/container_config.sh"
sudo chmod +x "$CONTAINER_PATH/usr/local/bin/start-session.sh"

# Disable snapd services before boot
echo "Disabling snapd services..."
sudo mkdir -p "$CONTAINER_PATH/etc/systemd/system/snapd.service.d"
sudo mkdir -p "$CONTAINER_PATH/etc/systemd/system/snapd.socket.d"
sudo mkdir -p "$CONTAINER_PATH/etc/systemd/system/snapd.seeded.service.d"

echo "[Install]
Mask=true" | sudo tee "$CONTAINER_PATH/etc/systemd/system/snapd.service.d/override.conf"

echo "[Install]
Mask=true" | sudo tee "$CONTAINER_PATH/etc/systemd/system/snapd.socket.d/override.conf"

echo "[Install]
Mask=true" | sudo tee "$CONTAINER_PATH/etc/systemd/system/snapd.seeded.service.d/override.conf"

echo "Running the configuration script in the container..."

# Configure network settings in the container
echo "Configuring network settings..."

# Setup network bridge
echo "Setting up network bridge..."
if ! ip link show virbr0 &>/dev/null; then
    echo "Creating network bridge..."
    sudo ip link add virbr0 type bridge
    sudo ip link set virbr0 up
    sudo ip addr add 192.168.122.1/24 dev virbr0
fi

# Ensure bridge is up and has an IP
if ! ip addr show virbr0 | grep -q "inet "; then
    sudo ip addr add 192.168.122.1/24 dev virbr0
fi

# Force bridge to be up and ensure it's properly configured
sudo ip link set virbr0 up
sudo ip link set dev virbr0 state up
sudo sysctl -w net.ipv4.ip_forward=1
sudo sysctl -w net.bridge.bridge-nf-call-iptables=1
sudo sysctl -w net.bridge.bridge-nf-call-ip6tables=1

# Enable IP forwarding
echo "Enabling IP forwarding..."
echo 1 | sudo tee /proc/sys/net/ipv4/ip_forward

# Ensure container filesystem is properly initialized
echo "Initializing container filesystem..."
sudo mkdir -p "$CONTAINER_PATH/etc"
sudo mkdir -p "$CONTAINER_PATH/usr/local/bin"
sudo mkdir -p "$CONTAINER_PATH/var/lib"
sudo mkdir -p "$CONTAINER_PATH/usr/share/zoneinfo"
sudo mkdir -p "$CONTAINER_PATH/var/lib/dpkg"
sudo mkdir -p "$CONTAINER_PATH/var/lib/apt/lists/partial"
sudo mkdir -p "$CONTAINER_PATH/var/cache/apt/archives/partial"
sudo chmod 755 "$CONTAINER_PATH/etc"
sudo chmod 755 "$CONTAINER_PATH/usr/local/bin"
sudo chmod 755 "$CONTAINER_PATH/var/lib"
sudo chmod 755 "$CONTAINER_PATH/var/lib/dpkg"
sudo chmod 755 "$CONTAINER_PATH/var/lib/apt/lists/partial"
sudo chmod 755 "$CONTAINER_PATH/var/cache/apt/archives/partial"

# Configure container network
echo "Configuring container network..."
sudo mkdir -p "$CONTAINER_PATH/etc/systemd/network"
cat > "$CONTAINER_PATH/etc/systemd/network/20-container.network" << 'NETWORK_EOF'
[Match]
Name=host0

[Network]
DHCP=yes
DNS=8.8.8.8
DNS=8.8.4.4

[DHCP]
UseDNS=yes
NETWORK_EOF

# Run the configuration script in the container
sudo systemd-nspawn -D "$CONTAINER_PATH" \
    --chdir=/ \
    --bind="${SCRIPT_DIR}/config/container_config.sh:/container_config.sh" \
    --setenv=SYSTEMD_NSPAWN_UNIFIED_HIERARCHY=1 \
    --setenv=SYSTEMD_NSPAWN_USE_CGNS=0 \
    --network-veth \
    --network-bridge=virbr0 \
    --capability=CAP_NET_ADMIN,CAP_NET_BIND_SERVICE \
    --resolv-conf=copy-host \
    --bind=/etc/resolv.conf:/etc/resolv.conf \
    /bin/bash -c "/container_config.sh 2>&1 | tee /tmp/container_setup.log"

echo "----------------------------------------"
echo "Container configuration finished!"

# Create lock file to indicate setup is complete
echo "Creating lock file..."
sudo touch "$LOCK_FILE"
sudo chmod 644 "$LOCK_FILE"

echo "Base container setup complete at $CONTAINER_PATH"
