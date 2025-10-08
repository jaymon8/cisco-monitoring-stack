#!/bin/bash

# Exit on error
set -e

# Detect distribution
DISTRO="$(awk -F= '/^NAME/{print $2}' /etc/os-release 2>/dev/null || echo 'Unknown')"

# Check if .env file exists
if [ ! -f ".env" ]; then
    echo "Error: .env file not found!"
    echo "Please copy .env.example to .env and configure your settings:"
    echo "  cp .env.example .env"
    echo "  nano .env  # or use your preferred editor"
    exit 1
fi

# Load environment variables from .env file
set -a
source .env
set +a

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
  echo "Docker not found, installing..."
  if [[ $DISTRO == *"Ubuntu"* ]]; then
    sudo apt-get update
    sudo apt-get install -y apt-transport-https ca-certificates curl software-properties-common lsb-release
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /usr/share/keyrings/docker-archive-keyring.gpg
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
    sudo apt-get update
    sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
    sudo systemctl enable docker
    sudo systemctl start docker
    sudo usermod -aG docker $USER
  elif [[ $DISTRO == *"Debian"* ]]; then
    sudo apt-get update
    sudo apt-get install -y apt-transport-https ca-certificates curl software-properties-common lsb-release
    curl -fsSL https://download.docker.com/linux/debian/gpg | sudo gpg --dearmor -o /usr/share/keyrings/docker-archive-keyring.gpg
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] https://download.docker.com/linux/debian $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
    sudo apt-get update
    sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
    sudo systemctl enable docker
    sudo systemctl start docker
    sudo usermod -aG docker $USER
  elif [[ $DISTRO == *"CentOS"* ]] || [[ $DISTRO == *"Red Hat"* ]] || [[ $DISTRO == *"RHEL"* ]]; then
    sudo yum install -y yum-utils
    sudo yum-config-manager --add-repo https://download.docker.com/linux/centos/docker-ce.repo
    sudo yum install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
    sudo systemctl enable docker
    sudo systemctl start docker
    sudo usermod -aG docker $USER
  elif [[ $DISTRO == *"Amazon Linux"* ]]; then
    sudo yum update -y
    sudo yum install -y docker
    sudo systemctl enable docker
    sudo systemctl start docker
    sudo usermod -aG docker ec2-user
    sudo usermod -aG docker $USER
  elif [[ $DISTRO == *"Alpine"* ]]; then
    sudo apk update
    sudo apk add docker docker-compose
    sudo rc-update add docker boot
    sudo service docker start
    sudo usermod -aG docker $USER
  else
    echo "Unsupported distribution: $DISTRO"
    echo "Please install Docker manually: https://docs.docker.com/engine/install/"
    exit 1
  fi
  echo "Docker installed successfully."
  echo "Note: You may need to log out and back in for Docker group permissions to take effect."
else
  echo "Docker is already installed."
fi

# Install SNMP libraries for Telegraf SNMP Plugin
echo "Installing SNMP libraries..."
if [[ $DISTRO == *"Ubuntu"* ]]; then
  sudo apt-get update || echo "Warning: apt-get update failed"
  sudo apt-get install -y snmp snmpd snmp-mibs-downloader || echo "Warning: SNMP installation had issues but continuing..."
elif [[ $DISTRO == *"Debian"* ]]; then
  sudo apt-get update || echo "Warning: apt-get update failed"
  sudo apt-get install -y snmpd snmp-mibs-downloader || echo "Warning: SNMP installation had issues but continuing..."
elif [[ $DISTRO == *"CentOS"* ]] || [[ $DISTRO == *"Red Hat"* ]] || [[ $DISTRO == *"RHEL"* ]]; then
  sudo yum update -y || echo "Warning: yum update failed"
  sudo yum install -y net-snmp net-snmp-utils || echo "Warning: SNMP installation had issues but continuing..."
elif [[ $DISTRO == *"Amazon Linux"* ]]; then
  sudo yum update -y || echo "Warning: yum update failed"
  sudo yum install -y net-snmp net-snmp-utils net-snmp-libs || echo "Warning: SNMP installation had issues but continuing..."
elif [[ $DISTRO == *"Alpine"* ]]; then
  sudo apk update || echo "Warning: apk update failed"
  sudo apk add snmp net-snmp-tools || echo "Warning: SNMP installation had issues but continuing..."
else
  echo "Warning: Unknown distribution. Skipping SNMP installation."
  echo "If you need SNMP support, please install it manually."
fi
echo "SNMP installation complete (warnings are normal if packages already exist)"

# Get server IP address
SERVER_IP=$(hostname -I | awk '{print $1}')
if [ -z "$SERVER_IP" ]; then
  echo "Error: Could not determine server IP address"
  echo "Please set SERVER_IP manually in .env file"
  exit 1
fi
echo "Using server IP: $SERVER_IP"

# Update .env file with the server IP
sed -i.bak "s|INFLUXDB_URL=http://[^:]*:|INFLUXDB_URL=http://${SERVER_IP}:|" .env

# Update telegraf.conf in the telegraf folder
if [ -f "telegraf/telegraf.conf" ]; then
  sed -i.bak "s|urls = .*|urls = [\"http://${SERVER_IP}:8086\"]|" telegraf/telegraf.conf
  sed -i.bak "s|token = .*|token = \"${INFLUXDB_INIT_ADMIN_TOKEN}\"|" telegraf/telegraf.conf
  sed -i.bak "s|organization = .*|organization = \"${INFLUXDB_INIT_ORG}\"|" telegraf/telegraf.conf
  sed -i.bak "s|bucket = .*|bucket = \"${INFLUXDB_INIT_BUCKET}\"|" telegraf/telegraf.conf
else
  echo "telegraf/telegraf.conf not found. Please ensure the file exists."
fi

# Update prometheus.yaml in the prometheus folder
if [ -f "prometheus/prometheus.yml" ]; then
  sed -i.bak "s/\$SERVER_IP/$SERVER_IP/g" prometheus/prometheus.yml
else
  echo "prometheus/prometheus.yml not found. Please ensure the file exists."
fi

# Update nginx.conf in the nginx folder
if [ -f "nginx/nginx.conf" ]; then
  sed -i.bak "s|\${SERVER_IP}|${SERVER_IP}|g" nginx/nginx.conf
else
  echo "nginx/nginx.conf not found. Please ensure the file exists."
fi

# Update aci_health_collector.py in the scripts folder
if [ -f ".env" ]; then
  sed -i.bak "s|INFLUXDB_URL=.*|INFLUXDB_URL=http://${SERVER_IP}:8086|" .env
  sed -i.bak "s|INFLUXDB_TOKEN=.*|INFLUXDB_TOKEN=${INFLUXDB_INIT_ADMIN_TOKEN}|" .env
  sed -i.bak "s|INFLUXDB_ORG=.*|INFLUXDB_ORG=${INFLUXDB_INIT_ORG}|" .env
  sed -i.bak "s|INFLUXDB_BUCKET=.*|INFLUXDB_BUCKET=${INFLUXDB_INIT_BUCKET}|" .env
else
  echo ".env not found. Please ensure the file exists."
fi

# Copy .env file to scripts directory for Docker build
source_directory="./"
target_directory="./scripts"
env_file=".env"

if [ ! -d "$target_directory" ]; then
  mkdir -p "$target_directory"
fi

# Always copy to ensure it's up to date
if [ -f "${source_directory}/${env_file}" ]; then
  cp "${source_directory}/${env_file}" "${target_directory}/${env_file}"
  echo "Copied ${env_file} to ${target_directory}"
else
  echo "Error: ${env_file} not found in ${source_directory}"
  exit 1
fi

# Function to compare version numbers
version_gt() { test "$(printf '%s\n' "$@" | sort -V | head -n 1)" != "$1"; }

# Check if Docker Compose is available (either as plugin or standalone)
COMPOSE_CMD=""
if docker compose version &> /dev/null; then
  COMPOSE_CMD="docker compose"
  echo "Using Docker Compose plugin (docker compose)"
elif command -v docker-compose &> /dev/null; then
  COMPOSE_CMD="docker-compose"
  echo "Using standalone docker-compose"
else
  echo "Docker Compose not found. It should have been installed with Docker."
  echo "Please ensure Docker Compose plugin is properly installed."
  exit 1
fi

# Verify the installation
compose_version=$($COMPOSE_CMD version --short 2>/dev/null || $COMPOSE_CMD --version 2>/dev/null || echo "unknown")
echo "Docker Compose version: ${compose_version}"

# Check if containers are running
if $COMPOSE_CMD ps 2>/dev/null | grep -q "Up"; then
  echo "Containers are already running."
  echo "To restart with new changes, run: $COMPOSE_CMD down && $COMPOSE_CMD up -d"
else
  # Build Docker image using Dockerfile in the scripts folder
  echo "Building Docker image..."

  # Try multiple build methods in order of preference
  BUILD_SUCCESS=false

  # Try docker buildx build first (modern BuildKit)
  if docker buildx build --help &> /dev/null 2>&1; then
    echo "Using docker buildx build"
    if docker buildx build --no-cache -t cisco_monitoring ./scripts; then
      BUILD_SUCCESS=true
    fi
  fi

  # If buildx failed, try legacy docker build
  if [ "$BUILD_SUCCESS" = false ]; then
    echo "Using legacy docker build"
    if DOCKER_BUILDKIT=0 docker build --no-cache -t cisco_monitoring ./scripts; then
      BUILD_SUCCESS=true
    fi
  fi

  if [ "$BUILD_SUCCESS" = false ]; then
    echo "Error: Docker build failed with all methods"
    exit 1
  fi

  # Deploy Docker images using docker-compose.yml
  echo "Starting containers..."
  if ! $COMPOSE_CMD up -d; then
    echo "Error: Failed to start containers"
    exit 1
  fi

  echo ""
  echo "Deployment complete! Services are starting..."
  echo ""
  echo "Access your services at:"
  echo "  - Grafana:     http://${SERVER_IP}/grafana/ (admin / ${GF_SECURITY_ADMIN_PASSWORD:-changeme})"
  echo "  - Prometheus:  http://${SERVER_IP}/prometheus/"
  echo "  - InfluxDB:    http://${SERVER_IP}/influxdb/"
  echo "  - cAdvisor:    http://${SERVER_IP}/cadvisor/"
  echo ""
  echo "To view logs: $COMPOSE_CMD logs -f"
  echo "To stop:      $COMPOSE_CMD down"
fi
