#!/bin/bash
# system_setup.sh - System package installation and basic configuration

echo "Setting up system packages and configuration..."

# Install required packages
sudo apt update
sudo apt install -y \
    systemd-container \
    nginx \
    python3 \
    python3-pip \
    python3-venv \
    debootstrap \
    pulseaudio \
    gstreamer1.0-tools \
    gstreamer1.0-plugins-base \
    gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-bad \
    gstreamer1.0-plugins-ugly

# Install Poetry
curl -sSL https://install.python-poetry.org | python3 -

# Add Poetry to PATH
export PATH="/root/.local/bin:$PATH"

# Create directories
sudo mkdir -p /var/lib/machines
sudo mkdir -p /var/lib/container-manager
sudo mkdir -p /opt/container-manager

# Copy manager files
sudo cp -r manager/* /opt/container-manager/

# Setup Poetry environment
cd /opt/container-manager
sudo -E poetry config virtualenvs.in-project true
sudo -E poetry install --no-dev

# Copy systemd service file
sudo cp container-manager.service /etc/systemd/system/ 