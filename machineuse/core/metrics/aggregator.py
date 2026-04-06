"""Metrics aggregation for distributed system analytics."""

import logging
from datetime import datetime, timedelta
from statistics import mean, median
from typing import Any, Dict, List, Optional

from ..storage.base import AnalyticsProvider, MetricsData, MetricsQuery

logger = logging.getLogger(__name__)


class MetricsAggregator:
    """Aggregates metrics for analytics and reporting."""

    def __init__(self, analytics_provider: AnalyticsProvider):
        self.analytics_provider = analytics_provider

    async def aggregate_node_metrics(
        self, node_id: str, start_time: datetime, end_time: datetime, group_by: str = "hour"
    ) -> Dict[str, Any]:
        """Aggregate metrics for a specific node."""
        try:
            result = await self.analytics_provider.aggregate_metrics(
                node_id=node_id, start_time=start_time, end_time=end_time, group_by=group_by
            )

            return result

        except Exception as e:
            logger.error(f"Failed to aggregate node metrics for {node_id}: {e}")
            return {}

    async def aggregate_cluster_metrics(
        self, start_time: datetime, end_time: datetime, group_by: str = "hour"
    ) -> Dict[str, Any]:
        """Aggregate metrics across all nodes in the cluster."""
        try:
            result = await self.analytics_provider.aggregate_metrics(
                node_id=None,  # All nodes
                start_time=start_time,
                end_time=end_time,
                group_by=group_by,
            )

            return result

        except Exception as e:
            logger.error(f"Failed to aggregate cluster metrics: {e}")
            return {}

    async def get_node_summary(self, node_id: str, hours: int = 24) -> Dict[str, Any]:
        """Get summary statistics for a node over the specified time period."""
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=hours)

        try:
            # Query metrics for the time period
            query = MetricsQuery(node_id=node_id, start_time=start_time, end_time=end_time)

            metrics = await self.analytics_provider.query_metrics(query)

            # Group metrics by type
            metrics_by_type = {}
            for metric in metrics:
                if metric.metric_type not in metrics_by_type:
                    metrics_by_type[metric.metric_type] = []
                metrics_by_type[metric.metric_type].append(metric)

            # Calculate statistics for each metric type
            summary = {
                "node_id": node_id,
                "period_hours": hours,
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "metrics": {},
            }

            for metric_type, metric_list in metrics_by_type.items():
                values = [m.value for m in metric_list]

                if values:
                    summary["metrics"][metric_type] = {
                        "count": len(values),
                        "min": min(values),
                        "max": max(values),
                        "mean": mean(values),
                        "median": median(values),
                        "latest": metric_list[-1].value,
                        "unit": (
                            metric_list[-1].metadata.get("unit", "")
                            if metric_list[-1].metadata
                            else ""
                        ),
                    }

            return summary

        except Exception as e:
            logger.error(f"Failed to get node summary for {node_id}: {e}")
            return {"error": str(e)}

    async def get_cluster_summary(self, hours: int = 24) -> Dict[str, Any]:
        """Get summary statistics for the entire cluster."""
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=hours)

        try:
            # Query all metrics for the time period
            query = MetricsQuery(start_time=start_time, end_time=end_time)

            metrics = await self.analytics_provider.query_metrics(query)

            # Group by node and metric type
            nodes_data = {}
            for metric in metrics:
                node_id = metric.node_id
                metric_type = metric.metric_type

                if node_id not in nodes_data:
                    nodes_data[node_id] = {}

                if metric_type not in nodes_data[node_id]:
                    nodes_data[node_id][metric_type] = []

                nodes_data[node_id][metric_type].append(metric.value)

            # Calculate cluster-wide statistics
            cluster_metrics = {}
            all_nodes = list(nodes_data.keys())

            for metric_type in ["cpu", "memory", "disk", "load_avg"]:
                all_values = []
                node_averages = []

                for node_id in all_nodes:
                    if metric_type in nodes_data[node_id]:
                        node_values = nodes_data[node_id][metric_type]
                        all_values.extend(node_values)
                        if node_values:
                            node_averages.append(mean(node_values))

                if all_values:
                    cluster_metrics[metric_type] = {
                        "cluster_min": min(all_values),
                        "cluster_max": max(all_values),
                        "cluster_mean": mean(all_values),
                        "node_count": len([n for n in all_nodes if metric_type in nodes_data[n]]),
                        "node_averages": {
                            "min": min(node_averages) if node_averages else 0,
                            "max": max(node_averages) if node_averages else 0,
                            "mean": mean(node_averages) if node_averages else 0,
                        },
                    }

            return {
                "cluster_summary": cluster_metrics,
                "node_count": len(all_nodes),
                "period_hours": hours,
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to get cluster summary: {e}")
            return {"error": str(e)}

    async def get_instance_metrics_summary(
        self, instance_id: str, hours: int = 24
    ) -> Dict[str, Any]:
        """Get metrics summary for a specific instance."""
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=hours)

        try:
            query = MetricsQuery(instance_id=instance_id, start_time=start_time, end_time=end_time)

            metrics = await self.analytics_provider.query_metrics(query)

            if not metrics:
                return {
                    "instance_id": instance_id,
                    "period_hours": hours,
                    "message": "No metrics found for this instance",
                }

            # Group by metric type
            metrics_by_type = {}
            for metric in metrics:
                if metric.metric_type not in metrics_by_type:
                    metrics_by_type[metric.metric_type] = []
                metrics_by_type[metric.metric_type].append(metric)

            # Calculate statistics
            summary = {
                "instance_id": instance_id,
                "node_id": metrics[0].node_id,
                "period_hours": hours,
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "metrics": {},
            }

            for metric_type, metric_list in metrics_by_type.items():
                values = [m.value for m in metric_list]

                if values:
                    summary["metrics"][metric_type] = {
                        "count": len(values),
                        "min": min(values),
                        "max": max(values),
                        "mean": mean(values),
                        "median": median(values),
                        "latest": metric_list[-1].value,
                        "unit": (
                            metric_list[-1].metadata.get("unit", "")
                            if metric_list[-1].metadata
                            else ""
                        ),
                    }

            return summary

        except Exception as e:
            logger.error(f"Failed to get instance metrics summary for {instance_id}: {e}")
            return {"error": str(e)}

    async def get_top_consumers(
        self, metric_type: str, limit: int = 10, hours: int = 24
    ) -> List[Dict[str, Any]]:
        """Get top resource consumers by metric type."""
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=hours)

        try:
            query = MetricsQuery(
                metric_types=[metric_type], start_time=start_time, end_time=end_time
            )

            metrics = await self.analytics_provider.query_metrics(query)

            # Group by instance or node
            consumers = {}
            for metric in metrics:
                key = metric.instance_id if metric.instance_id else f"node:{metric.node_id}"

                if key not in consumers:
                    consumers[key] = {
                        "id": key,
                        "node_id": metric.node_id,
                        "instance_id": metric.instance_id,
                        "values": [],
                    }

                consumers[key]["values"].append(metric.value)

            # Calculate averages and sort
            consumer_list = []
            for consumer_data in consumers.values():
                values = consumer_data["values"]
                if values:
                    consumer_list.append(
                        {
                            "id": consumer_data["id"],
                            "node_id": consumer_data["node_id"],
                            "instance_id": consumer_data["instance_id"],
                            "average": mean(values),
                            "max": max(values),
                            "sample_count": len(values),
                        }
                    )

            # Sort by average descending
            consumer_list.sort(key=lambda x: x["average"], reverse=True)

            return consumer_list[:limit]

        except Exception as e:
            logger.error(f"Failed to get top consumers for {metric_type}: {e}")
            return []

    async def get_time_series(
        self,
        node_id: Optional[str] = None,
        instance_id: Optional[str] = None,
        metric_types: Optional[List[str]] = None,
        hours: int = 24,
        resolution_minutes: int = 5,
    ) -> Dict[str, Any]:
        """Get time series data for metrics."""
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=hours)

        try:
            query = MetricsQuery(
                node_id=node_id,
                instance_id=instance_id,
                metric_types=metric_types,
                start_time=start_time,
                end_time=end_time,
            )

            metrics = await self.analytics_provider.query_metrics(query)

            # Group metrics into time buckets
            bucket_size = timedelta(minutes=resolution_minutes)
            buckets = {}

            current_time = start_time
            while current_time < end_time:
                bucket_key = current_time.isoformat()
                buckets[bucket_key] = {}
                current_time += bucket_size

            # Place metrics into appropriate buckets
            for metric in metrics:
                # Find the appropriate bucket
                bucket_time = start_time
                while bucket_time < metric.timestamp:
                    bucket_time += bucket_size

                bucket_time -= bucket_size  # Go back to the correct bucket
                bucket_key = bucket_time.isoformat()

                if bucket_key in buckets:
                    if metric.metric_type not in buckets[bucket_key]:
                        buckets[bucket_key][metric.metric_type] = []
                    buckets[bucket_key][metric.metric_type].append(metric.value)

            # Calculate averages for each bucket
            time_series = []
            for bucket_time, bucket_data in sorted(buckets.items()):
                data_point = {"timestamp": bucket_time}

                for metric_type, values in bucket_data.items():
                    if values:
                        data_point[metric_type] = mean(values)

                time_series.append(data_point)

            return {
                "time_series": time_series,
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "resolution_minutes": resolution_minutes,
                "total_points": len(time_series),
            }

        except Exception as e:
            logger.error(f"Failed to get time series data: {e}")
            return {"error": str(e)}
