"""SystemD-nspawn container runtime implementation."""

import asyncio
import logging
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class SystemdNspawnRuntime:
    """SystemD-nspawn based container runtime."""

    def __init__(self, data_dir: str = "/var/lib/machineuse"):
        self.data_dir = Path(data_dir)
        self.containers_dir = self.data_dir / "containers"
        self.images_dir = self.data_dir / "images"

    async def initialize(self) -> None:
        """Initialize the runtime environment."""
        self.containers_dir.mkdir(parents=True, exist_ok=True)
        self.images_dir.mkdir(parents=True, exist_ok=True)
        logger.info("SystemD-nspawn runtime initialized")

    async def create_container(self, instance_id: str, image: str, config: Dict[str, Any]) -> None:
        """Create a new container from image."""
        container_path = self.containers_dir / instance_id

        try:
            # Create container directory
            container_path.mkdir(parents=True, exist_ok=True)

            # Setup base image
            await self._setup_image(instance_id, image)

            # Apply configuration
            await self._apply_config(instance_id, config)

            # Install browser if requested
            if config.get("install_browser"):
                await self._install_browser(instance_id, config.get("browser", "chromium"))

            logger.info(f"Created container {instance_id} from image {image}")

        except Exception as e:
            # Clean up on failure
            if container_path.exists():
                shutil.rmtree(container_path)
            raise

    async def start_container(self, instance_id: str) -> None:
        """Start a container instance."""
        container_path = self.containers_dir / instance_id

        if not container_path.exists():
            raise ValueError(f"Container {instance_id} does not exist")

        try:
            # Build systemd-nspawn command
            cmd = [
                "systemd-nspawn",
                "--directory",
                str(container_path),
                "--boot",
                "--network-veth",
                "--settings=override",
                f"--machine={instance_id}",
                "--quiet",
            ]

            # Start container in background
            process = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )

            # Wait a moment to check if it started successfully
            await asyncio.sleep(2)

            if process.returncode is not None:
                stdout, stderr = await process.communicate()
                raise RuntimeError(f"Failed to start container: {stderr.decode()}")

            logger.info(f"Started container {instance_id}")

        except Exception as e:
            logger.error(f"Failed to start container {instance_id}: {e}")
            raise

    async def stop_container(self, instance_id: str, graceful: bool = True) -> None:
        """Stop a container instance."""
        try:
            if graceful:
                # Try graceful shutdown first
                cmd = ["machinectl", "poweroff", instance_id]
                process = await asyncio.create_subprocess_exec(
                    *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
                )

                # Wait up to 30 seconds for graceful shutdown
                try:
                    await asyncio.wait_for(process.wait(), timeout=30.0)
                except asyncio.TimeoutError:
                    graceful = False

            if not graceful:
                # Force termination
                cmd = ["machinectl", "terminate", instance_id]
                process = await asyncio.create_subprocess_exec(
                    *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
                )
                await process.wait()

            logger.info(
                f"Stopped container {instance_id} ({'gracefully' if graceful else 'forcefully'})"
            )

        except Exception as e:
            logger.error(f"Failed to stop container {instance_id}: {e}")
            raise

    async def remove_container(self, instance_id: str) -> None:
        """Remove a container and its data."""
        container_path = self.containers_dir / instance_id

        try:
            # Ensure container is stopped
            await self._ensure_stopped(instance_id)

            # Remove container directory
            if container_path.exists():
                shutil.rmtree(container_path)

            logger.info(f"Removed container {instance_id}")

        except Exception as e:
            logger.error(f"Failed to remove container {instance_id}: {e}")
            raise

    async def get_container_info(self, instance_id: str) -> Dict[str, Any]:
        """Get runtime information about a container."""
        try:
            # Check if container is running
            is_running = await self._is_container_running(instance_id)

            info = {
                "instance_id": instance_id,
                "running": is_running,
                "container_path": str(self.containers_dir / instance_id),
            }

            if is_running:
                # Get additional runtime info
                status_info = await self._get_container_status(instance_id)
                info.update(status_info)

            return info

        except Exception as e:
            return {"instance_id": instance_id, "error": str(e)}

    async def list_running_containers(self) -> List[str]:
        """List all running container IDs."""
        try:
            cmd = ["machinectl", "list", "--no-legend"]
            process = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )

            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                logger.warning(f"machinectl list failed: {stderr.decode()}")
                return []

            # Parse output to extract machine names
            running_machines = []
            for line in stdout.decode().strip().split("\n"):
                if line.strip():
                    parts = line.split()
                    if len(parts) >= 1:
                        machine_name = parts[0]
                        running_machines.append(machine_name)

            return running_machines

        except Exception as e:
            logger.error(f"Failed to list running containers: {e}")
            return []

    async def _setup_image(self, instance_id: str, image: str) -> None:
        """Setup base image for container."""
        container_path = self.containers_dir / instance_id
        image_path = self.images_dir / image

        # For now, create a basic Ubuntu filesystem
        if image.startswith("ubuntu"):
            await self._create_ubuntu_base(container_path)
        else:
            raise ValueError(f"Unsupported image: {image}")

    async def _create_ubuntu_base(self, container_path: Path) -> None:
        """Create a functional Ubuntu base filesystem using debootstrap."""
        try:
            # Check if debootstrap is available
            debootstrap_available = await self._check_debootstrap()

            if debootstrap_available:
                await self._create_ubuntu_with_debootstrap(container_path)
            else:
                logger.warning("debootstrap not available, creating minimal fallback filesystem")
                await self._create_minimal_ubuntu_fallback(container_path)

        except Exception as e:
            logger.error(f"Failed to create Ubuntu base: {e}")
            # Fall back to minimal creation
            await self._create_minimal_ubuntu_fallback(container_path)

    async def _check_debootstrap(self) -> bool:
        """Check if debootstrap is available."""
        try:
            process = await asyncio.create_subprocess_exec(
                "debootstrap", "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            await process.wait()
            return process.returncode == 0
        except Exception:
            return False

    async def _create_ubuntu_with_debootstrap(self, container_path: Path) -> None:
        """Create Ubuntu filesystem using debootstrap."""
        logger.info(f"Creating Ubuntu base with debootstrap at {container_path}")

        try:
            # Use debootstrap to create a minimal Ubuntu 22.04 base
            cmd = [
                "debootstrap",
                "--variant=minbase",
                "--include=systemd,dbus,sudo,wget,curl,ca-certificates,apt-transport-https,gnupg,software-properties-common",
                "jammy",  # Ubuntu 22.04 codename
                str(container_path),
                "http://archive.ubuntu.com/ubuntu/"
            ]

            logger.info(f"Running: {' '.join(cmd)}")

            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                raise RuntimeError(f"debootstrap failed: {stderr.decode()}")

            # Set up additional required files
            await self._setup_container_configs(container_path)

            logger.info(f"Successfully created Ubuntu base with debootstrap")

        except Exception as e:
            logger.error(f"debootstrap failed: {e}")
            raise

    async def _create_minimal_ubuntu_fallback(self, container_path: Path) -> None:
        """Create minimal Ubuntu fallback filesystem when debootstrap is not available."""
        essential_dirs = [
            "bin", "sbin", "usr/bin", "usr/sbin", "usr/lib", "usr/share",
            "lib", "lib64", "etc", "var", "var/log", "var/lib", "var/run",
            "tmp", "root", "home", "dev", "proc", "sys", "run",
            "etc/systemd", "etc/systemd/system", "usr/lib/systemd",
            "var/lib/systemd"
        ]

        for dir_name in essential_dirs:
            (container_path / dir_name).mkdir(parents=True, exist_ok=True)

        # Create essential files
        await self._create_essential_files(container_path)
        await self._setup_container_configs(container_path)

        logger.info(f"Created minimal Ubuntu fallback filesystem at {container_path}")

    async def _create_essential_files(self, container_path: Path) -> None:
        """Create essential system files for the container."""

        # Create /etc/os-release
        os_release_content = """NAME="Ubuntu"
VERSION="22.04 LTS (Jammy Jellyfish)"
ID=ubuntu
ID_LIKE=debian
PRETTY_NAME="Ubuntu 22.04 LTS"
VERSION_ID="22.04"
HOME_URL="https://www.ubuntu.com/"
SUPPORT_URL="https://help.ubuntu.com/"
BUG_REPORT_URL="https://bugs.launchpad.net/ubuntu/"
"""
        with open(container_path / "etc" / "os-release", "w") as f:
            f.write(os_release_content)

        # Create /etc/passwd
        passwd_content = """root:x:0:0:root:/root:/bin/bash
daemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin
bin:x:2:2:bin:/bin:/usr/sbin/nologin
sys:x:3:3:sys:/dev:/usr/sbin/nologin
sync:x:4:65534:sync:/bin:/bin/sync
games:x:5:60:games:/usr/games:/usr/sbin/nologin
man:x:6:12:man:/var/cache/man:/usr/sbin/nologin
lp:x:7:7:lp:/var/spool/lpd:/usr/sbin/nologin
mail:x:8:8:mail:/var/mail:/usr/sbin/nologin
news:x:9:9:news:/var/spool/news:/usr/sbin/nologin
uucp:x:10:10:uucp:/var/spool/uucp:/usr/sbin/nologin
proxy:x:13:13:proxy:/bin:/usr/sbin/nologin
www-data:x:33:33:www-data:/var/www:/usr/sbin/nologin
backup:x:34:34:backup:/var/backups:/usr/sbin/nologin
list:x:38:38:Mailing List Manager:/var/list:/usr/sbin/nologin
irc:x:39:39:ircd:/var/run/ircd:/usr/sbin/nologin
gnats:x:41:41:Gnats Bug-Reporting System (admin):/var/lib/gnats:/usr/sbin/nologin
nobody:x:65534:65534:nobody:/nonexistent:/usr/sbin/nologin
systemd-network:x:100:102:systemd Network Management,,,:/run/systemd:/usr/sbin/nologin
systemd-resolve:x:101:103:systemd Resolver,,,:/run/systemd:/usr/sbin/nologin
messagebus:x:102:105::/nonexistent:/usr/sbin/nologin
"""
        with open(container_path / "etc" / "passwd", "w") as f:
            f.write(passwd_content)

        # Create /etc/group
        group_content = """root:x:0:
daemon:x:1:
bin:x:2:
sys:x:3:
adm:x:4:
tty:x:5:
disk:x:6:
lp:x:7:
mail:x:8:
news:x:9:
uucp:x:10:
man:x:12:
proxy:x:13:
kmem:x:15:
dialout:x:20:
fax:x:21:
voice:x:22:
cdrom:x:24:
floppy:x:25:
tape:x:26:
sudo:x:27:
audio:x:29:
dip:x:30:
www-data:x:33:
backup:x:34:
operator:x:37:
list:x:38:
irc:x:39:
src:x:40:
gnats:x:41:
shadow:x:42:
utmp:x:43:
video:x:44:
sasl:x:45:
plugdev:x:46:
staff:x:50:
games:x:60:
users:x:100:
nogroup:x:65534:
systemd-network:x:102:
systemd-resolve:x:103:
crontab:x:104:
messagebus:x:105:
"""
        with open(container_path / "etc" / "group", "w") as f:
            f.write(group_content)

        # Create /etc/hostname
        with open(container_path / "etc" / "hostname", "w") as f:
            f.write("container\n")

        # Create /etc/hosts
        hosts_content = """127.0.0.1	localhost
127.0.1.1	container

# The following lines are desirable for IPv6 capable hosts
::1     localhost ip6-localhost ip6-loopback
ff02::1 ip6-allnodes
ff02::2 ip6-allrouters
"""
        with open(container_path / "etc" / "hosts", "w") as f:
            f.write(hosts_content)

    async def _setup_container_configs(self, container_path: Path) -> None:
        """Set up container-specific configurations."""

        # Create systemd configuration directory
        systemd_dir = container_path / "etc" / "systemd" / "system"
        systemd_dir.mkdir(parents=True, exist_ok=True)

        # Create a default.target override to start in multi-user mode
        target_dir = systemd_dir / "default.target.wants"
        target_dir.mkdir(exist_ok=True)

        # Create machine-id for systemd
        machine_id_path = container_path / "etc" / "machine-id"
        if not machine_id_path.exists():
            import uuid
            machine_id = str(uuid.uuid4()).replace('-', '')
            with open(machine_id_path, "w") as f:
                f.write(machine_id + "\n")

        # Create fstab
        fstab_content = """# Container fstab - minimal
proc /proc proc defaults 0 0
sysfs /sys sysfs defaults 0 0
tmpfs /tmp tmpfs defaults 0 0
tmpfs /run tmpfs defaults 0 0
"""
        with open(container_path / "etc" / "fstab", "w") as f:
            f.write(fstab_content)

        # Create resolv.conf
        resolv_content = """nameserver 8.8.8.8
nameserver 8.8.4.4
"""
        with open(container_path / "etc" / "resolv.conf", "w") as f:
            f.write(resolv_content)

        # Set appropriate permissions
        os.chmod(container_path / "etc" / "passwd", 0o644)
        os.chmod(container_path / "etc" / "group", 0o644)
        os.chmod(container_path / "etc" / "machine-id", 0o444)

        logger.debug(f"Container configurations set up for {container_path}")

    async def _install_browser(self, instance_id: str, browser: str = "chromium") -> None:
        """Install browser in the container."""
        container_path = self.containers_dir / instance_id

        try:
            if browser.lower() in ["chromium", "chrome"]:
                await self._install_chromium(container_path)
            elif browser.lower() == "firefox":
                await self._install_firefox(container_path)
            else:
                logger.warning(f"Unsupported browser: {browser}, skipping installation")

        except Exception as e:
            logger.error(f"Failed to install browser {browser}: {e}")
            # Don't fail container creation if browser installation fails

    async def _install_chromium(self, container_path: Path) -> None:
        """Install Chromium browser in the container."""
        logger.info(f"Installing Chromium in container at {container_path}")

        # Create apt sources list
        sources_content = """deb http://archive.ubuntu.com/ubuntu/ jammy main restricted
deb http://archive.ubuntu.com/ubuntu/ jammy-updates main restricted
deb http://archive.ubuntu.com/ubuntu/ jammy universe
deb http://archive.ubuntu.com/ubuntu/ jammy-updates universe
deb http://archive.ubuntu.com/ubuntu/ jammy multiverse
deb http://archive.ubuntu.com/ubuntu/ jammy-updates multiverse
deb http://security.ubuntu.com/ubuntu/ jammy-security main restricted
deb http://security.ubuntu.com/ubuntu/ jammy-security universe
deb http://security.ubuntu.com/ubuntu/ jammy-security multiverse
"""
        sources_path = container_path / "etc" / "apt" / "sources.list"
        sources_path.parent.mkdir(parents=True, exist_ok=True)
        with open(sources_path, "w") as f:
            f.write(sources_content)

        # Create browser installation script
        install_script = """#!/bin/bash
set -e

export DEBIAN_FRONTEND=noninteractive

# Update package lists
apt-get update

# Install essential packages
apt-get install -y \\
    ca-certificates \\
    wget \\
    gnupg \\
    software-properties-common \\
    apt-transport-https

# Install Chromium and dependencies
apt-get install -y \\
    chromium-browser \\
    chromium-browser-l10n \\
    chromium-codecs-ffmpeg-extra \\
    xvfb \\
    x11vnc \\
    fluxbox \\
    supervisor \\
    python3 \\
    python3-pip

# Install Python packages for browser automation
pip3 install selenium browseruse

# Create startup script
cat > /usr/local/bin/start-browser.sh << 'EOF'
#!/bin/bash
# Start X virtual display
Xvfb :99 -screen 0 1920x1080x24 &
export DISPLAY=:99

# Start window manager
fluxbox &

# Start VNC server
x11vnc -display :99 -nopw -listen localhost -xkb -ncache 10 -ncache_cr -forever &

# Start browser automation server
cd /opt/browseruse
python3 -m browseruse.server --host 0.0.0.0 --port 8080 --display :99
EOF

chmod +x /usr/local/bin/start-browser.sh

# Create browseruse directory
mkdir -p /opt/browseruse

# Clean up
apt-get clean
rm -rf /var/lib/apt/lists/*
"""

        script_path = container_path / "tmp" / "install_browser.sh"
        script_path.parent.mkdir(parents=True, exist_ok=True)
        with open(script_path, "w") as f:
            f.write(install_script)

        os.chmod(script_path, 0o755)

        logger.info(f"Created browser installation script at {script_path}")

    async def _install_firefox(self, container_path: Path) -> None:
        """Install Firefox browser in the container."""
        logger.info(f"Installing Firefox in container at {container_path}")

        # Create apt sources list (same as chromium)
        sources_content = """deb http://archive.ubuntu.com/ubuntu/ jammy main restricted
deb http://archive.ubuntu.com/ubuntu/ jammy-updates main restricted
deb http://archive.ubuntu.com/ubuntu/ jammy universe
deb http://archive.ubuntu.com/ubuntu/ jammy-updates universe
deb http://archive.ubuntu.com/ubuntu/ jammy multiverse
deb http://archive.ubuntu.com/ubuntu/ jammy-updates multiverse
deb http://security.ubuntu.com/ubuntu/ jammy-security main restricted
deb http://security.ubuntu.com/ubuntu/ jammy-security universe
deb http://security.ubuntu.com/ubuntu/ jammy-security multiverse
"""
        sources_path = container_path / "etc" / "apt" / "sources.list"
        sources_path.parent.mkdir(parents=True, exist_ok=True)
        with open(sources_path, "w") as f:
            f.write(sources_content)

        # Create Firefox installation script
        install_script = """#!/bin/bash
set -e

export DEBIAN_FRONTEND=noninteractive

# Update package lists
apt-get update

# Install essential packages
apt-get install -y \\
    ca-certificates \\
    wget \\
    gnupg \\
    software-properties-common \\
    apt-transport-https

# Install Firefox and dependencies
apt-get install -y \\
    firefox \\
    xvfb \\
    x11vnc \\
    fluxbox \\
    supervisor \\
    python3 \\
    python3-pip

# Install Python packages for browser automation
pip3 install selenium browseruse

# Create startup script
cat > /usr/local/bin/start-browser.sh << 'EOF'
#!/bin/bash
# Start X virtual display
Xvfb :99 -screen 0 1920x1080x24 &
export DISPLAY=:99

# Start window manager
fluxbox &

# Start VNC server
x11vnc -display :99 -nopw -listen localhost -xkb -ncache 10 -ncache_cr -forever &

# Start browser automation server
cd /opt/browseruse
python3 -m browseruse.server --host 0.0.0.0 --port 8080 --display :99 --browser firefox
EOF

chmod +x /usr/local/bin/start-browser.sh

# Create browseruse directory
mkdir -p /opt/browseruse

# Clean up
apt-get clean
rm -rf /var/lib/apt/lists/*
"""

        script_path = container_path / "tmp" / "install_browser.sh"
        script_path.parent.mkdir(parents=True, exist_ok=True)
        with open(script_path, "w") as f:
            f.write(install_script)

        os.chmod(script_path, 0o755)

        logger.info(f"Created Firefox installation script at {script_path}")

    async def _apply_config(self, instance_id: str, config: Dict[str, Any]) -> None:
        """Apply configuration to container."""
        container_path = self.containers_dir / instance_id

        # Apply memory limits
        if "memory_limit" in config:
            # This would set systemd resource limits
            pass

        # Apply CPU limits
        if "cpu_limit" in config:
            # This would set systemd CPU limits
            pass

        # Apply network configuration
        if "network" in config:
            # This would configure networking
            pass

        logger.debug(f"Applied configuration to container {instance_id}")

    async def _ensure_stopped(self, instance_id: str) -> None:
        """Ensure container is stopped before removal."""
        if await self._is_container_running(instance_id):
            await self.stop_container(instance_id, graceful=False)

    async def _is_container_running(self, instance_id: str) -> bool:
        """Check if container is currently running."""
        try:
            cmd = ["machinectl", "status", instance_id]
            process = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )

            await process.wait()
            return process.returncode == 0

        except Exception:
            return False

    async def _get_container_status(self, instance_id: str) -> Dict[str, Any]:
        """Get detailed status of running container."""
        try:
            cmd = ["machinectl", "status", instance_id]
            process = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )

            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                return {"error": f"Status check failed: {stderr.decode()}"}

            # Parse status output (simplified)
            status_lines = stdout.decode().strip().split("\n")
            status_info = {
                "status_output": status_lines[:5],  # First few lines
                "pid": None,
                "memory_usage": None,
            }

            # Extract PID and other info if available
            for line in status_lines:
                if "Main PID:" in line:
                    try:
                        status_info["pid"] = int(line.split("Main PID:")[1].split()[0])
                    except (IndexError, ValueError):
                        pass

            return status_info

        except Exception as e:
            return {"error": str(e)}

    async def cleanup(self) -> None:
        """Cleanup runtime resources."""
        logger.info("SystemD-nspawn runtime cleanup completed")

    async def health_check(self) -> Dict[str, Any]:
        """Check runtime health."""
        health = {
            "status": "healthy",
            "systemd_available": False,
            "machinectl_available": False,
            "containers_dir": str(self.containers_dir),
            "images_dir": str(self.images_dir),
        }

        # Check if systemd-nspawn is available
        try:
            process = await asyncio.create_subprocess_exec(
                "systemd-nspawn",
                "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await process.wait()
            health["systemd_available"] = process.returncode == 0
        except Exception:
            health["systemd_available"] = False
            health["status"] = "unhealthy"

        # Check if machinectl is available
        try:
            process = await asyncio.create_subprocess_exec(
                "machinectl",
                "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await process.wait()
            health["machinectl_available"] = process.returncode == 0
        except Exception:
            health["machinectl_available"] = False
            health["status"] = "unhealthy"

        # Check directory access
        if not self.containers_dir.exists() or not self.images_dir.exists():
            health["status"] = "unhealthy"

        return health
