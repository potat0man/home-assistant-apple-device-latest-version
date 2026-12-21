"""Access to Apple's version feed, shared by every configured device."""

from __future__ import annotations

import asyncio
import pathlib
import ssl
import time
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN

API_URL = "https://gdmf.apple.com/v2/pmv"

# Devices refresh within seconds of each other, so one download serves them all.
CACHE_SECONDS = 60


class AppleFeedError(Exception):
    """The feed could not be fetched or understood."""


def _create_ssl_context() -> ssl.SSLContext:
    """Trust Apple's own root, which signs this host but is in no public store."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(
        cafile=pathlib.Path(__file__).parent / "apple_root_ca.pem"
    )
    return context


class AppleFeed:
    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._lock = asyncio.Lock()
        self._ssl_context: ssl.SSLContext | None = None
        self._assets: list[dict[str, Any]] = []
        self._fetched_at: float | None = None

    async def async_get_assets(self) -> list[dict[str, Any]]:
        """Return every release Apple currently offers, for all devices."""
        async with self._lock:
            if (
                self._fetched_at is None
                or time.monotonic() - self._fetched_at >= CACHE_SECONDS
            ):
                self._assets = await self._async_fetch()
                self._fetched_at = time.monotonic()
            return self._assets

    async def _async_fetch(self) -> list[dict[str, Any]]:
        if self._ssl_context is None:
            self._ssl_context = await self._hass.async_add_executor_job(
                _create_ssl_context
            )
        session = async_get_clientsession(self._hass)

        try:
            async with asyncio.timeout(10):
                async with session.get(API_URL, ssl=self._ssl_context) as response:
                    response.raise_for_status()
                    data = await response.json(content_type=None)
        except asyncio.TimeoutError as err:
            raise AppleFeedError("Timed out talking to Apple's version feed") from err
        except aiohttp.ClientError as err:
            raise AppleFeedError(f"Error talking to Apple's version feed: {err}") from err
        except ValueError as err:
            raise AppleFeedError(
                f"Apple's version feed was not valid JSON: {err}"
            ) from err

        asset_sets = data.get("PublicAssetSets") if isinstance(data, dict) else None
        if not isinstance(asset_sets, dict):
            raise AppleFeedError("Apple's version feed had an unexpected format")

        # Apple groups assets loosely: watchOS and tvOS releases are filed under
        # the "iOS" key rather than keys of their own, so all lists are merged.
        return [
            asset
            for asset_list in asset_sets.values()
            if isinstance(asset_list, list)
            for asset in asset_list
        ]


@callback
def async_get_feed(hass: HomeAssistant) -> AppleFeed:
    return hass.data.setdefault(DOMAIN, AppleFeed(hass))
