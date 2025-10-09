"""
Shared utilities for Cisco Catalyst SD-WAN data collection.
Provides common functionality for API calls, error handling, and data fetching.

Note: Uses Cisco Catalyst SD-WAN Manager API.
Variable names use 'vmanage' for backward compatibility.
"""
import asyncio
import aiohttp
import logging
from typing import List, Dict, Tuple, Optional, Any
from vmanage_auth import VManageAuth

logger = logging.getLogger(__name__)

class VManageAPIError(Exception):
    """Custom exception for Catalyst SD-WAN Manager API errors."""
    pass

class DeviceFetcher:
    """Handles fetching device data from Catalyst SD-WAN Manager API with error handling and retries."""

    MAX_RETRIES = 3
    RETRY_DELAY = 2  # seconds
    TIMEOUT = 30  # seconds

    def __init__(self, vmanage: Dict[str, str], connector_limit: int = 10):
        """
        Initialize DeviceFetcher with Catalyst SD-WAN Manager credentials.

        Args:
            vmanage: Dictionary with host, port, username, password
            connector_limit: Maximum number of concurrent connections (for reference only)
        """
        self.vmanage = vmanage
        self.base_url = f'https://{vmanage["host"]}:{vmanage["port"]}/dataservice'

    async def fetch(
        self,
        session: aiohttp.ClientSession,
        url: str,
        headers: Dict[str, str],
        retry_count: int = 0
    ) -> Optional[Dict[str, Any]]:
        """
        Make GET request with error handling and retries.

        Args:
            session: aiohttp ClientSession
            url: Full URL to fetch
            headers: Request headers
            retry_count: Current retry attempt

        Returns:
            JSON response or None on failure
        """
        try:
            # Extract Cookie from headers to pass separately (don't modify original)
            headers_copy = headers.copy()
            cookie_header = headers_copy.pop('Cookie', None)
            cookies = {}
            if cookie_header:
                # Parse the cookie string (format: "JSESSIONID=...")
                for cookie_part in cookie_header.split(';'):
                    if '=' in cookie_part:
                        name, value = cookie_part.strip().split('=', 1)
                        cookies[name] = value

            timeout = aiohttp.ClientTimeout(total=self.TIMEOUT)
            async with session.get(url, headers=headers_copy, cookies=cookies, ssl=False, timeout=timeout) as response:
                # Check HTTP status code
                if response.status == 200:
                    return await response.json()
                elif response.status in [503, 504]:  # Service unavailable or gateway timeout
                    if retry_count < self.MAX_RETRIES:
                        logger.warning(
                            f"Transient error {response.status} for {url}. "
                            f"Retry {retry_count + 1}/{self.MAX_RETRIES} in {self.RETRY_DELAY}s"
                        )
                        await asyncio.sleep(self.RETRY_DELAY)
                        return await self.fetch(session, url, headers, retry_count + 1)
                    else:
                        logger.error(f"Failed after {self.MAX_RETRIES} retries: {url} returned {response.status}")
                        return None
                else:
                    error_text = await response.text()
                    logger.error(f"API error {response.status} for {url}: {error_text}")
                    return None

        except asyncio.TimeoutError:
            if retry_count < self.MAX_RETRIES:
                logger.warning(
                    f"Timeout for {url}. Retry {retry_count + 1}/{self.MAX_RETRIES} in {self.RETRY_DELAY}s"
                )
                await asyncio.sleep(self.RETRY_DELAY)
                return await self.fetch(session, url, headers, retry_count + 1)
            else:
                logger.error(f"Timeout after {self.MAX_RETRIES} retries: {url}")
                return None

        except aiohttp.ContentTypeError as e:
            logger.error(f"Invalid JSON response from {url}: {e}")
            return None

        except Exception as e:
            logger.error(f"Unexpected error fetching {url}: {type(e).__name__}: {e}")
            import traceback
            logger.debug(f"Full traceback: {traceback.format_exc()}")
            return None

    async def get_device_list(self, headers: Dict[str, str], exclude_controllers: bool = True) -> List[str]:
        """
        Get list of all device IDs from Catalyst SD-WAN Manager.

        Args:
            headers: Authentication headers
            exclude_controllers: If True, exclude controller devices (vmanage, vbond, vsmart)

        Returns:
            List of device system IPs (edge devices only if exclude_controllers=True)
        """
        url = f'{self.base_url}/device'

        async with aiohttp.ClientSession() as session:
            response = await self.fetch(session, url, headers)

        if response and response.get('error') is None:
            devices = response.get('data', [])

            if exclude_controllers:
                # Filter out controller devices (vmanage, vbond, vsmart)
                controller_types = {'vmanage', 'vbond', 'vsmart'}
                edge_devices = [
                    item['system-ip'] for item in devices
                    if item.get('device-type', '').lower() not in controller_types
                ]
                logger.info(
                    f"Retrieved {len(edge_devices)} edge devices from Catalyst SD-WAN Manager "
                    f"(excluded {len(devices) - len(edge_devices)} controllers)"
                )
                return edge_devices
            else:
                device_ids = [item['system-ip'] for item in devices]
                logger.info(f"Retrieved {len(device_ids)} devices from Catalyst SD-WAN Manager")
                return device_ids
        else:
            error_details = response.get('error', {}).get('details', 'Unknown error') if response else 'No response'
            logger.error(f'Failed to get device list: {error_details}')
            return []

    async def get_device_data(
        self,
        device_id: str,
        api_path: str,
        headers: Dict[str, str],
        session: Optional[aiohttp.ClientSession] = None
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        """
        Get data for a specific device and API endpoint.

        Args:
            device_id: Device system IP
            api_path: API path (e.g., '/device/interface')
            headers: Authentication headers
            session: Optional aiohttp session (if not provided, creates a new one)

        Returns:
            Tuple of (device_id, response_data or None)
        """
        url = f'{self.base_url}{api_path}?deviceId={device_id}'

        if session:
            # Use provided session
            response = await self.fetch(session, url, headers)
        else:
            # Create new session
            async with aiohttp.ClientSession() as new_session:
                response = await self.fetch(new_session, url, headers)

        return device_id, response

    async def get_all_devices_data(
        self,
        device_ids: List[str],
        api_path: str,
        headers: Dict[str, str]
    ) -> List[Tuple[str, Optional[Dict[str, Any]]]]:
        """
        Get data for multiple devices concurrently with rate limiting.

        Args:
            device_ids: List of device system IPs
            api_path: API path to query
            headers: Authentication headers

        Returns:
            List of tuples (device_id, response_data or None)
        """
        # Use semaphore for rate limiting
        semaphore = asyncio.Semaphore(5)  # Max 5 concurrent requests

        async def fetch_with_limit(session, device_id):
            async with semaphore:
                return await self.get_device_data(device_id, api_path, headers, session=session)

        # Create a single shared session for all requests
        async with aiohttp.ClientSession() as session:
            tasks = [fetch_with_limit(session, device_id) for device_id in device_ids]
            results = await asyncio.gather(*tasks)

        # Log success/failure statistics
        successful = sum(1 for _, data in results if data is not None)
        logger.info(f"Retrieved data for {successful}/{len(device_ids)} devices from {api_path}")

        return results


class SharedAuthCache:
    """Cache authentication tokens to reduce API calls."""

    def __init__(self):
        self._headers = None
        self._last_auth_time = 0
        self._lock = asyncio.Lock()

    async def get_headers(self, vmanage: Dict[str, str], max_age: int = 3600) -> Dict[str, str]:
        """
        Get authentication headers, using cache if valid.

        Args:
            vmanage: Catalyst SD-WAN Manager credentials
            max_age: Maximum age of cached auth in seconds (default: 3600 = 1 hour)

        Returns:
            Authentication headers
        """
        async with self._lock:
            import time
            current_time = time.time()

            # Check if we need to re-authenticate
            if self._headers is None or (current_time - self._last_auth_time) > max_age:
                logger.info("Authenticating to Catalyst SD-WAN Manager (cache expired or empty)")
                self._headers = VManageAuth.authentication(vmanage)
                self._last_auth_time = current_time
            else:
                logger.debug("Using cached authentication")

            return self._headers


class SharedDeviceListCache:
    """Cache device list to reduce API calls."""

    def __init__(self):
        self._device_list = None
        self._last_fetch_time = 0
        self._lock = asyncio.Lock()

    async def get_device_list(
        self,
        fetcher: DeviceFetcher,
        headers: Dict[str, str],
        exclude_controllers: bool = True,
        max_age: int = 43200  # 12 hours
    ) -> List[str]:
        """
        Get device list, using cache if valid.

        Args:
            fetcher: DeviceFetcher instance
            headers: Authentication headers
            exclude_controllers: If True, exclude controller devices
            max_age: Maximum age of cached device list in seconds (default: 43200 = 12 hours)

        Returns:
            List of device system IPs
        """
        async with self._lock:
            import time
            current_time = time.time()

            # Check if we need to refresh the device list
            if self._device_list is None or (current_time - self._last_fetch_time) > max_age:
                logger.info("Fetching device list from Catalyst SD-WAN Manager (cache expired or empty)")
                self._device_list = await fetcher.get_device_list(headers, exclude_controllers)
                self._last_fetch_time = current_time
                logger.info(f"Device list cached for 12 hours ({len(self._device_list)} devices)")
            else:
                time_until_refresh = int((max_age - (current_time - self._last_fetch_time)) / 60)
                logger.info(f"Using cached device list ({len(self._device_list)} devices, refreshes in {time_until_refresh} min)")

            return self._device_list


# Global cache instances
auth_cache = SharedAuthCache()
device_list_cache = SharedDeviceListCache()
