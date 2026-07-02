# machineuse-cli

The command-line interface for **[Machineuse](https://github.com/dotcommoners/machineuse)** — distributed container management for browser automation at scale, by [dotcommoners](https://www.dotcommoners.com).

`machineuse-cli` is distributed as part of the [`machineuse`](../machineuse-api/) package (entry point `machineuse.cli.main`). Installing that package puts the `machineuse-cli` command on your `PATH`.

## Install

```bash
cd ../machineuse-api
poetry install
```

## Commands

```bash
# Instance management
machineuse-cli create --image ubuntu:22.04    # Create an isolated browser instance
machineuse-cli list --node worker-1           # List instances
machineuse-cli delete <id>                    # Delete an instance
machineuse-cli dormant <id>                   # Snapshot to dormancy
machineuse-cli revive <id>                    # Revive a dormant instance

# Cluster management
machineuse-cli nodes list                     # List worker nodes
machineuse-cli cluster status                 # Cluster overview
machineuse-cli metrics --node worker-1        # Node metrics
```

## Links

- **Website:** https://docs.dotcommoners.com/machineuse/
- **Documentation:** https://docs.dotcommoners.com/machineuse/
- **Source:** https://github.com/dotcommoners/machineuse
- **Contact:** contact@dotcommoners.com

## License

MIT License — part of the Machineuse system.
