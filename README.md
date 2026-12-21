Apple Device Latest Version integration for Home Assistant

Tracks the latest iOS/iPadOS/watchOS/tvOS/macOS version available for a given Apple device.

## Adding a device

1. Choose the device type — iPhone, iPad, Apple Watch, Apple TV, HomePod, Apple HomeView, Apple Vision Pro or a Mac family.
2. Choose the model by name — "iPhone 13 mini (iPhone14,4)" — then name the sensor.

Which models exist comes from Apple's own version feed, so the list stays current on its own. The model can also be typed by hand (for example `iPhone14,4`) if it is not in the list.

Apple's feed publishes only identifiers, never marketing names, so the names come from a bundled table generated from [AppleDB](https://github.com/littlebyteorg/appledb) (MIT licensed). A device newer than that table is still listed and selectable, just shown as its bare identifier. Refresh the table with:

```
git clone --depth 1 https://github.com/littlebyteorg/appledb /tmp/appledb
python3 scripts/generate_device_names.py /tmp/appledb
```

## Install

- Marketplace/HACS: add this repository as a custom repository of type Integration, install it, then restart Home Assistant.
- Manual: extract `apple_device_latest_version.zip` from the [latest release](https://github.com/potat0man/home-assistant-apple-device-latest-version/releases/latest) into `config/custom_components/apple_device_latest_version/`, then restart Home Assistant.

## Behavior

- The feed is checked every 10 minutes, with one download shared by all devices.
- If the feed is unreachable, the last known version is kept for up to 24 hours.
- Apple's feed can briefly go back to the previous version around a release. A lower version is only shown once it has been seen for about an hour.

<img width="431" height="560" alt="image" src="https://github.com/user-attachments/assets/c41a01a5-bfb6-4186-9cf4-a6e64e384439" />
