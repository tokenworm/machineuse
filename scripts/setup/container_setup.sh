#!/bin/bash
# setup-container.sh - Sets up base container for Wayland/Chromium
# This script creates a base container that will be used as a template
# for multiple container instances managed by the container manager.

set -e

CONTAINER_BASE_NAME="wayland-chromium"
CONTAINER_PATH="/var/lib/machines/${CONTAINER_BASE_NAME}-base"
LOCK_FILE="$CONTAINER_PATH/.setup_complete"
IMAGE_URL="https://cloud-images.ubuntu.com/jammy/current/jammy-server-cloudimg-amd64-root.tar.xz"
TEMP_DIR="/tmp/container-setup"
DOWNLOAD_FILE="$TEMP_DIR/ubuntu-image.tar.xz"

# Function to stop and cleanup systemd-nspawn container
stop_nspawn_container() {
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
    echo "Cleaning up container..."
    
    # Stop systemd-nspawn container first
    stop_nspawn_container
    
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

# Check if container is already set up
if [ -f "$LOCK_FILE" ]; then
    echo "Base container already set up at $CONTAINER_PATH"
    echo "This base container will be used as a template for multiple instances."
    echo "To force rebuild, remove the lock file: sudo rm $LOCK_FILE"
    exit 0
fi

# Clean up any existing container
cleanup_container

# Create container directory with proper permissions
echo "Creating base container directory..."
sudo mkdir -p "$CONTAINER_PATH"
sudo chmod 755 "$CONTAINER_PATH"

# Create temporary directory for downloads
mkdir -p "$TEMP_DIR"

# Install aria2 if not present
if ! command -v aria2c &> /dev/null; then
    echo "Installing aria2 for multipart downloads..."
    if command -v apt-get &> /dev/null; then
        sudo apt-get update && sudo apt-get install -y aria2
    elif command -v brew &> /dev/null; then
        brew install aria2
    else
        echo "Error: Could not install aria2. Please install it manually."
        exit 1
    fi
fi

# Download image using aria2 with multiple connections
echo "Downloading pre-built Ubuntu image using multipart download..."
aria2c \
    --max-connection-per-server=16 \
    --split=16 \
    --min-split-size=1M \
    --dir="$TEMP_DIR" \
    --out="$(basename "$DOWNLOAD_FILE")" \
    --allow-overwrite=true \
    --auto-file-renaming=false \
    "$IMAGE_URL"

# Verify download
if [ ! -f "$DOWNLOAD_FILE" ]; then
    echo "Error: Download failed"
    exit 1
fi

# Extract the downloaded image
echo "Extracting downloaded image..."
sudo tar -xf "$DOWNLOAD_FILE" -C "$CONTAINER_PATH"

# Clean up temporary files
rm -rf "$TEMP_DIR"

# Configure container
echo "Configuring container..."
echo "Starting container configuration - this may take several minutes..."
echo "Progress will be shown below:"
echo "----------------------------------------"

# Create a temporary script file for the container configuration
TEMP_SCRIPT="/tmp/container_config.sh"
cat > "$TEMP_SCRIPT" << 'EOF'
#!/bin/bash
set -x  # Enable command echoing

# Set timezone
echo "[1/8] Setting timezone..."
ln -sf /usr/share/zoneinfo/UTC /etc/localtime

# Update and install essential packages first
echo "[2/8] Updating package lists and installing essential packages..."
apt-get update
apt-get install -y systemd dbus ca-certificates wget curl

# Install additional system packages
echo "[3/8] Installing system packages..."
apt-get install -y software-properties-common wayland-protocols pulseaudio xdg-utils dconf-service dconf-gsettings-backend libdconf1

# Add required repositories
echo "[4/8] Adding required repositories..."
add-apt-repository -y ppa:savoury1/ffmpeg4
add-apt-repository -y ppa:savoury1/ffmpeg5
add-apt-repository -y ppa:chromium-team/stable
apt-get update

# Install additional packages
echo "[5/8] Installing browser and media packages..."
apt-get install -y weston chromium-browser gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly

# Create user for running browser
echo "[6/8] Setting up browser user..."
useradd -m -s /bin/bash browser
usermod -aG audio,video browser

# Configure PulseAudio for container
echo "[7/8] Configuring PulseAudio..."
mkdir -p /home/browser/.config/pulse
cat > /home/browser/.config/pulse/client.conf << 'PULSE_EOF'
default-server = unix:/tmp/pulse-socket
autospawn = no
PULSE_EOF

# Create startup script
echo "[8/8] Creating startup scripts and services..."
cat > /usr/local/bin/start-session.sh << 'SCRIPT_EOF'
#!/bin/bash
export XDG_RUNTIME_DIR="/tmp/runtime-browser"
export WAYLAND_DISPLAY="wayland-0" 
export PULSE_RUNTIME_PATH="/tmp/pulse"

mkdir -p $XDG_RUNTIME_DIR
chmod 700 $XDG_RUNTIME_DIR

# Start Weston compositor
weston --backend=headless-backend.so --width=1920 --height=1080 &
WESTON_PID=$!

sleep 2

# Start Chromium with remote debugging
chromium-browser \
  --no-sandbox \
  --disable-dev-shm-usage \
  --disable-gpu \
  --remote-debugging-address=0.0.0.0 \
  --remote-debugging-port=${DEBUG_PORT:-9222} \
  --enable-features=UseOzonePlatform \
  --ozone-platform=wayland \
  --disable-features=VizDisplayCompositor \
  "about:blank" &

CHROMIUM_PID=$!

# Start GStreamer pipeline for streaming
gst-launch-1.0 \
  waylandsrc display-name="wayland-0" ! \
  video/x-raw,width=1920,height=1080,framerate=30/1 ! \
  x264enc tune=zerolatency bitrate=2000 speed-preset=ultrafast ! \
  rtph264pay ! \
  udpsink host=0.0.0.0 port=${STREAM_PORT:-5000} &

GSTREAMER_PID=$!

# Wait for processes
wait $WESTON_PID $CHROMIUM_PID $GSTREAMER_PID
SCRIPT_EOF

chmod +x /usr/local/bin/start-session.sh
chown browser:browser /usr/local/bin/start-session.sh

# Create systemd service
cat > /etc/systemd/system/browser-session.service << 'SERVICE_EOF'
[Unit]
Description=Browser Session
After=network.target

[Service]
Type=forking
User=browser
Group=browser
Environment=DEBUG_PORT=9222
Environment=STREAM_PORT=5000
ExecStart=/usr/local/bin/start-session.sh
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
SERVICE_EOF

systemctl enable browser-session.service

echo "Container configuration completed successfully!"
EOF

# Make the script executable
sudo chmod +x "$TEMP_SCRIPT"

# Run the configuration script in the container with proper output handling
sudo systemd-nspawn -D "$CONTAINER_PATH" --boot --bind="$TEMP_SCRIPT:/container_config.sh" /bin/bash -c "/container_config.sh 2>&1 | tee /tmp/container_setup.log"

# Clean up the temporary script
sudo rm -f "$TEMP_SCRIPT"

echo "----------------------------------------"
echo "Container configuration finished!"

# Create lock file to indicate setup is complete
echo "Creating lock file..."
sudo touch "$LOCK_FILE"
sudo chmod 644 "$LOCK_FILE"

echo "Base container setup complete at $CONTAINER_PATH"
