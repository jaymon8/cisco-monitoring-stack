FROM python:3.13-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the bridge script
COPY netflow_bridge.py .

# Make it executable
RUN chmod +x netflow_bridge.py

# Run the bridge
CMD ["python3", "-u", "netflow_bridge.py"]
