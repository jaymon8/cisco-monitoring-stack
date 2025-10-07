"""
Unit tests for vManage authentication module.
"""
import unittest
from unittest.mock import patch, MagicMock, Mock
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../scripts/cisco_sdwan'))

from vmanage_auth import VManageAuth, get_vmanage_credentials


class TestGetVManageCredentials(unittest.TestCase):
    """Test get_vmanage_credentials function."""

    @patch.dict(os.environ, {
        'VMANAGE_HOST': 'test-host.example.com',
        'VMANAGE_PORT': '443',
        'VMANAGE_USERNAME': 'testuser',
        'VMANAGE_PASSWORD': 'testpass'
    })
    def test_get_credentials_success(self):
        """Test successful credential loading."""
        with patch('vmanage_auth.load_dotenv'):
            creds = get_vmanage_credentials()

            self.assertEqual(creds['host'], 'test-host.example.com')
            self.assertEqual(creds['port'], '443')
            self.assertEqual(creds['username'], 'testuser')
            self.assertEqual(creds['password'], 'testpass')

    @patch.dict(os.environ, {
        'VMANAGE_HOST': '',
        'VMANAGE_PORT': '443',
        'VMANAGE_USERNAME': 'testuser',
        'VMANAGE_PASSWORD': 'testpass'
    })
    def test_get_credentials_missing_host(self):
        """Test error when host is missing."""
        with patch('vmanage_auth.load_dotenv'):
            with self.assertRaises(ValueError) as context:
                get_vmanage_credentials()

            self.assertIn('host', str(context.exception).lower())


class TestVManageAuth(unittest.TestCase):
    """Test VManageAuth class methods."""

    def setUp(self):
        """Set up test fixtures."""
        self.vmanage = {
            'host': 'test-vmanage.example.com',
            'port': '443',
            'username': 'testuser',
            'password': 'testpass'
        }

    @patch('vmanage_auth.requests.post')
    def test_get_jsessionid_success(self, mock_post):
        """Test successful JSESSIONID retrieval."""
        # Mock successful response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {'Set-Cookie': 'JSESSIONID=abc123; Path=/'}
        mock_post.return_value = mock_response

        result = VManageAuth.get_jsessionid(self.vmanage)

        self.assertEqual(result, 'JSESSIONID=abc123')
        mock_post.assert_called_once()

    @patch('vmanage_auth.requests.post')
    @patch('vmanage_auth.time.sleep')
    def test_get_jsessionid_retry(self, mock_sleep, mock_post):
        """Test retry logic on failure."""
        # Mock failed response
        mock_response = Mock()
        mock_response.status_code = 401
        mock_response.text = 'Unauthorized'
        mock_post.return_value = mock_response

        with self.assertRaises(SystemExit):
            VManageAuth.get_jsessionid(self.vmanage)

        # Should retry 3 times before exiting
        self.assertEqual(mock_post.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)

    @patch('vmanage_auth.requests.get')
    def test_get_token_success(self, mock_get):
        """Test successful token retrieval."""
        # Mock successful response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.text = 'test-token-xyz'
        mock_get.return_value = mock_response

        result = VManageAuth.get_token(self.vmanage, 'JSESSIONID=abc123')

        self.assertEqual(result, 'test-token-xyz')
        mock_get.assert_called_once()

    @patch('vmanage_auth.requests.get')
    @patch('vmanage_auth.time.sleep')
    def test_get_token_failure(self, mock_sleep, mock_get):
        """Test token retrieval failure."""
        # Mock failed response
        mock_response = Mock()
        mock_response.status_code = 500
        mock_response.text = 'Internal Server Error'
        mock_get.return_value = mock_response

        result = VManageAuth.get_token(self.vmanage, 'JSESSIONID=abc123')

        self.assertIsNone(result)
        self.assertEqual(mock_get.call_count, 3)

    @patch('vmanage_auth.VManageAuth.get_jsessionid')
    @patch('vmanage_auth.VManageAuth.get_token')
    def test_authentication_success(self, mock_get_token, mock_get_jsessionid):
        """Test full authentication flow."""
        mock_get_jsessionid.return_value = 'JSESSIONID=abc123'
        mock_get_token.return_value = 'test-token-xyz'

        result = VManageAuth.authentication(self.vmanage)

        self.assertIsInstance(result, dict)
        self.assertEqual(result['Cookie'], 'JSESSIONID=abc123')
        self.assertEqual(result['X-XSRF-TOKEN'], 'test-token-xyz')
        self.assertEqual(result['Content-Type'], 'application/json')

    @patch('vmanage_auth.VManageAuth.get_jsessionid')
    @patch('vmanage_auth.VManageAuth.get_token')
    def test_authentication_no_token(self, mock_get_token, mock_get_jsessionid):
        """Test authentication failure when no token."""
        mock_get_jsessionid.return_value = 'JSESSIONID=abc123'
        mock_get_token.return_value = None

        with self.assertRaises(SystemExit):
            VManageAuth.authentication(self.vmanage)

    @patch('vmanage_auth.requests.get')
    def test_logout_success(self, mock_get):
        """Test successful logout."""
        mock_response = Mock()
        mock_response.status_code = 302
        mock_response.headers = {'Location': 'https://test-vmanage.example.com/welcome.html?nocache='}
        mock_get.return_value = mock_response

        # Should not raise exception
        VManageAuth.logout(self.vmanage, 'JSESSIONID=abc123')
        mock_get.assert_called_once()


class TestVManageAuthRetryLogic(unittest.TestCase):
    """Test retry logic specifically."""

    def setUp(self):
        """Set up test fixtures."""
        self.vmanage = {
            'host': 'test-vmanage.example.com',
            'port': '443',
            'username': 'testuser',
            'password': 'testpass'
        }

    @patch('vmanage_auth.requests.post')
    @patch('vmanage_auth.time.sleep')
    def test_retry_delay_increases(self, mock_sleep, mock_post):
        """Test that retry happens with correct delays."""
        # Mock timeout error
        mock_post.side_effect = Exception("Connection timeout")

        with self.assertRaises(SystemExit):
            VManageAuth.get_jsessionid(self.vmanage)

        # Verify sleep was called with correct delay
        expected_calls = [unittest.mock.call(2), unittest.mock.call(2)]
        mock_sleep.assert_has_calls(expected_calls)

    @patch('vmanage_auth.requests.post')
    @patch('vmanage_auth.time.sleep')
    def test_eventual_success_after_retry(self, mock_sleep, mock_post):
        """Test success after initial failures."""
        # Mock failure then success
        failure_response = Mock()
        failure_response.status_code = 503
        failure_response.text = 'Service Unavailable'

        success_response = Mock()
        success_response.status_code = 200
        success_response.headers = {'Set-Cookie': 'JSESSIONID=abc123; Path=/'}

        mock_post.side_effect = [failure_response, success_response]

        result = VManageAuth.get_jsessionid(self.vmanage)

        self.assertEqual(result, 'JSESSIONID=abc123')
        self.assertEqual(mock_post.call_count, 2)
        self.assertEqual(mock_sleep.call_count, 1)


if __name__ == '__main__':
    unittest.main()
