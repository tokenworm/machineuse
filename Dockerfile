# Machineuse Dockerfile
# Multi-stage build for the management API
# Note: Actual browser containers require bare-metal with systemd-nspawn

# =============================================================================
# Stage 1: Build dependencies
# =============================================================================
FROM python:3.11-slim as builder

WORKDIR /build

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Poetry
ENV POETRY_HOME=/opt/poetry
ENV PATH="$POETRY_HOME/bin:$PATH"
RUN curl -sSL https://install.python-poetry.org | python3 -

# Copy dependency files
COPY machineuse-api/pyproject.toml machineuse-api/poetry.lock* ./

# Create virtual environment and install dependencies
RUN poetry config virtualenvs.in-project true && \
    poetry install --no-dev --no-root --no-interaction

# =============================================================================
# Stage 2: Runtime
# =============================================================================
FROM python:3.11-slim as runtime

WORKDIR /app

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --shell /bin/bash machineuse

# Copy virtual environment from builder
COPY --from=builder /build/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH"

# Copy application code
COPY machineuse-api/machineuse /app/machineuse

# Create data directories
RUN mkdir -p /var/lib/machineuse /etc/machineuse && \
    chown -R machineuse:machineuse /var/lib/machineuse /etc/machineuse

# Environment variables
ENV MACHINEUSE_DATA_DIR=/var/lib/machineuse
ENV MACHINEUSE_LOG_LEVEL=INFO
ENV PYTHONUNBUFFERED=1

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Expose API port
EXPOSE 8000

# Run as non-root user
USER machineuse

# Default command
CMD ["python", "-m", "uvicorn", "machineuse.api.server:app", "--host", "0.0.0.0", "--port", "8000"]
