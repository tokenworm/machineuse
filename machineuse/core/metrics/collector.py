"""Metrics collection for system and instance monitoring."""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

import psutil

from ..storage.base import AnalyticsProvider, MetricsData

logger = logging.getLogger(__name__)


class MetricsCollector:
    """Collects system and instance metrics for monitoring."""

    def __init__(self, node_id: str, analytics_provider: AnalyticsProvider):
        self.node_id = node_id
        self.analytics_provider = analytics_provider

    async def collect_system_metrics(self) -> List[MetricsData]:
        """Collect system-level metrics."""
        timestamp = datetime.now()
        metrics = []

        try:
            # CPU metrics
            cpu_percent = psutil.cpu_percent(interval=1)
            metrics.append(
                MetricsData(
                    node_id=self.node_id,
                    instance_id=None,
                    timestamp=timestamp,
                    metric_type="cpu",
                    value=cpu_percent,
                    metadata={"unit": "percent"},
                )
            )

            # Memory metrics
            memory = psutil.virtual_memory()
            metrics.append(
                MetricsData(
                    node_id=self.node_id,
                    instance_id=None,
                    timestamp=timestamp,
                    metric_type="memory",
                    value=memory.percent,
                    metadata={
                        "unit": "percent",
                        "total_gb": round(memory.total / (1024**3), 2),
                        "available_gb": round(memory.available / (1024**3), 2),
                    },
                )
            )

            # Disk metrics
            disk = psutil.disk_usage("/")
            disk_percent = (disk.used / disk.total) * 100
            metrics.append(
                MetricsData(
                    node_id=self.node_id,
                    instance_id=None,
                    timestamp=timestamp,
                    metric_type="disk",
                    value=disk_percent,
                    metadata={
                        "unit": "percent",
                        "total_gb": round(disk.total / (1024**3), 2),
                        "free_gb": round(disk.free / (1024**3), 2),
                    },
                )
            )

            # Network metrics
            network = psutil.net_io_counters()
            metrics.extend(
                [
                    MetricsData(
                        node_id=self.node_id,
                        instance_id=None,
                        timestamp=timestamp,
                        metric_type="network_rx",
                        value=network.bytes_recv,
                        metadata={"unit": "bytes"},
                    ),
                    MetricsData(
                        node_id=self.node_id,
                        instance_id=None,
                        timestamp=timestamp,
                        metric_type="network_tx",
                        value=network.bytes_sent,
                        metadata={"unit": "bytes"},
                    ),
                ]
            )

            # Load average (if available)
            try:
                import os

                if hasattr(os, "getloadavg"):
                    load_avg = os.getloadavg()
                    metrics.append(
                        MetricsData(
                            node_id=self.node_id,
                            instance_id=None,
                            timestamp=timestamp,
                            metric_type="load_avg",
                            value=load_avg[0],
                            metadata={"period": "1min"},
                        )
                    )
            except Exception:
                pass

        except Exception as e:
            logger.error(f"Failed to collect system metrics: {e}")

        return metrics

    async def collect_instance_metrics(self) -> List[MetricsData]:
        """Collect metrics for running instances."""
        metrics = []
        timestamp = datetime.now()

        try:
            # Get running containers/instances
            running_instances = await self._get_running_instances()

            for instance_id in running_instances:
                instance_metrics = await self._collect_instance_specific_metrics(
                    instance_id, timestamp
                )
                metrics.extend(instance_metrics)

        except Exception as e:
            logger.error(f"Failed to collect instance metrics: {e}")

        return metrics

    async def _get_running_instances(self) -> List[str]:
        """Get list of running instance IDs."""
        # This would integrate with the container manager
        # For now, return empty list as placeholder
        return []

    async def _collect_instance_specific_metrics(
        self, instance_id: str, timestamp: datetime
    ) -> List[MetricsData]:
        """Collect metrics for a specific instance."""
        metrics = []

        try:
            # In a real implementation, this would use systemd-nspawn
            # metrics or cgroup statistics

            # Placeholder metrics
            metrics.extend(
                [
                    MetricsData(
                        node_id=self.node_id,
                        instance_id=instance_id,
                        timestamp=timestamp,
                        metric_type="cpu",
                        value=15.0,  # Placeholder value
                        metadata={"unit": "percent"},
                    ),
                    MetricsData(
                        node_id=self.node_id,
                        instance_id=instance_id,
                        timestamp=timestamp,
                        metric_type="memory",
                        value=512.0,  # Placeholder value
                        metadata={"unit": "MB"},
                    ),
                    MetricsData(
                        node_id=self.node_id,
                        instance_id=instance_id,
                        timestamp=timestamp,
                        metric_type="network_rx",
                        value=1024.0,  # Placeholder value
                        metadata={"unit": "bytes"},
                    ),
                ]
            )

        except Exception as e:
            logger.error(f"Failed to collect metrics for instance {instance_id}: {e}")

        return metrics

    async def collect_container_metrics(self, instance_id: str) -> Dict[str, Any]:
        """Collect detailed metrics for a specific container."""
        try:
            # This would use systemd-nspawn specific metrics
            # For now, return placeholder data
            return {
                "instance_id": instance_id,
                "cpu_percent": 15.0,
                "memory_mb": 512.0,
                "network_rx_bytes": 1024,
                "network_tx_bytes": 2048,
                "disk_read_bytes": 4096,
                "disk_write_bytes": 8192,
                "processes": 25,
                "uptime_seconds": 3600,
            }

        except Exception as e:
            logger.error(f"Failed to collect container metrics for {instance_id}: {e}")
            return {"error": str(e)}

    async def collect_custom_metrics(
        self, metric_definitions: List[Dict[str, Any]]
    ) -> List[MetricsData]:
        """Collect custom metrics based on definitions."""
        metrics = []
        timestamp = datetime.now()

        for definition in metric_definitions:
            try:
                metric_type = definition.get("type")
                instance_id = definition.get("instance_id")
                value_source = definition.get("value_source")

                # Collect based on source type
                if value_source == "command":
                    value = await self._collect_command_metric(definition.get("command"))
                elif value_source == "file":
                    value = await self._collect_file_metric(definition.get("file_path"))
                elif value_source == "http":
                    value = await self._collect_http_metric(definition.get("url"))
                else:
                    continue

                if value is not None:
                    metrics.append(
                        MetricsData(
                            node_id=self.node_id,
                            instance_id=instance_id,
                            timestamp=timestamp,
                            metric_type=metric_type,
                            value=value,
                            metadata=definition.get("metadata", {}),
                        )
                    )

            except Exception as e:
                logger.error(f"Failed to collect custom metric {definition.get('type')}: {e}")

        return metrics

    async def _collect_command_metric(self, command: str) -> Optional[float]:
        """Collect metric from command output."""
        try:
            import subprocess

            result = subprocess.run(command.split(), capture_output=True, text=True, timeout=10)

            if result.returncode == 0:
                return float(result.stdout.strip())
        except Exception as e:
            logger.error(f"Command metric collection failed: {e}")

        return None

    async def _collect_file_metric(self, file_path: str) -> Optional[float]:
        """Collect metric from file content."""
        try:
            with open(file_path, "r") as f:
                content = f.read().strip()
                return float(content)
        except Exception as e:
            logger.error(f"File metric collection failed: {e}")

        return None

    async def _collect_http_metric(self, url: str) -> Optional[float]:
        """Collect metric from HTTP endpoint."""
        try:
            import aiohttp

            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=10) as response:
                    if response.status == 200:
                        content = await response.text()
                        return float(content.strip())
        except Exception as e:
            logger.error(f"HTTP metric collection failed: {e}")

        return None

    async def store_metrics(self, metrics: List[MetricsData]) -> None:
        """Store collected metrics in analytics provider."""
        try:
            await self.analytics_provider.record_metrics(metrics)
            logger.debug(f"Stored {len(metrics)} metrics")
        except Exception as e:
            logger.error(f"Failed to store metrics: {e}")

    async def get_recent_metrics(
        self,
        metric_type: Optional[str] = None,
        instance_id: Optional[str] = None,
        minutes: int = 60,
    ) -> List[MetricsData]:
        """Get recent metrics from storage."""
        try:
            from ..storage.base import MetricsQuery

            end_time = datetime.now()
            start_time = end_time.replace(minute=end_time.minute - minutes)

            query = MetricsQuery(
                node_id=self.node_id,
                instance_id=instance_id,
                metric_types=[metric_type] if metric_type else None,
                start_time=start_time,
                end_time=end_time,
            )

            return await self.analytics_provider.query_metrics(query)

        except Exception as e:
            logger.error(f"Failed to get recent metrics: {e}")
            return []
