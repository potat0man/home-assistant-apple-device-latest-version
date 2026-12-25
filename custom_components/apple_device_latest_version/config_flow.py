from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
import logging
import re
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector

from .const import DOMAIN
from .device_names import DEVICE_NAMES
from .feed import AppleFeedError, async_get_feed
from .models import canonical_model

_LOGGER = logging.getLogger(__name__)

# Apple device identifiers are a family prefix followed by a major,minor
# revision: "iPhone14,4", "Watch7,1", "MacBookPro18,1".
_IDENTIFIER = re.compile(r"^([A-Za-z]+)(\d+),(\d+)$")

# The product line of a Mac, from its name: "Mac16,8" doesn't tell.
_MAC_LINE = re.compile(
    r"iMac Pro|iMac|MacBook(?: Air| Neo| Pro)?|Mac (?:Pro|Studio|mini)"
)

# Bucket for identifiers that do not follow the pattern above.
OTHER_TYPE = "other"

# Friendly names for the device families Apple currently ships. A family that
# is missing here still shows up in the picker under its raw prefix, so new
# Apple hardware needs no code change to be selectable.
DEVICE_TYPE_NAMES = {
    "AppleTV": "Apple TV",
    "AudioAccessory": "HomePod",
    "HomeAccessory": "Apple HomeView",
    "iMac": "iMac",
    "iMacPro": "iMac Pro",
    "iPad": "iPad",
    "iPhone": "iPhone",
    "iPod": "iPod touch",
    "Mac": "Mac",
    "MacBook": "MacBook",
    "MacBookAir": "MacBook Air",
    "MacBookNeo": "MacBook Neo",
    "MacBookPro": "MacBook Pro",
    "Macmini": "Mac mini",
    "MacPro": "Mac Pro",
    "MacStudio": "Mac Studio",
    "RealityDevice": "Apple Vision Pro",
    "VirtualMac": "Virtual Mac",
    "Watch": "Apple Watch",
    OTHER_TYPE: "Other",
}

# The families most people are here for, shown at the top of the picker.
# Everything else follows alphabetically.
PREFERRED_TYPE_ORDER = (
    "iPhone",
    "iPad",
    "Watch",
    "AppleTV",
    "AudioAccessory",
    "HomeAccessory",
    "RealityDevice",
)


def _device_type(model: str) -> str:
    """Return the family of a model: Watch for Watch7,1, MacBookPro for Mac16,8."""
    if line := _MAC_LINE.match(DEVICE_NAMES.get(model, "")):
        return line.group().replace(" ", "")
    match = _IDENTIFIER.match(model)
    return match.group(1) if match else OTHER_TYPE


def _device_type_name(device_type: str) -> str:
    return DEVICE_TYPE_NAMES.get(device_type, device_type)


def _model_label(model: str) -> str:
    """Label a model as "iPhone 13 mini (iPhone14,4)".

    The identifier stays visible because it is what gets stored, and because
    several models share a marketing name (the Wi-Fi and cellular iPad Pro,
    for instance). A model Apple has published but the name table does not
    know yet is shown as the bare identifier.
    """
    name = DEVICE_NAMES.get(model)
    return f"{name} ({model})" if name else model


def _model_sort_key(model: str) -> tuple[int, bool, str, int, int]:
    """Sort model identifiers so iPhone9,1 comes before iPhone14,4.

    MacBookPro18,1 comes before Mac14,5, because that name replaced it.
    """
    if match := _IDENTIFIER.match(model):
        family, major, minor = match.groups()
        return (0, family == "Mac", family, int(major), int(minor))
    return (1, False, model, 0, 0)


def _device_type_sort_key(device_type: str) -> tuple[int, str]:
    try:
        return (PREFERRED_TYPE_ORDER.index(device_type), "")
    except ValueError:
        return (len(PREFERRED_TYPE_ORDER), _device_type_name(device_type).lower())


def _group_by_device_type(models: Iterable[str]) -> dict[str, list[str]]:
    """Group model identifiers by their family."""
    grouped: dict[str, list[str]] = defaultdict(list)
    for model in models:
        grouped[_device_type(model)].append(model)

    return {
        device_type: sorted(type_models, key=_model_sort_key)
        for device_type, type_models in grouped.items()
    }


async def _async_fetch_device_types(hass: HomeAssistant) -> dict[str, list[str]]:
    """Fetch every device Apple currently publishes versions for, by family."""
    models: set[str] = set()
    for asset in await async_get_feed(hass).async_get_assets():
        models.update(map(canonical_model, asset.get("SupportedDevices", [])))

    return _group_by_device_type(models)


def _validated_input(data: dict[str, Any]) -> dict[str, str]:
    device_model = canonical_model(data["device_model"].strip())
    device_name = data["device_name"].strip()

    if not device_model:
        raise InvalidDeviceModel

    if not device_name:
        raise InvalidDeviceName

    return {"device_model": device_model, "device_name": device_name}


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._models_by_type: dict[str, list[str]] = {}
        self._device_type: str = ""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick which kind of Apple device to track."""
        if not self._models_by_type:
            try:
                self._models_by_type = await _async_fetch_device_types(self.hass)
            except AppleFeedError as err:
                _LOGGER.warning(
                    "Could not fetch Apple's device list (%s); "
                    "falling back to entering a model identifier by hand",
                    err,
                )
                return await self.async_step_manual()

        if not self._models_by_type:
            return await self.async_step_manual()

        if user_input is not None:
            self._device_type = user_input["device_type"]
            return await self.async_step_model()

        options = [
            selector.SelectOptionDict(
                value=device_type, label=_device_type_name(device_type)
            )
            for device_type in sorted(self._models_by_type, key=_device_type_sort_key)
        ]

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required("device_type"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=options,
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def async_step_model(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the exact model within the chosen device type."""
        errors: dict[str, str] = {}

        if user_input is not None:
            if (entry := await self._async_create_entry(user_input, errors)) is not None:
                return entry

        device_type_name = _device_type_name(self._device_type)

        return self.async_show_form(
            step_id="model",
            data_schema=vol.Schema(
                {
                    vol.Required("device_model"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[
                                selector.SelectOptionDict(
                                    value=model, label=_model_label(model)
                                )
                                for model in self._models_by_type.get(
                                    self._device_type, []
                                )
                            ],
                            mode=selector.SelectSelectorMode.DROPDOWN,
                            custom_value=True,
                        )
                    ),
                    vol.Required("device_name", default=device_type_name): str,
                }
            ),
            errors=errors,
            description_placeholders={"device_type": device_type_name},
        )

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Enter a model identifier by hand when Apple's list is unreachable."""
        errors: dict[str, str] = {}

        if user_input is not None:
            if (entry := await self._async_create_entry(user_input, errors)) is not None:
                return entry

        return self.async_show_form(
            step_id="manual",
            data_schema=vol.Schema(
                {
                    vol.Required("device_model"): str,
                    vol.Required("device_name"): str,
                }
            ),
            errors=errors,
        )

    async def _async_create_entry(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> ConfigFlowResult | None:
        """Create the entry, or fill in errors and return None."""
        known = {
            model.lower(): model
            for models in self._models_by_type.values()
            for model in models
        }
        try:
            info = _validated_input(user_input)
            if known:
                if (model := known.get(info["device_model"].lower())) is None:
                    raise UnknownDeviceModel
                info["device_model"] = model
        except InvalidDeviceModel:
            errors["device_model"] = "invalid_device_model"
        except UnknownDeviceModel:
            errors["device_model"] = "unknown_device_model"
        except InvalidDeviceName:
            errors["device_name"] = "invalid_device_name"
        except Exception:  # pylint: disable=broad-except
            _LOGGER.exception("Unexpected exception")
            errors["base"] = "unknown"
        else:
            await self.async_set_unique_id(info["device_model"])
            self._abort_if_unique_id_configured()
            # Macs added before their identifier worked are stored by board ID.
            if any(
                canonical_model(entry.data["device_model"]) == info["device_model"]
                for entry in self._async_current_entries()
            ):
                return self.async_abort(reason="already_configured")
            return self.async_create_entry(title=info["device_name"], data=info)

        return None


class InvalidDeviceModel(HomeAssistantError):
    """Error to indicate invalid device model."""


class UnknownDeviceModel(HomeAssistantError):
    """Error to indicate a device model that Apple's feed doesn't have."""


class InvalidDeviceName(HomeAssistantError):
    """Error to indicate invalid device name."""
