# Machineuse Architecture

## Overview
Machineuse is a container management system that creates and manages isolated Wayland/Chromium browser instances. Each instance runs in its own systemd-nspawn container with dedicated resources (debug port, stream port, HTTP port) and is accessible via dynamically generated subdomains.

## System Components

### 1. Container Manager (FastAPI Service)
- **Location**: `machineuse/api/server.py`
- **Technology**: Python, FastAPI, systemd-nspawn
- **Function**: Central orchestration service that manages container lifecycle
- **Key Responsibilities**:
  - Create/delete container instances
  - Manage port allocation
  - Generate Nginx configurations
  - Track instance status and resource usage
  - Provide REST API endpoints

### 2. Base Container Template
- **Setup Script**: `scripts/setup/container_setup.sh`
- **Configuration**: `scripts/setup/config/container_config.sh`
- **Function**: Creates a base Ubuntu container image used as template for all instances
- **Components**:
  - Ubuntu cloud image as base
  - Wayland (Weston) compositor
  - Chromium browser with remote debugging
  - GStreamer pipeline for video streaming
  - PulseAudio for audio
  - Systemd services for session management

### 3. Nginx Reverse Proxy
- **Setup Script**: `scripts/config/nginx_setup.sh`
- **Function**: Routes requests to appropriate container instances
- **Configuration**:
  - Dynamically generated configs for each instance
  - Debug port proxying
  - Stream endpoint proxying
  - HTTP access proxying

### 4. CLI Tool
- **Location**: `machineuse/cli/main.py`
- **Function**: Command-line interface for managing containers
- **Commands**: create, list, delete instances

### 5. Deployment System
- **Main Script**: `scripts/deploy.sh`
- **Components**: 
  - System setup (`scripts/setup/system_setup.sh`)
  - Container setup (`scripts/setup/container_setup.sh`)
  - GStreamer setup (`scripts/setup/gstreamer_setup.sh`)
  - Nginx setup (`scripts/config/nginx_setup.sh`)
  - CLI setup (`scripts/cli/setup_cli.sh`)

## Data Flow

1. **Instance Creation**:
   - User requests new instance via CLI or API
   - Manager allocates ports and generates subdomain
   - Manager creates Nginx config for subdomain
   - Manager starts container using base template
   - Container runs browser session with streaming

2. **Access**:
   - Requests to `subdomain.example.com` are routed by Nginx
   - Nginx proxies to appropriate ports in container
   - Debug interface, stream, and HTTP access available

3. **Instance Deletion**:
   - Container is terminated
   - Nginx configs are removed
   - Ports are freed for reuse

## Key Technologies
- **Containerization**: systemd-nspawn
- **Web Framework**: FastAPI (Python)
- **Reverse Proxy**: Nginx
- **Streaming**: GStreamer with Wayland source
- **Browser**: Chromium with remote debugging
- **Display Server**: Wayland (Weston compositor)
- **Package Management**: Poetry

## Directory Structure
```
machineuse/
├── machineuse/              # Main Python package
│   ├── api/                 # FastAPI server implementation
│   ├── client/              # Client library
│   ├── cli/                 # Command-line interface
│   ├── core/                # Core functionality
│   ├── utils/               # Utility functions
│   └── __init__.py          # Package initialization
├── app/                     # FastAPI application entry point
├── scripts/                 # Deployment and setup scripts
├── tests/                   # Test suite
├── pyproject.toml           # Package configuration
└── README.md                # Project documentation
```

## Port Allocation
- **API Port**: 8000 (FastAPI manager)
- **Debug Ports**: Starting at 9222, incrementing
- **Stream Ports**: Starting at 5000, incrementing
- **HTTP Ports**: Starting at 8080, incrementing

## Security Model
- Each container is isolated
- Dedicated ports per instance
- Subdomain-based access control
- Root privileges required for container management