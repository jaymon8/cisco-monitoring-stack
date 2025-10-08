#!/usr/bin/env python3
"""
NetFlow to InfluxDB Bridge
Reads NetFlow/IPFIX data from GoFlow2 and writes to InfluxDB
"""

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
import logging

from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# InfluxDB configuration from environment
INFLUXDB_URL = os.getenv('INFLUXDB_URL', 'http://influxdb:8086')
INFLUXDB_TOKEN = os.getenv('INFLUXDB_INIT_ADMIN_TOKEN')
INFLUXDB_ORG = os.getenv('INFLUXDB_INIT_ORG', 'influxdata-org')
INFLUXDB_BUCKET = os.getenv('INFLUXDB_NETFLOW_BUCKET', 'netflow')

# GoFlow2 output file
FLOW_FILE = '/flows/flows.json'
CHECK_INTERVAL = 5  # seconds


def create_influxdb_client():
    """Create and return an InfluxDB client"""
    try:
        client = InfluxDBClient(
            url=INFLUXDB_URL,
            token=INFLUXDB_TOKEN,
            org=INFLUXDB_ORG
        )
        # Test connection
        health = client.health()
        logger.info(f"InfluxDB health: {health.status}")
        return client
    except Exception as e:
        logger.error(f"Failed to connect to InfluxDB: {e}")
        raise


def create_bucket_if_not_exists(client):
    """Create the NetFlow bucket if it doesn't exist"""
    try:
        buckets_api = client.buckets_api()
        bucket = buckets_api.find_bucket_by_name(INFLUXDB_BUCKET)

        if bucket is None:
            logger.info(f"Creating bucket: {INFLUXDB_BUCKET}")
            org_api = client.organizations_api()
            org = org_api.find_organizations(org=INFLUXDB_ORG)[0]

            buckets_api.create_bucket(
                bucket_name=INFLUXDB_BUCKET,
                org_id=org.id,
                retention_rules=[{"everySeconds": 2592000}]  # 30 days
            )
            logger.info(f"Bucket {INFLUXDB_BUCKET} created successfully")
        else:
            logger.info(f"Bucket {INFLUXDB_BUCKET} already exists")
    except Exception as e:
        logger.error(f"Error checking/creating bucket: {e}")
        raise


def parse_flow_record(flow):
    """Parse a NetFlow record and create an InfluxDB point"""
    try:
        # Extract key fields from flow record
        point = Point("netflow")

        # Add tags (indexed fields)
        if 'SrcAddr' in flow:
            point.tag("src_ip", flow['SrcAddr'])
        if 'DstAddr' in flow:
            point.tag("dst_ip", flow['DstAddr'])
        if 'SrcPort' in flow:
            point.tag("src_port", str(flow['SrcPort']))
        if 'DstPort' in flow:
            point.tag("dst_port", str(flow['DstPort']))
        if 'Proto' in flow:
            # Map protocol number to name
            proto_map = {1: 'ICMP', 6: 'TCP', 17: 'UDP', 47: 'GRE', 50: 'ESP'}
            proto = proto_map.get(flow['Proto'], str(flow['Proto']))
            point.tag("protocol", proto)
        if 'SrcAS' in flow:
            point.tag("src_as", str(flow['SrcAS']))
        if 'DstAS' in flow:
            point.tag("dst_as", str(flow['DstAS']))
        if 'NextHop' in flow:
            point.tag("next_hop", flow['NextHop'])
        if 'SamplerAddress' in flow:
            point.tag("exporter", flow['SamplerAddress'])
        if 'InIf' in flow:
            point.tag("in_interface", str(flow['InIf']))
        if 'OutIf' in flow:
            point.tag("out_interface", str(flow['OutIf']))

        # Add fields (non-indexed values)
        if 'Bytes' in flow:
            point.field("bytes", int(flow['Bytes']))
        if 'Packets' in flow:
            point.field("packets", int(flow['Packets']))
        if 'Tos' in flow:
            point.field("tos", int(flow['Tos']))
        if 'TCPFlags' in flow:
            point.field("tcp_flags", int(flow['TCPFlags']))

        # Set timestamp
        if 'TimeFlowEnd' in flow:
            # TimeFlowEnd is in seconds since epoch
            timestamp = int(flow['TimeFlowEnd'])
            point.time(timestamp, write_precision='s')

        return point
    except Exception as e:
        logger.error(f"Error parsing flow record: {e}")
        logger.debug(f"Problematic flow: {flow}")
        return None


def process_flows(client):
    """Process NetFlow records from GoFlow2 output file"""
    write_api = client.write_api(write_options=SYNCHRONOUS)
    flow_file = Path(FLOW_FILE)
    last_position = 0
    flows_processed = 0
    batch = []
    batch_size = 100

    logger.info("Starting NetFlow processing...")

    while True:
        try:
            if not flow_file.exists():
                logger.debug(f"Waiting for flow file: {FLOW_FILE}")
                time.sleep(CHECK_INTERVAL)
                continue

            # Read new lines from file
            with open(FLOW_FILE, 'r') as f:
                f.seek(last_position)
                new_lines = f.readlines()
                last_position = f.tell()

            if new_lines:
                for line in new_lines:
                    line = line.strip()
                    if not line:
                        continue

                    try:
                        flow = json.loads(line)
                        point = parse_flow_record(flow)

                        if point:
                            batch.append(point)
                            flows_processed += 1

                            # Write batch when it reaches batch_size
                            if len(batch) >= batch_size:
                                write_api.write(
                                    bucket=INFLUXDB_BUCKET,
                                    record=batch
                                )
                                logger.info(f"Wrote {len(batch)} flows to InfluxDB (total: {flows_processed})")
                                batch = []

                    except json.JSONDecodeError as e:
                        logger.warning(f"Invalid JSON: {e}")
                        continue

                # Write remaining flows in batch
                if batch:
                    write_api.write(
                        bucket=INFLUXDB_BUCKET,
                        record=batch
                    )
                    logger.info(f"Wrote {len(batch)} flows to InfluxDB (total: {flows_processed})")
                    batch = []

            time.sleep(CHECK_INTERVAL)

        except KeyboardInterrupt:
            logger.info("Shutting down...")
            if batch:
                write_api.write(bucket=INFLUXDB_BUCKET, record=batch)
            break
        except Exception as e:
            logger.error(f"Error processing flows: {e}")
            time.sleep(CHECK_INTERVAL)


def main():
    """Main entry point"""
    logger.info("NetFlow to InfluxDB Bridge starting...")

    # Wait for InfluxDB to be ready
    max_retries = 30
    retry_count = 0

    while retry_count < max_retries:
        try:
            client = create_influxdb_client()
            create_bucket_if_not_exists(client)
            break
        except Exception as e:
            retry_count += 1
            logger.warning(f"Waiting for InfluxDB... (attempt {retry_count}/{max_retries})")
            time.sleep(10)

    if retry_count >= max_retries:
        logger.error("Failed to connect to InfluxDB after maximum retries")
        sys.exit(1)

    # Start processing flows
    process_flows(client)

    # Cleanup
    client.close()
    logger.info("NetFlow bridge stopped")


if __name__ == '__main__':
    main()
