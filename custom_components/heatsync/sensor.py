"""Sensors: bus readings, device health, and the device's cost and energy totals.

Each sensor reads from one source:
  indoor / outdoor  the /api/live blob for that NASA address
  system            /api/diagnose system block (every 30 s)
  cost / carbon     /api/cost/status and /api/carbon/status (every 60 s)
  daily             /api/energy/daily, most recent complete day (hourly)
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfInformation,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

from .coordinator import HeatSyncConfigEntry, HeatSyncCoordinator
from .entity import HeatSyncEntity

PARALLEL_UPDATES = 0

Source = Literal["indoor", "outdoor", "system", "cost", "carbon", "daily"]


@dataclass(frozen=True, kw_only=True)
class HeatSyncSensorDescription(SensorEntityDescription):
    source: Source
    value_fn: Callable[[dict[str, Any]], StateType]
    attrs_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    resets_daily: bool = False


def _get(field: str) -> Callable[[dict[str, Any]], StateType]:
    return lambda data: data.get(field)


def _int(field: str) -> Callable[[dict[str, Any]], StateType]:
    def read(data: dict[str, Any]) -> int | None:
        value = data.get(field)
        return int(value) if value is not None else None

    return read


def _rounded(field: str, digits: int, scale: float = 1.0) -> Callable[[dict[str, Any]], StateType]:
    def read(data: dict[str, Any]) -> float | None:
        value = data.get(field)
        return round(float(value) / scale, digits) if value is not None else None

    return read


def _sum_kwh(peak: str, off_peak: str, legacy: str | None = None) -> Callable[[dict[str, Any]], StateType]:
    def read(data: dict[str, Any]) -> float | None:
        p, o = data.get(peak), data.get(off_peak)
        if p is None and o is None:
            value = data.get(legacy) if legacy else None
            return float(value) if value is not None else None
        return round(float(p or 0) + float(o or 0), 3)

    return read


def _wifi_quality(data: dict[str, Any]) -> int | None:
    """-50 dBm or better is 100 %, -100 dBm or worse is 0 %, linear between."""
    rssi = data.get("wifiRssi")
    if rssi is None:
        return None
    return max(0, min(100, 2 * (int(rssi) + 100)))


def _cop(day: dict[str, Any]) -> float | None:
    elec, thermal = day.get("kwhElec"), day.get("kwhThermal")
    if not elec or not thermal or float(elec) <= 0:
        return None
    return round(float(thermal) / float(elec), 2)


def _temperature(key: str, translation_key: str, source: Source) -> HeatSyncSensorDescription:
    return HeatSyncSensorDescription(
        key=key,
        translation_key=translation_key,
        source=source,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=_get(key),
    )


def _mode_energy(mode: str) -> HeatSyncSensorDescription:
    return HeatSyncSensorDescription(
        key=f"energy_today_{mode}",
        translation_key=f"energy_today_{mode}",
        source="cost",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        entity_registry_enabled_default=False,
        value_fn=_sum_kwh(f"{mode}PeakKwh", f"{mode}OffPeakKwh", f"{mode}Kwh"),
    )


SENSORS: tuple[HeatSyncSensorDescription, ...] = (
    # Indoor unit
    _temperature("evaIn", "eva_in", "indoor"),
    _temperature("evaOut", "eva_out", "indoor"),
    _temperature("tankTemp", "tank_temp", "indoor"),
    _temperature("flowActual", "flow_actual", "indoor"),
    _temperature("flowTarget", "flow_target", "indoor"),
    _temperature("waterInlet", "water_inlet", "indoor"),
    _temperature("waterLawTarget", "water_law_target", "indoor"),
    _temperature("waterLawOffset", "water_law_offset", "indoor"),
    HeatSyncSensorDescription(
        key="flowRate",
        translation_key="flow_rate",
        source="indoor",
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolumeFlowRate.LITERS_PER_MINUTE,
        suggested_display_precision=1,
        value_fn=_get("flowRate"),
    ),
    HeatSyncSensorDescription(
        key="humidity",
        translation_key="humidity",
        source="indoor",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=_get("humidity"),
    ),
    HeatSyncSensorDescription(
        key="thermalW",
        translation_key="thermal_power",
        source="indoor",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        value_fn=_get("thermalW"),
    ),
    HeatSyncSensorDescription(
        key="pumpPwm",
        translation_key="pump_pwm",
        source="indoor",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=_get("pumpPwm"),
    ),
    HeatSyncSensorDescription(
        key="eevIndoor",
        translation_key="eev_indoor",
        source="indoor",
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=_get("eevIndoor"),
    ),
    # Outdoor unit
    _temperature("outdoorTemp", "outdoor_temp", "outdoor"),
    _temperature("dischargeTemp", "discharge_temp", "outdoor"),
    _temperature("suctionTemp", "suction_temp", "outdoor"),
    _temperature("highSatTemp", "high_sat_temp", "outdoor"),
    _temperature("lowSatTemp", "low_sat_temp", "outdoor"),
    HeatSyncSensorDescription(
        key="powerW",
        translation_key="power",
        source="outdoor",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        value_fn=_get("powerW"),
    ),
    HeatSyncSensorDescription(
        key="energyKwh",
        translation_key="energy",
        source="outdoor",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        value_fn=_get("energyKwh"),
    ),
    HeatSyncSensorDescription(
        key="currentA",
        translation_key="current",
        source="outdoor",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=2,
        value_fn=_get("currentA"),
    ),
    HeatSyncSensorDescription(
        key="voltageV",
        translation_key="voltage",
        source="outdoor",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        value_fn=_get("voltageV"),
    ),
    HeatSyncSensorDescription(
        key="compFreq",
        translation_key="compressor_freq",
        source="outdoor",
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        value_fn=_get("compFreq"),
    ),
    HeatSyncSensorDescription(
        key="compFreqTarget",
        translation_key="compressor_freq_target",
        source="outdoor",
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        entity_registry_enabled_default=False,
        value_fn=_get("compFreqTarget"),
    ),
    HeatSyncSensorDescription(
        key="eevMain",
        translation_key="eev_outdoor",
        source="outdoor",
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=_get("eevMain"),
    ),
    HeatSyncSensorDescription(
        key="fanRpm",
        translation_key="fan_rpm",
        source="outdoor",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        value_fn=_get("fanRpm"),
    ),
    HeatSyncSensorDescription(
        key="cyclesPerHour",
        translation_key="cycles_per_hour",
        source="outdoor",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="/h",
        value_fn=_get("cyclesPerHour"),
    ),
    HeatSyncSensorDescription(
        key="errorCode",
        translation_key="error_code",
        source="outdoor",
        value_fn=_get("errorCode"),
        attrs_fn=lambda data: {"description": data.get("errorDescription")},
    ),
    # Device health
    HeatSyncSensorDescription(
        key="chip_temp",
        translation_key="chip_temp",
        source="system",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=_get("chipTempC"),
    ),
    HeatSyncSensorDescription(
        key="wifi_quality",
        translation_key="wifi_signal",
        source="system",
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=_wifi_quality,
    ),
    HeatSyncSensorDescription(
        key="wifi_rssi",
        translation_key="wifi_rssi",
        source="system",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        entity_registry_enabled_default=False,
        value_fn=_int("wifiRssi"),
    ),
    HeatSyncSensorDescription(
        key="heap_free",
        translation_key="heap_free",
        source="system",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.DATA_SIZE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        value_fn=_int("heapFree"),
    ),
    HeatSyncSensorDescription(
        key="heap_largest",
        translation_key="heap_largest",
        source="system",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.DATA_SIZE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        entity_registry_enabled_default=False,
        value_fn=_int("heapLargestBlock"),
    ),
    HeatSyncSensorDescription(
        key="uptime",
        translation_key="uptime",
        source="system",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        value_fn=_int("uptimeSec"),
    ),
    # Today's totals, reset by the device at midnight
    HeatSyncSensorDescription(
        key="energy_today",
        translation_key="energy_today",
        source="cost",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=_sum_kwh("peakKwh", "offPeakKwh"),
    ),
    _mode_energy("heating"),
    _mode_energy("dhw"),
    _mode_energy("defrost"),
    _mode_energy("standby"),
    HeatSyncSensorDescription(
        key="cost_today",
        translation_key="cost_today",
        source="cost",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement="GBP",
        suggested_display_precision=2,
        resets_daily=True,
        value_fn=_rounded("todayPence", 2, scale=100),
    ),
    HeatSyncSensorDescription(
        key="tariff_rate_now",
        translation_key="tariff_rate",
        source="cost",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="GBP/kWh",
        suggested_display_precision=4,
        value_fn=_rounded("rateNowPence", 4, scale=100),
    ),
    HeatSyncSensorDescription(
        key="tariff_bucket",
        translation_key="tariff_bucket",
        source="cost",
        value_fn=_get("bucket"),
    ),
    HeatSyncSensorDescription(
        key="carbon_intensity_now",
        translation_key="carbon_intensity",
        source="carbon",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="gCO2/kWh",
        value_fn=_int("currentG"),
        attrs_fn=lambda data: {"region": data.get("region"), "postcode": data.get("postcode")},
    ),
    # Yesterday's summary
    HeatSyncSensorDescription(
        key="energy_yesterday",
        translation_key="energy_yesterday",
        source="daily",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        entity_registry_enabled_default=False,
        value_fn=_rounded("kwhElec", 2),
    ),
    HeatSyncSensorDescription(
        key="energy_yesterday_thermal",
        translation_key="energy_yesterday_thermal",
        source="daily",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        entity_registry_enabled_default=False,
        value_fn=_rounded("kwhThermal", 2),
    ),
    HeatSyncSensorDescription(
        key="cop_yesterday",
        translation_key="cop_yesterday",
        source="daily",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=_cop,
    ),
    HeatSyncSensorDescription(
        key="outdoor_avg_yesterday",
        translation_key="outdoor_temp_yesterday",
        source="daily",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=_get("outdoorAvg"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatSyncConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    addresses = {
        "indoor": coordinator.first_address("indoor"),
        "outdoor": coordinator.first_address("outdoor"),
    }
    entities: list[HeatSyncSensor] = []
    for description in SENSORS:
        if description.source in addresses:
            if (address := addresses[description.source]) is None:
                continue
            entities.append(HeatSyncSensor(coordinator, address, description))
        else:
            entities.append(HeatSyncSensor(coordinator, None, description))
    async_add_entities(entities)


class HeatSyncSensor(HeatSyncEntity, SensorEntity):
    entity_description: HeatSyncSensorDescription

    def __init__(
        self,
        coordinator: HeatSyncCoordinator,
        address: str | None,
        description: HeatSyncSensorDescription,
    ) -> None:
        super().__init__(coordinator, address, description.key)
        self.entity_description = description

    def _source(self) -> dict[str, Any] | None:
        """The data this sensor reads, or None while it has not arrived."""
        source = self.entity_description.source
        if source in ("indoor", "outdoor"):
            return self.device
        if source == "system":
            return self.coordinator.system_data or None
        if source == "daily":
            # Days are oldest first and the last one is today, still running.
            days = (self.coordinator.extras_data.get("daily") or {}).get("days") or []
            return days[-2] if len(days) >= 2 else None
        return self.coordinator.extras_data.get(source) or None

    @property
    def available(self) -> bool:
        return super().available and self._source() is not None

    @property
    def native_value(self) -> StateType:
        data = self._source()
        return self.entity_description.value_fn(data) if data is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        data = self._source()
        if self.entity_description.attrs_fn is None or data is None:
            return None
        return self.entity_description.attrs_fn(data)

    @property
    def last_reset(self) -> datetime | None:
        if not self.entity_description.resets_daily:
            return None
        return dt_util.start_of_local_day()
