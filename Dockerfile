# Use standard lightweight Python base image
FROM python:3.10-slim

# Set working directory inside container
WORKDIR /app

# Copy requirements file (for future dependency safety)
COPY requirements.txt .

# Install dependencies if any exist
RUN pip install --no-cache-dir -r requirements.txt

# Copy the server script and the music directory structure
COPY icecast_radio.py .
COPY music/ ./music/

# Expose the default port (will be dynamically overridden by Railway via PORT env)
EXPOSE 8081

# Run the streaming server
CMD ["python", "icecast_radio.py"]
