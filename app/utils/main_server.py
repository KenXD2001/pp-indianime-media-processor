import httpx
import logging
from ..config import settings

logger = logging.getLogger(__name__)


class MainServerClient:
    def __init__(self):
        self.base_url = settings.MAIN_SERVER_URL
        self.api_key = settings.MAIN_SERVER_API_KEY

    async def update_episode_status(
        self,
        episode_id: str,
        status: str,
        assets: dict | None = None,
    ) -> bool:
        try:
            async with httpx.AsyncClient() as client:
                response = await client.put(
                    f"{self.base_url}/api/v1/episodes/{episode_id}/status",
                    json={
                        "processingStatus": status,
                        "assets": assets,
                    },
                    headers=self._get_headers(),
                )
                response.raise_for_status()
                logger.info(f"Updated episode {episode_id} status to {status}")
                return True
        except Exception as e:
            logger.error(f"Failed to update episode status: {e}")
            return False

    def _get_headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        return headers


main_server_client = MainServerClient()
