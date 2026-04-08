#!/bin/bash
# setup_cli.sh - CLI tool installation and setup

echo "Setting up CLI tool..."

# Copy CLI tool to bin directory
sudo cp "$(dirname "$0")/cli/container_cli.py" /usr/local/bin/container-cli
sudo chmod +x /usr/local/bin/container-cli

# Install CLI dependencies
/opt/container-manager/venv/bin/pip install requests 