"""Configuration management for Machineuse distributed system."""

import os
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Union
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)

SESSION_SECRET_ENV = "MACHINEUSE_SESSION_SECRET"
CORS_ORIGINS_ENV = "MACHINEUSE_CORS_ORIGINS"


def parse_cors_origins(raw: Optional[str]) -> list:
    """Parse a comma-separated list of allowed CORS origins.

    Empty or unset means no cross-origin access (same-origin only). A bare
    ``*`` is ignored: list the origins that need access explicitly.
    """
    if not raw:
        return []
    return [o.strip() for o in raw.split(",") if o.strip() and o.strip() != "*"]


def cors_origins_from_env() -> list:
    """Allowed CORS origins from ``MACHINEUSE_CORS_ORIGINS``."""
    return parse_cors_origins(os.getenv(CORS_ORIGINS_ENV))


class DeploymentMode(Enum):
    """Deployment modes for Machineuse."""
    SINGLE_NODE = "single_node"
    DISTRIBUTED = "distributed"
    CONTROL_PLANE = "control_plane"
    WORKER_NODE = "worker_node"


class StorageBackend(Enum):
    """Available storage backends."""
    SQLITE = "sqlite"
    POSTGRESQL = "postgresql"


class AnalyticsBackend(Enum):
    """Available analytics backends."""
    DUCKDB = "duckdb"
    POSTGRESQL = "postgresql"


@dataclass
class StorageConfig:
    """Storage configuration settings."""
    backend: StorageBackend = StorageBackend.SQLITE
    connection_string: str = ":memory:"
    distributed: bool = False
    max_connections: int = 20
    connection_timeout: int = 30


@dataclass
class AnalyticsConfig:
    """Analytics configuration settings."""
    backend: AnalyticsBackend = AnalyticsBackend.DUCKDB
    connection_string: str = ":memory:"
    retention_days: int = 30
    collection_interval: int = 60
    batch_size: int = 100


@dataclass
class MessagingConfig:
    """NNG messaging configuration."""
    control_plane_address: str = "tcp://127.0.0.1:5555"
    worker_heartbeat_interval: int = 30
    worker_timeout: int = 120
    message_timeout: int = 5000
    max_retries: int = 3


@dataclass
class ContainerConfig:
    """Container management configuration."""
    base_path: str = "/var/lib/machineuse"
    max_instances_per_node: int = 50
    default_cpu_cores: int = 2
    default_memory_mb: int = 2048
    default_disk_mb: int = 20480
    snapshot_compression: str = "gzip"
    snapshot_compression_level: int = 6


@dataclass
class SchedulingConfig:
    """Load balancing and scheduling configuration."""
    cpu_weight: float = 0.3
    memory_weight: float = 0.4
    disk_weight: float = 0.2
    network_weight: float = 0.1
    rebalance_threshold: int = 20
    reserve_cpu_percent: int = 10
    reserve_memory_percent: int = 15


@dataclass
class MonitoringConfig:
    """Monitoring and alerting configuration."""
    metrics_enabled: bool = True
    health_check_interval: int = 60
    alert_thresholds: Dict[str, float] = field(default_factory=lambda: {
        "cpu_warning": 80.0,
        "cpu_critical": 95.0,
        "memory_warning": 85.0,
        "memory_critical": 95.0,
        "disk_warning": 80.0,
        "disk_critical": 90.0
    })
    smtp_server: Optional[str] = None
    smtp_port: int = 587
    alert_recipients: list = field(default_factory=list)


@dataclass
class APIConfig:
    """API server configuration."""
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False
    cors_enabled: bool = True
    # Empty means same-origin only; list origins explicitly to allow others.
    cors_origins: list = field(default_factory=list)
    auth_enabled: bool = False
    # Not written to the JSON config. Supply it with MACHINEUSE_SESSION_SECRET
    # or session_secret_file (a file readable only by the service user).
    session_secret: Optional[str] = None
    session_secret_file: Optional[str] = None

    def resolve_session_secret(self) -> Optional[str]:
        """Return the session secret.

        Order: ``MACHINEUSE_SESSION_SECRET``, then ``session_secret_file``,
        then a ``session_secret`` value loaded from an older config file.
        """
        env_secret = os.getenv(SESSION_SECRET_ENV)
        if env_secret:
            return env_secret
        if self.session_secret_file:
            path = Path(self.session_secret_file)
            try:
                if os.name == "posix" and path.stat().st_mode & 0o077:
                    logger.warning(
                        f"{path} is readable by other users; restrict it with chmod 600"
                    )
                return path.read_text().strip() or None
            except OSError as e:
                logger.error(f"Cannot read session secret file {path}: {e}")
                return None
        return self.session_secret


@dataclass
class MachineUseConfig:
    """Complete configuration for Machineuse system."""
    deployment_mode: DeploymentMode = DeploymentMode.SINGLE_NODE
    node_id: Optional[str] = None

    # Component configurations
    storage: StorageConfig = field(default_factory=StorageConfig)
    analytics: AnalyticsConfig = field(default_factory=AnalyticsConfig)
    messaging: MessagingConfig = field(default_factory=MessagingConfig)
    containers: ContainerConfig = field(default_factory=ContainerConfig)
    scheduling: SchedulingConfig = field(default_factory=SchedulingConfig)
    monitoring: MonitoringConfig = field(default_factory=MonitoringConfig)
    api: APIConfig = field(default_factory=APIConfig)

    # Additional settings
    log_level: str = "INFO"
    data_dir: str = "/var/lib/machineuse"
    config_file: Optional[str] = None

    @classmethod
    def from_file(cls, config_path: Union[str, Path]) -> "MachineUseConfig":
        """Load configuration from JSON file."""
        config_path = Path(config_path)

        if not config_path.exists():
            logger.warning(f"Config file {config_path} not found, using defaults")
            return cls()

        try:
            with open(config_path, 'r') as f:
                data = json.load(f)

            # Convert nested dictionaries to dataclass instances
            config = cls()

            # Update top-level fields
            for key, value in data.items():
                if hasattr(config, key) and not isinstance(getattr(config, key), (StorageConfig, AnalyticsConfig, MessagingConfig, ContainerConfig, SchedulingConfig, MonitoringConfig, APIConfig)):
                    setattr(config, key, value)

            # Handle enum conversions and update nested configurations
            if 'deployment_mode' in data:
                config.deployment_mode = DeploymentMode(data['deployment_mode'])

            if 'storage' in data:
                storage_data = data['storage'].copy()
                if 'backend' in storage_data:
                    storage_data['backend'] = StorageBackend(storage_data['backend'])
                config.storage = StorageConfig(**storage_data)

            if 'analytics' in data:
                analytics_data = data['analytics'].copy()
                if 'backend' in analytics_data:
                    analytics_data['backend'] = AnalyticsBackend(analytics_data['backend'])
                config.analytics = AnalyticsConfig(**analytics_data)

            if 'messaging' in data:
                config.messaging = MessagingConfig(**data['messaging'])
            if 'containers' in data:
                config.containers = ContainerConfig(**data['containers'])
            if 'scheduling' in data:
                config.scheduling = SchedulingConfig(**data['scheduling'])
            if 'monitoring' in data:
                config.monitoring = MonitoringConfig(**data['monitoring'])
            if 'api' in data:
                config.api = APIConfig(**data['api'])
                if config.api.session_secret:
                    logger.warning(
                        f"session_secret in {config_path} is deprecated and will not be saved "
                        f"back; set {SESSION_SECRET_ENV} or session_secret_file instead"
                    )

            config.config_file = str(config_path)
            logger.info(f"Loaded configuration from {config_path}")
            return config

        except Exception as e:
            logger.error(f"Failed to load config from {config_path}: {e}")
            return cls()

    @classmethod
    def from_env(cls) -> "MachineUseConfig":
        """Load configuration from environment variables."""
        config = cls()

        # Top-level configuration
        config.deployment_mode = DeploymentMode(os.getenv("MACHINEUSE_DEPLOYMENT_MODE", "single_node"))
        config.node_id = os.getenv("MACHINEUSE_NODE_ID")
        config.log_level = os.getenv("MACHINEUSE_LOG_LEVEL", "INFO")
        config.data_dir = os.getenv("MACHINEUSE_DATA_DIR", "/var/lib/machineuse")

        # Storage configuration
        config.storage.backend = StorageBackend(os.getenv("MACHINEUSE_STORAGE_BACKEND", "sqlite"))
        config.storage.connection_string = os.getenv("MACHINEUSE_STORAGE_CONNECTION", ":memory:")
        config.storage.distributed = os.getenv("MACHINEUSE_STORAGE_DISTRIBUTED", "false").lower() == "true"

        # Analytics configuration
        config.analytics.backend = AnalyticsBackend(os.getenv("MACHINEUSE_ANALYTICS_BACKEND", "duckdb"))
        config.analytics.connection_string = os.getenv("MACHINEUSE_ANALYTICS_CONNECTION", ":memory:")
        config.analytics.retention_days = int(os.getenv("MACHINEUSE_ANALYTICS_RETENTION_DAYS", "30"))

        # Messaging configuration
        config.messaging.control_plane_address = os.getenv("MACHINEUSE_CONTROL_PLANE_ADDRESS", "tcp://127.0.0.1:5555")
        config.messaging.worker_heartbeat_interval = int(os.getenv("MACHINEUSE_WORKER_HEARTBEAT_INTERVAL", "30"))

        # Container configuration
        config.containers.base_path = os.getenv("MACHINEUSE_CONTAINER_BASE_PATH", "/var/lib/machineuse")
        config.containers.max_instances_per_node = int(os.getenv("MACHINEUSE_MAX_INSTANCES_PER_NODE", "50"))

        # API configuration
        config.api.host = os.getenv("MACHINEUSE_API_HOST", "0.0.0.0")
        config.api.port = int(os.getenv("MACHINEUSE_API_PORT", "8000"))
        config.api.debug = os.getenv("MACHINEUSE_API_DEBUG", "false").lower() == "true"
        config.api.cors_origins = cors_origins_from_env()
        config.api.session_secret = os.getenv(SESSION_SECRET_ENV)

        logger.info("Loaded configuration from environment variables")
        return config

    def to_file(self, config_path: Union[str, Path]) -> None:
        """Save configuration to JSON file."""
        config_path = Path(config_path)
        config_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            # Convert dataclass to dictionary
            data = {
                "deployment_mode": self.deployment_mode.value,
                "node_id": self.node_id,
                "log_level": self.log_level,
                "data_dir": self.data_dir,
                "storage": {
                    "backend": self.storage.backend.value,
                    "connection_string": self.storage.connection_string,
                    "distributed": self.storage.distributed,
                    "max_connections": self.storage.max_connections,
                    "connection_timeout": self.storage.connection_timeout
                },
                "analytics": {
                    "backend": self.analytics.backend.value,
                    "connection_string": self.analytics.connection_string,
                    "retention_days": self.analytics.retention_days,
                    "collection_interval": self.analytics.collection_interval,
                    "batch_size": self.analytics.batch_size
                },
                "messaging": {
                    "control_plane_address": self.messaging.control_plane_address,
                    "worker_heartbeat_interval": self.messaging.worker_heartbeat_interval,
                    "worker_timeout": self.messaging.worker_timeout,
                    "message_timeout": self.messaging.message_timeout,
                    "max_retries": self.messaging.max_retries
                },
                "containers": {
                    "base_path": self.containers.base_path,
                    "max_instances_per_node": self.containers.max_instances_per_node,
                    "default_cpu_cores": self.containers.default_cpu_cores,
                    "default_memory_mb": self.containers.default_memory_mb,
                    "default_disk_mb": self.containers.default_disk_mb,
                    "snapshot_compression": self.containers.snapshot_compression,
                    "snapshot_compression_level": self.containers.snapshot_compression_level
                },
                "scheduling": {
                    "cpu_weight": self.scheduling.cpu_weight,
                    "memory_weight": self.scheduling.memory_weight,
                    "disk_weight": self.scheduling.disk_weight,
                    "network_weight": self.scheduling.network_weight,
                    "rebalance_threshold": self.scheduling.rebalance_threshold,
                    "reserve_cpu_percent": self.scheduling.reserve_cpu_percent,
                    "reserve_memory_percent": self.scheduling.reserve_memory_percent
                },
                "monitoring": {
                    "metrics_enabled": self.monitoring.metrics_enabled,
                    "health_check_interval": self.monitoring.health_check_interval,
                    "alert_thresholds": self.monitoring.alert_thresholds,
                    "smtp_server": self.monitoring.smtp_server,
                    "smtp_port": self.monitoring.smtp_port,
                    "alert_recipients": self.monitoring.alert_recipients
                },
                "api": {
                    "host": self.api.host,
                    "port": self.api.port,
                    "debug": self.api.debug,
                    "cors_enabled": self.api.cors_enabled,
                    "cors_origins": self.api.cors_origins,
                    "auth_enabled": self.api.auth_enabled,
                    # The session secret itself is never written here.
                    "session_secret_file": self.api.session_secret_file
                }
            }

            # The file can hold connection strings, so keep it private to the
            # owner (mode 0600) like other credential-bearing config.
            fd = os.open(config_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            if os.name == "posix":
                os.fchmod(fd, 0o600)
            with os.fdopen(fd, 'w') as f:
                json.dump(data, f, indent=2)

            logger.info(f"Saved configuration to {config_path}")

        except Exception as e:
            logger.error(f"Failed to save config to {config_path}: {e}")

    def get_storage_provider(self):
        """Get storage provider based on configuration."""
        from .storage.base import StorageFactory
        return StorageFactory.create_storage(
            self.storage.backend.value,
            self.storage.connection_string,
            distributed=self.storage.distributed
        )

    def get_analytics_provider(self):
        """Get analytics provider based on configuration."""
        from .storage.base import StorageFactory
        return StorageFactory.create_analytics(
            self.analytics.backend.value,
            self.analytics.connection_string
        )

    def is_distributed(self) -> bool:
        """Check if running in distributed mode."""
        return self.deployment_mode in [DeploymentMode.DISTRIBUTED, DeploymentMode.CONTROL_PLANE, DeploymentMode.WORKER_NODE]

    def is_control_plane(self) -> bool:
        """Check if this node is a control plane."""
        return self.deployment_mode == DeploymentMode.CONTROL_PLANE

    def is_worker_node(self) -> bool:
        """Check if this node is a worker node."""
        return self.deployment_mode == DeploymentMode.WORKER_NODE

    def validate(self) -> list:
        """Validate configuration and return list of errors."""
        errors = []

        # Validate node ID for distributed modes
        if self.is_distributed() and not self.node_id:
            errors.append("node_id is required for distributed deployment modes")

        # Validate storage configuration
        if self.storage.backend == StorageBackend.POSTGRESQL and not self.storage.connection_string.startswith("postgresql://"):
            errors.append("PostgreSQL backend requires valid connection string")

        # Validate messaging configuration
        if not self.messaging.control_plane_address:
            errors.append("control_plane_address is required")

        # Validate paths
        try:
            Path(self.data_dir).mkdir(parents=True, exist_ok=True)
        except Exception:
            errors.append(f"Cannot create data directory: {self.data_dir}")

        try:
            Path(self.containers.base_path).mkdir(parents=True, exist_ok=True)
        except Exception:
            errors.append(f"Cannot create container directory: {self.containers.base_path}")

        return errors


# Predefined configuration templates
SINGLE_NODE_CONFIG = MachineUseConfig(
    deployment_mode=DeploymentMode.SINGLE_NODE,
    storage=StorageConfig(
        backend=StorageBackend.SQLITE,
        connection_string="sqlite:///data/machineuse.db"
    ),
    analytics=AnalyticsConfig(
        backend=AnalyticsBackend.DUCKDB,
        connection_string="data/analytics.duckdb"
    )
)

CONTROL_PLANE_CONFIG = MachineUseConfig(
    deployment_mode=DeploymentMode.CONTROL_PLANE,
    storage=StorageConfig(
        backend=StorageBackend.POSTGRESQL,
        distributed=True
    ),
    analytics=AnalyticsConfig(
        backend=AnalyticsBackend.POSTGRESQL
    )
)

WORKER_NODE_CONFIG = MachineUseConfig(
    deployment_mode=DeploymentMode.WORKER_NODE,
    storage=StorageConfig(
        backend=StorageBackend.SQLITE,
        connection_string="sqlite:///data/worker.db"
    ),
    analytics=AnalyticsConfig(
        backend=AnalyticsBackend.DUCKDB,
        connection_string="data/worker_analytics.duckdb"
    )
)


def load_config(config_path: Optional[str] = None) -> MachineUseConfig:
    """Load configuration from file or environment variables."""
    # Try loading from specified file
    if config_path:
        return MachineUseConfig.from_file(config_path)

    # Try loading from default locations
    default_paths = [
        "/etc/machineuse/config.json",
        "config.json",
        "machineuse.json"
    ]

    for path in default_paths:
        if Path(path).exists():
            return MachineUseConfig.from_file(path)

    # Fall back to environment variables
    return MachineUseConfig.from_env()


def create_config_template(mode: str, output_path: str) -> None:
    """Create configuration template file."""
    templates = {
        "single_node": SINGLE_NODE_CONFIG,
        "control_plane": CONTROL_PLANE_CONFIG,
        "worker_node": WORKER_NODE_CONFIG
    }

    if mode not in templates:
        raise ValueError(f"Unknown config template: {mode}")

    config = templates[mode]
    config.to_file(output_path)
    print(f"Created {mode} configuration template at {output_path}")