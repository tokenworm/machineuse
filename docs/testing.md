# Testing Guide

## Overview

The Machineuse project includes comprehensive testing capabilities at multiple levels:

1. **Unit Tests** - Individual component testing
2. **Integration Tests** - System component interaction testing
3. **System Tests** - End-to-end workflow testing
4. **Load Monitoring Tests** - Resource and scaling logic testing
5. **Script Validation** - Deployment and system script testing

## Test Structure

```
tests/
├── conftest.py              # Shared fixtures and configuration
├── test_api.py             # FastAPI server tests
├── test_client.py          # Client library tests
├── test_cli.py             # CLI functionality tests
├── test_monitoring.py      # Load monitoring and DuckDB tests
├── test_scripts.py         # System script validation tests
└── test_machineuse.py      # Basic package tests
```

## Running Tests

### Basic Test Execution

```bash
# Run all tests
poetry run pytest

# Run with verbose output
poetry run pytest -v

# Run specific test file
poetry run pytest tests/test_api.py

# Run specific test
poetry run pytest tests/test_api.py::TestHealthEndpoint::test_health_check_empty
```

### Test Categories

```bash
# Run only fast tests (exclude slow and integration tests)
poetry run pytest -m "not slow and not integration"

# Run integration tests only
poetry run pytest -m integration

# Run tests that require root privileges
poetry run pytest -m requires_root

# Run all tests including slow ones
poetry run pytest -m "not requires_root"
```

### Coverage Reporting

```bash
# Run tests with coverage
poetry run pytest --cov=machineuse

# Generate HTML coverage report
poetry run pytest --cov=machineuse --cov-report=html

# Show missing line numbers
poetry run pytest --cov=machineuse --cov-report=term-missing
```

## System Testing Script

The project includes a comprehensive system testing script for end-to-end validation:

```bash
# Run all system tests
./scripts/test_system.py

# Run specific test
./scripts/test_system.py --test health
./scripts/test_system.py --test lifecycle
./scripts/test_system.py --test load

# Include stress testing
./scripts/test_system.py --stress

# Test against different API endpoint
./scripts/test_system.py --url http://remote-server:8000
```

### Available System Tests

- **health** - API health check and basic connectivity
- **lifecycle** - Complete instance create/verify/delete cycle
- **load** - Load monitoring and scaling decision testing
- **monitoring** - Time series data storage and retrieval
- **multiple** - Multiple simultaneous instance creation
- **scripts** - System script validation and syntax checking
- **stress** - High-frequency create/delete operations

## Load Monitoring Tests

### Testing DuckDB Integration

```bash
# Test monitoring functionality
poetry run pytest tests/test_monitoring.py

# Test specific monitoring features
poetry run pytest tests/test_monitoring.py::TestSystemMonitor
poetry run pytest tests/test_monitoring.py::TestLoadAwareInstanceManager
```

### Manual Load Testing

```python
from machineuse.core.monitoring import SystemMonitor

# Create monitor instance
monitor = SystemMonitor("/tmp/test-metrics.db")

# Collect current metrics
metrics = monitor.collect_metrics(active_containers=2)
print(f"CPU: {metrics.cpu_percent}%")
print(f"Memory: {metrics.memory_percent}%")

# Store metrics
monitor.store_metrics(metrics)

# Check if system can handle new instance
can_create, reason = monitor.can_create_instance()
print(f"Can create: {can_create} - {reason}")
```

## Mock Testing Environment

### Using Mock System Calls

```python
from unittest.mock import patch

# Mock system resource calls
with patch('psutil.cpu_percent') as mock_cpu:
    mock_cpu.return_value = 45.0
    # Test code here
```

### Mock Container Environment

The test suite includes fixtures for mocking system executables:

```python
def test_with_mock_environment(temp_script_env):
    """Test using mock system executables."""
    # Uses temporary directory with mock systemctl, nginx, etc.
    result = subprocess.run(['systemctl', 'status'])
    assert "Mock systemctl called" in result.stdout
```

## Performance Testing

### Load Testing Configuration

```python
# Adjust performance test thresholds in test_monitoring.py
PERFORMANCE_THRESHOLDS = {
    'store_time_per_1000_records': 30.0,  # seconds
    'query_time_max': 5.0,                # seconds
    'memory_usage_max': 100,              # MB
}
```

### Stress Testing

```bash
# Run stress test for 5 minutes
./scripts/test_system.py --test stress

# Monitor system during stress test
watch -n 1 'curl -s http://localhost:8000/metrics | jq .current_metrics'
```

## Testing Best Practices

### 1. Test Isolation

- Each test should be independent
- Use fixtures for setup/teardown
- Clean up resources after tests

### 2. Mocking External Dependencies

```python
# Mock subprocess calls
@patch('subprocess.run')
def test_container_operation(mock_run):
    mock_run.return_value.returncode = 0
    # Test code
```

### 3. Testing Async Code

```python
@pytest.mark.asyncio
async def test_async_function():
    result = await async_function()
    assert result is not None
```

### 4. Database Testing

```python
@pytest.fixture
def temp_db():
    """Create temporary database for testing."""
    with tempfile.NamedTemporaryFile(suffix='.db') as f:
        yield f.name
```

## Continuous Integration

### GitHub Actions Configuration

```yaml
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: '3.11'
      - name: Install Poetry
        run: pip install poetry
      - name: Install dependencies
        run: poetry install
      - name: Run tests
        run: poetry run pytest --cov=machineuse
      - name: Run system tests
        run: ./scripts/test_system.py --test health
```

### Test Environment Variables

```bash
# Set test environment
export MACHINEUSE_ENV=test
export MACHINEUSE_DB_PATH=/tmp/test-metrics.db
export MACHINEUSE_API_URL=http://localhost:8000
```

## Debugging Tests

### Verbose Output

```bash
# Maximum verbosity
poetry run pytest -vvv

# Show print statements
poetry run pytest -s

# Drop into debugger on failure
poetry run pytest --pdb
```

### Test Data Inspection

```python
def test_with_debugging():
    # Add temporary debugging
    import json
    print(json.dumps(test_data, indent=2))

    # Or use logging
    import logging
    logging.basicConfig(level=logging.DEBUG)
```

## Custom Test Markers

The project defines several custom pytest markers:

- `@pytest.mark.slow` - Long-running tests
- `@pytest.mark.integration` - Integration tests requiring system resources
- `@pytest.mark.requires_root` - Tests requiring root privileges

Add markers to tests:

```python
@pytest.mark.slow
@pytest.mark.integration
def test_full_system_deployment():
    # Test implementation
```

## Test Data Management

### Fixtures for Test Data

```python
@pytest.fixture
def sample_metrics():
    return SystemMetrics(
        timestamp=datetime.now(),
        cpu_percent=45.0,
        memory_percent=60.0,
        # ... other fields
    )
```

### Temporary File Management

```python
@pytest.fixture
def temp_config():
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json') as f:
        json.dump(test_config, f)
        f.flush()
        yield f.name
```

## Error Scenarios Testing

### Testing Error Conditions

```python
def test_api_error_handling():
    # Test 429 (rate limited) responses
    # Test 500 (server error) responses
    # Test network timeouts
    # Test invalid input validation
```

### Recovery Testing

```python
def test_system_recovery():
    # Test recovery from database corruption
    # Test recovery from process crashes
    # Test recovery from network failures
```

This comprehensive testing framework ensures the reliability and robustness of the Machineuse container management system across all operational scenarios.