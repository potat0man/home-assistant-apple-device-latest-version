# Apple Device Latest Version for Home Assistant

Adds a sensor with the newest software version Apple offers for a given device model: iOS, iPadOS, watchOS, tvOS, visionOS, macOS or HomePod software. Use it to get a notification when an update for your device comes out.

It reads Apple's public version feed and needs no account. It doesn't know which version your device is running, only which one is available.

<img width="431" height="560" alt="Latest version sensor for an Apple Watch, with its build, posting date and supported devices" src="https://github.com/user-attachments/assets/c41a01a5-bfb6-4186-9cf4-a6e64e384439" />

## Install

Requires Home Assistant 2025.10.3 or newer.

Marketplace (HACS on versions before 2026.11) → three dots → Custom repositories → `potat0man/home-assistant-apple-device-latest-version`, category Integration → install → restart.

Manual: download `apple_device_latest_version.zip` from the [latest release](https://github.com/potat0man/home-assistant-apple-device-latest-version/releases/latest), unzip it into `config/custom_components/apple_device_latest_version/`, restart.

## Add a device

Settings → Devices & services → Add integration → **Apple Device Latest Version**.

1. Choose the device type, for example iPhone.
2. Choose the model, for example "iPhone 13 mini (iPhone14,4)", and name the sensor.

Repeat for each model you want to track. If yours isn't listed, type its identifier, for example `iPhone14,4`.

**Macs** are listed under **Other**, because Apple's feed has only their board IDs, such as `J614sAP`. Identifiers like `Mac16,8` don't work for them. To find the board ID, open your Mac on [AppleDB](https://appledb.dev) and look for "Board".

## Sensor

The entity is named after the device, for example `sensor.latest_version_iphone`. Its state is the version number, such as `27.3.1`.

| Attribute | Example | |
| --- | --- | --- |
| `product_version` | `27.3.1` | Same as the state |
| `build` | `24C101` | Build number |
| `posting_date` | `2026-12-21` | Date in Apple's feed. Apple sometimes changes it for an existing version. |
| `device_model` | `iPhone14,4` | The model you chose |
| `supported_devices` | `iPhone14,4`, … | All models that get this release. Not saved in history. |

## Example: notify about a new version

```yaml
alias: Apple update available
triggers:
  - trigger: state
    entity_id:
      - sensor.latest_version_iphone
      - sensor.latest_version_apple_watch
    not_from: [unknown, unavailable]
    not_to: [unknown, unavailable]
conditions:
  - condition: template
    value_template: "{{ version(trigger.to_state.state) > version(trigger.from_state.state) }}"
actions:
  - action: notify.notify
    data:
      title: Apple update available
      message: "{{ trigger.to_state.name }}: {{ trigger.to_state.state }}"
mode: queued
```

## How it works

- The feed is checked every 10 minutes, with one download shared by all devices.
- If the feed is unreachable, the last known version is kept for up to 24 hours. After that the sensor becomes unavailable.
- Around a release, the feed can briefly go back to the previous version. A lower version is only shown once it has been seen for about an hour.
- If Apple offers several versions for a device, the highest one is shown.
- If the feed has nothing for a model, the state is unknown.

## Development

Apple's feed has no marketing names, so they come from a table generated from [AppleDB](https://github.com/littlebyteorg/appledb) (MIT). Models missing from the table show up by identifier only. To refresh it:

```bash
git clone --depth 1 https://github.com/littlebyteorg/appledb /tmp/appledb
python3 scripts/generate_device_names.py /tmp/appledb
```

To release, run the Release workflow with a version in the form `YYYY.MM.DD.HHMM`. It updates `manifest.json`, builds the ZIP and publishes the GitHub release.

## License

[MIT](LICENSE)
