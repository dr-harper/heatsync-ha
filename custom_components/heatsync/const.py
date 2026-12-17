"""Constants for the HeatSync integration."""
from __future__ import annotations

from datetime import timedelta

from homeassistant.const import Platform

DOMAIN = "heatsync"

# /api/live poll. The device's own dashboard polls every ~3 s; 5 s keeps
# HA responsive without loading the device's WiFi or the NASA bus.
UPDATE_INTERVAL = timedelta(seconds=5)

# Slower cadences for endpoints whose values move slowly, piggy-backed on
# whichever /api/live poll crosses the threshold.
DIAGNOSE_INTERVAL_SEC = 30
EXTRAS_INTERVAL_SEC = 60
DAILY_INTERVAL_SEC = 3600

# The device answers in well under 100 ms on a LAN; anything slower means
# it is busy, and a missed poll is better than a blocked coordinator.
HTTP_TIMEOUT_SEC = 4

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.WATER_HEATER,
]
