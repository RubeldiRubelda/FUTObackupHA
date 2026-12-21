"""Token setup, reauthentication and polling options."""
import voluptuous as vol

from homeassistant import config_entries
from .const import CONF_API_TOKEN
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import FutoApi, FutoAuthError, FutoError
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN

TOKEN_SCHEMA = vol.Schema({
    vol.Required(CONF_API_TOKEN): selector.TextSelector(
        selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
    )
})


class FutoConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _validate(self, data, expected=None):
        api = FutoApi(async_get_clientsession(self.hass), data[CONF_API_TOKEN])
        return await api.snapshot(expected)

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            data = {CONF_API_TOKEN: user_input[CONF_API_TOKEN].strip()}
            try:
                result = await self._validate(data)
            except FutoAuthError:
                errors["base"] = "invalid_auth"
            except FutoError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(result["account"])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="FUTO Backups", data=data)
        return self.async_show_form(step_id="user", data_schema=TOKEN_SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        errors = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            data = {CONF_API_TOKEN: user_input[CONF_API_TOKEN].strip()}
            try:
                await self._validate(data, entry.unique_id)
            except FutoAuthError:
                errors["base"] = "invalid_auth"
            except FutoError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(entry, data_updates=data)
        return self.async_show_form(step_id="reauth_confirm", data_schema=TOKEN_SCHEMA, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return FutoOptionsFlow()


class FutoOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Required(CONF_SCAN_INTERVAL, default=self.config_entry.options.get(
                    CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                )): vol.All(vol.Coerce(int), vol.Range(min=60, max=3600))
            }),
        )
