"""
Cisco SD-WAN Application-Aware Routing Statistics Collector.
Collects AAR metrics (loss, latency, jitter, vQoE) and stores in InfluxDB.
"""
import asyncio
import aiohttp
import re
import os
import logging
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS
from dotenv import load_dotenv
from vmanage_auth import get_vmanage_credentials
from common import DeviceFetcher, auth_cache, device_list_cache

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Load environment variables
root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
dotenv_path = os.path.join(root_dir, '.env')
load_dotenv(dotenv_path)

# Load Catalyst SD-WAN Manager credentials
vmanage = get_vmanage_credentials()

# Get InfluxDB environment variables
influxdb_url = os.getenv("INFLUXDB_URL")
influxdb_token = os.getenv("INFLUXDB_INIT_ADMIN_TOKEN")
influxdb_org = os.getenv("INFLUXDB_INIT_ORG")
influxdb_bucket = os.getenv("INFLUXDB_INIT_BUCKET")

async def get_device_mapping(fetcher: DeviceFetcher, headers: dict):
    """Get mapping of device IPs to hostnames (edge devices only, excludes controllers)."""
    device_ids = await device_list_cache.get_device_list(fetcher, headers, exclude_controllers=True)
    if not device_ids:
        return {}

    device_data = await fetcher.get_all_devices_data(device_ids, '/device/system/info', headers)

    device_mapping = {}
    for device_id, device_response in device_data:
        if device_response and device_response.get('error') is None:
            hostname = device_response.get('data', [{}])[0].get('host-name')
            if hostname:
                system_ip = device_response.get('data', [{}])[0].get('system-ip')
                device_mapping[system_ip] = hostname
        else:
            logger.warning(f'Failed to get hostname for device {device_id}')

    logger.info(f"Built device mapping with {len(device_mapping)} edge devices")
    return device_mapping

def extract_parts(name: str):
    """Extract source/destination device and service from AAR name."""
    # Transport colors can contain hyphens, e.g. biz-internet.
    address = r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}"
    match = re.fullmatch(rf"({address}):(.+?)-({address}):(.+)", name)
    if match:
        return match.groups()
    match = re.match(r'([^:]+):([^:]+)-([^:]+):(.+)', name)
    if match:
        source_device, source_service, destination_device, destination_service = match.groups()
        return source_device, source_service, destination_device, destination_service
    else:
        logger.warning(f"Name does not follow expected format: {name}")
        return None

def create_payload():
    """Create payload for app route statistics query."""
    return {
        "query": {
            "condition": "AND",
            "rules": [
                {
                    "value": ["1"],
                    "field": "entry_time",
                    "type": "date",
                    "operator": "last_n_hours"
                }
            ]
        },
        "aggregation": {
            "field": [
                {
                    "property": "name",
                    "sequence": 1,
                    "size": 6000
                }
            ],
            "metrics": [
                {"property": "loss_percentage", "type": "avg"},
                {"property": "vqoe_score", "type": "avg"},
                {"property": "latency", "type": "avg"},
                {"property": "jitter", "type": "avg"}
            ]
        }
    }

async def approute_statistics(device_mapping: dict, headers: dict):
    """Fetch application-aware routing statistics."""
    base_url = f'https://{vmanage["host"]}:{vmanage["port"]}/dataservice'
    api = "/statistics/approute/fec/aggregation"
    url = base_url + api
    payload = create_payload()

    try:
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession() as session:
            async with session.post(url=url, headers=headers, json=payload, ssl=False, timeout=timeout) as response:
                if response.status == 200:
                    items = (await response.json()).get('data', [])
                    logger.info(f"Retrieved {len(items)} AAR statistics")
                else:
                    error_text = await response.text()
                    logger.error(f"Failed to get AAR statistics: HTTP {response.status} - {error_text}")
                    return []
    except Exception as e:
        logger.error(f"Error fetching AAR statistics: {e}")
        return []

    points = []
    for item in items:
        name_parts = extract_parts(item.get("name", ""))
        if name_parts:
            source_device, source_service, destination_device, destination_service = name_parts

            # Update device names using the mapping
            source_device_name = device_mapping.get(source_device, source_device).lower()
            destination_device_name = device_mapping.get(destination_device, destination_device).lower()

            point = (
                Point("cisco_sdwan_approute")
                .tag("source_device", source_device_name)
                .tag("source_service", source_service.lower())
                .tag("destination_device", destination_device_name)
                .tag("destination_service", destination_service.lower())
            )
            measured = False
            for metric in ("loss_percentage", "vqoe_score", "latency", "jitter"):
                if item.get(metric) is not None:
                    point.field(metric, float(item[metric]))
                    measured = True
            if measured:
                points.append(point)

    return points

async def collect_and_store():
    """Main collection loop."""
    # Initialize resources once before entering the loop
    fetcher = DeviceFetcher(vmanage, connector_limit=10)

    # Create InfluxDB client and write API once
    with InfluxDBClient(url=influxdb_url, token=influxdb_token) as client:
        write_api = client.write_api(write_options=SYNCHRONOUS)

        while True:
            try:
                # Get cached authentication
                headers = await auth_cache.get_headers(vmanage)

                # Build device mapping
                device_mapping = await get_device_mapping(fetcher, headers)

                # Collect AAR statistics
                points = await approute_statistics(device_mapping, headers)

                # Write to InfluxDB
                if points:
                    write_api.write(bucket=influxdb_bucket, org=influxdb_org, record=points)
                    logger.info(f"Wrote {len(points)} AAR data points to InfluxDB")
                else:
                    logger.warning("No AAR data to write")

            except Exception as e:
                logger.error(f"Error in collection loop: {e}")

            await asyncio.sleep(60)

if __name__ == '__main__':
    asyncio.run(collect_and_store())
