"""Tests of the config flow."""

from __future__ import annotations

import pytest

from custom_components.apple_device_latest_version.const import DOMAIN
from custom_components.apple_device_latest_version.feed import API_URL
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import FEED, device


def _options(result, field: str) -> dict[str, str]:
    """Return the choices of a dropdown as {value: label}."""
    selector = result["data_schema"].schema[field]
    return {option["value"]: option["label"] for option in selector.config["options"]}


async def _start(hass: HomeAssistant, device_type: str | None = None):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    if device_type:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device_type": device_type}
        )
    return result


async def test_types_and_models(hass: HomeAssistant, aioclient_mock) -> None:
    """Everything in the feed can be picked by name, Macs included."""
    aioclient_mock.get(API_URL, json=FEED)
    result = await _start(hass)
    assert _options(result, "device_type") == {
        "iPhone": "iPhone",
        "iPad": "iPad",
        "Watch": "Apple Watch",
        "MacBookAir": "MacBook Air",
        "MacBookPro": "MacBook Pro",
        "other": "Other",
        "VirtualMac": "Virtual Mac",
    }
    result = await _start(hass, "MacBookPro")
    assert list(_options(result, "device_model").items()) == [
        ("MacBookPro16,1", "MacBook Pro (16-inch, 2019) (MacBookPro16,1)"),
        ("Mac16,8", "MacBook Pro (14-inch, M4 Pro, Nov 2024) (Mac16,8)"),
    ]
    result = await _start(hass, "iPhone")
    assert list(_options(result, "device_model")) == ["iPhone9,1", "iPhone14,4"]


@pytest.mark.parametrize(
    ("typed", "stored"),
    [("iPhone14,4", "iPhone14,4"), (" iphone14,4 ", "iPhone14,4"), ("J614sAP", "Mac16,8")],
)
async def test_create(hass: HomeAssistant, aioclient_mock, typed, stored) -> None:
    """A model can be picked or typed."""
    aioclient_mock.get(API_URL, json=FEED)
    result = await _start(hass, "iPhone")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_model": typed, "device_name": " Phone "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Phone"
    assert result["data"] == {"device_model": stored, "device_name": "Phone"}


async def test_errors(hass: HomeAssistant, aioclient_mock) -> None:
    """A typo is reported, instead of making a sensor that stays unknown."""
    aioclient_mock.get(API_URL, json=FEED)
    result = await _start(hass, "iPhone")
    for user_input, errors in (
        ({"device_model": "iPhone14.4", "device_name": "x"}, {"device_model": "unknown_device_model"}),
        ({"device_model": " ", "device_name": "x"}, {"device_model": "invalid_device_model"}),
        ({"device_model": "iPhone14,4", "device_name": " "}, {"device_name": "invalid_device_name"}),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], user_input)
        assert result["errors"] == errors


@pytest.mark.parametrize("existing", ["Mac16,8", "J614sAP"])
async def test_duplicate(hass: HomeAssistant, aioclient_mock, existing) -> None:
    """The same Mac can't be added twice, also if it was added by board ID."""
    aioclient_mock.get(API_URL, json=FEED)
    device(existing).add_to_hass(hass)
    result = await _start(hass, "MacBookPro")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_model": "Mac16,8", "device_name": "Mac"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_feed_down(hass: HomeAssistant, aioclient_mock) -> None:
    """Without the feed, any identifier can be typed."""
    aioclient_mock.get(API_URL, status=503)
    result = await _start(hass)
    assert result["step_id"] == "manual"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_model": "iPhone14,4", "device_name": "Phone"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
