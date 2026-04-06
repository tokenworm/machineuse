#!/bin/bash
# Start Machineuse v2.0 - Queue-Only Architecture

set -e

# Configuration
export DATABASE_URL="${DATABASE_URL:-/var/lib/machineuse/machineuse.db}"
export ANALYTICS_DB_PATH="${ANALYTICS_DB_PATH:-/var/lib/machineuse/analytics.db}"
export SNAPSHOTS_DIR="${SNAPSHOTS_DIR:-/var/lib/machineuse/snapshots}"
export BASE_DOMAIN="${BASE_DOMAIN:-localhost}"

# Generate secret key if not provided
if [ -z "$SECRET_KEY" ]; then
    echo "⚠️ Generating SECRET_KEY - set SECRET_KEY environment variable for production"
    export SECRET_KEY=$(python3 -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')
fi

# Queue configuration (mandatory)
export QUEUE_DISCOVERY_ADDRESS="${QUEUE_DISCOVERY_ADDRESS:-tcp://127.0.0.1:6001}"
export QUEUE_WORKER_ID="${QUEUE_WORKER_ID:-machineuse-main-worker}"

# Ensure directories exist
mkdir -p "$(dirname "$DATABASE_URL")"
mkdir -p "$(dirname "$ANALYTICS_DB_PATH")"
mkdir -p "$SNAPSHOTS_DIR"

echo "🚀 Starting Machineuse v2.0 - Queue-Only Architecture"
echo "📊 Database: $DATABASE_URL"
echo "📈 Analytics: $ANALYTICS_DB_PATH"
echo "📸 Snapshots: $SNAPSHOTS_DIR"
echo "🌐 Domain: $BASE_DOMAIN"
echo "🔄 Queue Discovery: $QUEUE_DISCOVERY_ADDRESS"
echo "👷 Worker ID: $QUEUE_WORKER_ID"
echo "================================================"

# Function to cleanup on exit
cleanup() {
    echo "🔄 Shutting down Machineuse v2.0..."
    jobs -p | xargs -r kill
    wait
    echo "✅ Shutdown complete"
}

# Set trap for cleanup
trap cleanup EXIT INT TERM

# Start the FastAPI server
echo "🚀 Starting Machineuse v2.0 API server..."
python3 -m uvicorn machineuse.api.v2_server:app \
    --host 0.0.0.0 \
    --port 8000 \
    --log-level info &

API_PID=$!
echo "✅ API server started with PID: $API_PID"

# Wait for API server to be ready
echo "⏳ Waiting for server to be ready..."
for i in {1..30}; do
    if curl -s http://localhost:8000/v2/health > /dev/null 2>&1; then
        echo "✅ Server is ready!"
        break
    fi
    sleep 2
    if [ $i -eq 30 ]; then
        echo "❌ Server failed to start within 60 seconds"
        exit 1
    fi
done

echo ""
echo "🎉 Machineuse v2.0 is running!"
echo "📡 API Server: http://localhost:8000"
echo "💚 Health Check: http://localhost:8000/v2/health"
echo "🔄 Queue Status: http://localhost:8000/v2/queue/status"
echo "📚 Documentation: http://localhost:8000/docs"
echo ""
echo "💡 All operations are queued - no blocking API calls!"
echo "📋 Check task status: GET /v2/tasks/{task_id}"
echo ""
echo "Press Ctrl+C to stop..."

# Wait for main API server
wait $API_PID