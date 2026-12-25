from __future__ import annotations

from datetime import datetime, timedelta
import logging
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .feed import AppleFeedError, async_get_feed
from .models import canonical_model

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(minutes=10)

# How long the last known version stays valid while the feed is unreachable.
MAX_OUTAGE = timedelta(hours=24)

# Around a release the feed can briefly go back to the previous version. A lower
# version is only believed once this many polls in a row agree on it.
LOWER_VERSION_POLLS = 6

_BUILD = re.compile(r"^(\d+[A-Z])(\d+)")


def _version_key(version: str | None) -> tuple[int, ...]:
    """Compare versions numerically, so 26.6 beats 9.6.4."""
    return tuple(int(part) for part in re.findall(r"\d+", version or ""))


def _build_key(build: str | None) -> tuple[str, int]:
    match = _BUILD.match(build or "")
    return (match.group(1), int(match.group(2))) if match else ("", 0)


def _latest_release(assets: list[dict[str, Any]], model: str) -> dict[str, Any]:
    """Return the newest release offered to a model, or {} if there is none.

    Apple offers several release trains at once and may date them identically,
    so the highest version number wins and PostingDate only breaks ties.
    """
    wanted = canonical_model(model)
    matches = [
        asset
        for asset in assets
        if any(canonical_model(d) == wanted for d in asset.get("SupportedDevices", []))
    ]
    builds = {_build_key(a.get("Build")) for a in matches}

    def sort_key(asset: dict[str, Any]) -> tuple[Any, ...]:
        prefix, number = _build_key(asset.get("Build"))
        return (
            _version_key(asset.get("ProductVersion")),
            # Most releases are listed twice, as 24C101 and 24C6101. The real
            # build is the one without 6000 added.
            (prefix, number - 6000) not in builds,
            asset.get("PostingDate") or "",
            (prefix, number),
        )

    return max(matches, key=sort_key, default={})


class AppleVersionCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.device_model: str = entry.data["device_model"]
        self._last_success: datetime | None = None
        self._lower_polls = 0
        self._warned_missing = False
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"Apple Version {self.device_model}",
            update_interval=SCAN_INTERVAL,
        )

    async def _async_update_data(self) -> dict[str, Any]:
        now = dt_util.utcnow()
        try:
            assets = await async_get_feed(self.hass).async_get_assets()
        except AppleFeedError as err:
            if self._last_success and now - self._last_success < MAX_OUTAGE:
                _LOGGER.debug("Keeping the last known version: %s", err)
                return self.data
            raise UpdateFailed(str(err)) from err
        self._last_success = now

        latest = _latest_release(assets, self.device_model)
        version = latest.get("ProductVersion")

        if self.data and _version_key(version) < _version_key(self.data["version"]):
            self._lower_polls += 1
            if self._lower_polls < LOWER_VERSION_POLLS:
                return self.data
        self._lower_polls = 0

        if not latest and not self._warned_missing:
            _LOGGER.warning("No versions found for device model: %s", self.device_model)
        self._warned_missing = not latest

        return {
            "version": version,
            "build": latest.get("Build"),
            "posting_date": latest.get("PostingDate"),
            "supported_devices": latest.get("SupportedDevices", []),
        }
