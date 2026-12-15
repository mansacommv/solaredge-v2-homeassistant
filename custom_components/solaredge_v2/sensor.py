"""Sensors for SolarEdge V2 sites and storage devices."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_SITE_ID, CONF_SITE_NAME, DOMAIN
from .coordinator import SolarEdgeSiteCoordinator


def _energy(key: str, translation_key: str) -> SensorEntityDescription:
    # Daily totals reset at midnight, so state class TOTAL (not TOTAL_INCREASING).
    return SensorEntityDescription(
        key=key,
        translation_key=translation_key,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL,
    )


# (description, key in the parsed overview). The first two keep their "_wh"
# description keys so their unique_id and entity_id stay the same as before.
PRODUCTION = (_energy("production_wh", "production"), "production_kwh")
CONSUMPTION = (_energy("consumption_wh", "consumption"), "consumption_kwh")

# Optional: only created when the site reports a value for them.
OPTIONAL_OVERVIEW_SENSORS: tuple[tuple[SensorEntityDescription, str], ...] = (
    (_energy("production_to_grid", "production_to_grid"), "production_to_grid_kwh"),
    (
        _energy("production_to_self_consumption", "production_to_self_consumption"),
        "production_to_self_consumption_kwh",
    ),
    (_energy("production_to_storage", "production_to_storage"), "production_to_storage_kwh"),
    (_energy("consumption_from_pv", "consumption_from_pv"), "consumption_from_pv_kwh"),
    (
        _energy("consumption_from_storage", "consumption_from_storage"),
        "consumption_from_storage_kwh",
    ),
    (_energy("consumption_from_grid", "consumption_from_grid"), "consumption_from_grid_kwh"),
)

STORAGE_SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="state_of_energy",
        translation_key="battery_soc",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="charge_power",
        translation_key="battery_charge_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="discharge_power",
        translation_key="battery_discharge_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create sensors for this site."""
    coordinator: SolarEdgeSiteCoordinator = hass.data[DOMAIN][entry.entry_id]
    data = coordinator.data or {}
    overview = data.get("overview") or {}

    entities: list[SensorEntity] = [SolarEdgeOverviewSensor(coordinator, entry, *PRODUCTION)]

    # Only sensors for values the site actually reports (values are known after the first refresh).
    for description, field in (CONSUMPTION, *OPTIONAL_OVERVIEW_SENSORS):
        if overview.get(field) is not None:
            entities.append(SolarEdgeOverviewSensor(coordinator, entry, description, field))

    # Storage serials are known after the first refresh.
    for serial in data.get("storage", {}):
        for description in STORAGE_SENSORS:
            entities.append(
                SolarEdgeStorageSensor(coordinator, entry, serial, description)
            )
    async_add_entities(entities)


class _SiteEntity(CoordinatorEntity[SolarEdgeSiteCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: SolarEdgeSiteCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry.data[CONF_SITE_ID])},
            name=self._entry.data.get(CONF_SITE_NAME) or f"SolarEdge {self._entry.data[CONF_SITE_ID]}",
            manufacturer="SolarEdge",
        )


class SolarEdgeOverviewSensor(_SiteEntity):
    """Energy of today from the site overview, in kWh."""

    def __init__(
        self,
        coordinator: SolarEdgeSiteCoordinator,
        entry: ConfigEntry,
        description: SensorEntityDescription,
        field: str,
    ) -> None:
        super().__init__(coordinator, entry)
        self.entity_description = description
        self._field = field
        self._attr_unique_id = f"{entry.data[CONF_SITE_ID]}_{description.key}"

    @property
    def native_value(self) -> float | None:
        overview = (self.coordinator.data or {}).get("overview") or {}
        return overview.get(self._field)


class SolarEdgeStorageSensor(_SiteEntity):
    """One metric for one battery."""

    def __init__(
        self,
        coordinator: SolarEdgeSiteCoordinator,
        entry: ConfigEntry,
        serial: str,
        description: SensorEntityDescription,
    ) -> None:
        super().__init__(coordinator, entry)
        self._serial = serial
        self.entity_description = description
        self._attr_unique_id = f"{entry.data[CONF_SITE_ID]}_{serial}_{description.key}"
        self._attr_translation_placeholders = {"serial": serial}

    @property
    def native_value(self) -> float | None:
        storage = (self.coordinator.data or {}).get("storage", {})
        return storage.get(self._serial, {}).get(self.entity_description.key)
