"""Tests of the sensor."""

from __future__ import annotations

from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.apple_device_latest_version.feed import API_URL
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .conftest import FEED, device, feed, release

SENSOR = "sensor.latest_version_test"


async def _setup(hass: HomeAssistant, model: str):
    entry = device(model)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _poll(hass: HomeAssistant, freezer, minutes: int = 10) -> str:
    freezer.tick(timedelta(minutes=minutes, seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    return hass.states.get(SENSOR).state


async def test_newest_release(hass: HomeAssistant, aioclient_mock) -> None:
    """The highest version is shown, with its real build."""
    aioclient_mock.get(API_URL, json=FEED)
    await _setup(hass, "iPhone14,4")
    state = hass.states.get(SENSOR)
    assert state.state == "27.3.1"
    assert state.attributes["build"] == "24C101"
    assert state.attributes["posting_date"] == "2026-12-21"
    assert state.attributes["device_model"] == "iPhone14,4"
    assert state.attributes["supported_devices"] == ["iPhone14,4", "iPhone9,1"]


@pytest.mark.parametrize(
    ("model", "version"),
    [
        ("Mac16,8", "27.3.1"),
        ("J614sAP", "27.3.1"),  # The board of the same Mac.
        # A Mac with a T2 chip has two boards, and new releases only list one.
        ("MacBookPro16,1", "26.7.5"),
        ("Mac-E1008331FDC96864", "26.7.5"),
        ("J152FAP", "26.7.5"),
        ("X86LEGACYAP", "11.7.11"),  # Not in the table.
        ("iPhone1,1", "unknown"),
    ],
)
async def test_models(hass: HomeAssistant, aioclient_mock, model, version) -> None:
    """Macs are found by identifier and by board ID."""
    aioclient_mock.get(API_URL, json=FEED)
    await _setup(hass, model)
    assert hass.states.get(SENSOR).state == version


async def test_feed_down_at_start(hass: HomeAssistant, aioclient_mock) -> None:
    """Setup is tried again later."""
    aioclient_mock.get(API_URL, status=503)
    entry = await _setup(hass, "iPhone14,4")
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_outage(hass: HomeAssistant, aioclient_mock, freezer) -> None:
    """The last version is kept for a day."""
    aioclient_mock.get(API_URL, json=FEED)
    await _setup(hass, "iPhone14,4")
    aioclient_mock.clear_requests()
    aioclient_mock.get(API_URL, text="not json")
    assert await _poll(hass, freezer) == "27.3.1"
    assert await _poll(hass, freezer, 60 * 24) == "unavailable"


async def test_lower_version_has_to_last(hass: HomeAssistant, aioclient_mock, freezer) -> None:
    """The feed going back for a moment is ignored, a withdrawn release is not."""
    aioclient_mock.get(API_URL, json=FEED)
    await _setup(hass, "iPhone14,4")
    aioclient_mock.clear_requests()
    aioclient_mock.get(API_URL, json=feed(release("27.3", "24C90", "iPhone14,4")))
    for _ in range(5):
        assert await _poll(hass, freezer) == "27.3.1"
    assert await _poll(hass, freezer) == "27.3"


async def test_one_download_for_all(hass: HomeAssistant, aioclient_mock) -> None:
    """Devices share the download."""
    aioclient_mock.get(API_URL, json=FEED)
    await _setup(hass, "iPhone14,4")
    await _setup(hass, "Watch7,1")
    assert aioclient_mock.call_count == 1
