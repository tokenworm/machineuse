# Installation Guide

## System Requirements

- Ubuntu/Debian-based system (20.04+ recommended)
- systemd-nspawn support
- Python 3.11 or higher
- Poetry for dependency management
- Root/sudo access for container management
- At least 4GB RAM and 20GB disk space

## Dependencies

The system requires the following packages:
- systemd-container (for systemd-nspawn)
- nginx (reverse proxy)
- python3.11+ and poetry
- Various development tools

## Installation Steps

### 1. Clone the Repository

```bash
git clone https://github.com/your-username/machineuse.git
cd machineuse
```

### 2. Install Poetry

If you don't have Poetry installed:

```bash
curl -sSL https://install.python-poetry.org | python3 -
export PATH="$HOME/.local/bin:$PATH"
```

### 3. Install Python Dependencies

```bash
poetry install
```

### 4. System Setup (Requires Root)

The deployment script will:
- Install system dependencies
- Setup base container template
- Configure nginx
- Setup systemd services
- Configure firewall rules

```bash
sudo ./scripts/deploy.sh
```

### 5. Verify Installation

Check that services are running:

```bash
sudo systemctl status container-manager
sudo systemctl status nginx
```

Test the API:

```bash
curl http://localhost:8000/health
```

Test the CLI:

```bash
machineuse-cli health
```

## Configuration

### DNS Configuration

Configure DNS to point `*.yourdomain.com` to your server IP address. This is required for subdomain-based access to container instances.

### SSL/TLS (Production)

For production deployment, configure SSL certificates:

1. Install certbot:
   ```bash
   sudo apt install certbot python3-certbot-nginx
   ```

2. Obtain certificates:
   ```bash
   sudo certbot --nginx -d yourdomain.com -d *.yourdomain.com
   ```

### Firewall

The deployment script configures UFW rules. Verify with:

```bash
sudo ufw status
```

## Troubleshooting

### Common Issues

1. **Permission Denied**: Ensure the user has sudo privileges
2. **Port Conflicts**: Check if ports 8000, 80, 443 are available
3. **systemd-nspawn Not Found**: Install systemd-container package
4. **Container Creation Fails**: Check disk space and permissions

### Log Files

- Container Manager: `sudo journalctl -u container-manager`
- Nginx: `sudo journalctl -u nginx`
- System logs: `sudo journalctl -f`

### Service Management

```bash
# Restart services
sudo systemctl restart container-manager
sudo systemctl restart nginx

# Check service status
sudo systemctl status container-manager
sudo systemctl status nginx
```