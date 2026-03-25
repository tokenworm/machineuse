#!/bin/bash

# Function to stop and cleanup systemd-nspawn container
stop_nspawn_container() {
    local CONTAINER_BASE_NAME="$1"
    local CONTAINER_PATH="$2"
    
    echo "Stopping systemd-nspawn container..."
    
    # Stop the container if it's running
    if machinectl list | grep -q "${CONTAINER_BASE_NAME}-base"; then
        echo "Container is running, stopping it..."
        sudo machinectl terminate "${CONTAINER_BASE_NAME}-base" || true
        sudo machinectl poweroff "${CONTAINER_BASE_NAME}-base" || true
        sleep 2
    fi
    
    # Kill any remaining processes
    if pgrep -f "systemd-nspawn.*${CONTAINER_BASE_NAME}-base" > /dev/null; then
        echo "Killing remaining systemd-nspawn processes..."
        sudo pkill -f "systemd-nspawn.*${CONTAINER_BASE_NAME}-base" || true
        sleep 1
    fi
    
    # Force unmount any remaining mounts
    if mount | grep -q "$CONTAINER_PATH"; then
        echo "Unmounting remaining mounts..."
        sudo umount -f -R "$CONTAINER_PATH" 2>/dev/null || true
        sudo umount -l -R "$CONTAINER_PATH" 2>/dev/null || true
    fi
}

# Function to cleanup container
cleanup_container() {
    local CONTAINER_BASE_NAME="$1"
    local CONTAINER_PATH="$2"
    
    echo "Cleaning up container..."
    
    # Stop systemd-nspawn container first
    stop_nspawn_container "$CONTAINER_BASE_NAME" "$CONTAINER_PATH"
    
    # Kill any processes using the container directory
    echo "Checking for processes using container directory..."
    if lsof "$CONTAINER_PATH" 2>/dev/null; then
        echo "Terminating processes using container directory..."
        sudo lsof -t "$CONTAINER_PATH" | xargs -r sudo kill -9
    fi
    
    # Force unmount any bind mounts
    if mount | grep -q "$CONTAINER_PATH"; then
        echo "Force unmounting bind mounts..."
        sudo umount -f -R "$CONTAINER_PATH" 2>/dev/null || true
        # Try lazy unmount if force unmount fails
        sudo umount -l -R "$CONTAINER_PATH" 2>/dev/null || true
    fi
    
    # Wait a moment for unmounts to complete
    sleep 2
    
    # Check if directory is still busy
    if [ -d "$CONTAINER_PATH" ]; then
        if mountpoint -q "$CONTAINER_PATH"; then
            echo "Directory is still mounted, attempting final force unmount..."
            sudo umount -f "$CONTAINER_PATH" 2>/dev/null || true
        fi
        
        # Try to remove the directory
        echo "Removing container directory..."
        sudo rm -rf "$CONTAINER_PATH" || {
            echo "Failed to remove directory. Please run these commands manually:"
            echo "sudo machinectl terminate ${CONTAINER_BASE_NAME}-base"
            echo "sudo machinectl poweroff ${CONTAINER_BASE_NAME}-base"
            echo "sudo umount -f -R $CONTAINER_PATH"
            echo "sudo rm -rf $CONTAINER_PATH"
            exit 1
        }
    fi
} 