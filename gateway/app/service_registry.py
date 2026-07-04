# gateway/app/service_registry.py
from typing import Optional

import httpx


class ServiceRegistry:
    """Dynamic service registry for routing requests to microservices."""
    def __init__(self):
        self._services: dict[str, str] = {}

    def register(self, name: str, url: str) -> None:
        self._services[name] = url.rstrip("/")

    def unregister(self, name: str) -> None:
        self._services.pop(name, None)

    def get_url(self, name: str) -> Optional[str]:
        return self._services.get(name)

    def list_services(self) -> dict[str, str]:
        return dict(self._services)

    async def health_check(self, name: str) -> bool:
        url = self._services.get(name)
        if not url:
            return False
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(f"{url}/health")
                return resp.status_code == 200
        except Exception:
            return False


registry = ServiceRegistry()
