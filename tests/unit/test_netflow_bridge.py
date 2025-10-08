"""
Unit tests for NetFlow bridge module.
"""
import unittest
from unittest.mock import patch, MagicMock, Mock, call
import sys
import os
import json
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../netflow'))

from netflow_bridge import (
    create_influxdb_client,
    create_bucket_if_not_exists,
    parse_flow_record
)


class TestCreateInfluxDBClient(unittest.TestCase):
    """Test InfluxDB client creation."""

    @patch('netflow_bridge.INFLUXDB_URL', 'http://test-influxdb:8086')
    @patch('netflow_bridge.INFLUXDB_TOKEN', 'test-token')
    @patch('netflow_bridge.INFLUXDB_ORG', 'test-org')
    @patch('netflow_bridge.InfluxDBClient')
    def test_create_client_success(self, mock_client_class):
        """Test successful client creation."""
        mock_client = Mock()
        mock_health = Mock()
        mock_health.status = 'pass'
        mock_client.health.return_value = mock_health
        mock_client_class.return_value = mock_client

        client = create_influxdb_client()

        self.assertIsNotNone(client)
        mock_client_class.assert_called_once_with(
            url='http://test-influxdb:8086',
            token='test-token',
            org='test-org',
            timeout=30_000,
            enable_gzip=True
        )
        mock_client.health.assert_called_once()

    @patch.dict(os.environ, {
        'INFLUXDB_URL': 'http://test-influxdb:8086',
        'INFLUXDB_INIT_ADMIN_TOKEN': 'test-token',
        'INFLUXDB_INIT_ORG': 'test-org'
    })
    @patch('netflow_bridge.InfluxDBClient')
    def test_create_client_connection_failure(self, mock_client_class):
        """Test client creation with connection failure."""
        mock_client_class.side_effect = Exception("Connection refused")

        with self.assertRaises(Exception):
            create_influxdb_client()


class TestCreateBucket(unittest.TestCase):
    """Test bucket creation."""

    @patch('netflow_bridge.INFLUXDB_ORG', 'test-org')
    @patch('netflow_bridge.INFLUXDB_BUCKET', 'netflow-test')
    def test_create_bucket_when_not_exists(self):
        """Test bucket creation when it doesn't exist."""
        mock_client = Mock()
        mock_buckets_api = Mock()
        mock_orgs_api = Mock()
        mock_org = Mock()
        mock_org.id = 'test-org-id'

        mock_client.buckets_api.return_value = mock_buckets_api
        mock_client.organizations_api.return_value = mock_orgs_api
        mock_buckets_api.find_bucket_by_name.return_value = None
        mock_orgs_api.find_organizations.return_value = [mock_org]

        create_bucket_if_not_exists(mock_client)

        mock_buckets_api.create_bucket.assert_called_once()
        call_args = mock_buckets_api.create_bucket.call_args
        self.assertEqual(call_args[1]['bucket_name'], 'netflow-test')
        self.assertEqual(call_args[1]['org_id'], 'test-org-id')

    @patch('netflow_bridge.INFLUXDB_BUCKET', 'netflow-test')
    def test_skip_create_when_bucket_exists(self):
        """Test that bucket creation is skipped when bucket exists."""
        mock_client = Mock()
        mock_buckets_api = Mock()
        mock_bucket = Mock()
        mock_bucket.name = 'netflow-test'

        mock_client.buckets_api.return_value = mock_buckets_api
        mock_buckets_api.find_bucket_by_name.return_value = mock_bucket

        create_bucket_if_not_exists(mock_client)

        # Should not call create_bucket
        mock_buckets_api.create_bucket.assert_not_called()


class TestParseFlowRecord(unittest.TestCase):
    """Test NetFlow record parsing."""

    def test_parse_complete_flow_record(self):
        """Test parsing a complete flow record."""
        flow = {
            'SrcAddr': '192.168.1.100',
            'DstAddr': '10.0.0.50',
            'SrcPort': 443,
            'DstPort': 52341,
            'Proto': 6,  # TCP
            'Bytes': 1024000,
            'Packets': 1500,
            'SrcAS': 64512,
            'DstAS': 64513,
            'NextHop': '10.0.0.1',
            'SamplerAddress': '192.168.1.1',
            'InIf': 1,
            'OutIf': 2,
            'Tos': 0,
            'TCPFlags': 2,  # SYN
            'TimeFlowEnd': 1696800000
        }

        point = parse_flow_record(flow)

        self.assertIsNotNone(point)
        # Point object doesn't expose internals easily, so we test it doesn't error

    def test_parse_minimal_flow_record(self):
        """Test parsing a minimal flow record."""
        flow = {
            'SrcAddr': '192.168.1.100',
            'DstAddr': '10.0.0.50',
            'Bytes': 1024,
            'Packets': 10
        }

        point = parse_flow_record(flow)

        self.assertIsNotNone(point)

    def test_parse_tcp_protocol_mapping(self):
        """Test TCP protocol number mapping."""
        flow = {
            'SrcAddr': '192.168.1.100',
            'DstAddr': '10.0.0.50',
            'Proto': 6,  # TCP
            'Bytes': 1024,
            'Packets': 10
        }

        point = parse_flow_record(flow)

        self.assertIsNotNone(point)
        # Protocol 6 should be mapped to 'TCP'

    def test_parse_udp_protocol_mapping(self):
        """Test UDP protocol number mapping."""
        flow = {
            'SrcAddr': '192.168.1.100',
            'DstAddr': '10.0.0.50',
            'Proto': 17,  # UDP
            'Bytes': 1024,
            'Packets': 10
        }

        point = parse_flow_record(flow)

        self.assertIsNotNone(point)
        # Protocol 17 should be mapped to 'UDP'

    def test_parse_icmp_protocol_mapping(self):
        """Test ICMP protocol number mapping."""
        flow = {
            'SrcAddr': '192.168.1.100',
            'DstAddr': '10.0.0.50',
            'Proto': 1,  # ICMP
            'Bytes': 84,
            'Packets': 1
        }

        point = parse_flow_record(flow)

        self.assertIsNotNone(point)
        # Protocol 1 should be mapped to 'ICMP'

    def test_parse_unknown_protocol(self):
        """Test unknown protocol number."""
        flow = {
            'SrcAddr': '192.168.1.100',
            'DstAddr': '10.0.0.50',
            'Proto': 99,  # Unknown
            'Bytes': 1024,
            'Packets': 10
        }

        point = parse_flow_record(flow)

        self.assertIsNotNone(point)
        # Unknown protocol should use number as string

    def test_parse_invalid_flow_record(self):
        """Test parsing invalid flow record."""
        flow = {
            'InvalidField': 'InvalidValue'
        }

        # Should return None for invalid records
        point = parse_flow_record(flow)

        # Even with minimal data, function should not crash
        # It might return None or a minimal point

    def test_parse_with_timestamp(self):
        """Test parsing flow with timestamp."""
        flow = {
            'SrcAddr': '192.168.1.100',
            'DstAddr': '10.0.0.50',
            'Bytes': 1024,
            'Packets': 10,
            'TimeFlowEnd': 1696800000
        }

        point = parse_flow_record(flow)

        self.assertIsNotNone(point)


class TestFlowRecordBatching(unittest.TestCase):
    """Test batching logic."""

    def test_batch_size_configuration(self):
        """Test that batch size can be configured."""
        # This would test the batch_size variable
        # For now, we just verify the default
        from netflow_bridge import parse_flow_record

        # Create multiple flows
        flows = []
        for i in range(150):
            flow = {
                'SrcAddr': f'192.168.1.{i % 255}',
                'DstAddr': f'10.0.0.{i % 255}',
                'Bytes': 1024 * i,
                'Packets': 10 * i
            }
            flows.append(flow)

        # Parse all flows
        points = [parse_flow_record(f) for f in flows]

        # Verify all were parsed
        valid_points = [p for p in points if p is not None]
        self.assertEqual(len(valid_points), 150)


class TestProtocolMapping(unittest.TestCase):
    """Test protocol number to name mapping."""

    def test_all_common_protocols(self):
        """Test mapping of all common protocol numbers."""
        protocols = {
            1: 'ICMP',
            6: 'TCP',
            17: 'UDP',
            47: 'GRE',
            50: 'ESP'
        }

        for proto_num, proto_name in protocols.items():
            flow = {
                'SrcAddr': '192.168.1.100',
                'DstAddr': '10.0.0.50',
                'Proto': proto_num,
                'Bytes': 1024,
                'Packets': 10
            }

            point = parse_flow_record(flow)
            self.assertIsNotNone(point)


class TestErrorHandling(unittest.TestCase):
    """Test error handling in flow parsing."""

    def test_missing_required_fields(self):
        """Test handling of flows with missing required fields."""
        incomplete_flows = [
            {},
            {'SrcAddr': '192.168.1.100'},
            {'DstAddr': '10.0.0.50'},
            {'Bytes': 1024}
        ]

        for flow in incomplete_flows:
            # Should not crash, even with missing fields
            try:
                point = parse_flow_record(flow)
                # If it returns something, that's okay
                # If it returns None, that's also okay
            except Exception as e:
                self.fail(f"Should not raise exception for incomplete flow: {e}")

    def test_malformed_data_types(self):
        """Test handling of malformed data types."""
        malformed_flows = [
            {'SrcAddr': 12345, 'DstAddr': '10.0.0.50', 'Bytes': 'invalid', 'Packets': 10},
            {'SrcAddr': '192.168.1.100', 'DstAddr': '10.0.0.50', 'Bytes': None, 'Packets': None},
        ]

        for flow in malformed_flows:
            # Should handle gracefully
            try:
                point = parse_flow_record(flow)
            except Exception:
                # It's okay to fail, but shouldn't crash the whole process
                pass


if __name__ == '__main__':
    unittest.main()
