"""Safe diagnostics without secrets, account IDs or backup names."""
from .const import DOMAIN


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data
    data = coordinator.data or {}
    return {
        "integration": DOMAIN,
        "last_update_success": coordinator.last_update_success,
        "summary": data.get("summary", {}),
        "billing_enabled": data.get("billing") is not None,
    }
