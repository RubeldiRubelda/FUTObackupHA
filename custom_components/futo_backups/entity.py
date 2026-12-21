"""Shared entity identity and dynamic discovery."""
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo, DeviceEntryType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


class FutoEntity(CoordinatorEntity):
    """A stable entity keyed by the account and cloud object ID."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, group, object_id, description):
        super().__init__(coordinator)
        self.group = group
        self.object_id = object_id
        self.entity_description = description
        account = coordinator.account_id
        key = f"{account}:{group}:{object_id}"
        account_device = (DOMAIN, f"{account}:account")
        self._attr_unique_id = f"{key}:{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={account_device if group in ("summary", "billing") else (DOMAIN, key)},
            name="FUTO Backups" if group in ("summary", "billing") else self.values.get("name", "FUTO Backup"),
            manufacturer="FUTO",
            model={"repositories": "Backup", "connections": "Connection"}.get(group, "Cloud account"),
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://backups.futo.cloud/dashboard",
            via_device=None if group in ("summary", "billing") else account_device,
        )

    @property
    def values(self):
        data = self.coordinator.data or {}
        group = data.get(self.group)
        if self.group in ("summary", "billing"):
            return group or {}
        return (group or {}).get(self.object_id, {})

    @property
    def available(self):
        return super().available and bool(self.values)


@callback
def discover_entities(entry, async_add_entities, descriptions, entity_class):
    """Add entities for new cloud repositories or connections on every update."""
    coordinator = entry.runtime_data
    known = set()

    @callback
    def add_new():
        data = coordinator.data or {}
        new = []
        for group, definitions in descriptions.items():
            collection = data.get(group)
            if collection is None:
                continue
            ids = ["account"] if group in ("summary", "billing") else collection.keys()
            for object_id in ids:
                for description in definitions:
                    key = (group, object_id, description.key)
                    if key not in known:
                        known.add(key)
                        new.append(entity_class(coordinator, group, object_id, description))
        if new:
            async_add_entities(new)

    add_new()
    entry.async_on_unload(coordinator.async_add_listener(add_new))
