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