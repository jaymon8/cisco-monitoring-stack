import datetime
import asyncio
import aiohttp
import re
import urllib3
from prometheus_client import Gauge, start_http_server
from vmanage_auth import VManageAuth, get_vmanage_credentials

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Load vManage credentials
vmanage = get_vmanage_credentials()

async def fetch(session, url, headers):
    async with session.get(url, headers=headers, ssl=False) as response:
        return await response.json()

async def get_device_data(vmanage, device_id, headers):
    async with aiohttp.ClientSession() as session:
        base_url = f'https://{vmanage["host"]}:{vmanage["port"]}/dataservice'
        device_url = f'{base_url}/device/system/info?deviceId={device_id}'
        return device_id, await fetch(session, device_url, headers)

async def get_devices(device_ids, vmanage, headers):
    coroutines = [get_device_data(vmanage, device_id, headers) for device_id in device_ids]
    results = await asyncio.gather(*coroutines)
    return results

def extract_parts(name):
    match = re.match(r'([^:]+):([^:]+)-([^:]+):(.+)', name)
    if match:
        source_device, source_service, destination_device, destination_service = match.groups()
        return source_device, source_service, destination_device, destination_service
    else:
        print(f"Name does not follow the expected format: {name}")
        return None

async def get_device_mapping():
    headers = VManageAuth.authentication(vmanage)
    base_url = f'https://{vmanage["host"]}:{vmanage["port"]}/dataservice'
    api = '/device'
    url = base_url + api

    async with aiohttp.ClientSession() as session:
        response = await fetch(session, url, headers)

    if response.get('error') is None:
        device_ids = [item['system-ip'] for item in response['data']]
    else:
        print(f'Failed to get list of devices {response["error"]["details"]}')
        exit()

    device_data = await get_devices(device_ids, vmanage, headers)

    device_mapping = {}
    for device_id, device_response in device_data:
        if device_response.get('error') is None:
            device_mapping[device_response['data'][0]['system-ip']] = device_response['data'][0]['host-name']
        else:
            print(f'Failed to get stats for device {device_id}: {device_response["error"]["details"]}')
            continue

    return device_mapping

# Create payload for app route statistics
def create_payload():
    return {
        "query": {
            "condition": "AND",
            "rules": [
                {
                    "value": [
                        "1"
                    ],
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
                {
                    "property": "loss_percentage",
                    "type": "avg"
                },
                {
                    "property": "vqoe_score",
                    "type": "avg"
                },
                {
                    "property": "latency",
                    "type": "avg"
                },
                {
                    "property": "jitter",
                    "type": "avg"
                }
            ]
        }
    }

async def approute_statistics(device_mapping):
    headers = VManageAuth.authentication(vmanage)
    base_url = "https://" + f'{vmanage["host"]}:{vmanage["port"]}/dataservice'
    api = f"/statistics/approute/fec/aggregation"
    url = base_url + api

    payload = create_payload()

    async with aiohttp.ClientSession() as session:
        response = await session.post(url=url, headers=headers, json=payload, ssl=False)
        response_text = await response.text()
        if response.status == 200:
            items = (await response.json())['data']
        else:
            print("Failed to get list of devices " + str(response_text))
            exit()

    json_data = []

    for item in items:
        name_parts = extract_parts(item["name"])
        if name_parts:
            source_device, source_service, destination_device, destination_service = name_parts

            # Update source_device and destination_device using the device_mapping
            source_device_name = device_mapping.get(source_device, source_device)
            destination_device_name = device_mapping.get(destination_device, destination_device)

            data = {
                "source_device": source_device_name.lower(),
                "source_service": source_service.lower(),
                "destination_device": destination_device_name.lower(),
                "destination_service": destination_service.lower(),
                "time": datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%S'),
                "loss_percentage": float(item["loss_percentage"]),
                "vqoe_score": float(item["vqoe_score"]),
                "latency": float(item["latency"]),
                "jitter": float(item["jitter"])
            }
            json_data.append(data)

    return json_data

# Create Prometheus gauges
loss_percentage_gauge = Gauge("vmanage_loss_percentage", "Loss percentage", ["source_device", "source_service", "destination_device", "destination_service"])
vqoe_score_gauge = Gauge("vmanage_vqoe_score", "VQoE Score", ["source_device", "source_service", "destination_device", "destination_service"])
latency_gauge = Gauge("vmanage_latency", "Latency", ["source_device", "source_service", "destination_device", "destination_service"])
jitter_gauge = Gauge("vmanage_jitter", "Jitter", ["source_device", "source_service", "destination_device", "destination_service"])

def update_gauges(json_data):
    for data in json_data:
        labels = (data["source_device"], data["source_service"], data["destination_device"], data["destination_service"])
        loss_percentage_gauge.labels(*labels).set(data["loss_percentage"])
        vqoe_score_gauge.labels(*labels).set(data["vqoe_score"])
        latency_gauge.labels(*labels).set(data["latency"])
        jitter_gauge.labels(*labels).set(data["jitter"])

async def update_metrics(device_mapping):
    while True:
        json_data = await approute_statistics(device_mapping)
        update_gauges(json_data)
        await asyncio.sleep(60)  # Update metrics every minute

if __name__ == '__main__':
    device_mapping = asyncio.run(get_device_mapping())

    # Start Prometheus HTTP server on port 12400
    start_http_server(62400)

    # Continuously update metrics
    asyncio.run(update_metrics(device_mapping))