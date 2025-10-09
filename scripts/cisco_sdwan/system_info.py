"""
Cisco SD-WAN System Info Collector.
Collects system information and health data and stores in InfluxDB.
"""
import asyncio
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

async def system_info(fetcher: DeviceFetcher, headers: dict):
    """Collect system info for edge devices (excludes controllers)."""
    device_ids = await device_list_cache.get_device_list(fetcher, headers, exclude_controllers=True)
    if not device_ids:
        logger.error("No edge devices found")
        return []

    device_data = await fetcher.get_all_devices_data(device_ids, '/device/system/info', headers)

    points = []
    for device_id, device_response in device_data:
        if not device_response or device_response.get('error'):
            logger.warning(f'Failed to get system info for device {device_id}')
            continue

        # Get device name from response
        device_name = next(
            (data.get('host-name') for data in device_response.get('data', [])
             if 'host-name' in data),
            device_id
        )

        # Process system info data
        point = Point("cisco_sdwan_system_info").tag("device", device_name)

        # Add all data fields from response, excluding metadata
        for key, value in device_response.items():
            if key not in ["@rid", "header"]:
                if key == "data":
                    for data_item in value:
                        for data_key, data_value in data_item.items():
                            if isinstance(data_value, list):
                                data_value = ','.join(map(str, data_value))
                            point.field(data_key, data_value)
                else:
                    point.field(key, value)

        points.append(point)

    logger.info(f"Collected {len(points)} system info data points")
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

                # Collect system info data
                points = await system_info(fetcher, headers)

                # Write to InfluxDB
                if points:
                    write_api.write(bucket=influxdb_bucket, org=influxdb_org, record=points)
                    logger.info(f"Wrote {len(points)} system info data points to InfluxDB")
                else:
                    logger.warning("No system info data to write")

            except Exception as e:
                logger.error(f"Error in collection loop: {e}")

            await asyncio.sleep(60)

if __name__ == '__main__':
    asyncio.run(collect_and_store())
