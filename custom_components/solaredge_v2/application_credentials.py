"""Application credentials platform for SolarEdge V2.

Each user registers their own app in the SolarEdge developer portal and
enters the client ID and secret in Home Assistant. No secret ships with
this integration.
"""

from __future__ import annotations

import json
import time
from typing import Any

import aiohttp

from homeassistant.components.application_credentials import (
    AuthorizationServer,
    ClientCredential,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.network import get_url

from .const import AUTHORIZE_URL, TOKEN_URL
from .http import CALLBACK_PATH


class SolarEdgeOAuth2Implementation(config_entry_oauth2_flow.LocalOAuth2Implementation):
    """OAuth implementation adapted to SolarEdge.

    - Token requests are JSON, not form-encoded.
    - The redirect URI is HA's own callback at the cloud or external address,
      not the generic /auth/external/callback.
    """

    @property
    def redirect_uri(self) -> str:
        # prefer_cloud gives the Nabu Casa address, which is stable and
        # reachable from the internet. Register exactly this URL in SolarEdge.
        base = get_url(self.hass, prefer_cloud=True, allow_internal=False, allow_ip=False)
        return f"{base}{CALLBACK_PATH}"

    async def async_resolve_external_data(self, external_data: Any) -> dict[str, Any]:
        """Exchange the authorization code for tokens."""
        token = await self._token_request(
            {
                "grant_type": "authorization_code",
                "code": external_data["code"],
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "redirect_uri": self.redirect_uri,
            }
        )
        token["expires_at"] = time.time() + token.get("expires_in", 7200)
        return token

    async def _async_refresh_token(self, token: dict) -> dict:
        """Refresh the access token with a standard OAuth2 refresh request.

        The authorization-code exchange works with a JSON body, but the refresh
        was rejected with invalid_client in that form. Try the standard form
        encoded body with client credentials in the body first, then HTTP Basic
        authentication. The first format SolarEdge accepts is used.
        """
        session = async_get_clientsession(self.hass)
        base = {"grant_type": "refresh_token", "refresh_token": token["refresh_token"]}
        attempts = [
            ({**base, "client_id": self.client_id, "client_secret": self.client_secret}, None),
            (base, aiohttp.BasicAuth(self.client_id, self.client_secret)),
        ]
        last_error = "no attempt made"
        for data, auth in attempts:
            resp = await session.post(
                self.token_url,
                data=data,
                auth=auth,
                headers={"Accept": "application/json"},
                timeout=30,
            )
            body_text = await resp.text()
            if resp.status < 400:
                new_token = json.loads(body_text)
                # Keep the current refresh token if SolarEdge does not return a new one.
                new_token.setdefault("refresh_token", token["refresh_token"])
                new_token["expires_at"] = time.time() + new_token.get("expires_in", 7200)
                return {**token, **new_token}
            last_error = f"HTTP {resp.status}: {body_text[:200]}"
            if resp.status not in (400, 401):
                break
        raise config_entry_oauth2_flow.OAuth2TokenRequestError(
            f"SolarEdge token refresh failed ({last_error})"
        )

    async def _token_request(self, data: dict[str, Any]) -> dict[str, Any]:
        session = async_get_clientsession(self.hass)
        resp = await session.post(
            self.token_url,
            json=data,
            headers={"Accept": "application/json"},
            timeout=30,
        )
        body_text = await resp.text()
        if resp.status >= 400:
            raise config_entry_oauth2_flow.OAuth2TokenRequestError(
                f"SolarEdge token request failed ({resp.status}): {body_text[:200]}"
            )
        new_token = json.loads(body_text)
        # SolarEdge rotates refresh tokens; keep the old one only if none is returned.
        if "refresh_token" not in new_token and "refresh_token" in data:
            new_token["refresh_token"] = data["refresh_token"]
        if "expires_at" not in new_token and "expires_in" in new_token:
            new_token["expires_at"] = time.time() + new_token["expires_in"]
        return new_token


async def async_get_authorization_server(hass: HomeAssistant) -> AuthorizationServer:
    """Return the SolarEdge OAuth endpoints."""
    return AuthorizationServer(authorize_url=AUTHORIZE_URL, token_url=TOKEN_URL)


async def async_get_auth_implementation(
    hass: HomeAssistant, auth_domain: str, credential: ClientCredential
) -> config_entry_oauth2_flow.AbstractOAuth2Implementation:
    """Return the auth implementation for the credentials the user entered."""
    return SolarEdgeOAuth2Implementation(
        hass,
        auth_domain,
        credential.client_id,
        credential.client_secret,
        AUTHORIZE_URL,
        TOKEN_URL,
    )
