#!/bin/bash
set -e

echo "=== Testing Bridge Setup ==="

# Cleanup existing bridge
echo -e "\nCleaning up existing bridge..."
sudo ip link delete virbr0 2>/dev/null || true

# Create fresh bridge
echo -e "\nCreating fresh bridge..."
sudo ip link add virbr0 type bridge
sudo ip link set virbr0 up
sudo ip link set dev virbr0 state up
sudo ip addr add 192.168.122.1/24 dev virbr0

# Enable forwarding
echo -e "\nEnabling IP forwarding..."
echo 1 | sudo tee /proc/sys/net/ipv4/ip_forward
sudo sysctl -w net.bridge.bridge-nf-call-iptables=1
sudo sysctl -w net.bridge.bridge-nf-call-ip6tables=1

# Show bridge status
echo -e "\nBridge status:"
ip addr show virbr0

# Test network connectivity
echo -e "\nTesting network connectivity..."
ping -c 1 192.168.122.1 || echo "Failed to ping bridge IP"

# Create a test container
echo -e "\nCreating test container..."
TEST_CONTAINER="/tmp/test-container"
sudo rm -rf "$TEST_CONTAINER"
sudo mkdir -p "$TEST_CONTAINER"

# Run a simple container with network
echo -e "\nRunning test container..."
sudo systemd-nspawn -D "$TEST_CONTAINER" \
    --network-veth \
    --network-bridge=virbr0 \
    --capability=CAP_NET_ADMIN \
    --resolv-conf=copy-host \
    /bin/bash -c "ip addr show && ping -c 1 8.8.8.8 || echo 'Failed to ping Google DNS'"

echo -e "\n=== Test Complete ===" 