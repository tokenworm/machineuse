"""DuckDB-based analytics provider for Machineuse distributed system."""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any, Union

import duckdb
from dataclasses import asdict

from .base import AnalyticsProvider, MetricsData, MetricsQuery

logger = logging.getLogger(__name__)


class DuckDBAnalyticsProvider(AnalyticsProvider):
    """DuckDB-based analytics provider for time-series metrics and analytics."""

    def __init__(self, database_path: Union[str, Path] = ":memory:"):
        """Initialize DuckDB analytics provider.

        Args:
            database_path: Path to DuckDB database file or ":memory:" for in-memory
        """
        self.database_path = str(database_path)
        self.connection: Optional[duckdb.DuckDBPyConnection] = None

    async def initialize(self) -> None:
        """Initialize DuckDB connection and create analytics tables."""
        try:
            # Create DuckDB connection
            self.connection = duckdb.connect(self.database_path)

            # Create metrics table with time-series optimizations
            await self._create_metrics_table()

            # Create indexes for performance
            await self._create_indexes()

            logger.info(f"DuckDB analytics provider initialized: {self.database_path}")

        except Exception as e:
            logger.error(f"Failed to initialize DuckDB provider: {e}")
            raise

    async def _create_metrics_table(self) -> None:
        """Create the metrics table with optimized schema."""
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS metrics (
            id BIGINT PRIMARY KEY,
            node_id VARCHAR(255) NOT NULL,
            instance_id VARCHAR(255),
            timestamp TIMESTAMP NOT NULL,
            metric_type VARCHAR(100) NOT NULL,
            value DOUBLE NOT NULL,
            metadata JSON,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """

        self.connection.execute(create_table_sql)

        # Create sequence for ID generation
        self.connection.execute("""
            CREATE SEQUENCE IF NOT EXISTS metrics_id_seq START 1
        """)

    async def _create_indexes(self) -> None:
        """Create indexes for query performance."""
        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_metrics_timestamp ON metrics(timestamp)",
            "CREATE INDEX IF NOT EXISTS idx_metrics_node_id ON metrics(node_id)",
            "CREATE INDEX IF NOT EXISTS idx_metrics_instance_id ON metrics(instance_id)",
            "CREATE INDEX IF NOT EXISTS idx_metrics_type ON metrics(metric_type)",
            "CREATE INDEX IF NOT EXISTS idx_metrics_node_time ON metrics(node_id, timestamp)",
            "CREATE INDEX IF NOT EXISTS idx_metrics_type_time ON metrics(metric_type, timestamp)"
        ]

        for index_sql in indexes:
            try:
                self.connection.execute(index_sql)
            except Exception as e:
                logger.warning(f"Failed to create index: {e}")

    async def record_metrics(self, metrics: List[MetricsData]) -> None:
        """Store multiple metrics data points."""
        await self.store_metrics(metrics)

    async def record_metric(self, metric: MetricsData) -> None:
        """Store single metrics data point."""
        await self.store_metrics([metric])

    async def store_metrics(self, metrics: List[MetricsData]) -> bool:
        """Store metrics data in DuckDB."""
        if not metrics:
            return True

        try:
            # Prepare data for bulk insert
            data = []
            for metric in metrics:
                data.append((
                    metric.node_id,
                    metric.instance_id,
                    metric.timestamp,
                    metric.metric_type,
                    metric.value,
                    json.dumps(metric.metadata) if metric.metadata else None
                ))

            # Bulk insert using prepared statement
            self.connection.executemany("""
                INSERT INTO metrics (id, node_id, instance_id, timestamp, metric_type, value, metadata)
                VALUES (nextval('metrics_id_seq'), ?, ?, ?, ?, ?, ?)
            """, data)

            logger.debug(f"Stored {len(metrics)} metrics in DuckDB")
            return True

        except Exception as e:
            logger.error(f"Failed to store metrics: {e}")
            return False

    async def query_metrics(self, query: MetricsQuery) -> List[MetricsData]:
        """Query metrics data from DuckDB."""
        try:
            # Build SQL query
            sql_parts = ["SELECT node_id, instance_id, timestamp, metric_type, value, metadata FROM metrics WHERE 1=1"]
            params = []

            # Add filters
            if query.node_id:
                sql_parts.append("AND node_id = ?")
                params.append(query.node_id)

            if query.instance_id:
                sql_parts.append("AND instance_id = ?")
                params.append(query.instance_id)

            if query.metric_types:
                placeholders = ",".join(["?" for _ in query.metric_types])
                sql_parts.append(f"AND metric_type IN ({placeholders})")
                params.extend(query.metric_types)

            if query.start_time:
                sql_parts.append("AND timestamp >= ?")
                params.append(query.start_time)

            if query.end_time:
                sql_parts.append("AND timestamp <= ?")
                params.append(query.end_time)

            # Add ordering and limit
            sql_parts.append("ORDER BY timestamp ASC")

            if query.limit:
                sql_parts.append("LIMIT ?")
                params.append(query.limit)

            sql = " ".join(sql_parts)

            # Execute query
            results = self.connection.execute(sql, params).fetchall()

            # Convert to MetricsData objects
            metrics = []
            for row in results:
                metadata = json.loads(row[5]) if row[5] else None
                metrics.append(MetricsData(
                    node_id=row[0],
                    instance_id=row[1],
                    timestamp=row[2],
                    metric_type=row[3],
                    value=row[4],
                    metadata=metadata
                ))

            return metrics

        except Exception as e:
            logger.error(f"Failed to query metrics: {e}")
            return []

    async def get_node_metrics_summary(self, node_id: str, hours: int = 24) -> Dict[str, Any]:
        """Get aggregated metrics summary for a node."""
        try:
            end_time = datetime.now()
            start_time = end_time - timedelta(hours=hours)

            # Query for system metrics summary
            summary_sql = """
            SELECT
                metric_type,
                COUNT(*) as count,
                AVG(value) as mean,
                MIN(value) as min,
                MAX(value) as max,
                PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY value) as median,
                PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY value) as p95
            FROM metrics
            WHERE node_id = ?
              AND timestamp >= ?
              AND timestamp <= ?
              AND instance_id IS NULL
            GROUP BY metric_type
            """

            results = self.connection.execute(summary_sql, [node_id, start_time, end_time]).fetchall()

            metrics = {}
            for row in results:
                metrics[row[0]] = {
                    "count": row[1],
                    "mean": round(row[2], 2) if row[2] else 0,
                    "min": round(row[3], 2) if row[3] else 0,
                    "max": round(row[4], 2) if row[4] else 0,
                    "median": round(row[5], 2) if row[5] else 0,
                    "p95": round(row[6], 2) if row[6] else 0
                }

            # Get latest values
            latest_sql = """
            SELECT metric_type, value
            FROM metrics
            WHERE node_id = ?
              AND instance_id IS NULL
              AND timestamp >= ?
            QUALIFY ROW_NUMBER() OVER (PARTITION BY metric_type ORDER BY timestamp DESC) = 1
            """

            latest_results = self.connection.execute(latest_sql, [node_id, start_time]).fetchall()

            for metric_type, value in latest_results:
                if metric_type in metrics:
                    metrics[metric_type]["latest"] = round(value, 2)

            # Get instance count
            instance_count_sql = """
            SELECT COUNT(DISTINCT instance_id)
            FROM metrics
            WHERE node_id = ?
              AND instance_id IS NOT NULL
              AND timestamp >= ?
            """

            instance_count = self.connection.execute(instance_count_sql, [node_id, start_time]).fetchone()[0]

            return {
                "node_id": node_id,
                "time_range": {"start": start_time, "end": end_time, "hours": hours},
                "metrics": metrics,
                "instance_count": instance_count
            }

        except Exception as e:
            logger.error(f"Failed to get node metrics summary: {e}")
            return {"node_id": node_id, "metrics": {}, "instance_count": 0}

    async def get_cluster_metrics_summary(self, hours: int = 24) -> Dict[str, Any]:
        """Get aggregated metrics summary for the entire cluster."""
        try:
            end_time = datetime.now()
            start_time = end_time - timedelta(hours=hours)

            # Get cluster-wide statistics
            cluster_sql = """
            SELECT
                metric_type,
                COUNT(DISTINCT node_id) as node_count,
                AVG(value) as cluster_mean,
                MIN(value) as cluster_min,
                MAX(value) as cluster_max,
                STDDEV(value) as cluster_stddev
            FROM metrics
            WHERE timestamp >= ?
              AND timestamp <= ?
              AND instance_id IS NULL
            GROUP BY metric_type
            """

            results = self.connection.execute(cluster_sql, [start_time, end_time]).fetchall()

            cluster_summary = {}
            for row in results:
                cluster_summary[row[0]] = {
                    "node_count": row[1],
                    "cluster_mean": round(row[2], 2) if row[2] else 0,
                    "cluster_min": round(row[3], 2) if row[3] else 0,
                    "cluster_max": round(row[4], 2) if row[4] else 0,
                    "cluster_stddev": round(row[5], 2) if row[5] else 0
                }

            # Get per-node averages for each metric type
            node_averages_sql = """
            SELECT
                node_id,
                metric_type,
                AVG(value) as node_avg
            FROM metrics
            WHERE timestamp >= ?
              AND timestamp <= ?
              AND instance_id IS NULL
            GROUP BY node_id, metric_type
            ORDER BY node_id, metric_type
            """

            node_results = self.connection.execute(node_averages_sql, [start_time, end_time]).fetchall()

            # Organize node averages by metric type
            for metric_type in cluster_summary:
                cluster_summary[metric_type]["node_averages"] = {}

            for node_id, metric_type, avg_value in node_results:
                if metric_type in cluster_summary:
                    cluster_summary[metric_type]["node_averages"][node_id] = round(avg_value, 2)

            # Get total node and instance counts
            node_count_sql = """
            SELECT COUNT(DISTINCT node_id)
            FROM metrics
            WHERE timestamp >= ? AND instance_id IS NULL
            """

            total_instance_sql = """
            SELECT COUNT(DISTINCT instance_id)
            FROM metrics
            WHERE timestamp >= ? AND instance_id IS NOT NULL
            """

            node_count = self.connection.execute(node_count_sql, [start_time]).fetchone()[0]
            instance_count = self.connection.execute(total_instance_sql, [start_time]).fetchone()[0]

            return {
                "time_range": {"start": start_time, "end": end_time, "hours": hours},
                "node_count": node_count,
                "total_instances": instance_count,
                "cluster_summary": cluster_summary
            }

        except Exception as e:
            logger.error(f"Failed to get cluster metrics summary: {e}")
            return {"node_count": 0, "total_instances": 0, "cluster_summary": {}}

    async def get_instance_metrics_summary(self, instance_id: str, hours: int = 24) -> Dict[str, Any]:
        """Get metrics summary for a specific instance."""
        try:
            end_time = datetime.now()
            start_time = end_time - timedelta(hours=hours)

            # Get instance metrics summary
            summary_sql = """
            SELECT
                metric_type,
                COUNT(*) as count,
                AVG(value) as mean,
                MIN(value) as min,
                MAX(value) as max,
                PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY value) as p95
            FROM metrics
            WHERE instance_id = ?
              AND timestamp >= ?
              AND timestamp <= ?
            GROUP BY metric_type
            """

            results = self.connection.execute(summary_sql, [instance_id, start_time, end_time]).fetchall()

            metrics = {}
            for row in results:
                metrics[row[0]] = {
                    "count": row[1],
                    "mean": round(row[2], 2) if row[2] else 0,
                    "min": round(row[3], 2) if row[3] else 0,
                    "max": round(row[4], 2) if row[4] else 0,
                    "p95": round(row[5], 2) if row[5] else 0
                }

            # Get the node this instance is running on
            node_sql = """
            SELECT DISTINCT node_id
            FROM metrics
            WHERE instance_id = ?
              AND timestamp >= ?
            ORDER BY timestamp DESC
            LIMIT 1
            """

            node_result = self.connection.execute(node_sql, [instance_id, start_time]).fetchone()
            node_id = node_result[0] if node_result else None

            return {
                "instance_id": instance_id,
                "node_id": node_id,
                "time_range": {"start": start_time, "end": end_time, "hours": hours},
                "metrics": metrics
            }

        except Exception as e:
            logger.error(f"Failed to get instance metrics summary: {e}")
            return {"instance_id": instance_id, "metrics": {}}

    async def get_top_consumers(self, metric_type: str, limit: int = 10, hours: int = 24) -> List[Dict[str, Any]]:
        """Get top resource consumers for a specific metric."""
        try:
            end_time = datetime.now()
            start_time = end_time - timedelta(hours=hours)

            # Get top consumers (instances only)
            top_consumers_sql = """
            SELECT
                instance_id,
                node_id,
                AVG(value) as average,
                MAX(value) as max,
                COUNT(*) as sample_count
            FROM metrics
            WHERE metric_type = ?
              AND instance_id IS NOT NULL
              AND timestamp >= ?
              AND timestamp <= ?
            GROUP BY instance_id, node_id
            ORDER BY average DESC
            LIMIT ?
            """

            results = self.connection.execute(top_consumers_sql, [metric_type, start_time, end_time, limit]).fetchall()

            consumers = []
            for row in results:
                consumers.append({
                    "id": row[0],
                    "node_id": row[1],
                    "average": round(row[2], 2),
                    "max": round(row[3], 2),
                    "sample_count": row[4]
                })

            return consumers

        except Exception as e:
            logger.error(f"Failed to get top consumers: {e}")
            return []

    async def aggregate_metrics(
        self,
        node_id: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        group_by: str = "hour",
    ) -> Dict[str, Any]:
        """Get aggregated metrics."""
        try:
            if not start_time:
                start_time = datetime.now() - timedelta(hours=24)
            if not end_time:
                end_time = datetime.now()

            # Group by time periods
            interval_map = {
                "minute": "1 minute",
                "hour": "1 hour",
                "day": "1 day"
            }
            interval = interval_map.get(group_by, "1 hour")

            # Build aggregation query
            conditions = ["timestamp >= ? AND timestamp <= ?"]
            params = [start_time, end_time]

            if node_id:
                conditions.append("node_id = ?")
                params.append(node_id)

            agg_sql = f"""
            SELECT
                DATE_TRUNC('{group_by}', timestamp) as time_bucket,
                metric_type,
                AVG(value) as avg_value,
                MIN(value) as min_value,
                MAX(value) as max_value,
                COUNT(*) as count
            FROM metrics
            WHERE {' AND '.join(conditions)}
            GROUP BY time_bucket, metric_type
            ORDER BY time_bucket ASC
            """

            results = self.connection.execute(agg_sql, params).fetchall()

            # Organize results
            aggregated = {}
            for time_bucket, metric_type, avg_val, min_val, max_val, count in results:
                bucket_str = time_bucket.isoformat()
                if bucket_str not in aggregated:
                    aggregated[bucket_str] = {"timestamp": bucket_str}

                aggregated[bucket_str][metric_type] = {
                    "avg": round(avg_val, 2),
                    "min": round(min_val, 2),
                    "max": round(max_val, 2),
                    "count": count
                }

            return {
                "start_time": start_time,
                "end_time": end_time,
                "group_by": group_by,
                "node_id": node_id,
                "aggregated": list(aggregated.values())
            }

        except Exception as e:
            logger.error(f"Failed to aggregate metrics: {e}")
            return {"aggregated": []}

    async def get_time_series(
        self,
        node_id: Optional[str] = None,
        metric_types: List[str] = None,
        hours: int = 12,
        resolution_minutes: int = 5
    ) -> Dict[str, Any]:
        """Get time series data with specified resolution."""
        try:
            end_time = datetime.now()
            start_time = end_time - timedelta(hours=hours)

            # Build query conditions
            conditions = ["timestamp >= ? AND timestamp <= ?"]
            params = [start_time, end_time]

            if node_id:
                conditions.append("node_id = ?")
                params.append(node_id)

            if metric_types:
                placeholders = ",".join(["?" for _ in metric_types])
                conditions.append(f"metric_type IN ({placeholders})")
                params.extend(metric_types)

            # Time series aggregation query
            time_series_sql = f"""
            SELECT
                DATE_TRUNC('minute', timestamp) +
                INTERVAL '{resolution_minutes} minutes' *
                FLOOR(EXTRACT(minute FROM timestamp) / {resolution_minutes}) as time_bucket,
                metric_type,
                AVG(value) as avg_value
            FROM metrics
            WHERE {' AND '.join(conditions)}
              AND instance_id IS NULL
            GROUP BY time_bucket, metric_type
            ORDER BY time_bucket ASC
            """

            results = self.connection.execute(time_series_sql, params).fetchall()

            # Organize data by time buckets
            time_series = {}
            for timestamp, metric_type, avg_value in results:
                timestamp_str = timestamp.isoformat()
                if timestamp_str not in time_series:
                    time_series[timestamp_str] = {"timestamp": timestamp_str}
                time_series[timestamp_str][metric_type] = round(avg_value, 2)

            # Convert to list and fill gaps
            time_points = sorted(time_series.values(), key=lambda x: x["timestamp"])

            return {
                "start_time": start_time,
                "end_time": end_time,
                "resolution_minutes": resolution_minutes,
                "node_id": node_id,
                "metric_types": metric_types or [],
                "time_series": time_points
            }

        except Exception as e:
            logger.error(f"Failed to get time series: {e}")
            return {"time_series": []}

    async def cleanup_old_metrics(self, retention_days: int = 30) -> int:
        """Remove metrics older than specified retention period."""
        try:
            cutoff_date = datetime.now() - timedelta(days=retention_days)

            # Delete old metrics
            delete_sql = "DELETE FROM metrics WHERE timestamp < ?"
            result = self.connection.execute(delete_sql, [cutoff_date])

            deleted_count = result.rowcount if hasattr(result, 'rowcount') else 0

            # Vacuum to reclaim space
            self.connection.execute("VACUUM")

            logger.info(f"Cleaned up {deleted_count} old metrics (older than {retention_days} days)")
            return deleted_count

        except Exception as e:
            logger.error(f"Failed to cleanup old metrics: {e}")
            return 0

    async def close(self) -> None:
        """Close DuckDB connection."""
        if self.connection:
            self.connection.close()
            self.connection = None
            logger.info("DuckDB analytics provider connection closed")

    async def health_check(self) -> Dict[str, Any]:
        """Check DuckDB analytics provider health."""
        try:
            if not self.connection:
                return {"status": "unhealthy", "error": "No connection"}

            # Test query
            result = self.connection.execute("SELECT COUNT(*) FROM metrics").fetchone()
            metric_count = result[0] if result else 0

            # Check database file size (if not in-memory)
            db_size_mb = 0
            if self.database_path != ":memory:":
                db_path = Path(self.database_path)
                if db_path.exists():
                    db_size_mb = db_path.stat().st_size / (1024 * 1024)

            return {
                "status": "healthy",
                "database_path": self.database_path,
                "total_metrics": metric_count,
                "database_size_mb": round(db_size_mb, 2)
            }

        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}