"""Client library for interacting with the Container Manager API."""

import requests
from typing import List, Optional
from datetime import datetime
from dataclasses import dataclass


@dataclass
class ContainerInstance:
    """Represents a container instance."""
    id: str
    name: str
    subdomain: str
    debug_port: int
    stream_port: int
    http_port: int
    created_at: str
    status: str
    pid: Optional[int] = None
    cpu_percent: float = 0.0
    memory_mb: float = 0.0


class ContainerManager:
    """Client for managing container instances via the API."""
    
    def __init__(self, base_url: str = "http://localhost:8000"):
        """
        Initialize the ContainerManager client.
        
        Args:
            base_url: Base URL of the Container Manager API
        """
        self.base_url = base_url.rstrip('/')
        
    def create_instance(self) -> ContainerInstance:
        """
        Create a new container instance.
        
        Returns:
            ContainerInstance: The created instance
            
        Raises:
            requests.RequestException: If the request fails
        """
        response = requests.post(f"{self.base_url}/instances")
        response.raise_for_status()
        return ContainerInstance(**response.json())
        
    def list_instances(self) -> List[ContainerInstance]:
        """
        List all container instances.
        
        Returns:
            List[ContainerInstance]: List of all instances
            
        Raises:
            requests.RequestException: If the request fails
        """
        response = requests.get(f"{self.base_url}/instances")
        response.raise_for_status()
        return [ContainerInstance(**instance) for instance in response.json()]
        
    def get_instance(self, instance_id: str) -> ContainerInstance:
        """
        Get details of a specific instance.
        
        Args:
            instance_id: ID of the instance to retrieve
            
        Returns:
            ContainerInstance: The requested instance
            
        Raises:
            requests.RequestException: If the request fails
        """
        response = requests.get(f"{self.base_url}/instances/{instance_id}")
        response.raise_for_status()
        return ContainerInstance(**response.json())
        
    def delete_instance(self, instance_id: str) -> dict:
        """
        Delete a container instance.
        
        Args:
            instance_id: ID of the instance to delete
            
        Returns:
            dict: Response from the API
            
        Raises:
            requests.RequestException: If the request fails
        """
        response = requests.delete(f"{self.base_url}/instances/{instance_id}")
        response.raise_for_status()
        return response.json()
        
    def health_check(self) -> dict:
        """
        Perform a health check of the service.
        
        Returns:
            dict: Health check results
            
        Raises:
            requests.RequestException: If the request fails
        """
        response = requests.get(f"{self.base_url}/health")
        response.raise_for_status()
        return response.json()