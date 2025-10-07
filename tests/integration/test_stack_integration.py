"""
Integration tests for the full monitoring stack.
Tests the interaction between services and end-to-end data flow.
"""
import pytest
import requests
import time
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
def wait_for_services():
    """Wait for all services to be ready."""
    services = {
        'InfluxDB': 'http://influxdb-test:8086/health',
        'Prometheus': 'http://prometheus-test:9090/-/healthy',
        'Grafana': 'http://grafana-test:3000/api/health',
        'Mock vManage': 'https://mock-vmanage:8443/health'
    }

    max_retries = 30
    for service_name, health_url in services.items():
        for i in range(max_retries):
            try:
                verify = False if 'https' in health_url else True
                response = requests.get(health_url, timeout=2, verify=verify)
                if response.status_code == 200:
                    print(f"✓ {service_name} is ready")
                    break
            except requests.exceptions.RequestException:
                if i == max_retries - 1:
                    pytest.fail(f"{service_name} did not become ready")
                time.sleep(2)


class TestInfluxDBIntegration:
    """Test InfluxDB integration."""

    def test_influxdb_health(self):
        """Test InfluxDB health endpoint."""
        response = requests.get('http://influxdb-test:8086/health')
        assert response.status_code == 200

    def test_influxdb_ready(self):
        """Test InfluxDB ready endpoint."""
        response = requests.get('http://influxdb-test:8086/ready')
        assert response.status_code == 200

    def test_influxdb_api_accessible(self, influxdb_client):
        """Test InfluxDB API is accessible."""
        # Test that we can access the API
        buckets_api = influxdb_client.buckets_api()
        buckets = buckets_api.find_buckets()
        assert buckets is not None

    def test_influxdb_bucket_exists(self, influxdb_client):
        """Test that test bucket exists."""
        buckets_api = influxdb_client.buckets_api()
        bucket = buckets_api.find_bucket_by_name("test-bucket")
        assert bucket is not None
        assert bucket.name == "test-bucket"


class TestPrometheusIntegration:
    """Test Prometheus integration."""

    def test_prometheus_health(self):
        """Test Prometheus health endpoint."""
        response = requests.get('http://prometheus-test:9090/-/healthy')
        assert response.status_code == 200

    def test_prometheus_ready(self):
        """Test Prometheus ready endpoint."""
        response = requests.get('http://prometheus-test:9090/-/ready')
        assert response.status_code == 200

    def test_prometheus_config(self):
        """Test Prometheus configuration is loaded."""
        response = requests.get('http://prometheus-test:9090/api/v1/status/config')
        assert response.status_code == 200
        data = response.json()
        assert data['status'] == 'success'

    def test_prometheus_targets(self):
        """Test Prometheus targets are configured."""
        response = requests.get('http://prometheus-test:9090/api/v1/targets')
        assert response.status_code == 200
        data = response.json()
        assert data['status'] == 'success'
        assert len(data['data']['activeTargets']) > 0


class TestGrafanaIntegration:
    """Test Grafana integration."""

    def test_grafana_health(self):
        """Test Grafana health endpoint."""
        response = requests.get('http://grafana-test:3000/api/health')
        assert response.status_code == 200
        data = response.json()
        assert data['database'] == 'ok'

    def test_grafana_login(self):
        """Test Grafana login."""
        response = requests.post(
            'http://grafana-test:3000/login',
            json={'user': 'admin', 'password': 'admin'}
        )
        assert response.status_code == 200

    def test_grafana_api_access(self):
        """Test Grafana API with authentication."""
        auth = ('admin', 'admin')
        response = requests.get(
            'http://grafana-test:3000/api/org',
            auth=auth
        )
        assert response.status_code == 200


class TestMockVManageIntegration:
    """Test mock vManage server integration."""

    def test_vmanage_health(self):
        """Test mock vManage health endpoint."""
        response = requests.get('https://mock-vmanage:8443/health', verify=False)
        assert response.status_code == 200

    def test_vmanage_authentication_flow(self):
        """Test full authentication flow with mock vManage."""
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

        # Step 1: Login
        login_response = requests.post(
            'https://mock-vmanage:8443/j_security_check',
            data={'j_username': 'testuser', 'j_password': 'testpass'},
            verify=False
        )
        assert login_response.status_code == 200
        assert 'Set-Cookie' in login_response.headers

        # Extract session cookie
        cookie_header = login_response.headers['Set-Cookie']
        session_id = cookie_header.split(';')[0]

        # Step 2: Get token
        token_response = requests.get(
            'https://mock-vmanage:8443/dataservice/client/token',
            headers={'Cookie': session_id},
            verify=False
        )
        assert token_response.status_code == 200
        token = token_response.text

        # Step 3: Get devices
        devices_response = requests.get(
            'https://mock-vmanage:8443/dataservice/device',
            headers={
                'Cookie': session_id,
                'X-XSRF-TOKEN': token
            },
            verify=False
        )
        assert devices_response.status_code == 200
        data = devices_response.json()
        assert 'data' in data
        assert len(data['data']) > 0

    def test_vmanage_device_data(self):
        """Test retrieving device data from mock vManage."""
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

        # Authenticate first
        login_response = requests.post(
            'https://mock-vmanage:8443/j_security_check',
            data={'j_username': 'testuser', 'j_password': 'testpass'},
            verify=False
        )
        session_id = login_response.headers['Set-Cookie'].split(';')[0]

        token_response = requests.get(
            'https://mock-vmanage:8443/dataservice/client/token',
            headers={'Cookie': session_id},
            verify=False
        )
        token = token_response.text

        # Get system info for a device
        system_info_response = requests.get(
            'https://mock-vmanage:8443/dataservice/device/system/info',
            params={'deviceId': '10.0.0.1'},
            headers={
                'Cookie': session_id,
                'X-XSRF-TOKEN': token
            },
            verify=False
        )
        assert system_info_response.status_code == 200
        data = system_info_response.json()
        assert data['data'][0]['host-name'] == 'test-device-1'


class TestEndToEndDataFlow:
    """Test end-to-end data flow through the stack."""

    def test_data_collection_to_influxdb(self, influxdb_client, wait_for_services):
        """Test that data can be written to and read from InfluxDB."""
        from influxdb_client import Point
        from influxdb_client.client.write_api import SYNCHRONOUS

        # Write test data
        write_api = influxdb_client.write_api(write_options=SYNCHRONOUS)
        point = Point("test_measurement") \
            .tag("test_tag", "test_value") \
            .field("test_field", 123.45)

        write_api.write(bucket="test-bucket", org="test-org", record=point)

        # Wait for data to be written
        time.sleep(2)

        # Read data back
        query_api = influxdb_client.query_api()
        query = 'from(bucket:"test-bucket") |> range(start: -10m) |> filter(fn: (r) => r._measurement == "test_measurement")'
        tables = query_api.query(query, org="test-org")

        # Verify data exists
        assert len(tables) > 0
        assert len(tables[0].records) > 0
        assert tables[0].records[0].get_field() == "test_field"
        assert tables[0].records[0].get_value() == 123.45

    def test_prometheus_scraping(self, wait_for_services):
        """Test that Prometheus can scrape metrics."""
        # Wait a bit for Prometheus to scrape
        time.sleep(10)

        # Query Prometheus for metrics
        response = requests.get(
            'http://prometheus-test:9090/api/v1/query',
            params={'query': 'up'}
        )
        assert response.status_code == 200
        data = response.json()
        assert data['status'] == 'success'
        assert len(data['data']['result']) > 0


@pytest.mark.slow
class TestServiceResilience:
    """Test service resilience and recovery."""

    def test_services_stay_healthy(self, wait_for_services):
        """Test that services remain healthy over time."""
        for _ in range(5):
            # Check InfluxDB
            response = requests.get('http://influxdb-test:8086/health')
            assert response.status_code == 200

            # Check Prometheus
            response = requests.get('http://prometheus-test:9090/-/healthy')
            assert response.status_code == 200

            # Check Grafana
            response = requests.get('http://grafana-test:3000/api/health')
            assert response.status_code == 200

            time.sleep(2)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
