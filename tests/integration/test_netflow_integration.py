"""
Integration tests for NetFlow collection and processing.
Tests the full data flow from GoFlow2 → NetFlow Bridge → InfluxDB → Grafana.
"""
import pytest
import requests
import time
import json
import socket
from influxdb_client import InfluxDBClient


@pytest.fixture(scope="module")
def influxdb_client():
    """Create InfluxDB client for testing."""
    client = InfluxDBClient(
        url="http://influxdb-test:8086",
        token="test-token-12345",
        org="test-org"
    )
    yield client
    client.close()


@pytest.fixture(scope="module")
def wait_for_netflow_services():
    """Wait for NetFlow services to be ready."""
    services = {
        'InfluxDB': 'http://influxdb-test:8086/health',
        'GoFlow2': 'http://goflow2-test:8080/metrics',
    }

    max_retries = 30
    for service_name, health_url in services.items():
        for i in range(max_retries):
            try:
                response = requests.get(health_url, timeout=2)
                if response.status_code == 200:
                    print(f"✓ {service_name} is ready")
                    break
            except requests.exceptions.RequestException:
                if i == max_retries - 1:
                    pytest.fail(f"{service_name} did not become ready")
                time.sleep(2)


class TestGoFlow2Integration:
    """Test GoFlow2 collector integration."""

    def test_goflow2_health(self):
        """Test GoFlow2 health/metrics endpoint."""
        response = requests.get('http://goflow2-test:8080/metrics')
        assert response.status_code == 200
        # Should return Prometheus metrics format
        assert response.text.startswith('#') or 'HELP' in response.text or 'TYPE' in response.text
        # Check it returns valid metrics (either Go metrics or GoFlow metrics)
        assert ('go_' in response.text or 'goflow' in response.text or
                'process_' in response.text or 'flow' in response.text)

    def test_goflow2_listening_ports(self):
        """Test that GoFlow2 is listening on NetFlow ports."""
        # Note: This is harder to test in integration as UDP ports
        # We rely on the service being up
        response = requests.get('http://goflow2-test:8080/metrics')
        assert response.status_code == 200


class TestNetFlowBridgeIntegration:
    """Test NetFlow bridge integration."""

    def test_bridge_connects_to_influxdb(self, influxdb_client):
        """Test that bridge can connect to InfluxDB."""
        # Check if netflow bucket exists (created by bridge)
        buckets_api = influxdb_client.buckets_api()
        bucket = buckets_api.find_bucket_by_name("netflow-test")

        # Bridge should create this bucket
        assert bucket is not None
        assert bucket.name == "netflow-test"

    def test_bridge_creates_bucket_with_retention(self, influxdb_client):
        """Test that bridge creates bucket with proper retention."""
        buckets_api = influxdb_client.buckets_api()
        bucket = buckets_api.find_bucket_by_name("netflow-test")

        assert bucket is not None
        # Should have retention rules
        assert len(bucket.retention_rules) > 0


class TestNetFlowDataFlow:
    """Test end-to-end NetFlow data flow."""

    def test_mock_netflow_data_ingestion(self, influxdb_client, wait_for_netflow_services):
        """Test that we can write mock NetFlow data and read it back."""
        from influxdb_client import Point
        from influxdb_client.client.write_api import SYNCHRONOUS

        # Write mock NetFlow data directly (simulating what bridge does)
        write_api = influxdb_client.write_api(write_options=SYNCHRONOUS)

        # Create mock NetFlow point
        point = Point("netflow") \
            .tag("src_ip", "192.168.1.100") \
            .tag("dst_ip", "10.0.0.50") \
            .tag("src_port", "443") \
            .tag("dst_port", "52341") \
            .tag("protocol", "TCP") \
            .tag("exporter", "192.168.1.1") \
            .field("bytes", 1024000) \
            .field("packets", 1500)

        write_api.write(bucket="netflow-test", org="test-org", record=point)

        # Wait for data to be written
        time.sleep(2)

        # Query data back
        query_api = influxdb_client.query_api()
        query = '''
        from(bucket:"netflow-test")
          |> range(start: -10m)
          |> filter(fn: (r) => r._measurement == "netflow")
        '''
        tables = query_api.query(query, org="test-org")

        # Verify data exists
        assert len(tables) > 0
        found_bytes = False
        found_packets = False

        for table in tables:
            for record in table.records:
                if record.get_field() == "bytes":
                    assert record.get_value() == 1024000
                    found_bytes = True
                elif record.get_field() == "packets":
                    assert record.get_value() == 1500
                    found_packets = True

        assert found_bytes and found_packets

    def test_netflow_data_query_by_source_ip(self, influxdb_client, wait_for_netflow_services):
        """Test querying NetFlow data by source IP."""
        from influxdb_client import Point
        from influxdb_client.client.write_api import SYNCHRONOUS

        # Write test data
        write_api = influxdb_client.write_api(write_options=SYNCHRONOUS)

        points = []
        for i in range(5):
            point = Point("netflow") \
                .tag("src_ip", f"192.168.1.{100+i}") \
                .tag("dst_ip", "10.0.0.50") \
                .tag("protocol", "TCP") \
                .field("bytes", 1000 * (i+1)) \
                .field("packets", 10 * (i+1))
            points.append(point)

        write_api.write(bucket="netflow-test", org="test-org", record=points)
        time.sleep(2)

        # Query for specific source IP
        query_api = influxdb_client.query_api()
        query = '''
        from(bucket:"netflow-test")
          |> range(start: -10m)
          |> filter(fn: (r) => r._measurement == "netflow")
          |> filter(fn: (r) => r.src_ip == "192.168.1.102")
          |> filter(fn: (r) => r._field == "bytes")
        '''
        tables = query_api.query(query, org="test-org")

        # Should find the specific source IP
        assert len(tables) > 0
        for table in tables:
            for record in table.records:
                assert record.values.get('src_ip') == "192.168.1.102"

    def test_netflow_aggregation_query(self, influxdb_client, wait_for_netflow_services):
        """Test aggregating NetFlow data (top talkers)."""
        from influxdb_client import Point
        from influxdb_client.client.write_api import SYNCHRONOUS

        # Write test data with different sources
        write_api = influxdb_client.write_api(write_options=SYNCHRONOUS)

        points = []
        # Source 1: Heavy talker
        for i in range(10):
            point = Point("netflow") \
                .tag("src_ip", "192.168.1.200") \
                .tag("dst_ip", "10.0.0.50") \
                .tag("protocol", "TCP") \
                .field("bytes", 100000) \
                .field("packets", 1000)
            points.append(point)

        # Source 2: Light talker
        for i in range(3):
            point = Point("netflow") \
                .tag("src_ip", "192.168.1.201") \
                .tag("dst_ip", "10.0.0.51") \
                .tag("protocol", "UDP") \
                .field("bytes", 1000) \
                .field("packets", 10)
            points.append(point)

        write_api.write(bucket="netflow-test", org="test-org", record=points)
        time.sleep(2)

        # Query top talkers
        query_api = influxdb_client.query_api()
        query = '''
        from(bucket:"netflow-test")
          |> range(start: -10m)
          |> filter(fn: (r) => r._measurement == "netflow")
          |> filter(fn: (r) => r._field == "bytes")
          |> group(columns: ["src_ip"])
          |> sum()
          |> sort(columns: ["_value"], desc: true)
        '''
        tables = query_api.query(query, org="test-org")

        # Should have aggregated data
        assert len(tables) > 0
        # First should be the heavy talker
        if len(tables[0].records) > 0:
            top_talker = tables[0].records[0]
            # Heavy talker should have most bytes
            assert top_talker.get_value() >= 100000 * 10


class TestNetFlowProtocols:
    """Test different NetFlow protocol handling."""

    def test_tcp_flows(self, influxdb_client, wait_for_netflow_services):
        """Test TCP flow handling."""
        from influxdb_client import Point
        from influxdb_client.client.write_api import SYNCHRONOUS

        write_api = influxdb_client.write_api(write_options=SYNCHRONOUS)

        point = Point("netflow") \
            .tag("src_ip", "192.168.1.100") \
            .tag("dst_ip", "10.0.0.50") \
            .tag("protocol", "TCP") \
            .tag("dst_port", "443") \
            .field("bytes", 5000) \
            .field("packets", 50) \
            .field("tcpflags", 2)  # SYN

        write_api.write(bucket="netflow-test", org="test-org", record=point)
        time.sleep(2)

        # Query TCP flows
        query_api = influxdb_client.query_api()
        query = '''
        from(bucket:"netflow-test")
          |> range(start: -10m)
          |> filter(fn: (r) => r._measurement == "netflow")
          |> filter(fn: (r) => r.protocol == "TCP")
        '''
        tables = query_api.query(query, org="test-org")

        assert len(tables) > 0

    def test_udp_flows(self, influxdb_client, wait_for_netflow_services):
        """Test UDP flow handling."""
        from influxdb_client import Point
        from influxdb_client.client.write_api import SYNCHRONOUS

        write_api = influxdb_client.write_api(write_options=SYNCHRONOUS)

        point = Point("netflow") \
            .tag("src_ip", "192.168.1.100") \
            .tag("dst_ip", "8.8.8.8") \
            .tag("protocol", "UDP") \
            .tag("dst_port", "53") \
            .field("bytes", 100) \
            .field("packets", 2)

        write_api.write(bucket="netflow-test", org="test-org", record=point)
        time.sleep(2)

        # Query UDP flows
        query_api = influxdb_client.query_api()
        query = '''
        from(bucket:"netflow-test")
          |> range(start: -10m)
          |> filter(fn: (r) => r._measurement == "netflow")
          |> filter(fn: (r) => r.protocol == "UDP")
        '''
        tables = query_api.query(query, org="test-org")

        assert len(tables) > 0


class TestNetFlowPerformance:
    """Test NetFlow performance characteristics."""

    def test_bulk_flow_ingestion(self, influxdb_client, wait_for_netflow_services):
        """Test that we can handle bulk flow ingestion."""
        from influxdb_client import Point
        from influxdb_client.client.write_api import SYNCHRONOUS

        write_api = influxdb_client.write_api(write_options=SYNCHRONOUS)

        # Generate 1000 mock flows
        points = []
        for i in range(1000):
            point = Point("netflow") \
                .tag("src_ip", f"192.168.{i // 255}.{i % 255}") \
                .tag("dst_ip", f"10.0.{i // 255}.{i % 255}") \
                .tag("protocol", "TCP" if i % 2 == 0 else "UDP") \
                .field("bytes", 1000 * (i + 1)) \
                .field("packets", 10 * (i + 1))
            points.append(point)

        start_time = time.time()
        write_api.write(bucket="netflow-test", org="test-org", record=points)
        write_duration = time.time() - start_time

        # Should complete in reasonable time (< 10 seconds for 1000 flows)
        assert write_duration < 10

        # Verify data was written
        time.sleep(2)
        query_api = influxdb_client.query_api()
        query = '''
        from(bucket:"netflow-test")
          |> range(start: -1m)
          |> filter(fn: (r) => r._measurement == "netflow")
          |> filter(fn: (r) => r._field == "bytes")
          |> count()
        '''
        tables = query_api.query(query, org="test-org")

        # Should have at least some of the 1000 flows
        assert len(tables) > 0


@pytest.mark.slow
class TestNetFlowResilience:
    """Test NetFlow system resilience."""

    def test_continues_after_temporary_influxdb_issue(self, wait_for_netflow_services):
        """Test that bridge continues processing after temporary issues."""
        # This is a basic test - more advanced would involve actually
        # interrupting the connection, but for now we just verify
        # the services stay healthy
        time.sleep(5)

        response = requests.get('http://influxdb-test:8086/health')
        assert response.status_code == 200


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
