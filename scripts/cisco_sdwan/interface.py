import asyncio
import aiohttp
import time
import urllib3
from prometheus_client import Gauge, start_http_server
from vmanage_auth import VManageAuth, get_vmanage_credentials

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Enter the API path here
api = "/device/interface"

# Load vManage credentials
vmanage = get_vmanage_credentials()

# This class is used to fetch device data from the VManage API.
class DeviceFetcher:

    # This method makes a GET request to the specified URL and returns the JSON response.
    @staticmethod
    async def fetch(session, url, headers):
        async with session.get(url, headers=headers, ssl=False) as response:
            return await response.json()

    # This method gets the BFD sessions for the specified device ID.
    @staticmethod
    async def get_any_statistic(vmanage, device_id, headers):
        async with aiohttp.ClientSession() as session:
            base_url = f'https://{vmanage["host"]}:{vmanage["port"]}/dataservice'
            device_url = f'{base_url}{api}?deviceId={device_id}'
            return device_id, await DeviceFetcher.fetch(session, device_url, headers)

    # This method gets the device data for the specified device IDs.
    @classmethod
    async def get_devices(cls, device_ids, vmanage, headers):
        coroutines = [cls.get_any_statistic(vmanage, device_id, headers) for device_id in device_ids]
        results = await asyncio.gather(*coroutines)
        return results
    

# Add the Prometheus Gauges
rx_errors_gauge = Gauge('vmanage_rx_errors', 'Receive errors', ['description','ifname', 'vdevice_host_name'])
tx_kbps_gauge = Gauge('vmanage_tx_kbps', 'Transmit kilobits per second', ['description','ifname', 'vdevice_host_name'])
tx_errors_gauge = Gauge('vmanage_tx_errors', 'Transmit errors', ['description','ifname', 'vdevice_host_name'])
tx_pps_gauge = Gauge('vmanage_tx_pps', 'Transmit packets per seFcond', ['description','ifname', 'vdevice_host_name'])
rx_pps_gauge = Gauge('vmanage_rx_pps', 'Receive packets per second', ['description','ifname', 'vdevice_host_name'])
rx_drops_gauge = Gauge('vmanage_rx_drops', 'Receive drops', ['description','ifname', 'vdevice_host_name'])
tx_drops_gauge = Gauge('vmanage_tx_drops', 'Transmit drops', ['description','ifname', 'vdevice_host_name'])
rx_kbps_gauge = Gauge('vmanage_rx_kbps', 'Receive kilobits per second', ['description','ifname', 'vdevice_host_name'])

async def interface_stats():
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
            # Get the data from the 'data' key in the device_response
            device_data_list = device_response.get('data', [])

            for data in device_data_list:
                ifname = data['ifname']
                description = data.get('description', 'No description')
                vdevice_host_name = data['vdevice-host-name']

                if 'rx-errors' in data:
                    rx_errors_gauge.labels(description, ifname, vdevice_host_name).set(data['rx-errors'])
                if 'tx-kbps' in data:
                    tx_kbps_gauge.labels(description, ifname, vdevice_host_name).set(data['tx-kbps'])
                if 'tx-errors' in data:
                    tx_errors_gauge.labels(description, ifname, vdevice_host_name).set(data['tx-errors'])
                if 'tx-pps' in data:
                    tx_pps_gauge.labels(description, ifname, vdevice_host_name).set(data['tx-pps'])
                if 'rx-pps' in data:
                    rx_pps_gauge.labels(description, ifname, vdevice_host_name).set(data['rx-pps'])
                if 'rx-drops' in data:
                    rx_drops_gauge.labels(description, ifname, vdevice_host_name).set(data['rx-drops'])
                if 'tx-drops' in data:
                    tx_drops_gauge.labels(description, ifname, vdevice_host_name).set(data['tx-drops'])
                if 'rx-kbps' in data:
                    rx_kbps_gauge.labels(description, ifname, vdevice_host_name).set(data['rx-kbps'])

        else:
            print(f'Failed to get stats for device {device_id}: {device_response["error"]["details"]}')
            continue

    return 'Data has been successfully printed to console'

if __name__ == '__main__':
    # Start the Prometheus HTTP server
    start_http_server(62410)  # You can use any port number you prefer

    # Run the generic_response function periodically
    while True:
        asyncio.run(interface_stats())
        time.sleep(60)  # Adjust the sleep interval as needed
