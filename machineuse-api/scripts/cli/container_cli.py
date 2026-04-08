#!/usr/bin/env python3
"""Command line interface for container management"""

import requests
import json
import sys
import argparse

API_BASE = "http://localhost:8000"

def create_instance():
    response = requests.post(f"{API_BASE}/instances")
    if response.status_code == 200:
        instance = response.json()
        print(f"Created instance: {instance['id']}")
        print(f"Debug URL: http://{instance['subdomain']}.example.com/debug/")
        print(f"Stream URL: http://{instance['subdomain']}.example.com/stream")
        print(f"Debug Port: {instance['debug_port']}")
        print(f"Stream Port: {instance['stream_port']}")
    else:
        print(f"Error: {response.status_code} - {response.text}")

def list_instances():
    response = requests.get(f"{API_BASE}/instances")
    if response.status_code == 200:
        instances = response.json()
        print(f"{'ID':<12} {'Status':<10} {'Debug Port':<12} {'Stream Port':<12} {'Subdomain':<12}")
        print("-" * 70)
        for inst in instances:
            print(f"{inst['id']:<12} {inst['status']:<10} {inst['debug_port']:<12} {inst['stream_port']:<12} {inst['subdomain']:<12}")
    else:
        print(f"Error: {response.status_code} - {response.text}")

def delete_instance(instance_id):
    response = requests.delete(f"{API_BASE}/instances/{instance_id}")
    if response.status_code == 200:
        print(f"Deleted instance: {instance_id}")
    else:
        print(f"Error: {response.status_code} - {response.text}")

def main():
    parser = argparse.ArgumentParser(description='Container Management CLI')
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    subparsers.add_parser('create', help='Create new instance')
    subparsers.add_parser('list', help='List all instances')
    delete_parser = subparsers.add_parser('delete', help='Delete instance')
    delete_parser.add_argument('instance_id', help='Instance ID to delete')
    
    args = parser.parse_args()
    
    if args.command == 'create':
        create_instance()
    elif args.command == 'list':
        list_instances()
    elif args.command == 'delete':
        delete_instance(args.instance_id)
    else:
        parser.print_help()

if __name__ == "__main__":
    main() 