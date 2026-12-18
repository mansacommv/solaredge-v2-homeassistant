"""Data coordinator for one SolarEdge site."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    SolarEdgeAccessError,
    SolarEdgeAuthError,
    SolarEdgeClient,
    SolarEdgeCreditLimitError,
    SolarEdgeError,
    SolarEdgeRateLimitError,
)
from .const import CONF_SITE_ID, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

# Quarter-hour resolution allows at most 12 h per request. A 2 h window is
# enough to find the latest sample even if a poll is missed.
TELEMETRY_WINDOW = timedelta(hours=2)


class SolarEdgeSiteCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls storage telemetry and the site overview for one site."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: SolarEdgeClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.data[CONF_SITE_ID]}",
            update_interval=DEFAULT_SCAN_INTERVAL,
        )
        self.client = client
        self.site_id: str = str(entry.data[CONF_SITE_ID])

    async def _async_update_data(self) -> dict[str, Any]:
        # Only the overview is polled: the battery is on the P1 meter, not on SolarEdge,
        # so the storage telemetry call returned nothing for this site and was removed.
        try:
            overview_raw = await self.client.get(f"/sites/{self.site_id}/overview")
        except config_entry_oauth2_flow.OAuth2TokenRequestError as err:
            # Token refresh rejected: ask for re-authorization instead of
            # logging an unexpected error on every poll.
            raise ConfigEntryAuthFailed(str(err)) from err
        except SolarEdgeAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except SolarEdgeAccessError as err:
            # Usually a missing scope (DEVICE_DATA) or a revoked grant.
            raise ConfigEntryAuthFailed(str(err)) from err
        except SolarEdgeRateLimitError as err:
            raise UpdateFailed(f"Rate limited, retry next cycle: {err}") from err
        except SolarEdgeCreditLimitError as err:
            raise UpdateFailed(f"Monthly credit limit reached: {err}") from err
        except SolarEdgeError as err:
            raise UpdateFailed(str(err)) from err

        return {
            "storage": {},
            "overview": parse_overview(overview_raw),
        }


def _iso_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_storage_telemetry(payload: Any) -> dict[str, dict[str, float | None]]:
    """Return the latest value per battery serial.

    Response shape (from the docs example):
      {"storage": {"<serial>": {"chargePower": {"unit": "W",
        "values": [{"timestamp": "...", "value": 3000}, ...]}, ...}}}
    """
    result: dict[str, dict[str, float | None]] = {}
    storage = payload.get("storage", {}) if isinstance(payload, dict) else {}
    for serial, metrics in storage.items():
        if not isinstance(metrics, dict):
            continue
        latest = {
            "state_of_energy": _latest_value(metrics.get("stateOfEnergy")),
            "charge_power": _latest_value(metrics.get("chargePower")),
            "discharge_power": _latest_value(metrics.get("dischargePower")),
        }
        result[str(serial)] = latest
    return result


def _latest_value(series: Any) -> float | None:
    if not isinstance(series, dict):
        return None
    values = [
        v for v in series.get("values", []) if isinstance(v, dict) and v.get("value") is not None
    ]
    if not values:
        return None
    # ISO timestamps in one response sort correctly as strings.
    latest = max(values, key=lambda v: str(v.get("timestamp", "")))
    return float(latest["value"])


# API section -> {API field: output key}. Output keys are kWh values of today.
# Verified live: production has total/toGrid/toSelfConsumption/toStorage,
# consumption has total/fromPv/fromStorage/fromGrid. Fields the site does not
# measure come back as None.
OVERVIEW_FIELDS: dict[str, dict[str, str]] = {
    "production": {
        "total": "production_kwh",
        "toGrid": "production_to_grid_kwh",
        "toSelfConsumption": "production_to_self_consumption_kwh",
        "toStorage": "production_to_storage_kwh",
    },
    "consumption": {
        "total": "consumption_kwh",
        "fromPv": "consumption_from_pv_kwh",
        "fromStorage": "consumption_from_storage_kwh",
        "fromGrid": "consumption_from_grid_kwh",
    },
}


def parse_overview(payload: Any) -> dict[str, float | None]:
    """Today's energy values in kWh from the overview response.

    The API reports Wh; values are converted here. A missing or None field stays None.
    """
    result: dict[str, float | None] = {}
    for section, fields in OVERVIEW_FIELDS.items():
        block = payload.get(section) if isinstance(payload, dict) else None
        for api_field, out_key in fields.items():
            result[out_key] = _kwh(block, api_field)
    return result


def _kwh(block: Any, api_field: str) -> float | None:
    if not isinstance(block, dict):
        return None
    value = block.get(api_field)
    if not isinstance(value, (int, float)):
        return None
    unit = str(block.get("unit", "WH")).upper()
    return float(value) / 1000 if unit == "WH" else float(value)
