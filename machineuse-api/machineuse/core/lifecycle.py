"""Instance lifecycle management engine for Machineuse v2.0."""

import asyncio
import json
import secrets
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import docker

from ..models.v2 import (
    InstanceConfig,
    InstanceCreationRequest,
    InstanceCreationResponse,
    InstanceUrls,
    RevivalMethod,
    RevivalRequest,
    RevivalResponse,
)
from .activity import ActivityMonitor, ActivityType
from .auth import InstanceKeyManager
from .snapshots import SnapshotManager
from .storage import InstanceData, InstanceStatus, StorageProvider


class ContainerManager:
    """Manages systemd-nspawn containers."""

    def __init__(self, base_domain: str = "localhost"):
        self.base_domain = base_domain
        self.docker_client = docker.from_env()

    async def create_container(
        self, instance_id: str, config: InstanceConfig
    ) -> Tuple[str, str, Dict[str, int]]:
        """Create and start a new container."""
        container_name = f"machineuse-{instance_id}"
        subdomain = f"instance-{instance_id[:8]}"

        # Create container directory
        container_path = Path(f"/var/lib/machines/{container_name}")
        container_path.mkdir(parents=True, exist_ok=True)

        # Create basic container filesystem from template
        await self._setup_container_filesystem(container_path, config)

        # Allocate ports
        ports = await self._allocate_ports()

        # Start container with systemd-nspawn
        await self._start_nspawn_container(container_name, ports, config)

        # Setup nginx proxy
        await self._setup_nginx_proxy(subdomain, ports)

        return container_name, subdomain, ports

    async def _setup_container_filesystem(self, container_path: Path, config: InstanceConfig):
        """Setup basic container filesystem."""
        # Create minimal directory structure
        dirs = ["etc", "usr", "var", "tmp", "home", "root"]
        for dir_name in dirs:
            (container_path / dir_name).mkdir(exist_ok=True)

        # Create basic config files
        hostname_file = container_path / "etc" / "hostname"
        hostname_file.write_text("browseruse-instance\n")

        # Setup browser user
        passwd_file = container_path / "etc" / "passwd"
        passwd_file.write_text(
            """root:x:0:0:root:/root:/bin/bash
browser:x:1000:1000:Browser User:/home/browser:/bin/bash
"""
        )

        # Create browser home directory
        browser_home = container_path / "home" / "browser"
        browser_home.mkdir(exist_ok=True)

        # Copy browser setup script if it exists
        setup_script = Path("/opt/machineuse/setup-browser.sh")
        if setup_script.exists():
            import shutil

            shutil.copy2(
                setup_script, container_path / "usr" / "local" / "bin" / "setup-browser.sh"
            )

    async def _allocate_ports(self) -> Dict[str, int]:
        """Allocate available ports for container services."""
        # Simple port allocation - in production, use a proper port manager
        base_port = 8000
        used_ports = set()

        # Check existing containers
        try:
            containers = self.docker_client.containers.list()
            for container in containers:
                if container.name.startswith("machineuse-"):
                    for port_mapping in container.ports.values():
                        if port_mapping:
                            for port_info in port_mapping:
                                used_ports.add(int(port_info["HostPort"]))
        except Exception:
            pass

        # Allocate 3 consecutive ports
        for start_port in range(base_port, base_port + 1000, 3):
            ports = {"browser": start_port, "debug": start_port + 1, "api": start_port + 2}
            if not any(port in used_ports for port in ports.values()):
                return ports

        raise RuntimeError("No available ports found")

    async def _start_nspawn_container(
        self, container_name: str, ports: Dict[str, int], config: InstanceConfig
    ):
        """Start systemd-nspawn container."""
        container_path = f"/var/lib/machines/{container_name}"

        # Build systemd-nspawn command
        cmd = [
            "systemd-nspawn",
            "--directory",
            container_path,
            "--machine",
            container_name,
            "--boot",
            "--network-veth",
            "--bind-ro=/usr/bin",
            "--bind-ro=/usr/lib",
            "--bind-ro=/lib",
            "--bind-ro=/lib64",
            f"--port={ports['browser']}:80",
            f"--port={ports['debug']}:9222",
            f"--port={ports['api']}:8080",
        ]

        # Add resource limits if specified
        if config.container_config:
            if "memory_limit" in config.container_config:
                cmd.extend(["--property", f"MemoryMax={config.container_config['memory_limit']}"])
            if "cpu_limit" in config.container_config:
                cmd.extend(["--property", f"CPUQuota={config.container_config['cpu_limit']}%"])

        # Start container in background
        process = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )

        # Don't wait for completion as container runs indefinitely
        return process

    async def _setup_nginx_proxy(self, subdomain: str, ports: Dict[str, int]):
        """Setup nginx proxy configuration for subdomain."""
        nginx_config = f"""
server {{
    listen 80;
    server_name {subdomain}.{self.base_domain};

    location / {{
        proxy_pass http://localhost:{ports['browser']};
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # WebSocket support
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }}

    location /debug/ {{
        proxy_pass http://localhost:{ports['debug']}/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }}

    location /api/ {{
        proxy_pass http://localhost:{ports['api']}/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }}
}}
"""

        # Write nginx config
        config_path = Path(f"/etc/nginx/sites-available/{subdomain}")
        config_path.parent.mkdir(exist_ok=True)
        config_path.write_text(nginx_config)

        # Enable site
        enabled_path = Path(f"/etc/nginx/sites-enabled/{subdomain}")
        if enabled_path.exists():
            enabled_path.unlink()
        enabled_path.symlink_to(config_path)

        # Reload nginx
        await asyncio.create_subprocess_exec("nginx", "-s", "reload")

    async def stop_container(self, container_name: str) -> bool:
        """Stop a container."""
        try:
            # Stop systemd-nspawn container
            process = await asyncio.create_subprocess_exec(
                "machinectl",
                "poweroff",
                container_name,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await process.communicate()

            return process.returncode == 0
        except Exception:
            return False

    async def remove_container(self, container_name: str, subdomain: str) -> bool:
        """Remove container and cleanup."""
        # Stop container first
        await self.stop_container(container_name)

        # Remove container directory
        container_path = Path(f"/var/lib/machines/{container_name}")
        if container_path.exists():
            import shutil

            shutil.rmtree(container_path)

        # Remove nginx config
        config_path = Path(f"/etc/nginx/sites-available/{subdomain}")
        enabled_path = Path(f"/etc/nginx/sites-enabled/{subdomain}")

        if enabled_path.exists():
            enabled_path.unlink()
        if config_path.exists():
            config_path.unlink()

        # Reload nginx
        await asyncio.create_subprocess_exec("nginx", "-s", "reload")

        return True

    def is_container_running(self, container_name: str) -> bool:
        """Check if container is running."""
        try:
            result = subprocess.run(
                ["machinectl", "show", container_name], capture_output=True, text=True
            )
            return "State=running" in result.stdout
        except Exception:
            return False


class InstanceLifecycleManager:
    """Main instance lifecycle management engine."""

    def __init__(
        self,
        storage: StorageProvider,
        key_manager: InstanceKeyManager,
        activity_monitor: ActivityMonitor,
        snapshot_manager: SnapshotManager,
        base_domain: str = "localhost",
    ):
        self.storage = storage
        self.key_manager = key_manager
        self.activity_monitor = activity_monitor
        self.snapshot_manager = snapshot_manager
        self.container_manager = ContainerManager(base_domain)
        self.base_domain = base_domain

    async def create_instance(self, request: InstanceCreationRequest) -> InstanceCreationResponse:
        """Create a new instance."""
        # Generate instance ID and key
        instance_id = f"inst_{secrets.token_hex(8)}"
        instance_key = self.key_manager.generate_instance_key(instance_id)

        # Create container
        container_name, subdomain, ports = await self.container_manager.create_container(
            instance_id, request.config
        )

        # Create instance URLs
        urls = InstanceUrls(
            browser=f"http://{subdomain}.{self.base_domain}",
            debug=f"http://{subdomain}.{self.base_domain}/debug",
            stream=f"http://{subdomain}.{self.base_domain}/stream",
            api=f"http://{subdomain}.{self.base_domain}/api",
        )

        # Create instance data
        instance_data = InstanceData(
            instance_id=instance_id,
            instance_key=instance_key,
            subdomain=subdomain,
            status=InstanceStatus.CREATING,
            created_at=datetime.now(),
            last_activity=datetime.now(),
            idle_timeout_minutes=request.config.idle_timeout_minutes,
            auto_snapshot=request.config.auto_snapshot,
            container_name=container_name,
            ports=ports,
            config=request.config.dict(),
            tags=request.config.tags,
        )

        # Store in database
        await self.storage.create_instance(instance_data)

        # Start monitoring
        await self.activity_monitor.start_monitoring_instance(instance_id)

        # Record creation activity
        await self.activity_monitor.record_activity(
            instance_id,
            ActivityType.API_ACCESS,
            1.0,
            {"event": "instance_created", "template": request.template_id},
        )

        # Wait for container to be ready and update status
        await asyncio.sleep(2)  # Give container time to start
        await self.storage.update_instance(instance_id, {"status": InstanceStatus.ACTIVE.value})

        return InstanceCreationResponse(
            instance_id=instance_id,
            instance_key=instance_key,
            urls=urls,
            status=InstanceStatus.ACTIVE,
            created_at=instance_data.created_at,
            config=request.config,
        )

    async def revive_instance(self, instance_id: str, request: RevivalRequest) -> RevivalResponse:
        """Revive a dormant instance."""
        instance = await self.storage.get_instance(instance_id)
        if not instance:
            raise ValueError(f"Instance {instance_id} not found")

        if instance.status != InstanceStatus.DORMANT:
            raise ValueError(f"Instance {instance_id} is not dormant")

        # Generate revival ID for tracking
        revival_id = f"rev_{secrets.token_hex(6)}"

        # Update status to reviving
        await self.storage.update_instance(instance_id, {"status": InstanceStatus.REVIVING.value})

        # Record revival activity
        await self.activity_monitor.record_activity(
            instance_id,
            ActivityType.API_ACCESS,
            1.0,
            {"event": "revival_started", "method": request.method.value, "revival_id": revival_id},
        )

        estimated_seconds = 30  # Default estimate

        if request.method == RevivalMethod.QUICK_START:
            # Restore from snapshot
            if instance.snapshot_path:
                await self.snapshot_manager.restore_from_snapshot(instance_id)
                estimated_seconds = 15
            else:
                # Fall back to full restore
                await self._full_restore_instance(instance)
                estimated_seconds = 60
        else:  # FULL_RESTORE
            await self._full_restore_instance(instance)
            estimated_seconds = 60

        # Create URLs
        urls = InstanceUrls(
            browser=f"http://{instance.subdomain}.{self.base_domain}",
            debug=f"http://{instance.subdomain}.{self.base_domain}/debug",
            stream=f"http://{instance.subdomain}.{self.base_domain}/stream",
            api=f"http://{instance.subdomain}.{self.base_domain}/api",
        )

        # Start monitoring again
        await self.activity_monitor.start_monitoring_instance(instance_id)

        # If wait_for_ready is True, wait for instance to be fully active
        if request.wait_for_ready:
            await self._wait_for_instance_ready(instance_id, estimated_seconds)

        return RevivalResponse(
            instance_id=instance_id,
            status=InstanceStatus.REVIVING,
            estimated_seconds=estimated_seconds,
            urls=urls,
            revival_id=revival_id,
        )

    async def _full_restore_instance(self, instance: InstanceData):
        """Perform full restoration of instance."""
        if instance.snapshot_path:
            # Restore from snapshot
            await self.snapshot_manager.restore_from_snapshot(instance.instance_id)
        else:
            # Create new container
            container_name, _, ports = await self.container_manager.create_container(
                instance.instance_id, InstanceConfig(**instance.config)
            )
            await self.storage.update_instance(
                instance.instance_id, {"container_name": container_name, "ports": ports}
            )

    async def _wait_for_instance_ready(self, instance_id: str, timeout_seconds: int):
        """Wait for instance to become fully ready."""
        start_time = datetime.now()
        timeout = timedelta(seconds=timeout_seconds)

        while datetime.now() - start_time < timeout:
            instance = await self.storage.get_instance(instance_id)
            if instance and instance.status == InstanceStatus.ACTIVE:
                # Check if container is actually running
                if self.container_manager.is_container_running(instance.container_name):
                    break

            await asyncio.sleep(1)

        # Update status to active
        await self.storage.update_instance(
            instance_id, {"status": InstanceStatus.ACTIVE.value, "last_activity": datetime.now()}
        )

    async def transition_to_dormant(self, instance_id: str) -> bool:
        """Transition instance to dormant state."""
        instance = await self.storage.get_instance(instance_id)
        if not instance:
            return False

        # Create snapshot if auto_snapshot is enabled
        if instance.auto_snapshot:
            await self.snapshot_manager.create_auto_snapshot(instance_id)

        # Stop container
        if instance.container_name:
            await self.container_manager.stop_container(instance.container_name)

        # Update status
        await self.storage.update_instance(
            instance_id, {"status": InstanceStatus.DORMANT.value, "dormant_since": datetime.now()}
        )

        # Stop monitoring
        await self.activity_monitor.stop_monitoring_instance(instance_id)

        # Record dormant transition
        await self.activity_monitor.record_activity(
            instance_id, ActivityType.API_ACCESS, 0.0, {"event": "transition_to_dormant"}
        )

        return True

    async def delete_instance(self, instance_id: str) -> bool:
        """Completely delete an instance."""
        instance = await self.storage.get_instance(instance_id)
        if not instance:
            return False

        # Stop monitoring
        await self.activity_monitor.stop_monitoring_instance(instance_id)

        # Remove container
        if instance.container_name and instance.subdomain:
            await self.container_manager.remove_container(
                instance.container_name, instance.subdomain
            )

        # Delete snapshots
        snapshots = await self.snapshot_manager.list_instance_snapshots(instance_id)
        for snapshot in snapshots:
            await self.snapshot_manager.delete_snapshot(snapshot.snapshot_id)

        # Delete from database
        await self.storage.delete_instance(instance_id)

        return True

    async def cleanup_failed_instances(self) -> int:
        """Clean up instances that failed to start properly."""
        failed_instances = await self.storage.list_instances(
            {"status": InstanceStatus.FAILED.value}
        )

        cleaned_count = 0
        for instance in failed_instances:
            # Check if instance has been failed for more than 1 hour
            if datetime.now() - instance.created_at > timedelta(hours=1):
                await self.delete_instance(instance.instance_id)
                cleaned_count += 1

        return cleaned_count

    async def get_system_statistics(self) -> Dict[str, Any]:
        """Get system-wide statistics."""
        # Count instances by status
        all_instances = await self.storage.list_instances()
        status_counts = {}
        for status in InstanceStatus:
            status_counts[status.value] = len([i for i in all_instances if i.status == status])

        # Get snapshot statistics
        snapshot_stats = await self.snapshot_manager.get_snapshot_statistics()

        # System load
        import psutil

        system_load = {
            "cpu_percent": psutil.cpu_percent(),
            "memory_percent": psutil.virtual_memory().percent,
            "disk_percent": psutil.disk_usage("/").percent,
        }

        return {
            "instance_counts": status_counts,
            "total_instances": len(all_instances),
            "system_load": system_load,
            "snapshots": snapshot_stats,
            "timestamp": datetime.now().isoformat(),
        }


# Utility functions
async def create_lifecycle_manager(
    storage: StorageProvider,
    key_manager: InstanceKeyManager,
    activity_monitor: ActivityMonitor,
    snapshot_manager: SnapshotManager,
    base_domain: str = "localhost",
) -> InstanceLifecycleManager:
    """Create lifecycle manager with dependencies."""
    return InstanceLifecycleManager(
        storage, key_manager, activity_monitor, snapshot_manager, base_domain
    )
