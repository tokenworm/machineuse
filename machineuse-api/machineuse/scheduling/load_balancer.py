"""Load balancer for optimal node selection in distributed system."""

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from ..core.storage.base import DistributedStorageProvider, NodeData

logger = logging.getLogger(__name__)


class LoadBalancer:
    """Intelligent load balancer for container placement."""

    def __init__(self, storage_provider: DistributedStorageProvider):
        self.storage_provider = storage_provider
        self.weights = {"cpu": 0.3, "memory": 0.4, "disk": 0.2, "network": 0.1}

    async def select_best_node(
        self, requirements: Dict[str, Any], excluded_nodes: Optional[List[str]] = None
    ) -> Optional[str]:
        """Select the best node based on current load and requirements."""
        try:
            # Get all healthy nodes
            healthy_nodes = await self._get_healthy_nodes(excluded_nodes or [])

            if not healthy_nodes:
                logger.warning("No healthy nodes available")
                return None

            # Calculate scores for each node
            node_scores = []
            for node in healthy_nodes:
                score = await self._calculate_node_score(node, requirements)
                if score > 0:  # Only consider nodes that can handle the workload
                    node_scores.append((node.node_id, score))

            if not node_scores:
                logger.warning("No suitable nodes found for requirements")
                return None

            # Sort by score (higher is better)
            node_scores.sort(key=lambda x: x[1], reverse=True)

            selected_node = node_scores[0][0]
            logger.info(f"Selected node {selected_node} with score {node_scores[0][1]:.2f}")

            return selected_node

        except Exception as e:
            logger.error(f"Failed to select best node: {e}")
            return None

    async def get_cluster_load(self) -> Dict[str, Any]:
        """Get overall cluster load statistics."""
        try:
            nodes = await self.storage_provider.list_nodes({"status": "healthy"})

            if not nodes:
                return {"status": "no_nodes", "total_nodes": 0}

            total_instances = 0
            total_capacity = 0
            load_by_node = {}

            for node in nodes:
                node_load = await self._get_node_load(node)
                load_by_node[node.node_id] = node_load

                total_instances += node.instance_count
                capacity = node.capabilities.get("max_instances", 10)
                total_capacity += capacity

            cluster_utilization = (
                (total_instances / total_capacity) * 100 if total_capacity > 0 else 0
            )

            return {
                "status": "healthy",
                "total_nodes": len(nodes),
                "total_instances": total_instances,
                "total_capacity": total_capacity,
                "cluster_utilization": round(cluster_utilization, 2),
                "nodes": load_by_node,
            }

        except Exception as e:
            logger.error(f"Failed to get cluster load: {e}")
            return {"status": "error", "error": str(e)}

    async def balance_cluster(self) -> Dict[str, Any]:
        """Rebalance cluster by suggesting instance migrations."""
        try:
            nodes = await self.storage_provider.list_nodes({"status": "healthy"})

            if len(nodes) < 2:
                return {"message": "Not enough nodes for balancing", "migrations": []}

            # Calculate current load for each node
            node_loads = {}
            for node in nodes:
                load = await self._get_node_load(node)
                node_loads[node.node_id] = {
                    "node": node,
                    "load": load,
                    "instances": await self.storage_provider.list_node_instances(node.node_id),
                }

            # Find overloaded and underloaded nodes
            overloaded_nodes = []
            underloaded_nodes = []

            avg_utilization = sum(
                data["load"]["utilization"] for data in node_loads.values()
            ) / len(node_loads)

            for node_id, data in node_loads.items():
                utilization = data["load"]["utilization"]
                if utilization > avg_utilization + 20:  # 20% above average
                    overloaded_nodes.append((node_id, data))
                elif utilization < avg_utilization - 20:  # 20% below average
                    underloaded_nodes.append((node_id, data))

            # Generate migration suggestions
            migrations = []
            for overloaded_node_id, overloaded_data in overloaded_nodes:
                instances = overloaded_data["instances"]

                for instance in instances:
                    if len(migrations) >= 5:  # Limit migrations per cycle
                        break

                    # Find best target node
                    best_target = None
                    best_score = 0

                    for underloaded_node_id, underloaded_data in underloaded_nodes:
                        if underloaded_data["load"]["utilization"] < 70:  # Don't overload target
                            target_node = underloaded_data["node"]
                            score = 100 - underloaded_data["load"]["utilization"]

                            if score > best_score:
                                best_score = score
                                best_target = target_node

                    if best_target:
                        migrations.append(
                            {
                                "instance_id": instance.instance_id,
                                "from_node": overloaded_node_id,
                                "to_node": best_target.node_id,
                                "reason": "load_balancing",
                                "priority": "low",
                            }
                        )

            return {
                "status": "completed",
                "cluster_avg_utilization": round(avg_utilization, 2),
                "overloaded_nodes": len(overloaded_nodes),
                "underloaded_nodes": len(underloaded_nodes),
                "suggested_migrations": len(migrations),
                "migrations": migrations,
            }

        except Exception as e:
            logger.error(f"Failed to balance cluster: {e}")
            return {"status": "error", "error": str(e)}

    async def _get_healthy_nodes(self, excluded_nodes: List[str]) -> List[NodeData]:
        """Get list of healthy nodes excluding specified ones."""
        try:
            all_nodes = await self.storage_provider.list_nodes()
            healthy_nodes = []

            for node in all_nodes:
                if (
                    node.status == "healthy"
                    and node.node_id not in excluded_nodes
                    and self._is_node_responsive(node)
                ):
                    healthy_nodes.append(node)

            return healthy_nodes

        except Exception as e:
            logger.error(f"Failed to get healthy nodes: {e}")
            return []

    def _is_node_responsive(self, node: NodeData) -> bool:
        """Check if node is responsive based on last heartbeat."""
        if not node.last_heartbeat:
            return False

        # Consider node responsive if heartbeat is within 2 minutes
        cutoff = datetime.now() - timedelta(minutes=2)
        return node.last_heartbeat > cutoff

    async def _calculate_node_score(self, node: NodeData, requirements: Dict[str, Any]) -> float:
        """Calculate suitability score for a node."""
        try:
            # Get current node load
            node_load = await self._get_node_load(node)

            # Check if node meets minimum requirements
            if not self._meets_requirements(node, requirements):
                return 0.0

            # Calculate resource availability scores (0-100)
            cpu_score = 100 - node_load.get("cpu_percent", 50)
            memory_score = 100 - node_load.get("memory_percent", 50)
            disk_score = 100 - node_load.get("disk_percent", 50)
            instance_score = 100 - node_load.get("utilization", 50)

            # Apply weights
            weighted_score = (
                cpu_score * self.weights["cpu"]
                + memory_score * self.weights["memory"]
                + disk_score * self.weights["disk"]
                + instance_score * 0.3  # Instance utilization
            )

            # Apply affinity bonuses
            affinity_bonus = self._calculate_affinity_bonus(node, requirements)

            # Apply penalty for overloaded nodes
            overload_penalty = self._calculate_overload_penalty(node_load)

            final_score = weighted_score + affinity_bonus - overload_penalty

            # Ensure score is between 0 and 100
            return max(0.0, min(100.0, final_score))

        except Exception as e:
            logger.error(f"Failed to calculate score for node {node.node_id}: {e}")
            return 0.0

    async def _get_node_load(self, node: NodeData) -> Dict[str, Any]:
        """Get current load metrics for a node."""
        try:
            # Get current load from node capabilities or current_load field
            current_load = node.current_load or {}

            # Calculate instance utilization
            max_instances = node.capabilities.get("max_instances", 10)
            utilization = (node.instance_count / max_instances) * 100 if max_instances > 0 else 0

            return {
                "cpu_percent": current_load.get("cpu_percent", 0),
                "memory_percent": current_load.get("memory_percent", 0),
                "disk_percent": current_load.get("disk_percent", 0),
                "load_avg": current_load.get("load_avg_1m", 0),
                "utilization": utilization,
                "instance_count": node.instance_count,
                "max_instances": max_instances,
            }

        except Exception as e:
            logger.error(f"Failed to get load for node {node.node_id}: {e}")
            return {"utilization": 100}  # Assume overloaded on error

    def _meets_requirements(self, node: NodeData, requirements: Dict[str, Any]) -> bool:
        """Check if node meets the minimum requirements."""
        try:
            capabilities = node.capabilities

            # Instance capacity is a hard placement limit, not just a load penalty.
            if node.instance_count >= capabilities.get("max_instances", 10):
                return False

            # Check CPU requirements
            if "cpu_cores" in requirements:
                if capabilities.get("cpu_cores", 0) < requirements["cpu_cores"]:
                    return False

            # Check memory requirements
            if "memory_gb" in requirements:
                if capabilities.get("memory_total_gb", 0) < requirements["memory_gb"]:
                    return False

            # Check disk requirements
            if "disk_gb" in requirements:
                if capabilities.get("disk_total_gb", 0) < requirements["disk_gb"]:
                    return False

            # Check supported images
            if "image" in requirements:
                supported_images = capabilities.get("supported_images", [])
                required_image = requirements["image"]

                # Check if the specific image or base image is supported
                image_supported = any(
                    required_image.startswith(supported) for supported in supported_images
                )

                if not image_supported:
                    return False

            # Check features
            if "required_features" in requirements:
                supported_features = set(capabilities.get("features", []))
                required_features = set(requirements["required_features"])

                if not required_features.issubset(supported_features):
                    return False

            return True

        except Exception as e:
            logger.error(f"Failed to check requirements for node {node.node_id}: {e}")
            return False

    def _calculate_affinity_bonus(self, node: NodeData, requirements: Dict[str, Any]) -> float:
        """Calculate affinity bonus based on preferences."""
        bonus = 0.0

        try:
            # Preferred node bonus
            if "preferred_node" in requirements:
                if node.node_id == requirements["preferred_node"]:
                    bonus += 20.0

            # Zone affinity bonus
            if "preferred_zone" in requirements:
                node_zone = node.capabilities.get("zone")
                if node_zone == requirements["preferred_zone"]:
                    bonus += 10.0

            # Image locality bonus (if node has used this image before)
            if "image" in requirements:
                # This could check if the node has cached the image
                bonus += 5.0

        except Exception as e:
            logger.error(f"Failed to calculate affinity bonus: {e}")

        return bonus

    def _calculate_overload_penalty(self, node_load: Dict[str, Any]) -> float:
        """Calculate penalty for overloaded nodes."""
        penalty = 0.0

        try:
            # CPU overload penalty
            cpu_percent = node_load.get("cpu_percent", 0)
            if cpu_percent > 80:
                penalty += (cpu_percent - 80) * 2

            # Memory overload penalty
            memory_percent = node_load.get("memory_percent", 0)
            if memory_percent > 85:
                penalty += (memory_percent - 85) * 3

            # Instance count penalty
            utilization = node_load.get("utilization", 0)
            if utilization > 90:
                penalty += (utilization - 90) * 2

        except Exception as e:
            logger.error(f"Failed to calculate overload penalty: {e}")

        return penalty
