"""API client for the SolarEdge Monitoring API V2.

Supports both access types:
- Fleet Access: static key sent as the X-API-Key header.
- Site Access: OAuth bearer token sent as Authorization: Bearer.
"""

from __future__ import annotations

import logging
from typing import Any

from aiohttp import ClientError
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import BASE_URL

_LOGGER = logging.getLogger(__name__)


class SolarEdgeError(Exception):
    """Generic API error."""


class SolarEdgeAuthError(SolarEdgeError):
    """Credentials missing, invalid, or revoked."""


class SolarEdgeAccessError(SolarEdgeError):
    """Credentials valid, but the scope or tier does not allow this call."""


class SolarEdgeRateLimitError(SolarEdgeError):
    """Calls-per-minute limit hit. Retry after a short wait."""


class SolarEdgeCreditLimitError(SolarEdgeError):
    """Monthly credit allowance used up. Retrying will not help."""


class SolarEdgeClient:
    """Thin async client that picks the right auth header."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        api_key: str | None = None,
        oauth_session: config_entry_oauth2_flow.OAuth2Session | None = None,
    ) -> None:
        if (api_key is None) == (oauth_session is None):
            raise ValueError("Provide exactly one of api_key or oauth_session")
        self._hass = hass
        self._api_key = api_key
        self._oauth = oauth_session

    async def _auth_headers(self) -> dict[str, str]:
        if self._api_key is not None:
            return {"X-API-Key": self._api_key}
        # Refreshes the access token when it is close to expiry.
        await self._oauth.async_ensure_token_valid()
        return {"Authorization": f"Bearer {self._oauth.token['access_token']}"}

    async def get(self, path: str, params: dict[str, str] | None = None) -> Any:
        """GET a path under the V2 base URL and return the decoded JSON."""
        headers = {"Accept": "application/json", **(await self._auth_headers())}
        session = async_get_clientsession(self._hass)
        try:
            resp = await session.get(
                f"{BASE_URL}{path}", headers=headers, params=params, timeout=30
            )
        except ClientError as err:
            raise SolarEdgeError(f"Connection error: {err}") from err

        if resp.status == 200:
            return await resp.json(content_type=None)
        if resp.status == 401:
            raise SolarEdgeAuthError("Unauthorized; check key or re-authorize")
        if resp.status == 403:
            raise SolarEdgeAccessError("Forbidden for this site, scope or tier")
        if resp.status == 429:
            # Calls-per-minute limits send retry-after; the monthly credit limit does not.
            if "retry-after" in resp.headers:
                raise SolarEdgeRateLimitError("Calls-per-minute limit reached")
            raise SolarEdgeCreditLimitError("Monthly credit limit reached")
        raise SolarEdgeError(f"Unexpected HTTP {resp.status} for {path}")

    async def list_sites(self) -> list[dict[str, Any]]:
        """Return sites visible to this key or grant as a flat list of dicts with an id."""
        payload = await self.get("/sites")
        return _find_site_dicts(payload)


def _find_site_dicts(node: Any) -> list[dict[str, Any]]:
    """Find dicts that carry an 'id', wherever the API nests them.

    The exact /sites envelope is not verified here, so this walks the JSON
    rather than assuming one shape.
    """
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if "id" in node and ("name" in node or "siteName" in node):
            found.append(node)
        else:
            for value in node.values():
                found.extend(_find_site_dicts(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(_find_site_dicts(item))
    return found
