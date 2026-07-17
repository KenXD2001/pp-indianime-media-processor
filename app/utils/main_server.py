import httpx
import logging
import asyncio
from typing import Optional, Dict, Any
from datetime import datetime

from app.config import settings

logger = logging.getLogger(__name__)


class MainServerClient:
    def __init__(self):
        self.base_url = settings.MAIN_SERVER_URL.rstrip("/")
        self.api_key = settings.MAIN_SERVER_API_KEY
        self._client: Optional[httpx.AsyncClient] = None
        self._retry_attempts = settings.RETRY_MAX_ATTEMPTS

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(30.0, connect=10.0),
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            )
        return self._client

    def _get_headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        return headers

    async def _request_with_retry(
        self,
        method: str,
        url: str,
        **kwargs,
    ) -> Optional[httpx.Response]:
        last_error = None

        for attempt in range(self._retry_attempts):
            try:
                client = await self._get_client()
                response = await client.request(method, url, **kwargs)

                if response.status_code < 500:
                    return response

                last_error = f"Server error: {response.status_code}"

            except httpx.TimeoutException as e:
                last_error = f"Timeout: {e}"
                logger.warning(f"Request timeout (attempt {attempt + 1}): {url}")

            except httpx.NetworkError as e:
                last_error = f"Network error: {e}"
                logger.warning(f"Network error (attempt {attempt + 1}): {e}")

            except Exception as e:
                last_error = f"Unexpected error: {e}"
                logger.error(f"Unexpected error (attempt {attempt + 1}): {e}")

            await asyncio.sleep(settings.RETRY_BASE_DELAY * (2 ** attempt))

        logger.error(f"All {self._retry_attempts} attempts failed for {url}")
        return None

    async def update_episode_status(
        self,
        episode_id: str,
        status: str,
        assets: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
    ) -> bool:
        url = f"{self.base_url}/api/v1/episodes/{episode_id}/status"

        payload = {
            "processingStatus": status,
            "assets": assets,
        }

        if error:
            payload["error"] = error

        try:
            response = await self._request_with_retry(
                "PUT",
                url,
                json=payload,
                headers=self._get_headers(),
            )

            if response and response.status_code < 400:
                logger.info(f"Updated episode {episode_id} status to {status}")
                return True

            logger.error(f"Failed to update episode {episode_id}: {response}")
            return False

        except Exception as e:
            logger.error(f"Exception updating episode {episode_id}: {e}")
            return False

    async def notify_processing_complete(
        self,
        episode_id: str,
        status: str,
        output_files: Dict[str, Any],
    ) -> bool:
        url = f"{self.base_url}/api/v1/episodes/{episode_id}/status"

        payload = {
            "processingStatus": status,
            "assets": output_files,
        }

        try:
            response = await self._request_with_retry(
                "PUT",
                url,
                json=payload,
                headers=self._get_headers(),
            )

            if response and response.status_code < 400:
                logger.info(f"Notified processing complete for {episode_id}")
                return True

            return False

        except Exception as e:
            logger.error(f"Failed to notify processing complete: {e}")
            return False

    async def close(self):
        if self._client:
            await self._client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()


main_server_client = MainServerClient()