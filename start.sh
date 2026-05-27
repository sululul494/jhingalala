#!/bin/bash
set -e

# Start Icecast in the background
echo "Starting Icecast2..."
icecast2 -c /app/icecast.xml &

# Wait a moment to ensure Icecast is up
sleep 3

# Start Liquidsoap in a loop so it restarts if it crashes
echo "Starting Liquidsoap..."
while true; do
    liquidsoap /app/radio.liq
    echo "Liquidsoap crashed! Restarting in 5 seconds..."
    sleep 5
done
