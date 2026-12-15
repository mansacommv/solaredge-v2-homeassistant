"""Config flow for SolarEdge V2.

OAuth (Site Access) is the only path: the owner signs in via SolarEdge Connect
and approves one site. SolarEdge retired API keys, so the Fleet API-key path
was removed. The callback is handled by http.py, which resumes this flow.
"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlencode

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import config_entry_oauth2_flow

from .const import AUTH_METHOD_OAUTH, CONF_AUTH_METHOD, CONF_SITE_ID, DOMAIN
from .http import SolarEdgeCallbackView

_LOGGER = logging.getLogger(__name__)

_VIEW_REGISTERED_KEY = f"{DOMAIN}_callback_view"


def _ensure_callback_view(hass) -> None:
    """Register the callback view once.

    async_setup only runs when an entry exists, so the first OAuth flow
    would otherwise have no endpoint to return to.
    """
    if hass.data.get(_VIEW_REGISTERED_KEY):
        return
    hass.http.register_view(SolarEdgeCallbackView())
    hass.data[_VIEW_REGISTERED_KEY] = True


class SolarEdgeV2ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the SolarEdge V2 config flow."""

    VERSION = 1

    def __init__(self) -> None:
        super().__init__()
        self._impl: config_entry_oauth2_flow.AbstractOAuth2Implementation | None = None
        self._oauth_token: dict[str, Any] | None = None
        self._oauth_site_id: str | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Start the OAuth sign-in directly."""
        return await self.async_step_oauth()

    async def async_step_oauth(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Start SolarEdge Connect in an external step."""
        implementations = await config_entry_oauth2_flow.async_get_implementations(
            self.hass, DOMAIN
        )
        if not implementations:
            return self.async_abort(reason="missing_credentials")
        self._impl = next(iter(implementations.values()))
        _ensure_callback_view(self.hass)

        # external_id is returned by SolarEdge on the callback; http.py uses it
        # to resume this flow.
        query = urlencode(
            {
                "client_id": self._impl.client_id,
                "external_id": self.flow_id,
            }
        )
        return self.async_external_step(
            step_id="oauth_wait", url=f"{self._impl.authorize_url}?{query}"
        )

    async def async_step_oauth_wait(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Resumed by http.py with code and site_id, or called by the frontend."""
        if user_input is None:
            # Frontend poll while the user is still at SolarEdge.
            query = urlencode({"client_id": self._impl.client_id, "external_id": self.flow_id})
            return self.async_external_step(
                step_id="oauth_wait", url=f"{self._impl.authorize_url}?{query}"
            )

        if not user_input.get("code") or not user_input.get("site_id"):
            return self.async_abort(reason="oauth_failed")

        try:
            token = await self._impl.async_resolve_external_data(
                {"code": user_input["code"]}
            )
        except Exception as err:  # noqa: BLE001 - token exchange failed
            _LOGGER.error("SolarEdge token exchange failed: %s", err)
            return self.async_abort(reason="oauth_failed")

        self._oauth_token = token
        self._oauth_site_id = str(user_input["site_id"])
        return self.async_external_step_done(next_step_id="oauth_create")

    async def async_step_oauth_create(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Create the entry for the approved site."""
        site_id = self._oauth_site_id
        await self.async_set_unique_id(f"oauth_{site_id}")
        self._abort_if_unique_id_configured()

        return self.async_create_entry(
            title=f"SolarEdge site {site_id}",
            data={
                CONF_AUTH_METHOD: AUTH_METHOD_OAUTH,
                CONF_SITE_ID: site_id,
                "auth_implementation": self._impl.domain,
                "token": self._oauth_token,
            },
        )
