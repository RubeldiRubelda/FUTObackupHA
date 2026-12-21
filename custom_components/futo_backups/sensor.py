"""Account, repository, connection and billing sensors."""
from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass,
)
from homeassistant.const import UnitOfInformation, UnitOfTime
from homeassistant.helpers.entity import EntityCategory

from .api import STATUSES
from .entity import FutoEntity, discover_entities


def sensor(key, name, **kwargs):
    return SensorEntityDescription(key=key, translation_key=key, name=name, **kwargs)


def size(key="size", name="Stored data"):
    return sensor(key, name, device_class=SensorDeviceClass.DATA_SIZE,
                  native_unit_of_measurement=UnitOfInformation.BYTES,
                  suggested_unit_of_measurement=UnitOfInformation.GIGABYTES,
                  state_class=SensorStateClass.MEASUREMENT)


def count(key, name):
    return sensor(key, name, state_class=SensorStateClass.MEASUREMENT)


def date(key, name):
    return sensor(key, name, device_class=SensorDeviceClass.TIMESTAMP)


DESCRIPTIONS = {
    "summary": (
        count("backup_count", "Backups"),
        size(),
        count("complete_count", "Successful backups"),
        count("warn_count", "Backups with warnings"),
        count("failed_count", "Failed backups"),
        count("cancelled_count", "Cancelled backups"),
        count("incomplete_count", "Incomplete backups"),
        count("never_run_count", "Never run backups"),
        count("unknown_count", "Unknown backup status"),
        count("overdue_count", "Reported overdue backups"),
        count("connection_count", "Connections"),
    ),
    "repositories": (
        sensor("status", "Backup status", device_class=SensorDeviceClass.ENUM, options=list(STATUSES)),
        size(),
        count("objects", "Stored objects"),
        date("last_start", "Last backup started"),
        date("last_finish", "Last backup finished"),
        date("last_success", "Last successful backup"),
        sensor("last_duration", "Last backup duration", device_class=SensorDeviceClass.DURATION,
               native_unit_of_measurement=UnitOfTime.SECONDS, state_class=SensorStateClass.MEASUREMENT),
        date("meter_updated", "Storage measured at"),
        date("overdue_since", "Overdue since"),
    ),
    "connections": (
        sensor("connection_type", "Connection type", entity_category=EntityCategory.DIAGNOSTIC),
        date("last_seen", "Last seen"),
        count("backup_count", "Backups"),
        size(),
        count("objects", "Stored objects"),
        size("billable_size", "Billable storage"),
    ),
    "billing": (
        size("billable_size", "Billable storage"),
        count("active_backups", "Billable backups"),
        sensor("billing_status", "Billing status"),
        date("billing_starts", "Billing starts"),
        date("period_end", "Billing period ends"),
        sensor("free_gb", "Free storage allowance", device_class=SensorDeviceClass.DATA_SIZE,
               native_unit_of_measurement=UnitOfInformation.GIGABYTES),
        sensor("estimate_minor", "Billing estimate (minor currency units)"),
    ),
}


class FutoSensor(FutoEntity, SensorEntity):
    @property
    def native_value(self):
        return self.values.get(self.entity_description.key)

    @property
    def extra_state_attributes(self):
        if self.group == "billing" and self.entity_description.key == "estimate_minor":
            return {"currency": self.values.get("estimate_currency")}
        if self.group == "repositories" and self.entity_description.key == "status":
            return {"connection_type": self.values.get("connection_type")}
        return None


async def async_setup_entry(hass, entry, async_add_entities):
    discover_entities(entry, async_add_entities, DESCRIPTIONS, FutoSensor)
