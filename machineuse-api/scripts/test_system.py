#!/usr/bin/env python3
"""
System testing script for Machineuse container management system.
This script provides comprehensive testing capabilities for verifying system functionality.
"""

import asyncio
import json
import time
import subprocess
import sys
import requests
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import argparse

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from machineuse.client.manager import ContainerManager
from machineuse.core.monitoring import SystemMonitor


class SystemTester:
    """Comprehensive system testing for Machineuse."""

    def __init__(self, api_url: str = "http://localhost:8000"):
        """Initialize system tester."""
        self.api_url = api_url
        self.client = ContainerManager(api_url)
        self.created_instances = []
        self.start_time = datetime.now()

    def log(self, message: str, level: str = "INFO"):
        """Log a message with timestamp."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] {level}: {message}")

    def check_api_health(self) -> bool:
        """Check if the API is healthy and responding."""
        try:
            response = requests.get(f"{self.api_url}/health", timeout=10)
            if response.status_code == 200:
                data = response.json()
                self.log(f"API Health: {data['status']}")
                self.log(f"Instances: {data['instances_count']} total, {data['running_instances']} running")
                self.log(f"Can create instance: {data.get('can_create_instance', 'unknown')}")
                return True
            else:
                self.log(f"API health check failed: {response.status_code}", "ERROR")
                return False
        except Exception as e:
            self.log(f"API health check error: {e}", "ERROR")
            return False

    def test_instance_lifecycle(self) -> bool:
        """Test complete instance lifecycle: create, verify, delete."""
        self.log("Testing instance lifecycle...")

        try:
            # Create instance
            self.log("Creating instance...")
            instance = self.client.create_instance()
            self.created_instances.append(instance.id)
            self.log(f"Created instance: {instance.id}")
            self.log(f"Subdomain: {instance.subdomain}")
            self.log(f"Debug port: {instance.debug_port}")
            self.log(f"Stream port: {instance.stream_port}")

            # Verify instance exists
            self.log("Verifying instance...")
            retrieved = self.client.get_instance(instance.id)
            assert retrieved.id == instance.id
            assert retrieved.status in ["creating", "running"]
            self.log(f"Instance verified: {retrieved.status}")

            # List instances
            instances = self.client.list_instances()
            assert any(i.id == instance.id for i in instances)
            self.log(f"Instance found in list of {len(instances)} instances")

            # Wait a moment for container to start
            time.sleep(2)

            # Check if we can reach the debug interface (if nginx is configured)
            try:
                debug_url = f"http://{instance.subdomain}.example.com/debug/"
                response = requests.get(debug_url, timeout=5)
                if response.status_code == 200:
                    self.log("Debug interface accessible")
                else:
                    self.log(f"Debug interface returned {response.status_code}")
            except requests.RequestException:
                self.log("Debug interface not accessible (may need DNS/nginx setup)")

            # Delete instance
            self.log("Deleting instance...")
            result = self.client.delete_instance(instance.id)
            self.log(f"Delete result: {result.get('message', 'Success')}")
            self.created_instances.remove(instance.id)

            # Verify deletion
            try:
                self.client.get_instance(instance.id)
                self.log("ERROR: Instance still exists after deletion", "ERROR")
                return False
            except requests.HTTPError as e:
                if e.response.status_code == 404:
                    self.log("Instance successfully deleted")
                else:
                    self.log(f"Unexpected error checking deleted instance: {e}", "ERROR")
                    return False

            return True

        except Exception as e:
            self.log(f"Instance lifecycle test failed: {e}", "ERROR")
            return False

    def test_load_limits(self) -> bool:
        """Test system load limits and scaling behavior."""
        self.log("Testing load limits...")

        try:
            # Get current system metrics
            response = requests.get(f"{self.api_url}/metrics")
            if response.status_code != 200:
                self.log("Could not retrieve system metrics", "ERROR")
                return False

            metrics = response.json()
            self.log(f"Current CPU: {metrics['current_metrics']['cpu_percent']:.1f}%")
            self.log(f"Current Memory: {metrics['current_metrics']['memory_percent']:.1f}%")
            self.log(f"Load Average: {metrics['current_metrics']['load_avg_1m']:.2f}")

            # Test scaling evaluation
            response = requests.post(f"{self.api_url}/scaling/evaluate")
            if response.status_code != 200:
                self.log("Could not evaluate scaling", "ERROR")
                return False

            scaling = response.json()
            self.log(f"Scaling decision: {scaling['decision']}")
            self.log(f"Scaling reason: {scaling['reason']}")

            return True

        except Exception as e:
            self.log(f"Load limits test failed: {e}", "ERROR")
            return False

    def test_monitoring_data(self) -> bool:
        """Test monitoring data storage and retrieval."""
        self.log("Testing monitoring data...")

        try:
            # Get recent metrics
            response = requests.get(f"{self.api_url}/metrics/recent?minutes=5")
            if response.status_code != 200:
                self.log("Could not retrieve recent metrics", "ERROR")
                return False

            data = response.json()
            self.log(f"Retrieved {data['count']} metric samples")

            if data['count'] > 0:
                latest = data['data'][0]
                self.log(f"Latest metric timestamp: {latest['timestamp']}")
                self.log(f"Latest CPU: {latest['cpu_percent']:.1f}%")

            # Get scaling history
            response = requests.get(f"{self.api_url}/scaling/history?hours=1")
            if response.status_code == 200:
                history = response.json()
                self.log(f"Retrieved {history['count']} scaling decisions")
            else:
                self.log("Could not retrieve scaling history (may be empty)")

            return True

        except Exception as e:
            self.log(f"Monitoring data test failed: {e}", "ERROR")
            return False

    def test_multiple_instances(self, count: int = 3) -> bool:
        """Test creating multiple instances simultaneously."""
        self.log(f"Testing {count} simultaneous instances...")

        created = []
        try:
            # Create multiple instances
            for i in range(count):
                self.log(f"Creating instance {i+1}/{count}...")
                try:
                    instance = self.client.create_instance()
                    created.append(instance.id)
                    self.created_instances.append(instance.id)
                    self.log(f"Created instance {i+1}: {instance.id}")
                    time.sleep(1)  # Small delay between creations
                except requests.HTTPError as e:
                    if e.response.status_code == 429:
                        self.log(f"System at capacity after {i} instances: {e.response.json()['detail']}")
                        break
                    else:
                        raise

            self.log(f"Successfully created {len(created)} instances")

            # Verify all instances
            instances = self.client.list_instances()
            running_count = sum(1 for i in instances if i.status == "running")
            self.log(f"Total instances: {len(instances)}, Running: {running_count}")

            # Clean up
            for instance_id in created:
                try:
                    self.client.delete_instance(instance_id)
                    self.created_instances.remove(instance_id)
                    self.log(f"Deleted instance: {instance_id}")
                except Exception as e:
                    self.log(f"Error deleting instance {instance_id}: {e}", "ERROR")

            return True

        except Exception as e:
            self.log(f"Multiple instances test failed: {e}", "ERROR")
            # Clean up any created instances
            for instance_id in created:
                try:
                    self.client.delete_instance(instance_id)
                    if instance_id in self.created_instances:
                        self.created_instances.remove(instance_id)
                except:
                    pass
            return False

    def test_system_scripts(self) -> bool:
        """Test system scripts and dependencies."""
        self.log("Testing system scripts...")

        try:
            # Check if systemd-nspawn is available
            result = subprocess.run(['which', 'systemd-nspawn'],
                                  capture_output=True, text=True)
            if result.returncode == 0:
                self.log("systemd-nspawn found")
            else:
                self.log("systemd-nspawn not found - container operations may fail", "WARNING")

            # Check if nginx is available
            result = subprocess.run(['which', 'nginx'],
                                  capture_output=True, text=True)
            if result.returncode == 0:
                self.log("nginx found")
            else:
                self.log("nginx not found - reverse proxy may not work", "WARNING")

            # Check if machinectl is available
            result = subprocess.run(['which', 'machinectl'],
                                  capture_output=True, text=True)
            if result.returncode == 0:
                self.log("machinectl found")
            else:
                self.log("machinectl not found - container management may fail", "WARNING")

            # Test script syntax
            scripts_dir = Path(__file__).parent
            deploy_script = scripts_dir / "deploy.sh"
            if deploy_script.exists():
                result = subprocess.run(['bash', '-n', str(deploy_script)],
                                      capture_output=True, text=True)
                if result.returncode == 0:
                    self.log("deploy.sh syntax check passed")
                else:
                    self.log(f"deploy.sh syntax error: {result.stderr}", "ERROR")
                    return False
            else:
                self.log("deploy.sh not found", "WARNING")

            return True

        except Exception as e:
            self.log(f"System scripts test failed: {e}", "ERROR")
            return False

    def stress_test(self, duration_minutes: int = 5) -> bool:
        """Run a stress test with rapid instance creation/deletion."""
        self.log(f"Running stress test for {duration_minutes} minutes...")

        start_time = time.time()
        end_time = start_time + (duration_minutes * 60)
        operations = 0
        errors = 0

        try:
            while time.time() < end_time:
                try:
                    # Create instance
                    instance = self.client.create_instance()
                    self.created_instances.append(instance.id)
                    operations += 1

                    # Wait briefly
                    time.sleep(2)

                    # Delete instance
                    self.client.delete_instance(instance.id)
                    self.created_instances.remove(instance.id)
                    operations += 1

                    # Brief pause
                    time.sleep(1)

                    if operations % 10 == 0:
                        self.log(f"Completed {operations} operations, {errors} errors")

                except requests.HTTPError as e:
                    if e.response.status_code == 429:
                        self.log("System at capacity, waiting...")
                        time.sleep(10)
                    else:
                        errors += 1
                        self.log(f"Operation error: {e}", "WARNING")

                except Exception as e:
                    errors += 1
                    self.log(f"Unexpected error: {e}", "WARNING")

            elapsed = time.time() - start_time
            self.log(f"Stress test completed: {operations} operations in {elapsed:.1f}s")
            self.log(f"Error rate: {errors}/{operations} ({100*errors/operations:.1f}%)" if operations > 0 else "No operations completed")

            return errors < (operations * 0.1)  # Accept up to 10% error rate

        except Exception as e:
            self.log(f"Stress test failed: {e}", "ERROR")
            return False

    def cleanup(self):
        """Clean up any remaining instances."""
        if self.created_instances:
            self.log(f"Cleaning up {len(self.created_instances)} instances...")
            for instance_id in self.created_instances[:]:
                try:
                    self.client.delete_instance(instance_id)
                    self.created_instances.remove(instance_id)
                    self.log(f"Cleaned up instance: {instance_id}")
                except Exception as e:
                    self.log(f"Error cleaning up {instance_id}: {e}", "WARNING")

    def run_all_tests(self, include_stress: bool = False) -> bool:
        """Run all system tests."""
        self.log("Starting comprehensive system tests...")

        tests = [
            ("API Health", self.check_api_health),
            ("System Scripts", self.test_system_scripts),
            ("Instance Lifecycle", self.test_instance_lifecycle),
            ("Load Limits", self.test_load_limits),
            ("Monitoring Data", self.test_monitoring_data),
            ("Multiple Instances", lambda: self.test_multiple_instances(3)),
        ]

        if include_stress:
            tests.append(("Stress Test", lambda: self.stress_test(2)))

        passed = 0
        failed = 0

        for test_name, test_func in tests:
            self.log(f"\n{'='*50}")
            self.log(f"Running test: {test_name}")
            self.log('='*50)

            try:
                if test_func():
                    self.log(f"✅ {test_name} PASSED")
                    passed += 1
                else:
                    self.log(f"❌ {test_name} FAILED")
                    failed += 1
            except Exception as e:
                self.log(f"❌ {test_name} FAILED with exception: {e}")
                failed += 1

            time.sleep(1)  # Brief pause between tests

        # Summary
        total_time = datetime.now() - self.start_time
        self.log(f"\n{'='*50}")
        self.log("TEST SUMMARY")
        self.log('='*50)
        self.log(f"Total tests: {passed + failed}")
        self.log(f"Passed: {passed}")
        self.log(f"Failed: {failed}")
        self.log(f"Success rate: {100*passed/(passed+failed):.1f}%")
        self.log(f"Total time: {total_time}")

        return failed == 0


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Machineuse System Tester")
    parser.add_argument("--url", default="http://localhost:8000",
                       help="API base URL (default: http://localhost:8000)")
    parser.add_argument("--stress", action="store_true",
                       help="Include stress test")
    parser.add_argument("--test", choices=["health", "lifecycle", "load", "monitoring", "multiple", "scripts", "stress"],
                       help="Run specific test only")

    args = parser.parse_args()

    tester = SystemTester(args.url)

    try:
        if args.test:
            # Run specific test
            test_map = {
                "health": tester.check_api_health,
                "lifecycle": tester.test_instance_lifecycle,
                "load": tester.test_load_limits,
                "monitoring": tester.test_monitoring_data,
                "multiple": lambda: tester.test_multiple_instances(3),
                "scripts": tester.test_system_scripts,
                "stress": lambda: tester.stress_test(2)
            }

            if args.test in test_map:
                tester.log(f"Running {args.test} test...")
                success = test_map[args.test]()
                sys.exit(0 if success else 1)
            else:
                tester.log(f"Unknown test: {args.test}", "ERROR")
                sys.exit(1)
        else:
            # Run all tests
            success = tester.run_all_tests(include_stress=args.stress)
            sys.exit(0 if success else 1)

    except KeyboardInterrupt:
        tester.log("Testing interrupted by user")
        sys.exit(130)
    except Exception as e:
        tester.log(f"Testing failed with exception: {e}", "ERROR")
        sys.exit(1)
    finally:
        tester.cleanup()


if __name__ == "__main__":
    main()