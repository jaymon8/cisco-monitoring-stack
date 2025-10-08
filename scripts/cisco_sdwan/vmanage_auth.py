"""
Shared authentication module for Cisco Catalyst SD-WAN Manager (formerly vManage) API.
Provides authentication with retry logic and error handling.

Authentication is session-based:
1. Login with username/password to get JSESSIONID cookie
2. Get XSRF token for POST operations (required for Catalyst SD-WAN 19.2+)
3. Use JSESSIONID + XSRF token for API requests
4. Session lifespan: 24 hours (inactivity timeout: 30 minutes)
5. Max concurrent sessions: 100
"""
import requests
import urllib3
import sys
import time
import os
import logging
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Load environment variables from .env file
# In Docker container, .env is in /app; in local dev, it's in project root
dotenv_path = os.path.join(os.getcwd(), '.env')
print(f"DEBUG: CWD is {os.getcwd()}")
print(f"DEBUG: Checking for .env at: {dotenv_path}")
print(f"DEBUG: File exists: {os.path.exists(dotenv_path)}")
if not os.path.exists(dotenv_path):
    # Fallback to looking in parent directories for local development
    root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    dotenv_path = os.path.join(root_dir, '.env')
    print(f"DEBUG: Fallback to: {dotenv_path}")
    print(f"DEBUG: File exists: {os.path.exists(dotenv_path)}")

result = load_dotenv(dotenv_path)
print(f"DEBUG: load_dotenv returned: {result}")
print(f"DEBUG: VMANAGE_HOST from env: {repr(os.getenv('VMANAGE_HOST'))}")
print(f"DEBUG: VMANAGE_PORT from env: {repr(os.getenv('VMANAGE_PORT'))}")

# SSL Verification Configuration
# WARNING: Disabling SSL verification is insecure and should only be used
# with self-signed certificates in controlled environments
VERIFY_SSL = os.getenv('VMANAGE_VERIFY_SSL', 'false').lower() == 'true'

if not VERIFY_SSL:
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    logger.warning(
        "SSL certificate verification is DISABLED for Catalyst SD-WAN Manager. "
        "This is insecure and should only be used with self-signed certificates. "
        "Set VMANAGE_VERIFY_SSL=true in .env to enable verification."
    )


def get_vmanage_credentials():
    """Load Catalyst SD-WAN Manager credentials from environment variables."""
    vmanage = {
        "host": os.getenv("VMANAGE_HOST"),
        "port": os.getenv("VMANAGE_PORT"),
        "username": os.getenv("VMANAGE_USERNAME"),
        "password": os.getenv("VMANAGE_PASSWORD")
    }

    # Validate all credentials are present
    missing = [k for k, v in vmanage.items() if not v]
    if missing:
        error_msg = f"Missing Catalyst SD-WAN Manager credentials: {', '.join(missing)}"
        logger.error(error_msg)
        raise ValueError(error_msg)

    logger.debug(f"Loaded credentials for host: {vmanage['host']}")
    return vmanage


class VManageAuth:
    """Handles authentication to Cisco Catalyst SD-WAN Manager API with retry logic."""

    MAX_RETRIES = 2  # Number of retries after initial attempt (3 total attempts)
    RETRY_DELAY = 2  # seconds

    @staticmethod
    def get_jsessionid(vmanage, retry_count=0):
        """
        Get JSESSIONID cookie from Catalyst SD-WAN Manager.

        POST /j_security_check with x-www-form-urlencoded credentials.
        Response contains JSESSIONID cookie if successful.

        Args:
            vmanage: Dictionary with host, port, username, password
            retry_count: Current retry attempt number

        Returns:
            JSESSIONID cookie string

        Raises:
            SystemExit: If authentication fails after max retries
        """
        base_url = f'https://{vmanage["host"]}:{vmanage["port"]}'
        api = "/j_security_check"

        payload = {
            "j_username": vmanage["username"],
            "j_password": vmanage["password"]
        }

        try:
            response = requests.post(
                url=base_url + api,
                data=payload,
                verify=VERIFY_SSL,
                timeout=10
            )

            if response.status_code == 200:
                cookies = response.headers.get("Set-Cookie")
                if cookies:
                    jsessionid = cookies.split(";")[0]
                    logger.info(f"Successfully authenticated to Catalyst SD-WAN Manager at {vmanage['host']}")
                    return jsessionid
                else:
                    raise Exception("No Set-Cookie header in response")
            else:
                raise Exception(f"HTTP {response.status_code}: {response.text}")

        except Exception as e:
            if retry_count < VManageAuth.MAX_RETRIES:
                logger.warning(f"Login attempt {retry_count + 1} failed: {e}. Retrying in {VManageAuth.RETRY_DELAY}s...")
                time.sleep(VManageAuth.RETRY_DELAY)
                return VManageAuth.get_jsessionid(vmanage, retry_count + 1)
            else:
                logger.error(f"Login failed after {retry_count + 1} attempts: {e}")
                sys.exit(1)

    @staticmethod
    def get_token(vmanage, jsessionid, retry_count=0):
        """
        Get XSRF prevention token from Catalyst SD-WAN Manager.

        GET /dataservice/client/token with JSESSIONID cookie.
        Required for POST operations (Catalyst SD-WAN 19.2+).

        Args:
            vmanage: Dictionary with host, port, username, password
            jsessionid: JSESSIONID cookie from login
            retry_count: Current retry attempt number

        Returns:
            XSRF token string or None
        """
        headers = {'Cookie': jsessionid}
        base_url = f'https://{vmanage["host"]}:{vmanage["port"]}'
        api = "/dataservice/client/token"

        try:
            response = requests.get(
                url=base_url + api,
                headers=headers,
                verify=VERIFY_SSL,
                timeout=10
            )

            if response.status_code == 200:
                logger.debug("Successfully retrieved authentication token")
                return response.text
            else:
                raise Exception(f"HTTP {response.status_code}: {response.text}")

        except Exception as e:
            if retry_count < VManageAuth.MAX_RETRIES:
                logger.warning(f"Token retrieval attempt {retry_count + 1} failed: {e}. Retrying in {VManageAuth.RETRY_DELAY}s...")
                time.sleep(VManageAuth.RETRY_DELAY)
                return VManageAuth.get_token(vmanage, jsessionid, retry_count + 1)
            else:
                logger.error(f"Token retrieval failed after {retry_count + 1} attempts: {e}")
                return None

    @classmethod
    def authentication(cls, vmanage):
        """
        Authenticate to Catalyst SD-WAN Manager and return headers for API requests.

        Performs two-step authentication:
        1. Get JSESSIONID cookie via POST /j_security_check
        2. Get XSRF token via GET /dataservice/client/token

        Args:
            vmanage: Dictionary with host, port, username, password

        Returns:
            Dictionary with authentication headers (Cookie + X-XSRF-TOKEN)
        """
        jsessionid = cls.get_jsessionid(vmanage)
        token = cls.get_token(vmanage, jsessionid)

        if not token:
            logger.error("Failed to obtain authentication token")
            sys.exit(1)

        logger.info("Catalyst SD-WAN Manager authentication successful")

        header = {
            'Content-Type': "application/json",
            'Cookie': jsessionid,
            'X-XSRF-TOKEN': token
        }

        return header

    @staticmethod
    def logout(vmanage, jsessionid):
        """
        Logout from Catalyst SD-WAN Manager and destroy session.

        POST /logout?nocache= with JSESSIONID cookie.
        Good security practice and releases session resources.

        Args:
            vmanage: Dictionary with host, port, username, password
            jsessionid: JSESSIONID cookie from login
        """
        headers = {'Cookie': jsessionid}
        base_url = f'https://{vmanage["host"]}:{vmanage["port"]}'
        api = "/logout?nocache="

        try:
            response = requests.get(
                url=base_url + api,
                headers=headers,
                verify=VERIFY_SSL,
                timeout=10
            )

            expected_location = f'https://{vmanage["host"]}/welcome.html?nocache='
            if response.status_code == 302 and response.headers.get('Location') == expected_location:
                logger.info("Logout successful")
            else:
                logger.warning("Logout failed")
        except Exception as e:
            logger.error(f"Logout error: {e}")
