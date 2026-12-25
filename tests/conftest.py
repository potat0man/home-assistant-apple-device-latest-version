"""Fixtures for the Apple Device Latest Version tests."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.apple_device_latest_version.const import DOMAIN


def release(version: str, build: str, *devices: str) -> dict[str, Any]:
    """Return a release like in Apple's feed."""
    return {
        "ProductVersion": version,
        "Build": build,
        "PostingDate": "2026-12-21",
        "SupportedDevices": list(devices),
    }


def feed(*ios: dict[str, Any]) -> dict[str, Any]:
    """Return a small version of Apple's feed."""
    return {
        "PublicAssetSets": {
            "iOS": list(ios),
            "macOS": [
                release("27.3.1", "26C91", "J614sAP", "J413AP", "VMA2MACOSAP"),
                release("26.7.5", "25G450", "J152FAP", "J614sAP"),
                release("11.7.11", "20G1443", "Mac-E1008331FDC96864", "X86LEGACYAP"),
            ],
        },
        "AssetSets": {"iOS": [release("99.0", "1A1", "iPhone14,4")]},
    }


FEED = feed(
    release("27.3.1", "24C6101", "iPhone14,4", "iPhone9,1"),
    release("27.3.1", "24C101", "iPhone14,4", "iPhone9,1"),
    release("26.7.5", "23H510", "iPhone14,4", "iPad12,1"),
    release("9.6.4", "20U100", "Watch7,1"),
)


@pytest.fixture(autouse=True)
def allow_custom_integration(enable_custom_integrations) -> None:
    """Load the integration from this repository."""


def device(model: str) -> MockConfigEntry:
    """Return an entry for a model."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Test",
        unique_id=model,
        data={"device_model": model, "device_name": "Test"},
    )
