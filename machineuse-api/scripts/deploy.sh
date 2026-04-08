#!/bin/bash
# deploy.sh - Main deployment script

set -e

# Get the directory where the script is located, handling symlinks
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )"
PROJECT_ROOT="$( cd "$SCRIPT_DIR/.." &> /dev/null && pwd )"

echo "Starting deployment process..."
echo "Script directory: $SCRIPT_DIR"
echo "Project root: $PROJECT_ROOT"

# Source all setup scripts
source "$PROJECT_ROOT/scripts/setup/system_setup.sh"
echo "System setup complete"
source "$PROJECT_ROOT/scripts/setup/container_setup.sh"
echo "Container setup complete"
source "$PROJECT_ROOT/scripts/setup/gstreamer_setup.sh"
echo "GStreamer setup complete"

# Configure nginx
source "$PROJECT_ROOT/scripts/config/nginx_setup.sh"
echo "Nginx setup complete"

# Setup CLI tool
source "$PROJECT_ROOT/scripts/cli/setup_cli.sh"
echo "CLI setup complete"

# Enable and start services
sudo systemctl daemon-reload
sudo systemctl enable nginx
sudo systemctl enable container-manager
sudo systemctl start nginx
sudo systemctl start container-manager

# Setup firewall rules
sudo ufw allow 80
sudo ufw allow 443
sudo ufw allow 8000
sudo ufw allow 9222:9500/tcp  # Debug ports range
sudo ufw allow 5000:5500/udp  # Stream ports range

echo "Deployment complete!"
echo ""
echo "Usage:"
echo "  - API available at: http://localhost:8000"
echo "  - CLI tool: /usr/local/bin/container-cli"
echo "  - Create instance: container-cli create"
echo "  - List instances: container-cli list"
echo "  - Delete instance: container-cli delete <instance_id>"
echo ""
echo "Services:"
echo "  - FastAPI Manager: sudo systemctl status container-manager"
echo "  - Nginx: sudo systemctl status nginx"
echo ""
echo "Next steps:"
echo "1. Configure your DNS to point *.example.com to this server"
echo "2. Setup SSL certificates if needed"
echo "3. Adjust firewall rules as required"
echo "4. Test by creating an instance: container-cli create"
