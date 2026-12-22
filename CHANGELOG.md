# Changelog

All notable changes to Machineuse are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Comprehensive MkDocs documentation
- Docker deployment support
- GitHub Actions CI/CD pipeline

### Changed
- Updated repository URLs to dotcommoners organization

## [2.0.0] - 2026-04-08

### Added
- **Distributed Architecture**: Multi-node deployment with control plane and workers
- **NNG Messaging**: High-performance inter-node communication without external brokers
- **Intelligent Scheduling**: Weighted scoring algorithm for instance placement
- **Snapshot Dormancy**: Resource-efficient pause/resume with filesystem snapshots
- **DuckDB Analytics**: Time-series metrics and usage analytics
- **PostgreSQL Support**: Distributed storage backend for control plane
- **Auto-healing**: Automatic failure detection and instance migration
- **CLI Tool**: Comprehensive command-line interface (`machineuse-cli`)

### Changed
- Migrated from FastQueue to pure NNG messaging
- Restructured storage with three-tier architecture
- Improved container lifecycle management
- Enhanced configuration system with templates

### Removed
- FastQueue dependency
- Legacy single-node-only architecture

## [1.0.0] - 2026-03-19

### Added
- Initial release
- Single-node container management
- systemd-nspawn container runtime
- REST API for instance management
- Basic CLI commands
- SQLite storage backend
- Container resource monitoring

[Unreleased]: https://github.com/tokenworm/machineuse/compare/v2.0.0...HEAD
[2.0.0]: https://github.com/tokenworm/machineuse/compare/v1.0.0...v2.0.0
[1.0.0]: https://github.com/tokenworm/machineuse/releases/tag/v1.0.0
