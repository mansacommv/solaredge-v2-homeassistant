"""SolarEdge V2 integration for Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_entry_oauth2_flow

from .api import SolarEdgeClient
from .const import AUTH_METHOD_API_KEY, CONF_API_KEY, CONF_AUTH_METHOD, DOMAIN
from .coordinator import SolarEdgeSiteCoordinator
from .http import SolarEdgeCallbackView

PLATFORMS: list[Platform] = [Platform.SENSOR]

# Shared with config_flow.py so the view is registered only once.
_VIEW_REGISTERED_KEY = f"{DOMAIN}_callback_view"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the OAuth callback endpoint once."""
    if not hass.data.get(_VIEW_REGISTERED_KEY):
        hass.http.register_view(SolarEdgeCallbackView())
        hass.data[_VIEW_REGISTERED_KEY] = True
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up one site."""
    if entry.data.get(CONF_AUTH_METHOD) == AUTH_METHOD_API_KEY:
        client = SolarEdgeClient(hass, api_key=entry.data[CONF_API_KEY])
    else:
        implementation = await config_entry_oauth2_flow.async_get_config_entry_implementation(
            hass, entry
        )
        oauth_session = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation)
        client = SolarEdgeClient(hass, oauth_session=oauth_session)

    coordinator = SolarEdgeSiteCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload one site."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unloaded
