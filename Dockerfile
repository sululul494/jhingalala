FROM debian:bullseye-slim

ENV DEBIAN_FRONTEND=noninteractive

# Install dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    icecast2 \
    liquidsoap \
    liquidsoap-plugin-all \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Create necessary directories
RUN mkdir -p /app/music \
    && mkdir -p /var/log/icecast2 \
    && chown -R icecast2:icecast /var/log/icecast2

# Copy configuration, startup scripts, and music
COPY icecast.xml /app/icecast.xml
COPY radio.liq /app/radio.liq
COPY start.sh /app/start.sh
COPY music/ /app/music/

# Make start.sh executable
RUN chmod +x /app/start.sh

# Expose Icecast port
EXPOSE 8000

# Start script
CMD ["/app/start.sh"]
