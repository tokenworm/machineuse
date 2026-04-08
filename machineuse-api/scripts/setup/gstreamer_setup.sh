#!/bin/bash
# gstreamer_setup.sh - GStreamer streaming configuration

echo "Setting up GStreamer streaming..."

# Create GStreamer streaming setup script
sudo tee /usr/local/bin/setup-streaming.sh << 'EOF'
#!/bin/bash
# Setup GStreamer streaming for container

# Install additional GStreamer plugins if needed
export GST_DEBUG=3
export GST_PLUGIN_PATH=/usr/lib/x86_64-linux-gnu/gstreamer-1.0

# Test GStreamer pipeline
gst-inspect-1.0 waylandsrc || echo "Wayland source not available"
gst-inspect-1.0 x264enc || echo "x264 encoder not available"
gst-inspect-1.0 rtph264pay || echo "RTP H264 payloader not available"
gst-inspect-1.0 udpsink || echo "UDP sink not available"

echo "GStreamer setup complete"
EOF

sudo chmod +x /usr/local/bin/setup-streaming.sh 