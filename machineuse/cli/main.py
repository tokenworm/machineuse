"""Command line interface for container management."""

import argparse
import sys
from typing import List
from ..client.manager import ContainerManager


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
            print(f"{inst.id:<12} {inst.status:<10} {inst.debug_port:<12} {inst.stream_port:<12} {inst.subdomain:<12}")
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


def main(args: List[str] = None):
    """Main entry point for the CLI."""
    parser = argparse.ArgumentParser(description='Container Management CLI')
    parser.add_argument('--url', default='http://localhost:8000', 
                        help='Base URL of the Container Manager API')
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    subparsers.add_parser('create', help='Create new instance')
    subparsers.add_parser('list', help='List all instances')
    subparsers.add_parser('health', help='Check service health')
    
    delete_parser = subparsers.add_parser('delete', help='Delete instance')
    delete_parser.add_argument('instance_id', help='Instance ID to delete')
    
    parsed_args = parser.parse_args(args)
    
    # Create client
    client = ContainerManager(base_url=parsed_args.url)
    
    # Execute command
    if parsed_args.command == 'create':
        create_instance(client)
    elif parsed_args.command == 'list':
        list_instances(client)
    elif parsed_args.command == 'delete':
        if not hasattr(parsed_args, 'instance_id'):
            print("Error: instance_id is required for delete command")
            sys.exit(1)
        delete_instance(client, parsed_args.instance_id)
    elif parsed_args.command == 'health':
        health_check(client)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()