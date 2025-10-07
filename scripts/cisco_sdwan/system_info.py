import asyncio
import aiohttp
import time
import os
import urllib3
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS
from vmanage_auth import VManageAuth, get_vmanage_credentials
from dotenv import load_dotenv

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Api to call
api = "/device/system/info"

# Load environment variables from root .env
root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
dotenv_path = os.path.join(root_dir, '.env')
load_dotenv(dotenv_path)

# Load vManage credentials
vmanage = get_vmanage_credentials()

# Get InfluxDB environment variables
influxdb_url = os.getenv("INFLUXDB_URL")
influxdb_token = os.getenv("INFLUXDB_INIT_ADMIN_TOKEN")
influxdb_org = os.getenv("INFLUXDB_INIT_ORG")
influxdb_bucket = os.getenv("INFLUXDB_INIT_BUCKET")

# This class is used to fetch device data from the VManage API.
class DeviceFetcher:

    # This method makes a GET request to the specified URL and returns the JSON response.
    @staticmethod
    async def fetch(session, url, headers):
        async with session.get(url, headers=headers, ssl=False) as response:
            return await response.json()

    # This method gets the device data for the specified device ID.
    @staticmethod
    async def get_system_info(vmanage, device_id, headers):
        async with aiohttp.ClientSession() as session:
            base_url = f'https://{vmanage["host"]}:{vmanage["port"]}/dataservice'
            device_url = f'{base_url}{api}?deviceId={device_id}'
            return device_id, await DeviceFetcher.fetch(session, device_url, headers)

    # This method gets the device data for the specified device IDs.
    @classmethod
    async def get_devices(cls, device_ids, vmanage, headers):
        coroutines = [cls.get_system_info(vmanage, device_id, headers) for device_id in device_ids]
        results = await asyncio.gather(*coroutines)
        return results
    
async def system_info():
    # Create an InfluxDB client
    client = InfluxDBClient(url=influxdb_url, token=influxdb_token)

    headers = VManageAuth.authentication(vmanage)
    base_url = f'https://{vmanage["host"]}:{vmanage["port"]}/dataservice'
    api = '/device'
    url = base_url + api

    async with aiohttp.ClientSession() as session:
        response = await DeviceFetcher.fetch(session, url, headers)

    if response.get('error') is None:
        device_ids = [item['system-ip'] for item in response['data']]
    else:
        print(f'Failed to get list of devices {response["error"]["details"]}')
        exit()

    device_data = await DeviceFetcher.get_devices(device_ids, vmanage, headers)

    for device_id, device_response in device_data:
        if device_response.get('error') is None:
            # Set the device name based on the value of the 'host-name' key
            device_name = next((data['host-name'] for data in device_response['data'] if 'host-name' in data), None)
            if not device_name:
                print(f"No 'host-name' key found for device {device_id}")
                continue

            # Send all data points to InfluxDB
            point = Point("cisco_sdwan_system_info").tag("device_id", device_name)
            for key, value in device_response.items():
                if key not in ["@rid", "header"]:  # Exclude '@rid' and 'header' keys
                    if key == "data":
                        for data_item in value:
                            for data_key, data_value in data_item.items():
                                if isinstance(data_value, list):
                                    data_value = ','.join(map(str, data_value))
                                point.field(data_key, data_value)
                    else:
                        point.field(key, value)

            # Write the data to InfluxDB
            write_api = client.write_api(write_options=SYNCHRONOUS)
            write_api.write(bucket=influxdb_bucket, org=influxdb_org, record=point)

        else:
            print(f'Failed to get stats for device {device_id}: {device_response["error"]["details"]}')
            continue

    return 'Data has been successfully printed to console and sent to InfluxDB'

if __name__ == '__main__':
    while True:
        asyncio.run(system_info())
        time.sleep(60)  # Scrape data every 60 seconds
