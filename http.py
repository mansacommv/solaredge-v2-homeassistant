"""Callback endpoint for SolarEdge OAuth.

SolarEdge sends code, site_id and external_id to the redirect URL, but not
the 'state' parameter that Home Assistant's standard OAuth flow requires.
So the flow is completed here instead: external_id carries the config flow
ID, and the flow resumes with the code and site_id.
"""

from __future__ import annotations

import html
import logging

from aiohttp import web
from homeassistant.components.http import HomeAssistantView

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

CALLBACK_PATH = f"/api/{DOMAIN}/callback"


class SolarEdgeCallbackView(HomeAssistantView):
    """Receives the redirect from SolarEdge Connect."""

    url = CALLBACK_PATH
    name = f"api:{DOMAIN}:callback"
    # The browser comes back from SolarEdge without a Home Assistant token.
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app["hass"]
        params = request.query

        if params.get("error"):
            return _page("Autorisatie geweigerd of mislukt. Probeer het opnieuw.", 400)

        flow_id = params.get("external_id")
        code = params.get("code")
        site_id = params.get("site_id")
        if not (flow_id and code and site_id):
            return _page("Ontbrekende parameters in de terugkeer van SolarEdge.", 400)

        try:
            await hass.config_entries.flow.async_configure(
                flow_id, {"code": code, "site_id": site_id}
            )
        except Exception as err:  # noqa: BLE001 - flow may have expired
            _LOGGER.warning("SolarEdge callback could not resume flow: %s", err)
            return _page("Deze koppeling is verlopen. Start de koppeling opnieuw in Home Assistant.", 400)

        return _page(
            f"Site {html.escape(site_id)} is gekoppeld. Je mag dit venster sluiten."
        )


def _page(message: str, status: int = 200) -> web.Response:
    body = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>SolarEdge V2</title></head><body style='font-family:sans-serif;padding:2rem'>"
        f"<p>{message}</p></body></html>"
    )
    return web.Response(text=body, content_type="text/html", status=status)
