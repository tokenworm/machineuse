"""Instance scheduler for optimal placement and resource management."""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..core.storage.base import DistributedStorageProvider
from .load_balancer import LoadBalancer

logger = logging.getLogger(__name__)


class InstanceScheduler:
    """Intelligent scheduler for container instance placement."""

    def __init__(self, storage_provider: DistributedStorageProvider, load_balancer: LoadBalancer):
        self.storage_provider = storage_provider
        self.load_balancer = load_balancer

    async def schedule_instance(
        self, image: str, config: Dict[str, Any], preferred_node: Optional[str] = None
    ) -> Optional[str]:
        """Schedule an instance to the best available node."""
        try:
            # Parse requirements from config
            requirements = self._parse_requirements(image, config)

            # Add preferred node if specified
            if preferred_node:
                requirements["preferred_node"] = preferred_node

            # Use load balancer to find best node
            selected_node = await self.load_balancer.select_best_node(requirements)

            if selected_node:
                logger.info(f"Scheduled instance on node {selected_node}")
                return selected_node
            else:
                logger.warning("No suitable node found for instance scheduling")
                return None

        except Exception as e:
            logger.error(f"Failed to schedule instance: {e}")
            return None

    async def find_alternative_node(
        self, instance_id: str, excluded_nodes: Optional[List[str]] = None
    ) -> Optional[str]:
        """Find an alternative node for instance migration."""
        try:
            # Get instance details
            instance = await self.storage_provider.get_instance(instance_id)
            if not instance:
                logger.error(f"Instance {instance_id} not found")
                return None

            # Parse requirements from instance
            requirements = self._parse_requirements(instance.image, instance.config)

            # Find alternative node
            alternative_node = await self.load_balancer.select_best_node(
                requirements, excluded_nodes=excluded_nodes or []
            )

            if alternative_node:
                logger.info(f"Found alternative node {alternative_node} for instance {instance_id}")
            else:
                logger.warning(f"No alternative node found for instance {instance_id}")

            return alternative_node

        except Exception as e:
            logger.error(f"Failed to find alternative node for {instance_id}: {e}")
            return None

    async def reschedule_instances(self, node_id: str) -> Dict[str, Any]:
        """Reschedule all instances from a specific node."""
        try:
            # Get all instances on the node
            assignments = await self.storage_provider.list_node_instances(node_id)

            results = {
                "total_instances": len(assignments),
                "rescheduled": 0,
                "failed": 0,
                "details": [],
            }

            for assignment in assignments:
                try:
                    # Find alternative node
                    new_node = await self.find_alternative_node(
                        assignment.instance_id, excluded_nodes=[node_id]
                    )

                    if new_node:
                        # Reassign instance
                        success = await self.storage_provider.reassign_instance(
                            assignment.instance_id, new_node
                        )

                        if success:
                            results["rescheduled"] += 1
                            results["details"].append(
                                {
                                    "instance_id": assignment.instance_id,
                                    "new_node": new_node,
                                    "status": "rescheduled",
                                }
                            )
                        else:
                            results["failed"] += 1
                            results["details"].append(
                                {
                                    "instance_id": assignment.instance_id,
                                    "status": "reassignment_failed",
                                }
                            )
                    else:
                        results["failed"] += 1
                        results["details"].append(
                            {"instance_id": assignment.instance_id, "status": "no_alternative_node"}
                        )

                except Exception as e:
                    results["failed"] += 1
                    results["details"].append(
                        {"instance_id": assignment.instance_id, "status": "error", "error": str(e)}
                    )

            logger.info(
                f"Rescheduled {results['rescheduled']}/{results['total_instances']} instances from node {node_id}"
            )
            return results

        except Exception as e:
            logger.error(f"Failed to reschedule instances from node {node_id}: {e}")
            return {"error": str(e)}

    async def optimize_placement(self) -> Dict[str, Any]:
        """Analyze and optimize current instance placement."""
        try:
            # Get cluster load information
            cluster_load = await self.load_balancer.get_cluster_load()

            if cluster_load.get("status") != "healthy":
                return cluster_load

            # Get balancing recommendations
            balance_result = await self.load_balancer.balance_cluster()

            # Analyze placement efficiency
            efficiency_score = await self._calculate_placement_efficiency()

            optimization_result = {
                "timestamp": datetime.now().isoformat(),
                "cluster_status": cluster_load,
                "balance_recommendations": balance_result,
                "placement_efficiency": efficiency_score,
                "recommendations": [],
            }

            # Generate optimization recommendations
            if balance_result.get("suggested_migrations", 0) > 0:
                optimization_result["recommendations"].append(
                    {
                        "type": "load_balancing",
                        "priority": "medium",
                        "action": "migrate_instances",
                        "details": balance_result["migrations"],
                    }
                )

            if efficiency_score < 70:
                optimization_result["recommendations"].append(
                    {
                        "type": "placement_optimization",
                        "priority": "low",
                        "action": "review_node_configuration",
                        "details": "Consider adding more nodes or adjusting resource allocation",
                    }
                )

            if cluster_load["cluster_utilization"] > 85:
                optimization_result["recommendations"].append(
                    {
                        "type": "capacity_planning",
                        "priority": "high",
                        "action": "add_nodes",
                        "details": "Cluster is approaching capacity limits",
                    }
                )

            return optimization_result

        except Exception as e:
            logger.error(f"Failed to optimize placement: {e}")
            return {"error": str(e)}

    async def get_scheduling_metrics(self) -> Dict[str, Any]:
        """Get scheduling performance metrics."""
        try:
            # Get all instances and their assignments
            instances = await self.storage_provider.list_instances()
            nodes = await self.storage_provider.list_nodes()

            metrics = {
                "total_instances": len(instances),
                "total_nodes": len(nodes),
                "healthy_nodes": len([n for n in nodes if n.status == "healthy"]),
                "instance_distribution": {},
                "utilization_stats": {},
                "scheduling_efficiency": 0.0,
            }

            # Calculate instance distribution
            for instance in instances:
                node_id = instance.node_id or "unassigned"
                if node_id not in metrics["instance_distribution"]:
                    metrics["instance_distribution"][node_id] = 0
                metrics["instance_distribution"][node_id] += 1

            # Calculate utilization statistics
            utilizations = []
            for node in nodes:
                if node.status == "healthy":
                    max_instances = node.capabilities.get("max_instances", 10)
                    utilization = (
                        (node.instance_count / max_instances) * 100 if max_instances > 0 else 0
                    )
                    utilizations.append(utilization)

            if utilizations:
                metrics["utilization_stats"] = {
                    "min": min(utilizations),
                    "max": max(utilizations),
                    "avg": sum(utilizations) / len(utilizations),
                    "std_dev": self._calculate_std_dev(utilizations),
                }

                # Calculate scheduling efficiency (based on balanced utilization)
                std_dev = metrics["utilization_stats"]["std_dev"]
                metrics["scheduling_efficiency"] = max(0.0, 100.0 - std_dev)

            return metrics

        except Exception as e:
            logger.error(f"Failed to get scheduling metrics: {e}")
            return {"error": str(e)}

    def _parse_requirements(self, image: str, config: Dict[str, Any]) -> Dict[str, Any]:
        """Parse resource requirements from image and config."""
        requirements = {
            "image": image,
            "cpu_cores": config.get("cpu_cores", 1),
            "memory_gb": config.get("memory_gb", 2),
            "disk_gb": config.get("disk_gb", 10),
        }

        # Parse additional requirements
        if "network" in config:
            requirements["network"] = config["network"]

        if "volumes" in config:
            requirements["volumes"] = config["volumes"]

        if "features" in config:
            requirements["required_features"] = config["features"]

        if "zone" in config:
            requirements["preferred_zone"] = config["zone"]

        # Image-specific requirements
        if image.startswith("ubuntu"):
            requirements["required_features"] = requirements.get("required_features", []) + [
                "systemd"
            ]
        elif image.startswith("alpine"):
            requirements["memory_gb"] = max(requirements["memory_gb"], 0.5)

        return requirements

    async def _calculate_placement_efficiency(self) -> float:
        """Calculate overall placement efficiency score."""
        try:
            # Get cluster metrics
            scheduling_metrics = await self.get_scheduling_metrics()

            if "error" in scheduling_metrics:
                return 0.0

            # Base efficiency on utilization distribution
            utilization_stats = scheduling_metrics.get("utilization_stats", {})
            std_dev = utilization_stats.get("std_dev", 100)

            # Lower standard deviation means better balance
            balance_score = max(0.0, 100.0 - std_dev)

            # Factor in average utilization (too low or too high is inefficient)
            avg_utilization = utilization_stats.get("avg", 0)
            utilization_score = 100.0 - abs(avg_utilization - 60.0)  # Optimal around 60%

            # Combine scores
            efficiency = (balance_score * 0.6) + (utilization_score * 0.4)

            return max(0.0, min(100.0, efficiency))

        except Exception as e:
            logger.error(f"Failed to calculate placement efficiency: {e}")
            return 0.0

    def _calculate_std_dev(self, values: List[float]) -> float:
        """Calculate standard deviation of a list of values."""
        if not values:
            return 0.0

        mean = sum(values) / len(values)
        variance = sum((x - mean) ** 2 for x in values) / len(values)
        return variance**0.5
