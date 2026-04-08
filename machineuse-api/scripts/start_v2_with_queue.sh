#!/bin/bash
# Start Machineuse v2.0 - Queue-Only Architecture

set -e

# Configuration
export DATABASE_URL="${DATABASE_URL:-/var/lib/machineuse/machineuse.db}"
export ANALYTICS_DB_PATH="${ANALYTICS_DB_PATH:-/var/lib/machineuse/analytics.db}"
export SNAPSHOTS_DIR="${SNAPSHOTS_DIR:-/var/lib/machineuse/snapshots}"
export BASE_DOMAIN="${BASE_DOMAIN:-localhost}"
export SECRET_KEY="${SECRET_KEY:-$(python3 -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')}"

# Queue configuration
export QUEUE_DISCOVERY_ADDRESS="${QUEUE_DISCOVERY_ADDRESS:-tcp://127.0.0.1:6001}"
export QUEUE_WORKER_ID="${QUEUE_WORKER_ID:-machineuse-main-worker}"

# Ensure directories exist
mkdir -p "$(dirname "$DATABASE_URL")"
mkdir -p "$(dirname "$ANALYTICS_DB_PATH")"
mkdir -p "$SNAPSHOTS_DIR"

echo "=== Machineuse v2.0 - Queue-Only Architecture ==="
echo "Database: $DATABASE_URL"
echo "Analytics DB: $ANALYTICS_DB_PATH"
echo "Snapshots: $SNAPSHOTS_DIR"
echo "Domain: $BASE_DOMAIN"
echo "Queue Discovery: $QUEUE_DISCOVERY_ADDRESS"
echo "Worker ID: $QUEUE_WORKER_ID"
echo "=============================================="

# Function to cleanup on exit
cleanup() {
    echo "Shutting down Machineuse v2.0..."
    # Kill all background processes
    jobs -p | xargs -r kill
    wait
    echo "Shutdown complete"
}

# Set trap for cleanup
trap cleanup EXIT INT TERM

# Start the FastAPI server (queue-only architecture)
echo "Starting Machineuse v2.0 API server..."
python3 -m uvicorn machineuse.api.v2_server:app \
    --host 0.0.0.0 \
    --port 8000 \
    --reload \
    --log-level info &

API_PID=$!
echo "FastAPI server started with PID: $API_PID"

# Wait for API server to be ready
echo "Waiting for API server to be ready..."
for i in {1..30}; do
    if curl -s http://localhost:8000/v2/health > /dev/null 2>&1; then
        echo "API server is ready!"
        break
    fi
    sleep 2
    if [ $i -eq 30 ]; then
        echo "API server failed to start within 60 seconds"
        exit 1
    fi
done

# Optional: Start additional queue workers for scaling
if [ "${START_ADDITIONAL_WORKERS:-false}" = "true" ]; then
    echo "Starting additional queue workers..."

    for i in {2..${ADDITIONAL_WORKERS:-3}}; do
        export QUEUE_WORKER_ID="machineuse-worker-$i"
        python3 -c "
import asyncio
import os
from machineuse.queue.manager import QueueManager, create_queue_manager
from machineuse.core.storage import StorageProviderFactory
from machineuse.core.auth import InstanceKeyManager
from machineuse.core.activity import create_activity_monitor
from machineuse.core.snapshots import create_snapshot_manager
from machineuse.core.lifecycle import create_lifecycle_manager

async def start_worker():
    # Initialize components
    storage = StorageProviderFactory.create_provider('sqlite', database_path=os.getenv('DATABASE_URL'))
    await storage.initialize()

    key_manager = InstanceKeyManager(os.getenv('SECRET_KEY').encode())
    activity_monitor = await create_activity_monitor(storage, os.getenv('ANALYTICS_DB_PATH'))
    snapshot_manager = await create_snapshot_manager(storage, os.getenv('SNAPSHOTS_DIR'))
    lifecycle_manager = await create_lifecycle_manager(storage, key_manager, activity_monitor, snapshot_manager, os.getenv('BASE_DOMAIN'))

    # Create worker-only queue manager
    queue_manager = await create_queue_manager(
        storage, key_manager, activity_monitor, snapshot_manager, lifecycle_manager,
        os.getenv('QUEUE_WORKER_ID'), os.getenv('QUEUE_DISCOVERY_ADDRESS')
    )

    print(f'Worker {os.getenv(\"QUEUE_WORKER_ID\")} started')

    # Keep worker running
    try:
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        await queue_manager.shutdown()

if __name__ == '__main__':
    asyncio.run(start_worker())
" &

        WORKER_PID=$!
        echo "Additional worker $i started with PID: $WORKER_PID"
        sleep 2
    done
fi

echo "=== Machineuse v2.0 Queue-Only Architecture is running ==="
echo "API Server: http://localhost:8000"
echo "Health Check: http://localhost:8000/v2/health"
echo "Queue Status: http://localhost:8000/v2/queue/status"
echo "Documentation: http://localhost:8000/docs"
echo "=============================================="

# Wait for main API server
wait $API_PID