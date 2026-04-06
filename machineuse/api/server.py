"""FastAPI-based container instance manager for Wayland/Chromium containers."""

import asyncio
import json
import random
import string
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import aiofiles
import psutil
import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from ..core.monitoring import LoadAwareInstanceManager, SystemMonitor

# Configuration
CONTAINER_BASE_NAME = "wayland-chromium"
NGINX_CONFIG_PATH = "/etc/nginx/sites-available"
INSTANCES_FILE = "/var/lib/container-manager/instances.json"
BASE_DEBUG_PORT = 9222
BASE_STREAM_PORT = 5000
BASE_HTTP_PORT = 8080


class ContainerInstance(BaseModel):
    """Model representing a container instance."""

    id: str
    name: str
    subdomain: str
    debug_port: int
    stream_port: int
    http_port: int
    created_at: datetime
    status: str
    pid: Optional[int] = None
    cpu_percent: float = 0.0
    memory_mb: float = 0.0


class InstanceManager:
    """Manager for container instances."""

    def __init__(self):
        self.instances: Dict[str, ContainerInstance] = {}
        # Note: load_instances is a coroutine and needs to be awaited
        # It will be called during startup event

    async def load_instances(self):
        """Load existing instances from file."""
        try:
            if Path(INSTANCES_FILE).exists():
                async with aiofiles.open(INSTANCES_FILE, "r") as f:
                    data = json.loads(await f.read())
                    for item in data:
                        instance = ContainerInstance(**item)
                        self.instances[instance.id] = instance
        except Exception as e:
            print(f"Error loading instances: {e}")

    async def save_instances(self):
        """Save instances to file."""
        try:
            Path(INSTANCES_FILE).parent.mkdir(parents=True, exist_ok=True)
            data = [instance.model_dump() for instance in self.instances.values()]
            async with aiofiles.open(INSTANCES_FILE, "w") as f:
                await f.write(json.dumps(data, default=str, indent=2))
        except Exception as e:
            print(f"Error saving instances: {e}")

    def generate_subdomain(self) -> str:
        """Generate random subdomain."""
        return "".join(random.choices(string.ascii_lowercase + string.digits, k=8))

    def get_available_ports(self) -> tuple:
        """Get next available ports."""
        used_debug_ports = {i.debug_port for i in self.instances.values()}
        used_stream_ports = {i.stream_port for i in self.instances.values()}
        used_http_ports = {i.http_port for i in self.instances.values()}

        debug_port = BASE_DEBUG_PORT
        while debug_port in used_debug_ports:
            debug_port += 1

        stream_port = BASE_STREAM_PORT
        while stream_port in used_stream_ports:
            stream_port += 1

        http_port = BASE_HTTP_PORT
        while http_port in used_http_ports:
            http_port += 1

        return debug_port, stream_port, http_port

    async def create_nginx_config(self, instance: ContainerInstance):
        """Create nginx configuration for instance."""
        config_content = f"""
server {{
    listen 80;
    server_name {instance.subdomain}.example.com;

    # Debug port proxy
    location /debug/ {{
        proxy_pass http://127.0.0.1:{instance.debug_port}/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }}

    # Stream endpoint
    location /stream {{
        proxy_pass http://127.0.0.1:{instance.stream_port}/;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_buffering off;
    }}

    # HTTP proxy for general access
    location / {{
        proxy_pass http://127.0.0.1:{instance.http_port}/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }}
}}
"""
        config_file = Path(NGINX_CONFIG_PATH) / f"{instance.subdomain}"
        async with aiofiles.open(config_file, "w") as f:
            await f.write(config_content)

        # Enable site
        subprocess.run(
            [
                "sudo",
                "ln",
                "-sf",
                str(config_file),
                f"/etc/nginx/sites-enabled/{instance.subdomain}",
            ]
        )

        # Reload nginx
        subprocess.run(["sudo", "systemctl", "reload", "nginx"])

    async def start_container(self, instance: ContainerInstance):
        """Start a container instance."""
        container_name = instance.name

        # systemd-nspawn command
        cmd = [
            "sudo",
            "systemd-nspawn",
            f"--machine={container_name}",
            f"--directory=/var/lib/machines/{CONTAINER_BASE_NAME}-base",
            f"--bind=/tmp/pulse-{instance.id}:/tmp/pulse",
            f"--port={instance.debug_port}:{instance.debug_port}",
            f"--port={instance.stream_port}:{instance.stream_port}",
            f"--port={instance.http_port}:{instance.http_port}",
            "--setenv=DEBUG_PORT=" + str(instance.debug_port),
            "--setenv=STREAM_PORT=" + str(instance.stream_port),
            "--setenv=HTTP_PORT=" + str(instance.http_port),
            "--boot",
        ]

        # Start container in background
        process = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )

        instance.pid = process.pid
        instance.status = "running"
        return process

    async def update_resource_usage(self):
        """Update CPU and memory usage for all instances."""
        for instance in self.instances.values():
            if instance.pid and instance.status == "running":
                try:
                    process = psutil.Process(instance.pid)
                    instance.cpu_percent = process.cpu_percent()
                    instance.memory_mb = process.memory_info().rss / 1024 / 1024
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    instance.status = "stopped"
                    instance.pid = None


# Create instance manager and monitoring
manager = InstanceManager()
system_monitor = SystemMonitor()
load_aware_manager = LoadAwareInstanceManager(system_monitor)


async def resource_monitor():
    """Background task to monitor resource usage and system metrics."""
    while True:
        try:
            # Update instance resource usage
            await manager.update_resource_usage()
            await manager.save_instances()

            # Collect and store system metrics
            active_count = len([i for i in manager.instances.values() if i.status == "running"])
            metrics = system_monitor.collect_metrics(active_count)
            system_monitor.store_metrics(metrics)

            # Evaluate scaling decisions
            decision, reason, decision_data = await load_aware_manager.evaluate_scaling(
                active_count
            )

            if decision == "scale_down" and active_count > 1:
                # Find oldest instance to remove
                oldest_instance = min(
                    (i for i in manager.instances.values() if i.status == "running"),
                    key=lambda x: x.created_at,
                    default=None,
                )
                if oldest_instance:
                    print(f"Auto-scaling down: {reason}")
                    # Could trigger automatic scale-down here if desired

            elif decision == "at_capacity":
                print(f"System at capacity: {reason}")

            # Cleanup old metrics data daily
            if metrics.timestamp.hour == 2 and metrics.timestamp.minute < 1:  # Around 2 AM
                system_monitor.cleanup_old_data()

        except Exception as e:
            print(f"Error in resource monitor: {e}")

        await asyncio.sleep(30)  # Update every 30 seconds


from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan."""
    # Startup
    await manager.load_instances()
    monitor_task = asyncio.create_task(resource_monitor())
    yield
    # Shutdown
    monitor_task.cancel()
    try:
        await monitor_task
    except asyncio.CancelledError:
        pass


# Create FastAPI app
app = FastAPI(title="Container Instance Manager", lifespan=lifespan)


@app.post("/instances", response_model=ContainerInstance)
async def create_instance():
    """Create a new container instance with load awareness."""
    # Check if system can handle new instance
    can_create, reason = system_monitor.can_create_instance()
    if not can_create:
        raise HTTPException(status_code=429, detail=f"Cannot create instance: {reason}")

    instance_id = "".join(random.choices(string.ascii_lowercase + string.digits, k=12))
    subdomain = manager.generate_subdomain()
    debug_port, stream_port, http_port = manager.get_available_ports()

    instance = ContainerInstance(
        id=instance_id,
        name=f"{CONTAINER_BASE_NAME}-{instance_id}",
        subdomain=subdomain,
        debug_port=debug_port,
        stream_port=stream_port,
        http_port=http_port,
        created_at=datetime.now(),
        status="creating",
    )

    manager.instances[instance_id] = instance

    try:
        # Create nginx config
        await manager.create_nginx_config(instance)

        # Start container
        await manager.start_container(instance)

        instance.status = "running"
        await manager.save_instances()

        # Log the instance creation
        load_aware_manager.log_instance_created(
            instance_id,
            {
                "subdomain": subdomain,
                "ports": {"debug": debug_port, "stream": stream_port, "http": http_port},
            },
        )

        return instance

    except Exception as e:
        instance.status = "failed"
        await manager.save_instances()
        raise HTTPException(status_code=500, detail=f"Failed to create instance: {str(e)}")


@app.get("/instances", response_model=List[ContainerInstance])
async def list_instances():
    """List all container instances."""
    return list(manager.instances.values())


@app.get("/instances/{instance_id}", response_model=ContainerInstance)
async def get_instance(instance_id: str):
    """Get specific instance details."""
    if instance_id not in manager.instances:
        raise HTTPException(status_code=404, detail="Instance not found")
    return manager.instances[instance_id]


@app.delete("/instances/{instance_id}")
async def delete_instance(instance_id: str):
    """Stop and delete a container instance."""
    if instance_id not in manager.instances:
        raise HTTPException(status_code=404, detail="Instance not found")

    instance = manager.instances[instance_id]

    try:
        # Stop container
        if instance.pid:
            subprocess.run(["sudo", "machinectl", "terminate", instance.name])

        # Remove nginx config
        nginx_config = Path(NGINX_CONFIG_PATH) / instance.subdomain
        if nginx_config.exists():
            nginx_config.unlink()

        nginx_enabled = Path(f"/etc/nginx/sites-enabled/{instance.subdomain}")
        if nginx_enabled.exists():
            nginx_enabled.unlink()

        subprocess.run(["sudo", "systemctl", "reload", "nginx"])

        # Log the instance deletion
        load_aware_manager.log_instance_deleted(
            instance_id, {"reason": "user_requested", "subdomain": instance.subdomain}
        )

        # Remove from instances
        del manager.instances[instance_id]
        await manager.save_instances()

        return {"message": "Instance deleted successfully"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete instance: {str(e)}")


@app.get("/health")
async def health_check():
    """Health check endpoint with load awareness."""
    running_instances = len([i for i in manager.instances.values() if i.status == "running"])
    can_create, create_reason = system_monitor.can_create_instance()

    return {
        "status": "healthy",
        "instances_count": len(manager.instances),
        "running_instances": running_instances,
        "can_create_instance": can_create,
        "create_reason": create_reason,
        "system_load": system_monitor.get_metrics_summary(),
    }


@app.get("/metrics")
async def get_metrics():
    """Get current system metrics and load information."""
    return system_monitor.get_metrics_summary()


@app.get("/metrics/recent")
async def get_recent_metrics(minutes: int = 30):
    """Get recent metrics data."""
    try:
        df = system_monitor.get_recent_metrics(minutes)
        return {"data": df.to_dict("records"), "count": len(df), "time_range_minutes": minutes}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve metrics: {str(e)}")


@app.get("/scaling/history")
async def get_scaling_history(hours: int = 24):
    """Get scaling decision history."""
    try:
        df = system_monitor.get_scaling_history(hours)
        return {"decisions": df.to_dict("records"), "count": len(df), "time_range_hours": hours}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve scaling history: {str(e)}")


@app.post("/scaling/evaluate")
async def evaluate_scaling():
    """Manually trigger scaling evaluation."""
    try:
        active_count = len([i for i in manager.instances.values() if i.status == "running"])
        decision, reason, decision_data = await load_aware_manager.evaluate_scaling(active_count)

        return {
            "decision": decision,
            "reason": reason,
            "current_instances": active_count,
            "evaluation_data": decision_data,
            "timestamp": datetime.now(),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to evaluate scaling: {str(e)}")


@app.put("/scaling/thresholds")
async def update_thresholds(
    cpu_max: Optional[float] = None,
    memory_max: Optional[float] = None,
    load_avg_max: Optional[float] = None,
    cpu_min: Optional[float] = None,
    memory_min: Optional[float] = None,
    load_avg_min: Optional[float] = None,
):
    """Update scaling thresholds."""
    try:
        if cpu_max is not None:
            system_monitor.thresholds.cpu_max = cpu_max
        if memory_max is not None:
            system_monitor.thresholds.memory_max = memory_max
        if load_avg_max is not None:
            system_monitor.thresholds.load_avg_max = load_avg_max
        if cpu_min is not None:
            system_monitor.thresholds.cpu_min = cpu_min
        if memory_min is not None:
            system_monitor.thresholds.memory_min = memory_min
        if load_avg_min is not None:
            system_monitor.thresholds.load_avg_min = load_avg_min

        return {
            "message": "Thresholds updated successfully",
            "current_thresholds": system_monitor.thresholds.model_dump(),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update thresholds: {str(e)}")


def run_server(host: str = "0.0.0.0", port: int = 8000):
    """Run the FastAPI server."""
    uvicorn.run("machineuse.api.server:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    run_server()
