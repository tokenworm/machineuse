#!/bin/bash
# system_setup.sh - System package installation and basic configuration

# Get the directory where the script is located
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )"
PROJECT_ROOT="$( cd "$SCRIPT_DIR/../.." &> /dev/null && pwd )"

echo "Setting up system packages and configuration..."

# Add necessary repositories
sudo add-apt-repository -y universe
sudo add-apt-repository -y multiverse

# Update package lists
sudo apt update

# Install required packages
sudo apt install -y \
    systemd-container \
    nginx \
    python3 \
    python3-pip \
    python3-venv \
    python3-poetry \
    debootstrap \
    pulseaudio \
    gstreamer1.0-tools \
    gstreamer1.0-plugins-base \
    gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-bad \
    gstreamer1.0-plugins-ugly \
    chromium-browser \
    weston

# Create directories
sudo mkdir -p /var/lib/machines
sudo mkdir -p /var/lib/container-manager
sudo mkdir -p /opt/container-manager

# Copy manager files
sudo cp -r "$PROJECT_ROOT/manager"/* /opt/container-manager/

# Setup Poetry environment
cd /opt/container-manager
sudo poetry config virtualenvs.in-project true
sudo poetry install --no-dev

# Copy systemd service file
sudo cp "$SCRIPT_DIR/container-manager.service" /etc/systemd/system/ 