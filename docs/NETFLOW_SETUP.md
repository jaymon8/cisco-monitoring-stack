# NetFlow/IPFIX Monitoring Setup Guide

This guide walks you through setting up NetFlow/IPFIX collection for deep network traffic visibility in your Cisco monitoring stack.

## 🎯 What You'll Get

- **Top Talkers**: Identify bandwidth hogs and heavy traffic sources
- **Application Visibility**: See which applications/ports consume the most bandwidth
- **Security Analytics**: Detect port scans, DDoS attacks, and anomalies
- **Traffic Forensics**: Historical flow data for troubleshooting
- **Protocol Distribution**: Understand your network's traffic composition

## 📊 Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Cisco Network Devices                     │
│         (Routers, Switches, SD-WAN, Firewalls)              │
└────────────────┬────────────────────────────────────────────┘
                 │ NetFlow v5/v9/IPFIX
                 │ UDP 2055/2056/4739
    ┌────────────▼──────────────┐
    │   GoFlow2 Collector       │
    │   (Port 2055/2056/4739)   │
    └────────────┬──────────────┘
                 │ JSON Flows
    ┌────────────▼──────────────┐
    │  NetFlow-to-InfluxDB      │
    │       Bridge              │
    └────────────┬──────────────┘
                 │
    ┌────────────▼──────────────┐
    │      InfluxDB             │
    │   (netflow bucket)        │
    └────────────┬──────────────┘
                 │
    ┌────────────▼──────────────┐
    │   Grafana Dashboards      │
    │  - Overview               │
    │  - Security Analytics     │
    └───────────────────────────┘
```

## 🚀 Quick Start

### Step 1: Update Environment Configuration

The NetFlow bucket will be created automatically, but you can customize it:

```bash
# Edit .env file (optional)
nano .env

# Add/modify (if not already present):
INFLUXDB_NETFLOW_BUCKET=netflow
```

### Step 2: Deploy the Stack

If you're deploying for the first time:

```bash
sudo ./deploy_monitoring_stack.sh
```

If you already have the stack running, rebuild with NetFlow components:

```bash
docker-compose down
docker-compose up -d --build
```

### Step 3: Verify Services are Running

```bash
# Check all containers are up
docker-compose ps

# Expected output should include:
# - goflow2
# - netflow-bridge
# - influxdb
# - grafana

# Check GoFlow2 logs
docker-compose logs -f goflow2

# Check NetFlow bridge logs
docker-compose logs -f netflow-bridge
```

### Step 4: Configure Cisco Devices

See [NETFLOW_CISCO_CONFIG.md](./NETFLOW_CISCO_CONFIG.md) for detailed configuration examples.

**Quick Example (IOS/IOS-XE):**

```cisco
! Replace <SERVER_IP> with your monitoring server IP
ip flow-export version 9
ip flow-export destination <SERVER_IP> 2056
ip flow-export source GigabitEthernet0/0

interface GigabitEthernet0/0
  ip flow ingress
  ip flow egress
```

### Step 5: Access Dashboards

Navigate to Grafana:

```
http://your-server-ip/grafana/
```

Look for these new dashboards:
- **NetFlow Overview**: Traffic trends, top talkers, protocol distribution
- **NetFlow Security Analytics**: Anomaly detection, DDoS indicators, port scans

## 📡 Supported NetFlow Versions

| Version | Port | Description | Recommended For |
|---------|------|-------------|-----------------|
| NetFlow v5 | 2055 | Legacy, basic flow data | Older Cisco devices |
| NetFlow v9 | 2056 | Flexible, template-based | Modern IOS/IOS-XE |
| IPFIX | 4739 | Industry standard | IOS-XR, NX-OS |
| sFlow | 6343 | Sampled flows | High-speed links |

## 🔍 Dashboard Features

### NetFlow Overview Dashboard

- **Real-time Stats**:
  - Total traffic rate (bps)
  - Packets per second
  - Unique flows
  - Active exporters

- **Visualizations**:
  - Traffic by protocol (time series)
  - Protocol distribution (pie chart)
  - Top 20 source IPs
  - Top 20 destination IPs
  - Top applications (ports)
  - Traffic by device (exporter)

### NetFlow Security Analytics Dashboard

- **Threat Detection**:
  - TCP SYN packets (port scan detection)
  - High bandwidth sources (>100 Mbps)
  - High packet rate events (>10k pps)
  - Potential scanners (sources hitting many destinations)

- **Security Tables**:
  - Top scanners by unique destinations
  - High bandwidth consumers
  - Remote access attempts (SSH/RDP/Telnet)
  - Port scan detection (unique ports per source)

- **Anomaly Indicators**:
  - Packet rate spikes (DDoS detection)
  - SYN flood detection
  - Bandwidth anomalies

## 🛠️ Advanced Configuration

### Adjust Data Retention

Edit `.env`:

```bash
# Default is 30 days, change as needed
INFLUXDB_NETFLOW_BUCKET=netflow
```

Then recreate the bucket with custom retention:

```bash
docker-compose exec influxdb influx bucket update \
  -n netflow \
  -r 90d \
  -o influxdata-org
```

### Enable Sampling for High-Traffic Links

For links >1 Gbps, enable sampling on Cisco devices:

```cisco
! Sample 1 out of every 1000 packets
sampler NETFLOW-SAMPLER
  mode random 1 out-of 1000

interface GigabitEthernet0/0
  ip flow monitor NETFLOW-MONITOR sampler NETFLOW-SAMPLER input
```

### Custom Queries in Grafana

Navigate to **Explore** in Grafana and use Flux queries:

```flux
// Find top bandwidth consumers in last hour
from(bucket: "netflow")
  |> range(start: -1h)
  |> filter(fn: (r) => r["_measurement"] == "netflow")
  |> filter(fn: (r) => r["_field"] == "bytes")
  |> group(columns: ["src_ip"])
  |> sum()
  |> sort(columns: ["_value"], desc: true)
  |> limit(n: 10)
```

## 🔧 Troubleshooting

### No Data in Dashboards

1. **Check if flows are being received:**

```bash
# Check GoFlow2 logs
docker-compose logs goflow2 | grep -i "received"

# Check GoFlow2 metrics
curl http://localhost:8081/metrics | grep goflow
```

2. **Verify network connectivity:**

```bash
# From your Cisco device, test UDP connectivity
! On Cisco device
ping <SERVER_IP>

# Check if NetFlow is being sent
show ip flow export
show flow exporter statistics
```

3. **Check bridge is writing to InfluxDB:**

```bash
# Check bridge logs
docker-compose logs -f netflow-bridge

# Should see messages like:
# "Wrote 100 flows to InfluxDB"
```

4. **Verify InfluxDB has data:**

```bash
# Query InfluxDB directly
docker-compose exec influxdb influx query '
from(bucket: "netflow")
  |> range(start: -1h)
  |> filter(fn: (r) => r["_measurement"] == "netflow")
  |> count()
'
```

### High Memory Usage

If `netflow-bridge` uses too much memory:

1. Reduce batch size in `netflow/netflow_bridge.py`:
   ```python
   batch_size = 50  # Default is 100
   ```

2. Rebuild:
   ```bash
   docker-compose up -d --build netflow-bridge
   ```

### Port Already in Use

If NetFlow ports conflict with existing services:

```bash
# Check what's using the port
sudo netstat -tulpn | grep 2056

# Edit docker-compose.yml to change external ports
# Example: Change 2056:2056 to 12056:2056
nano docker-compose.yml
docker-compose up -d goflow2
```

### Flows Missing Protocol Names

GoFlow2 maps protocol numbers to names. If you see numbers instead:

- Protocol 6 = TCP
- Protocol 17 = UDP
- Protocol 1 = ICMP

This is normal for some visualizations.

## 📈 Performance Tuning

### Recommended Settings

| Network Size | Sampling | InfluxDB Retention | GoFlow2 Memory |
|--------------|----------|-------------------|----------------|
| < 100 devices | 1:1 | 30 days | 256M |
| 100-500 devices | 1:100 | 30 days | 512M |
| 500-1000 devices | 1:1000 | 14 days | 1G |
| > 1000 devices | 1:5000 | 7 days | 2G |

### Optimize for Storage

```bash
# Reduce retention
docker-compose exec influxdb influx bucket update \
  -n netflow -r 7d -o influxdata-org

# Enable downsampling (aggregate old data)
# Create continuous query in InfluxDB UI
```

### Optimize for Performance

Edit `docker-compose.yml`:

```yaml
goflow2:
  deploy:
    resources:
      limits:
        cpus: '2.0'
        memory: 2G
```

## 🔐 Security Best Practices

1. **Firewall Rules**: Only allow NetFlow from trusted devices
   ```bash
   # Example iptables rule
   sudo iptables -A INPUT -p udp --dport 2056 -s <TRUSTED_NETWORK> -j ACCEPT
   sudo iptables -A INPUT -p udp --dport 2056 -j DROP
   ```

2. **VPN/IPsec**: For sensitive environments, tunnel NetFlow over VPN

3. **Access Control**: Restrict Grafana dashboard access via authentication

4. **Sampling**: Enable sampling to reduce data volume and CPU load

## 📚 Additional Resources

- [Cisco NetFlow Configuration Guide](./NETFLOW_CISCO_CONFIG.md)
- [GoFlow2 Documentation](https://github.com/netsampler/goflow2)
- [InfluxDB Flux Query Guide](https://docs.influxdata.com/flux/)
- [Grafana Dashboard Best Practices](https://grafana.com/docs/grafana/latest/dashboards/)

## 🎓 Understanding Your Data

### Flow Records Explained

Each flow record contains:

- **Source IP/Port**: Who initiated the connection
- **Destination IP/Port**: Where the traffic went
- **Protocol**: TCP, UDP, ICMP, etc.
- **Bytes/Packets**: Volume of data transferred
- **Timestamps**: When the flow started/ended
- **Interfaces**: Ingress/egress interfaces
- **AS Numbers**: Autonomous system information (if configured)

### Common Use Cases

1. **Bandwidth Monitoring**: Who's using the most bandwidth?
2. **Application Analysis**: Which apps/services are most used?
3. **Security**: Detect scans, DDoS, lateral movement
4. **Capacity Planning**: Identify links nearing capacity
5. **Compliance**: Track data flows for regulatory requirements
6. **Troubleshooting**: Historical view of network activity

## 🚨 Alerting (Coming Soon)

We're working on Prometheus Alertmanager integration for:

- High bandwidth alerts
- Port scan detection
- DDoS indicators
- Unusual traffic patterns

Stay tuned!

## 💡 Tips & Tricks

1. **Start Small**: Configure 1-2 devices first, verify data, then expand
2. **Use Sampling**: For high-speed links (>1G), always enable sampling
3. **Dashboard Variables**: Create dashboard variables for filtering by exporter/protocol
4. **Export Reports**: Use Grafana's PDF export for weekly reports
5. **Combine with SNMP**: NetFlow + SNMP = complete visibility

## 🤝 Contributing

Found an issue or have a suggestion? Please open an issue on GitHub!

---

**Need Help?** Check the troubleshooting section or open an issue on GitHub.

**Pro Tip**: Combine NetFlow with your SD-WAN app-route metrics for ultimate visibility! 🚀
