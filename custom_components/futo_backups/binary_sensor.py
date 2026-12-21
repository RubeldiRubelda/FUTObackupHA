"""Read-only flags for backup health and schedule state."""
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass, BinarySensorEntity, BinarySensorEntityDescription,
)

from .entity import FutoEntity, discover_entities


def binary(key, name, **kwargs):
    return BinarySensorEntityDescription(key=key, translation_key=key, name=name, **kwargs)


DESCRIPTIONS = {
    "repositories": (
        binary("problem", "Backup problem", device_class=BinarySensorDeviceClass.PROBLEM),
        binary("overdue", "Backup overdue", device_class=BinarySensorDeviceClass.PROBLEM),
        binary("paused", "Schedule paused"),
        binary("worm", "Write-once protection"),
    ),
    "billing": (
        binary("billing_started", "Billing started"),
        binary("over_quota", "Storage allowance exceeded", device_class=BinarySensorDeviceClass.PROBLEM),
    ),
}


class FutoBinarySensor(FutoEntity, BinarySensorEntity):
    @property
    def is_on(self):
        return self.values.get(self.entity_description.key)


async def async_setup_entry(hass, entry, async_add_entities):
    discover_entities(entry, async_add_entities, DESCRIPTIONS, FutoBinarySensor)
