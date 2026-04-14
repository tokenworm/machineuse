# Contributing

Welcome! This guide helps you contribute to Machineuse.

## Getting Started

### Prerequisites

- Python 3.11+
- Poetry
- Git
- Ubuntu/Debian (for full testing)

### Setup

```bash
# Clone the repository
git clone https://github.com/dotcommoners/machineuse.git
cd machineuse

# Install dependencies
cd machineuse-api
poetry install --with dev

# Activate virtual environment
poetry shell
```

### Verify Setup

```bash
# Run tests
poetry run pytest

# Run linting
poetry run flake8 machineuse tests
poetry run mypy machineuse
```

## Development Workflow

### 1. Create a Branch

```bash
git checkout -b feature/your-feature-name
```

Branch naming conventions:
- `feature/` — New features
- `fix/` — Bug fixes
- `docs/` — Documentation changes
- `refactor/` — Code refactoring
- `test/` — Test additions

### 2. Make Changes

Write your code following our [Code Style](code-style.md) guide.

### 3. Write Tests

Add tests for new functionality:

```bash
# Run tests
poetry run pytest

# With coverage
poetry run pytest --cov=machineuse

# Specific test file
poetry run pytest tests/test_your_feature.py -v
```

### 4. Format and Lint

```bash
# Format code
poetry run black machineuse tests
poetry run isort machineuse tests

# Lint
poetry run flake8 machineuse tests
poetry run mypy machineuse
```

### 5. Commit Changes

Write clear commit messages:

```bash
git add .
git commit -m "feat: Add snapshot compression support

Implement gzip compression for snapshots to reduce storage.
Compression level is configurable via environment variable.

Closes #123"
```

### 6. Submit Pull Request

1. Push your branch: `git push origin feature/your-feature-name`
2. Open a PR on GitHub
3. Fill in the PR template
4. Wait for review

## Code of Conduct

We expect all contributors to:

- Be respectful and inclusive
- Provide constructive feedback
- Focus on the best outcome for the project
- Help others learn and grow

## Pull Request Guidelines

### PR Title

Use conventional commit format:

```
type: short description

Examples:
feat: Add distributed scheduling support
fix: Resolve container cleanup race condition
docs: Update installation guide
refactor: Simplify messaging client
```

### PR Description

Include:

1. **Summary**: What does this PR do?
2. **Motivation**: Why is this change needed?
3. **Changes**: List of changes made
4. **Testing**: How was this tested?
5. **Checklist**: Standard checks completed

### PR Template

```markdown
## Summary
Brief description of changes.

## Motivation
Why this change is needed.

## Changes
- Change 1
- Change 2

## Testing
How the changes were tested.

## Checklist
- [ ] Tests added/updated
- [ ] Documentation updated
- [ ] Code formatted and linted
- [ ] Self-reviewed
```

## Review Process

1. **Automated Checks**: CI runs tests and linting
2. **Code Review**: Maintainer reviews changes
3. **Feedback**: Address any requested changes
4. **Approval**: Maintainer approves PR
5. **Merge**: PR is merged to main

## Types of Contributions

### Bug Reports

1. Search existing issues first
2. Use the bug report template
3. Include reproduction steps
4. Provide system information

### Feature Requests

1. Search existing issues first
2. Use the feature request template
3. Explain the use case
4. Discuss implementation ideas

### Documentation

- Fix typos and errors
- Improve explanations
- Add examples
- Translate content

### Code

- Bug fixes
- New features
- Performance improvements
- Refactoring

## Development Tips

### Running the API Server

```bash
# Development mode with auto-reload
poetry run uvicorn machineuse.api.server:app --reload --host 0.0.0.0 --port 8000
```

### Testing Without Containers

For testing without systemd-nspawn:

```python
from unittest.mock import patch, MagicMock

@patch('subprocess.run')
def test_container_creation(mock_subprocess):
    mock_subprocess.return_value = MagicMock(returncode=0)
    # Your test code
```

### Debugging

```bash
# Enable debug logging
export MACHINEUSE_LOG_LEVEL=DEBUG

# Run with debugger
poetry run python -m debugpy --listen 5678 -m machineuse.api.server
```

## Getting Help

- **Questions**: Open a discussion on GitHub
- **Bugs**: Open an issue with the bug template
- **Chat**: Join our community chat (if available)

## Recognition

Contributors are recognized in:

- CONTRIBUTORS file
- Release notes
- Documentation

Thank you for contributing!
