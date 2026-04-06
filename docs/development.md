# Development Guide

## Development Environment Setup

### Prerequisites

- Python 3.11+
- Poetry
- Git
- Ubuntu/Debian system (for full testing)

### Setup Steps

1. **Clone and setup the repository:**
   ```bash
   git clone https://github.com/your-username/machineuse.git
   cd machineuse
   poetry install
   poetry shell
   ```

2. **Install development dependencies:**
   ```bash
   poetry install --with dev
   ```

## Project Structure

```
machineuse/
├── machineuse/              # Main Python package
│   ├── api/                 # FastAPI server implementation
│   │   ├── __init__.py
│   │   └── server.py        # Main API server
│   ├── client/              # Client library
│   │   ├── __init__.py
│   │   └── manager.py       # Container manager client
│   ├── cli/                 # Command-line interface
│   │   ├── __init__.py
│   │   ├── __main__.py
│   │   └── main.py          # CLI implementation
│   ├── core/                # Core functionality
│   ├── utils/               # Utility functions
│   └── __init__.py
├── app/                     # FastAPI application entry point
├── scripts/                 # Deployment and setup scripts
├── tests/                   # Test suite
├── docs/                    # Documentation
├── pyproject.toml           # Package configuration
└── README.md                # Project overview
```

## Running Tests

```bash
# Run all tests
poetry run pytest

# Run with coverage
poetry run pytest --cov=machineuse

# Run specific test file
poetry run pytest tests/test_api.py

# Run with verbose output
poetry run pytest -v
```

## Code Style

### Formatting
```bash
# Format code with black
poetry run black machineuse tests

# Sort imports with isort
poetry run isort machineuse tests
```

### Linting
```bash
# Run flake8
poetry run flake8 machineuse tests

# Run mypy for type checking
poetry run mypy machineuse
```

## Running the Development Server

```bash
# Start the API server
poetry run python -m machineuse.api.server

# Or using uvicorn directly
poetry run uvicorn machineuse.api.server:app --reload --host 0.0.0.0 --port 8000
```

## Testing the CLI

```bash
# Test CLI commands
poetry run python -m machineuse.cli.main health
poetry run python -m machineuse.cli.main list
```

## Development Workflow

### Making Changes

1. **Create a feature branch:**
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Make your changes and add tests**

3. **Run the test suite:**
   ```bash
   poetry run pytest
   ```

4. **Format and lint your code:**
   ```bash
   poetry run black machineuse tests
   poetry run isort machineuse tests
   poetry run flake8 machineuse tests
   ```

5. **Commit your changes:**
   ```bash
   git add .
   git commit -m "Add your feature description"
   ```

6. **Push and create a pull request**

### Testing Changes

For testing container functionality, you'll need:

1. **A test environment with systemd-nspawn:**
   ```bash
   # Install systemd-container
   sudo apt install systemd-container

   # Test systemd-nspawn
   sudo systemd-nspawn --version
   ```

2. **Mock testing for unit tests:**
   Use pytest mocks for testing without requiring actual containers:
   ```python
   from unittest.mock import patch, MagicMock

   @patch('subprocess.run')
   def test_container_creation(mock_subprocess):
       # Test implementation
   ```

## Debugging

### API Server
```bash
# Run with debug logging
PYTHONPATH=. poetry run python -c "
import logging
logging.basicConfig(level=logging.DEBUG)
from machineuse.api.server import run_server
run_server()
"
```

### Container Operations
```bash
# Check running containers
sudo machinectl list

# View container logs
sudo journalctl -M container-name

# Debug systemd-nspawn
sudo systemd-nspawn --help
```

## Contributing

### Code Review Checklist

- [ ] Code follows project style guidelines
- [ ] Tests are included for new functionality
- [ ] Documentation is updated
- [ ] Type hints are included
- [ ] Error handling is appropriate
- [ ] Security considerations are addressed

### Commit Message Format

```
type(scope): description

Longer description if needed

Fixes #issue-number
```

Types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`

## Common Development Tasks

### Adding a New API Endpoint

1. Add the endpoint to `machineuse/api/server.py`
2. Add the corresponding client method to `machineuse/client/manager.py`
3. Add CLI command if needed in `machineuse/cli/main.py`
4. Write tests for all three layers
5. Update API documentation

### Adding Dependencies

```bash
# Add runtime dependency
poetry add package-name

# Add development dependency
poetry add --group dev package-name
```

### Building and Publishing

```bash
# Build the package
poetry build

# Check the build
poetry run twine check dist/*

# Publish to PyPI (when ready)
poetry publish
```