"""
Cisco SD-WAN Interface Statistics Collector.
Collects interface metrics (errors, drops, bandwidth) and stores in InfluxDB.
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

async def interface_stats(fetcher: DeviceFetcher, headers: dict):
    """Collect interface statistics for edge devices (excludes controllers)."""
    device_ids = await device_list_cache.get_device_list(fetcher, headers, exclude_controllers=True)
    if not device_ids:
        logger.error("No edge devices found")
        return []

    device_data = await fetcher.get_all_devices_data(device_ids, '/device/interface', headers)

    points = []
    for device_id, device_response in device_data:
        if not device_response or device_response.get('error'):
            logger.warning(f'Failed to get interface stats for device {device_id}')
            continue

        # Process interface data
        device_data_list = device_response.get('data', [])

        for data in device_data_list:
            ifname = data.get('ifname', 'unknown')
            description = data.get('description', 'No description')
            vdevice_host_name = data.get('vdevice-host-name', device_id)

            # Create InfluxDB point
            point = (
                Point("cisco_sdwan_interface")
                .tag("device", vdevice_host_name)
                .tag("interface", ifname)
                .tag("description", description)
            )

            # Add metrics if available
            if 'rx-errors' in data:
                point.field("rx_errors", int(data['rx-errors']))
            if 'tx-kbps' in data:
                point.field("tx_kbps", float(data['tx-kbps']))
            if 'tx-errors' in data:
                point.field("tx_errors", int(data['tx-errors']))
            if 'tx-pps' in data:
                point.field("tx_pps", int(data['tx-pps']))
            if 'rx-pps' in data:
                point.field("rx_pps", int(data['rx-pps']))
            if 'rx-drops' in data:
                point.field("rx_drops", int(data['rx-drops']))
            if 'tx-drops' in data:
                point.field("tx_drops", int(data['tx-drops']))
            if 'rx-kbps' in data:
                point.field("rx_kbps", float(data['rx-kbps']))

            points.append(point)

    logger.info(f"Collected {len(points)} interface data points")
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

                # Collect interface statistics
                points = await interface_stats(fetcher, headers)

                # Write to InfluxDB
                if points:
                    write_api.write(bucket=influxdb_bucket, org=influxdb_org, record=points)
                    logger.info(f"Wrote {len(points)} interface data points to InfluxDB")
                else:
                    logger.warning("No interface data to write")

            except Exception as e:
                logger.error(f"Error in collection loop: {e}")

            await asyncio.sleep(60)

if __name__ == '__main__':
    asyncio.run(collect_and_store())
