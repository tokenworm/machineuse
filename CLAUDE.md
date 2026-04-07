# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Machineuse v2.0 is a distributed container management system for browser automation that creates and manages isolated browser instances across multiple nodes. The architecture has been transformed from a FastQueue-based system to a pure NNG (Next Generation Networking) distributed system with intelligent scheduling, snapshot-based dormancy, and flexible storage backends.

## Development Commands

### Environment Setup
```bash
# Install dependencies
poetry install

# Install with development dependencies
poetry install --with dev
```

### Code Quality
```bash
# Format code
poetry run black machineuse/ tests/
poetry run isort machineuse/ tests/

# Lint code
poetry run flake8 machineuse/ tests/

# Type checking
poetry run mypy machineuse/
```

### Testing
```bash
# Run all tests
poetry run pytest

# Run with coverage
poetry run pytest --cov=machineuse

# Run integration tests only
poetry run pytest -m integration

# Run tests excluding slow tests
poetry run pytest -m "not slow"

# Run tests that require root privileges
sudo poetry run pytest -m requires_root
```

### Configuration Management
```bash
# Create configuration templates
poetry run machineuse-cli config init single_node -o config.json
poetry run machineuse-cli config init control_plane -o control-plane.json
poetry run machineuse-cli config init worker_node -o worker-node.json

# Validate configuration
poetry run machineuse-cli config validate config.json

# Show current configuration
poetry run machineuse-cli config show
```

### Deployment Scripts
```bash
# Install single node
sudo ./scripts/install.sh --mode single_node

# Install control plane
sudo ./scripts/install.sh --mode control_plane

# Install worker node
sudo ./scripts/install.sh --mode worker_node

# Start services manually
./scripts/start-single-node.sh
./scripts/start-control-plane.sh
./scripts/start-worker-node.sh
```

### Web UI Development
```bash
# Install web UI dependencies
cd web-ui && npm install

# Start development server with API proxy
cd web-ui && npm run dev

# Build for production
cd web-ui && npm run build
```

## Architecture Overview

### Core Components

**Distributed Architecture**: The system operates in three deployment modes:
- `single_node`: Combined control plane and worker (development/small deployments)
- `control_plane`: Centralized scheduling and management
- `worker_node`: Container execution nodes

**NNG Messaging Patterns**:
- `REQ/REP`: Command/response between control plane and workers
- `PUB/SUB`: Event broadcasting (node status, metrics)
- `PUSH/PULL`: Task distribution and load balancing

**Storage Architecture**: Three-tier storage system:
- **Operational Storage**: SQLite (nodes) or PostgreSQL (control plane) via `machineuse.core.storage.*`
- **Analytics Storage**: DuckDB for time-series metrics via `DuckDBAnalyticsProvider`
- **Configuration**: JSON-based config with environment variable overrides

### Key Modules

**`machineuse.core.config`**: Configuration management system with templates, validation, and environment support. Handles deployment mode switching and storage backend selection.

**`machineuse.core.storage`**: Storage abstraction layer with providers:
- `SQLiteProvider`: Local node storage
- `PostgreSQLProvider`: Distributed control plane storage
- `DuckDBAnalyticsProvider`: Time-series analytics storage
- `StorageFactory`: Creates providers based on configuration

**`machineuse.core.containers`**: Container lifecycle management:
- `SystemdNspawnRuntime`: Container runtime using systemd-nspawn
- `SnapshotManager`: Snapshot creation and restoration for dormancy
- `ContainerManager`: High-level container operations

**`machineuse.core.messaging`**: NNG communication layer:
- `MessagingClient/Server`: Base NNG socket management
- Protocol implementations for REQ/REP, PUB/SUB, PUSH/PULL patterns
- Message routing and validation

**`machineuse.nodes`**: Distributed node components:
- `control_plane.py`: Central coordinator for multi-node deployments
- `agent.py`: Worker node agent for container execution

**`machineuse.scheduling`**: Intelligent placement system:
- Resource-based scoring (CPU: 30%, Memory: 40%, Disk: 20%, Network: 10%)
- Affinity/anti-affinity rules
- Automatic rebalancing based on utilization thresholds

### Container Runtime

**SystemD-nspawn Integration**: Uses systemd-nspawn for container isolation with:
- Debootstrap for Ubuntu filesystem creation (fallback to minimal filesystem)
- Automatic browser installation (Chromium/Firefox) with X11/VNC setup
- Snapshot-based dormancy using gzip compression
- Resource limits via systemd controls

**Browser Automation Setup**: Containers include:
- Xvfb for headless display
- x11vnc for VNC access
- Fluxbox window manager
- Pre-installed browser automation tools

## Configuration System

The configuration system supports multiple deployment scenarios through JSON config files with environment variable overrides:

**Configuration Locations** (checked in order):
1. `--config` CLI argument
2. `/etc/machineuse/config.json`
3. `config.json` in current directory
4. Environment variables with `MACHINEUSE_*` prefix

**Key Configuration Patterns**:
- Deployment mode determines component startup behavior
- Storage backend selection affects data persistence and distribution capabilities
- NNG address configuration enables network topology flexibility
- Resource limits and scheduling weights control cluster behavior

## Testing Patterns

**Test Categories**:
- Unit tests: Component isolation testing
- Integration tests: Multi-component interaction testing (`-m integration`)
- Root-required tests: Container operations requiring privileges (`-m requires_root`)
- Slow tests: Long-running operations (`-m slow`)

**Test Database**: Use temporary storage providers in tests to avoid data persistence issues.

**Container Testing**: Mock systemd-nspawn operations when systemd is not available (CI environments).

## Development Guidelines

**Storage Provider Pattern**: When adding new storage backends, implement the `StorageProvider` or `AnalyticsProvider` interface and register in `StorageFactory._providers` or `StorageFactory._analytics_providers`.

**NNG Communication**: Follow the established patterns for new message types - use structured message validation and proper error handling for network failures.

**Configuration Changes**: Update both the config dataclasses and CLI templates when adding new configuration options. Ensure backward compatibility for existing deployments.

**Container Runtime**: Container operations require root privileges in production. Use appropriate test markers and mocking for development environments without systemd-nspawn.

**Web UI Integration**: The Vue.js web UI builds to `machineuse/web/` and is served by the FastAPI backend. API endpoints should follow REST conventions with proper error responses.

## Common Issues

**Storage Import Errors**: The main `__init__.py` makes API imports optional to prevent failures when dependencies are missing. Always test imports in both development and minimal environments.

**Container Creation**: Requires systemd-nspawn and appropriate permissions. Falls back to minimal filesystem creation when debootstrap is unavailable.

**NNG Socket Management**: Properly close sockets in async contexts to prevent resource leaks. Use connection pooling for high-frequency operations.

**Configuration Validation**: Always validate configuration before starting services. The validation checks directory permissions and required system capabilities.