#!/bin/bash
set -x  # Enable command echoing

# Initialize network
echo "[1/9] Initializing network..."
systemctl start systemd-networkd
systemctl start systemd-resolved

# Wait for network to be ready
echo "Waiting for network to be ready..."
for i in {1..30}; do
    # First check if we have any network interfaces
    if ip link show | grep -q "state UP"; then
        # Try to ping using the first available interface
        if ping -c 1 archive.ubuntu.com &>/dev/null; then
            echo "Network is ready"
            break
        fi
    fi
    echo "Waiting for network... ($i/30)"
    sleep 1
done

# Set timezone
echo "[2/9] Setting timezone..."
ln -sf /usr/share/zoneinfo/UTC /etc/localtime

# Configure DNS
echo "[3/9] Configuring DNS..."
# Ensure /etc exists and is writable
if [ ! -d /etc ]; then
    mkdir -p /etc
fi

# Create resolv.conf if it doesn't exist
if [ ! -f /etc/resolv.conf ]; then
    touch /etc/resolv.conf
    chmod 644 /etc/resolv.conf
fi

# Write DNS configuration
cat > /etc/resolv.conf << 'DNS_EOF'
nameserver 8.8.8.8
nameserver 8.8.4.4
DNS_EOF

# Ensure DNS is working
echo "Testing DNS resolution..."
if ! ping -c 1 archive.ubuntu.com &>/dev/null; then
    echo "Warning: DNS resolution test failed. Continuing anyway..."
fi

# Update and install essential packages first
echo "[4/9] Updating package lists and installing essential packages..."
apt-get update
apt-get install -y systemd dbus ca-certificates wget curl

# Install additional system packages
echo "[5/9] Installing system packages..."
apt-get install -y software-properties-common wayland-protocols pulseaudio xdg-utils dconf-service dconf-gsettings-backend libdconf1

# Add required repositories
echo "[6/9] Adding required repositories..."
add-apt-repository -y ppa:savoury1/ffmpeg4
add-apt-repository -y ppa:savoury1/ffmpeg5
add-apt-repository -y ppa:chromium-team/stable
apt-get update

# Install additional packages
echo "[7/9] Installing browser and media packages..."
apt-get install -y weston chromium-browser gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly

# Create user for running browser
echo "[8/9] Setting up browser user..."
useradd -m -s /bin/bash browser
usermod -aG audio,video browser

# Configure PulseAudio for container
echo "[9/9] Configuring PulseAudio..."
mkdir -p /home/browser/.config/pulse
cat > /home/browser/.config/pulse/client.conf << 'PULSE_EOF'
default-server = unix:/tmp/pulse-socket
autospawn = no
PULSE_EOF

# Create startup script
echo "[10/9] Creating startup scripts and services..."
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