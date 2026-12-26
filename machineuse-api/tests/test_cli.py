"""Test suite for the CLI module."""

import pytest
import sys
from unittest.mock import patch, MagicMock
from io import StringIO

from machineuse.cli.main import main, create_instance, list_instances, delete_instance, health_check
from machineuse.client.manager import ContainerInstance, ContainerManager


@pytest.fixture
def sample_instance():
    """Create a sample container instance for testing."""
    return ContainerInstance(
        id="test123",
        name="wayland-chromium-test123",
        subdomain="testdom1",
        debug_port=9222,
        stream_port=5000,
        http_port=8080,
        created_at="2025-09-22T10:30:00",
        status="running",
        pid=12345,
        cpu_percent=2.5,
        memory_mb=256.0
    )


class TestCreateInstance:
    """Test the create_instance CLI function."""

    @patch('sys.stdout', new_callable=StringIO)
    def test_create_instance_success(self, mock_stdout, sample_instance):
        """Test successful instance creation via CLI."""
        mock_client = MagicMock()
        mock_client.create_instance.return_value = sample_instance

        create_instance(mock_client)

        output = mock_stdout.getvalue()
        assert "Created instance: test123" in output
        assert "Debug URL: http://testdom1.example.com/debug/" in output
        assert "Stream URL: http://testdom1.example.com/stream" in output
        assert "Debug Port: 9222" in output
        assert "Stream Port: 5000" in output

    @patch('sys.stdout', new_callable=StringIO)
    @patch('sys.exit')
    def test_create_instance_error(self, mock_exit, mock_stdout):
        """Test instance creation error handling."""
        mock_client = MagicMock()
        mock_client.create_instance.side_effect = Exception("API Error")

        create_instance(mock_client)

        output = mock_stdout.getvalue()
        assert "Error: API Error" in output
        mock_exit.assert_called_once_with(1)


class TestListInstances:
    """Test the list_instances CLI function."""

    @patch('sys.stdout', new_callable=StringIO)
    def test_list_instances_success(self, mock_stdout, sample_instance):
        """Test successful instance listing via CLI."""
        mock_client = MagicMock()
        mock_client.list_instances.return_value = [sample_instance]

        list_instances(mock_client)

        output = mock_stdout.getvalue()
        assert "ID" in output
        assert "Status" in output
        assert "Debug Port" in output
        assert "Stream Port" in output
        assert "Subdomain" in output
        assert "test123" in output
        assert "running" in output
        assert "9222" in output
        assert "5000" in output
        assert "testdom1" in output

    @patch('sys.stdout', new_callable=StringIO)
    def test_list_instances_empty(self, mock_stdout):
        """Test listing when no instances exist."""
        mock_client = MagicMock()
        mock_client.list_instances.return_value = []

        list_instances(mock_client)

        output = mock_stdout.getvalue()
        assert "No instances found" in output

    @patch('sys.stdout', new_callable=StringIO)
    @patch('sys.exit')
    def test_list_instances_error(self, mock_exit, mock_stdout):
        """Test instance listing error handling."""
        mock_client = MagicMock()
        mock_client.list_instances.side_effect = Exception("API Error")

        list_instances(mock_client)

        output = mock_stdout.getvalue()
        assert "Error: API Error" in output
        mock_exit.assert_called_once_with(1)


class TestDeleteInstance:
    """Test the delete_instance CLI function."""

    @patch('sys.stdout', new_callable=StringIO)
    def test_delete_instance_success(self, mock_stdout):
        """Test successful instance deletion via CLI."""
        mock_client = MagicMock()
        mock_client.delete_instance.return_value = {"message": "Instance deleted successfully"}

        delete_instance(mock_client, "test123")

        output = mock_stdout.getvalue()
        assert "Deleted instance: test123" in output
        assert "Instance deleted successfully" in output

    @patch('sys.stdout', new_callable=StringIO)
    @patch('sys.exit')
    def test_delete_instance_error(self, mock_exit, mock_stdout):
        """Test instance deletion error handling."""
        mock_client = MagicMock()
        mock_client.delete_instance.side_effect = Exception("API Error")

        delete_instance(mock_client, "test123")

        output = mock_stdout.getvalue()
        assert "Error: API Error" in output
        mock_exit.assert_called_once_with(1)


class TestHealthCheck:
    """Test the health_check CLI function."""

    @patch('sys.stdout', new_callable=StringIO)
    def test_health_check_success(self, mock_stdout):
        """Test successful health check via CLI."""
        mock_client = MagicMock()
        mock_client.health_check.return_value = {
            "status": "healthy",
            "instances_count": 3,
            "running_instances": 2
        }

        health_check(mock_client)

        output = mock_stdout.getvalue()
        assert "Status: healthy" in output
        assert "Instances: 3" in output
        assert "Running: 2" in output

    @patch('sys.stdout', new_callable=StringIO)
    @patch('sys.exit')
    def test_health_check_error(self, mock_exit, mock_stdout):
        """Test health check error handling."""
        mock_client = MagicMock()
        mock_client.health_check.side_effect = Exception("Connection refused")

        health_check(mock_client)

        output = mock_stdout.getvalue()
        assert "Error: Connection refused" in output
        mock_exit.assert_called_once_with(1)


class TestMainFunction:
    """Test the main CLI function."""

    @patch('machineuse.cli.main.create_instance')
    @patch('machineuse.cli.main.ContainerManager')
    def test_main_create_command(self, mock_manager_class, mock_create_func):
        """Test main function with create command."""
        mock_client = MagicMock()
        mock_manager_class.return_value = mock_client

        main(['create'])

        mock_manager_class.assert_called_once_with(base_url='http://localhost:8000')
        mock_create_func.assert_called_once_with(mock_client)

    @patch('machineuse.cli.main.list_instances')
    @patch('machineuse.cli.main.ContainerManager')
    def test_main_list_command(self, mock_manager_class, mock_list_func):
        """Test main function with list command."""
        mock_client = MagicMock()
        mock_manager_class.return_value = mock_client

        main(['list'])

        mock_manager_class.assert_called_once_with(base_url='http://localhost:8000')
        mock_list_func.assert_called_once_with(mock_client)

    @patch('machineuse.cli.main.delete_instance')
    @patch('machineuse.cli.main.ContainerManager')
    def test_main_delete_command(self, mock_manager_class, mock_delete_func):
        """Test main function with delete command."""
        mock_client = MagicMock()
        mock_manager_class.return_value = mock_client

        main(['delete', 'test123'])

        mock_manager_class.assert_called_once_with(base_url='http://localhost:8000')
        mock_delete_func.assert_called_once_with(mock_client, 'test123')

    @patch('machineuse.cli.main.health_check')
    @patch('machineuse.cli.main.ContainerManager')
    def test_main_health_command(self, mock_manager_class, mock_health_func):
        """Test main function with health command."""
        mock_client = MagicMock()
        mock_manager_class.return_value = mock_client

        main(['health'])

        mock_manager_class.assert_called_once_with(base_url='http://localhost:8000')
        mock_health_func.assert_called_once_with(mock_client)

    @patch('machineuse.cli.main.health_check')
    @patch('machineuse.cli.main.ContainerManager')
    def test_main_custom_url(self, mock_manager_class, mock_health_func):
        """Test main function with custom URL."""
        mock_client = MagicMock()
        mock_manager_class.return_value = mock_client

        main(['--url', 'http://custom:9000', 'health'])

        mock_manager_class.assert_called_once_with(base_url='http://custom:9000')
        mock_health_func.assert_called_once()

    @patch('argparse.ArgumentParser.print_help')
    def test_main_no_command(self, mock_help):
        """Test main function with no command (shows help)."""
        main([])
        # Should print help when no command is provided
        mock_help.assert_called_once()

    def test_main_invalid_command(self):
        """Test main function with invalid command."""
        with pytest.raises(SystemExit):
            main(['invalid'])


class TestConfigPathPrecedence:
    """Test global and command-specific configuration paths."""

    @pytest.mark.parametrize(
        ("args", "path", "mode"),
        [
            (["--config", "a.json", "run"], "a.json", None),
            (["run", "-c", "b.json"], "b.json", None),
            (["--config", "a.json", "run", "--config", "b.json"], "b.json", None),
            (["run"], None, None),
            (["--config", "a.json", "run", "-m", "worker_node"], "a.json", "worker_node"),
        ],
    )
    def test_run_config_path(self, args, path, mode):
        """Pass the selected file and optional mode to run_node."""
        with patch("machineuse.cli.main.run_node") as run:
            main(args)
        run.assert_called_once_with(path, mode)

    @pytest.mark.parametrize(
        ("args", "path"),
        [
            (["--config", "a.json", "config", "show"], "a.json"),
            (["config", "show", "-f", "b.json"], "b.json"),
            (["--config", "a.json", "config", "show", "--file", "b.json"], "b.json"),
            (["config", "show"], None),
        ],
    )
    def test_show_config_path(self, args, path):
        """Pass the selected file to config_show."""
        with patch("machineuse.cli.main.config_show") as show:
            main(args)
        show.assert_called_once_with(path)

    @pytest.mark.parametrize(
        ("args", "path"),
        [
            (["--config", "a.json", "config", "export"], "a.json"),
            (["config", "export", "-f", "b.json"], "b.json"),
            (["--config", "a.json", "config", "export", "--file", "b.json"], "b.json"),
            (["config", "export"], None),
        ],
    )
    def test_export_config_path(self, args, path):
        """Pass both the selected source and explicit destination to config_export."""
        with patch("machineuse.cli.main.config_export") as export:
            main(args + ["-o", "out.json"])
        export.assert_called_once_with(path, "out.json")


class TestCLIIntegration:
    """Integration tests for CLI functionality."""

    @patch('machineuse.cli.main.create_instance')
    @patch('machineuse.cli.main.list_instances')
    @patch('machineuse.cli.main.delete_instance')
    @patch('machineuse.cli.main.health_check')
    @patch('machineuse.cli.main.ContainerManager')
    def test_cli_workflow(self, mock_manager_class, mock_health, mock_delete, mock_list, mock_create, sample_instance):
        """Test a complete CLI workflow."""
        mock_client = MagicMock()
        mock_manager_class.return_value = mock_client

        # Test create
        main(['create'])
        mock_create.assert_called_once()

        # Test list
        main(['list'])
        mock_list.assert_called_once()

        # Test delete
        main(['delete', 'test123'])
        mock_delete.assert_called_once()

        # Test health
        main(['health'])
        mock_health.assert_called_once()