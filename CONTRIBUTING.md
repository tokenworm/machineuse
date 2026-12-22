# Contributing to Machineuse

Thank you for your interest in contributing to Machineuse! This document provides guidelines and instructions for contributing.

## Code of Conduct

By participating in this project, you agree to maintain a respectful and inclusive environment. Be kind, constructive, and professional in all interactions.

## Getting Started

1. **Fork the repository** on GitHub
2. **Clone your fork** locally:
   ```bash
   git clone https://github.com/YOUR-USERNAME/machineuse.git
   cd machineuse
   ```
3. **Set up the development environment**:
   ```bash
   cd machineuse-api
   poetry install --with dev
   ```
4. **Create a feature branch**:
   ```bash
   git checkout -b feature/your-feature-name
   ```

## Development Workflow

### Running Tests

```bash
# Run all tests
poetry run pytest

# Run with coverage
poetry run pytest --cov=machineuse

# Run specific test file
poetry run pytest tests/test_specific.py

# Run integration tests (requires root)
sudo poetry run pytest -m integration
```

### Code Quality

We use several tools to maintain code quality. Run these before submitting:

```bash
# Format code
poetry run black machineuse/ tests/
poetry run isort machineuse/ tests/

# Lint code
poetry run flake8 machineuse/ tests/

# Type checking
poetry run mypy machineuse/
```

### Code Style Guidelines

- **Python**: Follow PEP 8, enforced by `black` and `flake8`
- **Imports**: Sorted by `isort` with black-compatible settings
- **Type hints**: Required for all public functions
- **Docstrings**: Use Google-style docstrings for modules, classes, and functions
- **Line length**: 88 characters (black default)

## Making Changes

### Commit Messages

Write clear, concise commit messages:

- Use the imperative mood ("Add feature" not "Added feature")
- First line: 50 characters or less, summarizing the change
- Body (optional): Explain what and why, not how

Example:
```
Add snapshot compression support

Implement gzip compression for container snapshots to reduce
storage requirements. Compression level is configurable via
the SNAPSHOT_COMPRESSION_LEVEL environment variable.
```

### Pull Request Process

1. **Update documentation** if your changes affect user-facing behavior
2. **Add tests** for new functionality
3. **Ensure all tests pass** and code quality checks succeed
4. **Update CHANGELOG.md** if applicable
5. **Submit PR** with a clear description of changes

### PR Title Format

Use a descriptive title that summarizes the change:
- `feat: Add distributed scheduling support`
- `fix: Resolve container cleanup race condition`
- `docs: Update installation guide for Docker`
- `refactor: Simplify messaging client interface`

## Project Structure

```
machineuse/
├── machineuse-api/          # Main Python package
│   ├── machineuse/
│   │   ├── core/           # Core modules (config, storage, containers)
│   │   ├── nodes/          # Distributed node components
│   │   └── scheduling/     # Scheduling and load balancing
│   └── tests/              # Test suite
├── machineuse-cli/          # CLI package
├── machineuse-ui/           # Web UI
├── docs/                    # Developer documentation
├── documentation/           # User-facing MkDocs documentation
└── scripts/                 # Deployment and utility scripts
```

## Areas for Contribution

- **Bug fixes**: Check [open issues](https://github.com/dotcommoners/machineuse/issues)
- **Documentation**: Improve guides, add examples, fix typos
- **Testing**: Increase test coverage, add integration tests
- **Features**: Discuss in an issue before implementing major features

## Releasing

1. Add a `## [X.Y.Z] - YYYY-MM-DD` section to `CHANGELOG.md` (moving the `[Unreleased]` entries), and the same section to `documentation/docs/reference/changelog.md`.
2. Tag the commit `vX.Y.Z` and push the tag (`git tag vX.Y.Z && git push origin vX.Y.Z`).
3. The release workflow creates the GitHub Release with that changelog section as its notes, then builds and pushes the Docker image. If the section is missing, the release job fails and the image is not pushed.

## Questions?

- Open a [GitHub Issue](https://github.com/dotcommoners/machineuse/issues) for bugs or feature requests
- Check existing documentation in `docs/` and `documentation/`

Thank you for contributing!
