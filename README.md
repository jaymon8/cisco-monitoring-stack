# 🚀 Cisco Monitoring Stack

[On-premises SD-WAN forecasts, anomaly detection, path recommendations and SLA-triggered traces](docs/SDWAN_ANALYTICS.md)

A comprehensive, production-ready monitoring solution for Cisco infrastructure using Docker containers. Monitor your Cisco SD-WAN, ACI, and network devices with beautiful Grafana dashboards, powered by Prometheus, InfluxDB, and Telegraf.

![Cisco SD-WAN Dashboard](grafana/provisioning/dashboards/screenshots/cisco-sdwan.jpeg)

## 📑 Table of Contents

- [✨ Features](#-features)
- [🏗️ Architecture](#️-architecture)
- [📋 Prerequisites](#-prerequisites)
- [🚀 Quick Start](#-quick-start)
- [📊 Available Dashboards](#-available-dashboards)
- [🔧 Management Commands](#-management-commands)
- [📁 Directory Structure](#-directory-structure)
- [🌊 NetFlow/IPFIX Deep Dive](#-netflowipfix-deep-dive)
- [🔐 Security Considerations](#-security-considerations)
- [🐛 Troubleshooting](#-troubleshooting)
- [🔄 Automatic Data Collection](#-automatic-data-collection)
- [🧪 Testing](#-testing)
- [📈 Performance Tips](#-performance-tips)
- [🤝 Contributing](#-contributing)
- [📝 License](#-license)

## ✨ Features

- **📊 Real-time Monitoring**: Continuous data collection from Cisco SD-WAN vManage, ACI APIC, and SNMP-enabled devices
- **🎨 Beautiful Dashboards**: Pre-configured Grafana dashboards for device and system metrics
- **🌊 NetFlow/IPFIX Analytics**: Deep network traffic visibility with top talkers, security analytics, and flow forensics
- **🔄 Automatic Retries**: Built-in retry logic for reliable data collection
- **🐳 Fully Containerized**: One-command deployment using Docker Compose
- **🔐 Secure by Default**: Environment-based credential management
- **📈 Time-Series Storage**: InfluxDB for high-performance metrics storage
- **🎯 Prometheus Integration**: Metrics collection and alerting capabilities
- **🌐 Reverse Proxy**: Nginx for secure access to all services
- **🔧 Easy Updates**: Smart update script with Docker Hub integration

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        Nginx Reverse Proxy                   │
│                     (Port 80/443 - HTTPS)                    │
└────────────┬────────────────────────────┬───────────────────┘
             │                            │
    ┌────────▼─────────┐         ┌───────▼────────┐
    │    Grafana       │         │  Prometheus    │
    │   (Port 3000)    │         │  (Port 9090)   │
    └────────┬─────────┘         └───────┬────────┘
             │                            │
             │         ┌──────────────────┴────────┐
             │         │                            │
    ┌────────▼─────────▼────────┐         ┌────────▼─────────┐
    │      InfluxDB             │         │    GoFlow2       │
    │     (Port 8086)           │         │  (NetFlow/IPFIX) │
    └────────▲──────────────────┘         └────────▲─────────┘
             │                                      │
    ┌────────┴──────────────────┐         ┌────────┴─────────┐
    │      Telegraf             │         │ NetFlow Bridge   │
    │  (SNMP/Telemetry)         │         │  (Flow->InfluxDB)│
    └────────▲──────────────────┘         └──────────────────┘
             │                                      │
    ┌────────┴──────────────────┐         ┌────────┴─────────┐
    │   Python Collectors       │         │ Cisco Devices    │
    │  (Cisco SD-WAN/ACI)       │         │ (NetFlow Export) │
    └───────────────────────────┘         └──────────────────┘
```

## 📋 Prerequisites

- **Operating System**: Ubuntu, Debian, CentOS, RHEL, Amazon Linux, or Alpine Linux
- **Docker**: Will be installed automatically if not present
- **Docker Compose**: Will be installed automatically if not present
- **Minimum Resources**: 4GB RAM, 2 CPU cores, 20GB disk space
- **Network Access**: Connectivity to your Cisco infrastructure

## 🚀 Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/Swaeltjie/cisco-monitoring-stack.git
cd cisco-monitoring-stack
```

### 2. Configure Environment Variables

```bash
# Copy the example environment file
cp .env.example .env

# Edit the configuration
nano .env
```

**Required Configuration:**

```bash
# InfluxDB
INFLUXDB_INIT_PASSWORD=your-secure-password
INFLUXDB_INIT_ADMIN_TOKEN=your-secure-token

# Grafana
GF_SECURITY_ADMIN_PASSWORD=your-grafana-password
GF_SERVER_ROOT_URL=http://your-server-ip/grafana

# Cisco vManage (SD-WAN)
VMANAGE_HOST=your-vmanage-host
VMANAGE_PORT=443
VMANAGE_USERNAME=your-username
VMANAGE_PASSWORD=your-password

# Cisco ACI (if applicable)
# Configure in scripts/cisco_aci/aci_health_collector.py
```

### 3. Deploy the Stack

```bash
# Run the deployment script
sudo ./deploy_monitoring_stack.sh
```

The script will:
- ✅ Install Docker and Docker Compose if needed
- ✅ Install SNMP libraries for network monitoring
- ✅ Configure IP addresses automatically
- ✅ Build custom containers
- ✅ Start all services

### 4. Access Your Dashboards

After deployment completes, access your services:

| Service | URL | Default Credentials |
|---------|-----|---------------------|
| **Grafana** | `http://your-server-ip/grafana/` | admin / your-password |
| **Prometheus** | `http://your-server-ip/prometheus/` | No authentication |
| **InfluxDB** | `http://your-server-ip/influxdb/` | root / your-password |

## 📊 Available Dashboards

The stack includes pre-configured dashboards for:

### Cisco SD-WAN
- **Application Routes**: Loss, latency, jitter, VQoE scores
- **BFD Sessions**: Session status and statistics
- **Interface Statistics**: Bandwidth, errors, drops
- **OMP Summary**: Route advertisements and neighbors
- **System Information**: Device health and uptime

### Cisco ACI
- **Health Scores**: Fabric, pod, and node health
- **Tenant Metrics**: EPG and BD statistics
- **Fault Management**: Active faults and warnings

### NetFlow/IPFIX Analytics
- **NetFlow Overview**: Top talkers, protocol distribution, traffic trends, application analysis
- **NetFlow Security**: DDoS detection, port scan identification, anomaly detection, threat indicators

### System Monitoring
- **Node Exporter**: Host metrics (CPU, memory, disk, network)
- **cAdvisor**: Container resource usage and performance

## 🔧 Management Commands

### View Logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f grafana
docker-compose logs -f sdwan
```

### Stop Services

```bash
docker-compose down
```

### Restart Services

```bash
docker-compose restart
```

### Update Images

```bash
# Smart update with remote checking
./update_images.sh

# This will:
# - Check Docker Hub for new images
# - Compare with local versions
# - Only update changed images
# - Prompt for confirmation
# - Clean up old images
```

## 📁 Directory Structure

```
cisco-monitoring-stack/
├── .env.example              # Example environment variables
├── docker-compose.yml        # Service definitions
├── deploy_monitoring_stack.sh # One-command deployment
├── update_images.sh          # Smart image updater
│
├── grafana/                  # Grafana configuration
│   ├── grafana.ini
│   └── provisioning/
│       ├── dashboards/       # Pre-built dashboards
│       └── datasources/      # InfluxDB & Prometheus config
│
├── prometheus/               # Prometheus configuration
│   └── prometheus.yml        # Scrape configs
│
├── telegraf/                 # Telegraf configuration
│   └── telegraf.conf         # SNMP and metrics collection
│
├── nginx/                    # Reverse proxy config
│   ├── nginx.conf
│   └── ssl/                  # SSL certificates
│
├── scripts/                  # Python collectors
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── cisco_sdwan/          # SD-WAN collectors
│   │   ├── vmanage_auth.py   # Shared authentication
│   │   ├── approute.py
│   │   ├── bfd_sessions.py
│   │   ├── interface.py
│   │   ├── omp_summary.py
│   │   └── system_info.py
│   └── cisco_aci/            # ACI collectors
│       └── aci_health_collector.py
│
├── netflow/                  # NetFlow/IPFIX collection
│   ├── Dockerfile
│   ├── requirements.txt
│   └── netflow_bridge.py     # GoFlow2 to InfluxDB bridge
│
└── docs/                     # Documentation
    ├── NETFLOW_SETUP.md      # NetFlow setup guide
    └── NETFLOW_CISCO_CONFIG.md # Cisco config examples
```

## 🌊 NetFlow/IPFIX Deep Dive

The monitoring stack now includes comprehensive NetFlow/IPFIX collection for advanced network analytics:

### What's Included

- **GoFlow2 Collector**: Modern, high-performance NetFlow/IPFIX/sFlow collector
- **Automatic InfluxDB Integration**: Flows stored in dedicated `netflow` bucket
- **Pre-built Dashboards**: Overview and security analytics dashboards
- **Multi-Protocol Support**: NetFlow v5/v9, IPFIX, sFlow

### Quick Setup

1. **Deploy the stack** (NetFlow components included automatically):
   ```bash
   sudo ./deploy_monitoring_stack.sh
   ```

2. **Configure your Cisco devices** to export NetFlow (see [docs/NETFLOW_CISCO_CONFIG.md](docs/NETFLOW_CISCO_CONFIG.md)):
   ```cisco
   ip flow-export version 9
   ip flow-export destination <YOUR_SERVER_IP> 2056
   interface GigabitEthernet0/0
     ip flow ingress
     ip flow egress
   ```

3. **Access dashboards** in Grafana:
   - NetFlow Overview: Top talkers, protocols, traffic trends
   - NetFlow Security: DDoS detection, port scans, anomalies

### Documentation

- **[NetFlow Setup Guide](docs/NETFLOW_SETUP.md)**: Complete setup, troubleshooting, and optimization
- **[Cisco Configuration Examples](docs/NETFLOW_CISCO_CONFIG.md)**: IOS, IOS-XE, IOS-XR, NX-OS, SD-WAN, ASA/FTD
- **[Performance Tuning Guide](docs/NETFLOW_PERFORMANCE.md)**: Optimize for 1M+ flows/minute, reduce storage by 90%

### Ports Used

| Protocol | Port | Purpose |
|----------|------|---------|
| NetFlow v5 | 2055/udp | Legacy NetFlow |
| NetFlow v9 | 2056/udp | Flexible NetFlow |
| IPFIX | 4739/udp | Industry standard |
| sFlow | 6343/udp | Sampled flows |
| GoFlow2 Metrics | 8081/tcp | Prometheus metrics |

## 🔐 Security Considerations

- ✅ **Never commit `.env`** - Contains sensitive credentials (already in .gitignore)
- ✅ **Change default passwords** - Update all passwords in `.env`
- ✅ **Use HTTPS** - Configure SSL certificates in `nginx/ssl/`
- ✅ **Restrict access** - Use firewall rules to limit access
- ✅ **Regular updates** - Run `./update_images.sh` regularly
- ✅ **Secure tokens** - Generate strong random tokens for InfluxDB

## 🐛 Troubleshooting

### Connection Issues

If SD-WAN scripts show authentication errors:

```bash
# Check credentials in .env
cat .env | grep VMANAGE

# View collector logs
docker-compose logs -f sdwan

# Restart collectors
docker-compose restart sdwan
```

### No Data in Dashboards

```bash
# Check if containers are running
docker-compose ps

# Verify InfluxDB connection
docker-compose exec influxdb influx ping

# Check Telegraf is collecting data
docker-compose logs telegraf | grep error
```

### Port Conflicts

If ports are already in use:

```bash
# Check what's using the port
sudo netstat -tulpn | grep :3000

# Edit docker-compose.yml to change port mappings
```

## 🔄 Automatic Data Collection

The monitoring stack collects data automatically every 60 seconds:

- **SD-WAN Metrics**: vManage API polling
- **ACI Metrics**: APIC API polling
- **SNMP Metrics**: Telegraf SNMP plugin
- **System Metrics**: Node Exporter & cAdvisor

All scripts include automatic retry logic with exponential backoff to handle temporary network issues.

## 🧪 Testing

The project includes comprehensive unit and integration tests with automated CI/CD.

### Running Tests Locally

#### Unit Tests

```bash
# Install test dependencies
pip install -r tests/requirements.txt

# Run all unit tests
pytest tests/unit/ -v

# Run with coverage
pytest tests/unit/ --cov=scripts --cov-report=html

# View coverage report
open htmlcov/index.html
```

#### Integration Tests

```bash
# Run full integration test suite
docker-compose -f docker-compose.test.yml up --abort-on-container-exit

# Clean up after tests
docker-compose -f docker-compose.test.yml down -v
```

#### Test Specific Modules

```bash
# Test authentication only
pytest tests/unit/test_vmanage_auth.py -v

# Test with specific markers
pytest -m "not slow" -v

# Run tests in parallel
pytest -n auto tests/
```

### Test Coverage

Current test coverage includes:

- **vManage Authentication**: Login, token retrieval, retry logic, error handling
- **InfluxDB Integration**: Health checks, data write/read, bucket management
- **Prometheus Integration**: Scraping, targets, configuration
- **Grafana Integration**: API access, authentication, health
- **Mock vManage Server**: Full authentication flow, device data
- **End-to-End Flow**: Data collection and storage verification

### Continuous Integration

GitHub Actions automatically runs on every push and pull request:

- ✅ **Code Linting**: Black, Flake8
- ✅ **Unit Tests**: Python 3.13 with coverage
- ✅ **Integration Tests**: Full stack with Docker Compose
- ✅ **Security Scanning**: Trivy vulnerability scanner
- ✅ **Docker Build**: Multi-platform image builds
- ✅ **ShellCheck**: Bash script validation

View test results: ![CI Status](https://github.com/Swaeltjie/cisco-monitoring-stack/workflows/CI%2FCD%20Pipeline/badge.svg)

**NetFlow Testing**:
- Unit tests for flow parsing, protocol mapping, batching logic
- Integration tests for GoFlow2 → Bridge → InfluxDB data flow
- Performance tests for bulk flow ingestion (1000+ flows)
- Mock flow data generators for testing

### Test Environment

The test environment (`docker-compose.test.yml`) includes:

| Service | Purpose | Port |
|---------|---------|------|
| **influxdb-test** | Time-series database | 8087 |
| **prometheus-test** | Metrics collection | 9091 |
| **grafana-test** | Dashboards | 3001 |
| **mock-vmanage** | API simulation | 8443 |
| **test-runner** | Pytest execution | - |

### Writing New Tests

Example unit test:

```python
import pytest
from vmanage_auth import VManageAuth

def test_authentication():
    vmanage = {
        'host': 'test.example.com',
        'port': '443',
        'username': 'test',
        'password': 'test'
    }
    # Your test code here
```

Example integration test:

```python
@pytest.mark.integration
def test_influxdb_connectivity():
    response = requests.get('http://influxdb-test:8086/health')
    assert response.status_code == 200
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for detailed testing guidelines.

## 📈 Performance Tips

- **InfluxDB Retention**: Adjust `INFLUXDB_INIT_RETENTION` in `.env` based on your needs
- **Prometheus Retention**: Default 180 days, configured in `docker-compose.yml`
- **Resource Limits**: Add memory/CPU limits in `docker-compose.yml` for production
- **Disk Space**: Monitor `/var/lib/docker` - time-series data grows over time

## 🤝 Contributing

Contributions are welcome! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
