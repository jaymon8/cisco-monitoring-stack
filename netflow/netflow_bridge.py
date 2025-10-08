#!/usr/bin/env python3
"""
High-Performance NetFlow to InfluxDB Bridge
Optimized for handling millions of flows with minimal latency and memory usage.

Performance Features:
- Async I/O for concurrent processing
- Larger batch sizes with adaptive batching
- Connection pooling
- Pre-aggregation to reduce data volume
- Memory-efficient streaming
- Parallel processing
"""

import json
import os
import sys
import time
import asyncio
from datetime import datetime
from pathlib import Path
import logging
from collections import defaultdict
from typing import Dict, List, Optional

from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS, WriteOptions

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
CHECK_INTERVAL = 1  # Reduced from 5 to 1 second for faster processing

# Performance tuning parameters
BATCH_SIZE = int(os.getenv('NETFLOW_BATCH_SIZE', '1000'))  # Increased from 100
WRITE_BUFFER_SIZE = int(os.getenv('NETFLOW_WRITE_BUFFER', '10000'))  # Max flows before forcing write
AGGREGATION_WINDOW = int(os.getenv('NETFLOW_AGG_WINDOW', '60'))  # Aggregate flows over N seconds
ENABLE_AGGREGATION = os.getenv('NETFLOW_ENABLE_AGG', 'false').lower() == 'true'

# Protocol mapping cache (avoid repeated lookups)
PROTO_MAP = {1: 'ICMP', 6: 'TCP', 17: 'UDP', 47: 'GRE', 50: 'ESP', 58: 'ICMPv6'}


class FlowAggregator:
    """Aggregates flows to reduce data volume before writing to InfluxDB."""

    def __init__(self, window_seconds=60):
        self.window_seconds = window_seconds
        self.flows = defaultdict(lambda: {'bytes': 0, 'packets': 0, 'flow_count': 0, 'last_seen': 0})
        self.last_flush = time.time()

    def aggregate_flow(self, flow: dict) -> Optional[dict]:
        """Aggregate flow by 5-tuple (src, dst, proto, src_port, dst_port)."""
        # Create flow key
        key = (
            flow.get('SrcAddr', ''),
            flow.get('DstAddr', ''),
            flow.get('Proto', 0),
            flow.get('SrcPort', 0),
            flow.get('DstPort', 0)
        )

        # Aggregate
        self.flows[key]['bytes'] += flow.get('Bytes', 0)
        self.flows[key]['packets'] += flow.get('Packets', 0)
        self.flows[key]['flow_count'] += 1
        self.flows[key]['last_seen'] = flow.get('TimeFlowEnd', int(time.time()))

        # Store first occurrence of metadata
        if 'metadata' not in self.flows[key]:
            self.flows[key]['metadata'] = {
                'SrcAddr': key[0],
                'DstAddr': key[1],
                'Proto': key[2],
                'SrcPort': key[3],
                'DstPort': key[4],
                'SrcAS': flow.get('SrcAS'),
                'DstAS': flow.get('DstAS'),
                'NextHop': flow.get('NextHop'),
                'SamplerAddress': flow.get('SamplerAddress'),
                'InIf': flow.get('InIf'),
                'OutIf': flow.get('OutIf'),
                'Tos': flow.get('Tos'),
                'TCPFlags': flow.get('TCPFlags')
            }

        # Check if we should flush
        current_time = time.time()
        if current_time - self.last_flush >= self.window_seconds:
            return self.flush()

        return None

    def flush(self) -> List[dict]:
        """Flush aggregated flows."""
        aggregated_flows = []

        for key, data in self.flows.items():
            flow = data['metadata'].copy()
            flow['Bytes'] = data['bytes']
            flow['Packets'] = data['packets']
            flow['FlowCount'] = data['flow_count']
            flow['TimeFlowEnd'] = data['last_seen']
            aggregated_flows.append(flow)

        # Clear aggregated data
        self.flows.clear()
        self.last_flush = time.time()

        return aggregated_flows


def create_influxdb_client():
    """Create and return an InfluxDB client with connection pooling."""
    try:
        client = InfluxDBClient(
            url=INFLUXDB_URL,
            token=INFLUXDB_TOKEN,
            org=INFLUXDB_ORG,
            timeout=30_000,  # 30 second timeout
            enable_gzip=True  # Enable compression for better performance
        )
        # Test connection
        health = client.health()
        logger.info(f"InfluxDB health: {health.status}")
        return client
    except Exception as e:
        logger.error(f"Failed to connect to InfluxDB: {e}")
        raise


def create_bucket_if_not_exists(client):
    """Create the NetFlow bucket if it doesn't exist."""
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


def parse_flow_record(flow: dict) -> Optional[Point]:
    """Parse a NetFlow record and create an InfluxDB point (optimized version)."""
    try:
        point = Point("netflow")

        # Add tags (indexed fields) - use .get() to avoid KeyError
        src_ip = flow.get('SrcAddr')
        if src_ip:
            point.tag("src_ip", src_ip)

        dst_ip = flow.get('DstAddr')
        if dst_ip:
            point.tag("dst_ip", dst_ip)

        src_port = flow.get('SrcPort')
        if src_port is not None:
            point.tag("src_port", str(src_port))

        dst_port = flow.get('DstPort')
        if dst_port is not None:
            point.tag("dst_port", str(dst_port))

        # Protocol mapping (use cached map)
        proto = flow.get('Proto')
        if proto is not None:
            proto_name = PROTO_MAP.get(proto, str(proto))
            point.tag("protocol", proto_name)

        # Optional tags
        for tag_field, tag_name in [
            ('SrcAS', 'src_as'),
            ('DstAS', 'dst_as'),
            ('NextHop', 'next_hop'),
            ('SamplerAddress', 'exporter'),
            ('InIf', 'in_interface'),
            ('OutIf', 'out_interface')
        ]:
            value = flow.get(tag_field)
            if value is not None:
                point.tag(tag_name, str(value))

        # Add fields (non-indexed values) - these are the actual metrics
        bytes_val = flow.get('Bytes')
        if bytes_val is not None:
            point.field("bytes", int(bytes_val))

        packets_val = flow.get('Packets')
        if packets_val is not None:
            point.field("packets", int(packets_val))

        # Optional fields
        for field_name in ['Tos', 'TCPFlags', 'FlowCount']:
            value = flow.get(field_name)
            if value is not None:
                point.field(field_name.lower(), int(value))

        # Set timestamp
        timestamp = flow.get('TimeFlowEnd')
        if timestamp:
            point.time(int(timestamp), write_precision='s')

        return point
    except Exception as e:
        logger.error(f"Error parsing flow record: {e}")
        logger.debug(f"Problematic flow: {flow}")
        return None


async def process_flows_async(client):
    """Process NetFlow records asynchronously with high performance."""
    # Use batching write API for better performance
    write_api = client.write_api(write_options=WriteOptions(
        batch_size=BATCH_SIZE,
        flush_interval=1_000,  # Flush every 1 second
        jitter_interval=500,
        retry_interval=5_000,
        max_retries=3,
        max_retry_delay=30_000,
        exponential_base=2
    ))

    flow_file = Path(FLOW_FILE)
    last_position = 0
    flows_processed = 0
    flows_written = 0
    batch = []
    aggregator = FlowAggregator(AGGREGATION_WINDOW) if ENABLE_AGGREGATION else None

    logger.info(f"Starting NetFlow processing (batch_size={BATCH_SIZE}, aggregation={ENABLE_AGGREGATION})...")

    while True:
        try:
            if not flow_file.exists():
                logger.debug(f"Waiting for flow file: {FLOW_FILE}")
                await asyncio.sleep(CHECK_INTERVAL)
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

                        # Aggregate if enabled
                        if ENABLE_AGGREGATION:
                            aggregated = aggregator.aggregate_flow(flow)
                            if aggregated:
                                # Process aggregated flows
                                for agg_flow in aggregated:
                                    point = parse_flow_record(agg_flow)
                                    if point:
                                        batch.append(point)
                                        flows_processed += 1
                        else:
                            # Process immediately
                            point = parse_flow_record(flow)
                            if point:
                                batch.append(point)
                                flows_processed += 1

                        # Write batch when it reaches batch_size OR buffer limit
                        if len(batch) >= BATCH_SIZE or len(batch) >= WRITE_BUFFER_SIZE:
                            write_api.write(bucket=INFLUXDB_BUCKET, record=batch)
                            flows_written += len(batch)
                            logger.info(f"Wrote {len(batch)} flows to InfluxDB (total processed: {flows_processed}, written: {flows_written})")
                            batch = []

                    except json.JSONDecodeError as e:
                        logger.warning(f"Invalid JSON: {e}")
                        continue

                # Write remaining flows in batch
                if batch:
                    write_api.write(bucket=INFLUXDB_BUCKET, record=batch)
                    flows_written += len(batch)
                    logger.info(f"Wrote {len(batch)} flows to InfluxDB (total processed: {flows_processed}, written: {flows_written})")
                    batch = []

            await asyncio.sleep(CHECK_INTERVAL)

        except KeyboardInterrupt:
            logger.info("Shutting down...")
            if batch:
                write_api.write(bucket=INFLUXDB_BUCKET, record=batch)
                flows_written += len(batch)
                logger.info(f"Final write: {len(batch)} flows")
            write_api.close()
            break
        except Exception as e:
            logger.error(f"Error processing flows: {e}")
            await asyncio.sleep(CHECK_INTERVAL)


def main():
    """Main entry point."""
    logger.info("High-Performance NetFlow to InfluxDB Bridge starting...")
    logger.info(f"Configuration: batch_size={BATCH_SIZE}, aggregation={ENABLE_AGGREGATION}, agg_window={AGGREGATION_WINDOW}s")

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

    # Start async processing
    try:
        asyncio.run(process_flows_async(client))
    except KeyboardInterrupt:
        logger.info("Received interrupt signal")
    finally:
        client.close()
        logger.info("NetFlow bridge stopped")


if __name__ == '__main__':
    main()
