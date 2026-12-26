"""Regression tests for instance-capacity scheduling."""

import unittest
from datetime import datetime
from unittest.mock import AsyncMock

from machineuse.core.storage.base import NodeData
from machineuse.scheduling.load_balancer import LoadBalancer


def make_node(node_id, count, capacity=None, load=0):
    now = datetime.now()
    return NodeData(
        node_id=node_id,
        address="127.0.0.1",
        capabilities={} if capacity is None else {"max_instances": capacity},
        status="healthy",
        registered_at=now,
        last_heartbeat=now,
        current_load={
            "cpu_percent": load,
            "memory_percent": load,
            "disk_percent": load,
        },
        instance_count=count,
    )


class LoadBalancerCapacityTests(unittest.IsolatedAsyncioTestCase):
    async def select(self, nodes, requirements=None):
        storage = AsyncMock()
        storage.list_nodes.return_value = nodes
        return await LoadBalancer(storage).select_best_node(requirements or {})

    async def test_only_full_node_is_ineligible(self):
        self.assertIsNone(await self.select([make_node("full", 2, 2)]))

    async def test_available_node_wins_even_when_full_node_is_preferred(self):
        nodes = [make_node("full", 2, 2), make_node("available", 1, 2, load=60)]
        self.assertEqual(
            await self.select(nodes, {"preferred_node": "full"}), "available"
        )

    async def test_over_capacity_node_is_ineligible(self):
        self.assertIsNone(await self.select([make_node("overfull", 3, 2)]))

    async def test_zero_capacity_node_is_ineligible(self):
        self.assertIsNone(await self.select([make_node("disabled", 0, 0)]))

    async def test_default_capacity_is_enforced(self):
        self.assertIsNone(await self.select([make_node("full", 10)]))
        self.assertEqual(await self.select([make_node("available", 9)]), "available")

    async def test_node_below_explicit_capacity_remains_eligible(self):
        self.assertEqual(await self.select([make_node("available", 1, 2)]), "available")
