"""Cloud polling via a shared Home Assistant coordinator."""
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from .const import CONF_API_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import FutoApi, FutoAuthError, FutoError
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


class FutoCoordinator(DataUpdateCoordinator):
    """Fetch backup state and expose unavailable entities on API failures."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, name=DOMAIN, config_entry=entry,
            update_interval=timedelta(seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
            always_update=False,
        )
        self.api = FutoApi(async_get_clientsession(hass), entry.data[CONF_API_TOKEN])
        self.account_id = entry.unique_id

    async def _async_update_data(self):
        try:
            return await self.api.snapshot(self.account_id)
        except FutoAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except FutoError as err:
            raise UpdateFailed(str(err)) from err
