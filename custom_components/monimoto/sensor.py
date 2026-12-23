from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import MonimotoEntity
from .models import MonimotoDevice, coordinates, gps_fix_time


@dataclass(frozen=True, kw_only=True)
class MonimotoSensorDescription(SensorEntityDescription):
    value_fn: Callable[[MonimotoDevice], object]


SENSORS: tuple[MonimotoSensorDescription, ...] = (
    MonimotoSensorDescription(
        key="battery_percentage",
        translation_key="battery_percentage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.battery_percentage,
    ),
    MonimotoSensorDescription(
        key="key_battery",
        translation_key="key_battery",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.key_battery,
    ),
    MonimotoSensorDescription(
        key="temperature",
        translation_key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.temperature,
    ),
    MonimotoSensorDescription(
        key="sim_status",
        translation_key="sim_status",
        icon="mdi:sim",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.sim_status_label,
    ),
    MonimotoSensorDescription(
        key="firmware",
        translation_key="firmware",
        icon="mdi:chip",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.fw_version,
    ),
    MonimotoSensorDescription(
        key="device_status",
        translation_key="device_status",
        icon="mdi:shield-lock",
        value_fn=lambda d: d.device_status_label,
    ),
    MonimotoSensorDescription(
        key="last_message",
        translation_key="last_message",
        icon="mdi:message-text",
        value_fn=lambda d: d.last_report.message_text if d.last_report else None,
    ),
    MonimotoSensorDescription(
        key="last_report_time",
        translation_key="last_report_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.last_report.timestamp if d.last_report else None,
    ),
    MonimotoSensorDescription(
        key="last_known_location_updated_at",
        translation_key="last_known_location_updated_at",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.last_known_location_updated_at,
    ),
    MonimotoSensorDescription(
        key="regular_ping_interval_min",
        translation_key="regular_ping_interval_min",
        icon="mdi:timer-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.regular_ping_interval_min,
    ),
    MonimotoSensorDescription(
        key="last_cloud_poll",
        translation_key="last_cloud_poll",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.cloud_poll_at,
    ),
    MonimotoSensorDescription(
        key="gps_fix_time",
        translation_key="gps_fix_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=gps_fix_time,
    ),
    MonimotoSensorDescription(
        key="modem_firmware",
        translation_key="modem_firmware",
        icon="mdi:chip",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.modem_fw_version,
    ),
    MonimotoSensorDescription(
        key="imei",
        entity_registry_enabled_default=False,
        translation_key="imei",
        icon="mdi:barcode",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.imei,
    ),
    MonimotoSensorDescription(
        key="iccid",
        entity_registry_enabled_default=False,
        translation_key="iccid",
        icon="mdi:sim",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.iccid,
    ),
    MonimotoSensorDescription(
        key="gsm_level",
        translation_key="gsm_level",
        icon="mdi:signal",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.last_report.gsm_level if d.last_report else None,
    ),
    MonimotoSensorDescription(
        key="last_latitude",
        entity_registry_enabled_default=False,
        translation_key="last_latitude",
        icon="mdi:latitude",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: coordinates(d)[0],
    ),
    MonimotoSensorDescription(
        key="last_longitude",
        entity_registry_enabled_default=False,
        translation_key="last_longitude",
        icon="mdi:longitude",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: coordinates(d)[1],
    ),
)


class MonimotoSensor(MonimotoEntity, SensorEntity):
    entity_description: MonimotoSensorDescription

    def __init__(self, coordinator, device_id: str, description: MonimotoSensorDescription) -> None:
        super().__init__(coordinator, device_id)
        self.entity_description = description
        self._attr_unique_id = f"{self.device_slug}_{description.key}"
        self._attr_suggested_object_id = f"{self.device_slug}_{description.key}"

    @property
    def native_value(self):
        return self.entity_description.value_fn(self.device)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    entities: list[SensorEntity] = []

    for device_id in coordinator.data:
        for description in SENSORS:
            entities.append(MonimotoSensor(coordinator, device_id, description))

    async_add_entities(entities)
