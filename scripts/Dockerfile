# Use the official Python base image
FROM python:3.13-slim

# Set working directory
WORKDIR /app

# Install system dependencies in one layer
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy and install Python dependencies first (better layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy application scripts (these change more frequently)
COPY ./cisco_sdwan/vmanage_auth.py ./
COPY ./cisco_sdwan/common.py ./
COPY ./cisco_sdwan/approute.py ./
COPY ./cisco_sdwan/bfd_sessions.py ./
COPY ./cisco_sdwan/interface.py ./
COPY ./cisco_sdwan/omp_summary.py ./
COPY ./cisco_sdwan/system_info.py ./
COPY ./cisco_aci/aci_health_collector.py ./
COPY ./cisco_sdwan/analytics*.py ./
COPY run_scripts.sh ./

# Make script executable and create non-root user
# Note: Environment variables are injected at runtime via docker-compose env_file
RUN mkdir -p /app/state && chmod +x run_scripts.sh && \
    useradd -m -u 1000 collector && \
    chown -R collector:collector /app

# Switch to non-root user for security
USER collector

# No ports exposed - data written directly to InfluxDB

# Health check - verify processes are running
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD pgrep -f "python.*approute.py" > /dev/null || exit 1

# Run the shell script
CMD ["./run_scripts.sh"]
