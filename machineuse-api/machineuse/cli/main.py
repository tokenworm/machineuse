"""Command line interface for container management."""

import argparse
import sys
import json
from pathlib import Path
from typing import List

from machineuse.client.manager import ContainerManager
from machineuse.core.config import (
    MachineUseConfig,
    create_config_template,
    load_config,
    DeploymentMode
)


def create_instance(client: ContainerManager):
    """Create a new container instance."""
    try:
        instance = client.create_instance()
        print(f"Created instance: {instance.id}")
        print(f"Debug URL: http://{instance.subdomain}.example.com/debug/")
        print(f"Stream URL: http://{instance.subdomain}.example.com/stream")
        print(f"Debug Port: {instance.debug_port}")
        print(f"Stream Port: {instance.stream_port}")
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


def list_instances(client: ContainerManager):
    """List all container instances."""
    try:
        instances = client.list_instances()
        if not instances:
            print("No instances found")
            return

        print(f"{'ID':<12} {'Status':<10} {'Debug Port':<12} {'Stream Port':<12} {'Subdomain':<12}")
        print("-" * 70)
        for inst in instances:
            print(
                f"{inst.id:<12} {inst.status:<10} {inst.debug_port:<12} {inst.stream_port:<12} {inst.subdomain:<12}"
            )
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


def delete_instance(client: ContainerManager, instance_id: str):
    """Delete a container instance."""
    try:
        result = client.delete_instance(instance_id)
        print(f"Deleted instance: {instance_id}")
        print(result.get("message", "Instance deleted successfully"))
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


def health_check(client: ContainerManager):
    """Perform a health check."""
    try:
        result = client.health_check()
        print(f"Status: {result['status']}")
        print(f"Instances: {result['instances_count']}")
        print(f"Running: {result['running_instances']}")
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


def config_init(template: str, output: str):
    """Initialize configuration file from template."""
    try:
        create_config_template(template, output)
        print(f"Configuration template '{template}' created at {output}")
    except Exception as e:
        print(f"Error creating config template: {e}")
        sys.exit(1)


def config_validate(config_path: str):
    """Validate configuration file."""
    try:
        config = MachineUseConfig.from_file(config_path)
        errors = config.validate()

        if errors:
            print("Configuration validation failed:")
            for error in errors:
                print(f"  - {error}")
            sys.exit(1)
        else:
            print("Configuration is valid")
            print(f"Deployment mode: {config.deployment_mode.value}")
            print(f"Storage backend: {config.storage.backend.value}")
            print(f"Analytics backend: {config.analytics.backend.value}")
    except Exception as e:
        print(f"Error validating config: {e}")
        sys.exit(1)


def config_show(config_path: str = None):
    """Show current configuration."""
    try:
        config = load_config(config_path)

        print("=== Machineuse Configuration ===")
        print(f"Deployment Mode: {config.deployment_mode.value}")
        print(f"Node ID: {config.node_id or 'auto-generated'}")
        print(f"Data Directory: {config.data_dir}")
        print(f"Log Level: {config.log_level}")

        print("\n=== Storage Configuration ===")
        print(f"Backend: {config.storage.backend.value}")
        print(f"Connection: {config.storage.connection_string}")
        print(f"Distributed: {config.storage.distributed}")

        print("\n=== Analytics Configuration ===")
        print(f"Backend: {config.analytics.backend.value}")
        print(f"Connection: {config.analytics.connection_string}")
        print(f"Retention: {config.analytics.retention_days} days")

        print("\n=== Messaging Configuration ===")
        print(f"Control Plane: {config.messaging.control_plane_address}")
        print(f"Heartbeat Interval: {config.messaging.worker_heartbeat_interval}s")

        print("\n=== Container Configuration ===")
        print(f"Base Path: {config.containers.base_path}")
        print(f"Max Instances: {config.containers.max_instances_per_node}")
        print(f"Default Resources: {config.containers.default_cpu_cores} CPU, {config.containers.default_memory_mb}MB RAM")

        print("\n=== API Configuration ===")
        print(f"Listen: {config.api.host}:{config.api.port}")
        print(f"Debug: {config.api.debug}")
        print(f"CORS: {config.api.cors_enabled}")

    except Exception as e:
        print(f"Error showing config: {e}")
        sys.exit(1)


def config_export(config_path: str, output_path: str):
    """Export configuration to JSON file."""
    try:
        config = load_config(config_path)
        config.to_file(output_path)
        print(f"Configuration exported to {output_path}")
    except Exception as e:
        print(f"Error exporting config: {e}")
        sys.exit(1)


def run_node(config_path: str = None, mode: str = None):
    """Run Machineuse node with specified configuration."""
    try:
        config = load_config(config_path)

        if mode:
            config.deployment_mode = DeploymentMode(mode)

        errors = config.validate()
        if errors:
            print("Configuration validation failed:")
            for error in errors:
                print(f"  - {error}")
            sys.exit(1)

        print(f"Starting Machineuse node in {config.deployment_mode.value} mode...")
        print(f"Node ID: {config.node_id or 'auto-generated'}")
        print(f"Storage: {config.storage.backend.value}")
        print(f"Analytics: {config.analytics.backend.value}")

        if config.is_control_plane():
            print("Starting Control Plane...")
            # TODO: Start control plane
        elif config.is_worker_node():
            print("Starting Worker Node...")
            # TODO: Start worker node
        else:
            print("Starting Single Node...")
            # TODO: Start single node

        print("Node startup complete (placeholder)")

    except Exception as e:
        print(f"Error running node: {e}")
        sys.exit(1)


def main(args: List[str] = None):
    """Main entry point for the CLI."""
    parser = argparse.ArgumentParser(description="Machineuse Container Management CLI")
    parser.add_argument(
        "--url", default="http://localhost:8000", help="Base URL of the Container Manager API"
    )
    parser.add_argument(
        "--config", help="Path to configuration file"
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Instance management commands
    subparsers.add_parser("create", help="Create new instance")
    subparsers.add_parser("list", help="List all instances")
    subparsers.add_parser("health", help="Check service health")

    delete_parser = subparsers.add_parser("delete", help="Delete instance")
    delete_parser.add_argument("instance_id", help="Instance ID to delete")

    # Configuration management commands
    config_parser = subparsers.add_parser("config", help="Configuration management")
    config_subparsers = config_parser.add_subparsers(dest="config_command", help="Config commands")

    # config init
    init_parser = config_subparsers.add_parser("init", help="Initialize configuration from template")
    init_parser.add_argument("template", choices=["single_node", "control_plane", "worker_node"],
                             help="Configuration template")
    init_parser.add_argument("-o", "--output", default="machineuse.json",
                             help="Output file path")

    # config validate
    validate_parser = config_subparsers.add_parser("validate", help="Validate configuration file")
    validate_parser.add_argument("config_file", help="Configuration file to validate")

    # config show
    show_parser = config_subparsers.add_parser("show", help="Show current configuration")
    show_parser.add_argument(
        "-f", "--file", dest="config", default=argparse.SUPPRESS, help="Configuration file to show"
    )

    # config export
    export_parser = config_subparsers.add_parser("export", help="Export configuration to file")
    export_parser.add_argument(
        "-f", "--file", dest="config", default=argparse.SUPPRESS, help="Source configuration file"
    )
    export_parser.add_argument("-o", "--output", required=True, help="Output file path")

    # Node management commands
    run_parser = subparsers.add_parser("run", help="Run Machineuse node")
    run_parser.add_argument("-c", "--config", default=argparse.SUPPRESS, help="Configuration file")
    run_parser.add_argument("-m", "--mode", choices=["single_node", "control_plane", "worker_node"],
                            help="Override deployment mode")

    parsed_args = parser.parse_args(args)

    # Handle configuration commands
    if parsed_args.command == "config":
        if parsed_args.config_command == "init":
            config_init(parsed_args.template, parsed_args.output)
        elif parsed_args.config_command == "validate":
            config_validate(parsed_args.config_file)
        elif parsed_args.config_command == "show":
            config_show(parsed_args.config)
        elif parsed_args.config_command == "export":
            config_export(parsed_args.config, parsed_args.output)
        else:
            config_parser.print_help()
        return

    # Handle node management commands
    if parsed_args.command == "run":
        run_node(parsed_args.config, parsed_args.mode)
        return

    # Handle instance management commands
    if parsed_args.command in ["create", "list", "delete", "health"]:
        # Create client
        client = ContainerManager(base_url=parsed_args.url)

        # Execute command
        if parsed_args.command == "create":
            create_instance(client)
        elif parsed_args.command == "list":
            list_instances(client)
        elif parsed_args.command == "delete":
            if not hasattr(parsed_args, "instance_id"):
                print("Error: instance_id is required for delete command")
                sys.exit(1)
            delete_instance(client, parsed_args.instance_id)
        elif parsed_args.command == "health":
            health_check(client)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
