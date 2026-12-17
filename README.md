<p align="center">
  <img src="custom_components/heatsync/brand/icon@2x.png" width="96" height="96" alt="">
</p>

<h1 align="center">HeatSync for Home Assistant</h1>

<p align="center">
  Your Samsung heat pump in Home Assistant: heating, hot water, energy, cost and carbon.<br>
  Local, no cloud and no MQTT broker.
</p>

<p align="center">
  <a href="https://github.com/dr-harper/heatsync-ha/releases/latest"><img src="https://img.shields.io/github/v/release/dr-harper/heatsync-ha" alt="Latest release"></a>
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-custom-41BDF5" alt="HACS custom repository"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2025.2%2B-18BCF2" alt="Home Assistant 2025.2 or newer">
  <a href="https://github.com/dr-harper/heatsync-ha/actions/workflows/hassfest.yml"><img src="https://github.com/dr-harper/heatsync-ha/actions/workflows/hassfest.yml/badge.svg" alt="Validate"></a>
  <a href="https://github.com/dr-harper/heatsync-ha/actions/workflows/ci.yml"><img src="https://github.com/dr-harper/heatsync-ha/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#set-up">Set up</a> ·
  <a href="#what-you-get">Entities</a> ·
  <a href="#energy-dashboard">Energy dashboard</a> ·
  <a href="#automation-ideas">Automations</a> ·
  <a href="#troubleshooting">Troubleshooting</a>
</p>

---

[HeatSync](https://heatsync.dev) is a small ESP32 board that connects to the F1/F2 wires your Samsung heat pump's wired remote already uses. This integration talks to it over your local network and puts the heat pump into Home Assistant as one device: a thermostat, a hot-water tank, about 50 sensors, and controls for boost, quiet mode and away.

**You need** a HeatSync device on your network ([build and flash one](https://heatsync.dev/install/)) and Home Assistant 2025.2 or newer.

## Install

### With HACS (recommended)

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=dr-harper&repository=heatsync-ha&category=integration)

Or by hand:

1. In HACS, open the **⋮** menu → **Custom repositories**.
2. Add `https://github.com/dr-harper/heatsync-ha` with the type **Integration**.
3. Find **HeatSync** in HACS, select **Download**, then restart Home Assistant.

### Manually

Copy `custom_components/heatsync` from the [latest release](https://github.com/dr-harper/heatsync-ha/releases/latest) into your Home Assistant `config/custom_components/` folder and restart.

## Set up

1. **Get an API token.** On the HeatSync dashboard, go to **Settings → Home Assistant → API token** and select **Generate**. Copy it.
2. **Add the integration.** Home Assistant usually finds the device by itself and shows it under **Settings → Devices & services → Discovered**. If not:

   [![Open your Home Assistant instance and start setting up HeatSync.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=heatsync)

   Enter the device's address (`heatsync.local` or its IP) and paste the token.
3. **To control the heat pump** as well as watch it, turn on **Settings → Device → Allow bus writes** on the HeatSync dashboard. HeatSync starts read-only, so you can check the readings look right before letting anything change the heat pump.

**If the device's address changes**, open the HeatSync integration, choose **⋮ → Reconfigure** and enter the new one. **If you regenerate the token**, Home Assistant asks for the new one; nothing needs removing.

## What you get

Everything sits on one device called **HeatSync**. The entity IDs below assume you keep that name. Entities marked *off* are disabled by default; turn them on from the device page if you want them.

### Controls

| Entity | What it does |
|---|---|
| `climate.heatsync_heat_pump` | Space-heating mode (heat, cool, auto, off), room target and current room temperature |
| `water_heater.heatsync_hot_water` | Hot water on or off, tank target, and Samsung's own modes: Eco, Standard, Power, Force |
| `number.heatsync_water_law_offset` | Shifts the weather-compensation curve by up to ±5 °C |
| `switch.heatsync_quiet_mode` | Caps the compressor's speed for less noise, at some cost to output |
| `switch.heatsync_away` | Drops the heating target by the setback set on the device, and puts it back afterwards |
| `button.heatsync_heating_boost` | Raises the heating target by 1 °C for an hour |
| `button.heatsync_hot_water_boost` | Raises the tank target by 5 °C for an hour |

Not every Samsung unit accepts every hot-water mode. If a mode doesn't take, the heat pump stays on its previous one.

### Running state

| Entity | Shows |
|---|---|
| `binary_sensor.heatsync_compressor` | Compressor running |
| `binary_sensor.heatsync_water_pump` | Circulation pump running |
| `binary_sensor.heatsync_fault` | A fault is active. The `code` and `description` attributes say which, in plain English |
| `sensor.heatsync_error_code` | The Samsung error code, `0` when healthy |

### Readings

| Indoor unit | Outdoor unit |
|---|---|
| Tank temp, Flow actual, Flow target, Water inlet | Outdoor temp |
| Water-law target, Water-law offset | Power (W), Energy (kWh), Current, Voltage |
| Flow rate, Thermal power, Pump PWM, Humidity | Compressor freq, Fan RPM, Cycles per hour |
| Eva in, Eva out | Discharge, Suction, High sat and Low sat temps |
| EEV (indoor) *off* | Compressor freq target *off*, EEV (outdoor) *off* |

### Energy, cost and carbon

Worked out on the device from its own meter, your tariff and the National Grid carbon forecast. Today's figures reset at midnight.

| Entity | Shows |
|---|---|
| `sensor.heatsync_energy_today` | Electricity used today (kWh) |
| `sensor.heatsync_energy_today_heating`, `_hot_water`, `_defrost`, `_standby` *off* | Today's electricity split by what the heat pump was doing |
| `sensor.heatsync_cost_today` | Today's running cost (£) |
| `sensor.heatsync_tariff_rate` | Current price per kWh (£) |
| `sensor.heatsync_tariff_bucket` | `peak` or `offPeak` |
| `sensor.heatsync_carbon_intensity` | Grid carbon intensity now (gCO₂/kWh), with your region as an attribute |
| `sensor.heatsync_cop_yesterday` | Yesterday's whole-day efficiency (heat out ÷ electricity in) |
| Energy yesterday, Energy yesterday (thermal), Outdoor temp yesterday (avg) *off* | Yesterday's totals |

### Device health

Chip temperature, WiFi signal (%), free memory and uptime, plus WiFi RSSI and largest memory block *off*. These sit under **Diagnostic** on the device page.

## Energy dashboard

Under **Settings → Dashboards → Energy → Individual devices**, add `sensor.heatsync_energy_today` to see the heat pump's own electricity use next to the rest of your home. To show its running cost there too, use `sensor.heatsync_cost_today`.

## Automation ideas

**Tell me about a fault, in words:**

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.heatsync_fault
    to: "on"
actions:
  - action: notify.notify
    data:
      title: Heat pump fault
      message: >-
        {{ state_attr('binary_sensor.heatsync_fault', 'code') }}:
        {{ state_attr('binary_sensor.heatsync_fault', 'description') }}
```

**Top up the tank when grid electricity is cleanest:**

```yaml
triggers:
  - trigger: numeric_state
    entity_id: sensor.heatsync_carbon_intensity
    below: 80
conditions:
  - condition: numeric_state
    entity_id: water_heater.heatsync_hot_water
    attribute: current_temperature
    below: 45
actions:
  - action: button.press
    target:
      entity_id: button.heatsync_hot_water_boost
```

HeatSync can also schedule hot water by tariff, carbon or outdoor temperature on its own; see the [scheduling guide](https://heatsync.dev/dhw-schedule/).

## This integration or MQTT?

HeatSync can also publish to Home Assistant over MQTT. Both give you the same heat pump; **use one, not both**, or you'll get every entity twice.

| | This integration | MQTT |
|---|---|---|
| Needs | Nothing beyond Home Assistant | An MQTT broker, such as the Mosquitto add-on |
| Set-up | Install, paste a token | Enter broker details on the device |
| Updates | Every 5 seconds | As the bus changes, under a second |
| Energy, cost, carbon and yesterday sensors | Yes | No |

If you already run a broker and want sub-second updates, MQTT is a good choice. Otherwise, use this.

## Troubleshooting

**"The device refused the command: bus writes disabled".** Turn on **Settings → Device → Allow bus writes** on the HeatSync dashboard.

**Not discovered.** Discovery uses mDNS, which often doesn't cross VLANs or guest networks. Add the integration by hand with the device's IP address.

**Everything shows Unavailable.** Home Assistant can't reach the device. Check it is powered and on WiFi; if its address changed, use **Reconfigure**.

**Some sensors show Unknown.** Not every Samsung model reports every value. Cost and carbon need a tariff and region set on the device.

**Filing a bug.** On the HeatSync device page, select **⋮ → Download diagnostics** and attach the file to an [issue](https://github.com/dr-harper/heatsync-ha/issues). The token, addresses, WiFi network name, MAC address and postcode are removed from it.

## Removing

Delete the HeatSync entry under **Settings → Devices & services**, then remove HeatSync in HACS and restart.

## Development

```bash
uv venv -p 3.13 .venv
uv pip install -p .venv/bin/python pytest-homeassistant-custom-component pytest-cov ruff mypy
.venv/bin/pytest          # fails below 95 % coverage
.venv/bin/ruff check custom_components tests
.venv/bin/mypy custom_components
```

The tests run against a mocked HeatSync device, so no hardware is needed. CI also runs hassfest and the HACS validator. Changes are listed in the [changelog](CHANGELOG.md).

## Licence

MIT. The heat pump side is the [HeatSync firmware](https://github.com/dr-harper/heatsync).
