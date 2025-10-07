## Overview

The `cisco_aci` and `cisco_sdwan` directories contain Python scripts for pulling information from the respective APIs. The `Dockerfile` defines a Docker image that includes the necessary dependencies and copies the Python scripts into the image. The `docker-compose.yml` file defines a Docker Compose service for running the image. The `requirements.txt` file lists the Python dependencies required by the scripts.

## Script Details

### Cisco ACI Scripts

- `aci_health_collector.py`: Retrieves the health scores for nodes, tenants and overall system health and pushed it into InfluxDB.

### Cisco SD-WAN Scripts

- `approute.py`: Retrieves the application route statistics from a Cisco vManage controller makes it available for Prometheus to scrape. 
- `system_info.py`: Retrieves system information from a Cisco vManage controller and sends it to Influxdb.
- `bfd_sessions.py`: Retrieves BFD session information and pushes it to Influxdb.
- `interface.py`: Retrieves interface statistics and makes it available for Prometheus to scrape. 
- `omp_summary.py`: Retrieves OMP statistics and pushes it to Influxdb.
