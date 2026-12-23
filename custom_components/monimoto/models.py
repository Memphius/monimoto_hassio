from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


def _dt_from_unix(value: int | float | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromtimestamp(value, tz=UTC)
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _dt_from_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt
    except (ValueError, TypeError, AttributeError):
        return None


@dataclass(slots=True)
class MonimotoReport:
    timestamp: datetime | None
    message_text: str | None
    latitude: float | None
    longitude: float | None
    battery_percent: int | None
    battery_temperature: int | None
    gsm_level: int | None
    raw: dict[str, Any]

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "MonimotoReport":
        coords = (
            ((data.get("location") or {}).get("gps") or {}).get("coordinates") or {}
        )
        battery = data.get("battery") or {}
        network = data.get("network") or {}

        return cls(
            timestamp=_dt_from_unix(data.get("time")),
            message_text=data.get("message_text"),
            latitude=coords.get("latitude"),
            longitude=coords.get("longitude"),
            battery_percent=battery.get("level_percent"),
            battery_temperature=battery.get("temperature"),
            gsm_level=network.get("gsm_level"),
            raw={},
        )


@dataclass(slots=True)
class MonimotoDevice:
    device_id: str
    blename: str
    name: str
    imei: str | None
    iccid: str | None
    uid: str | None
    battery_percentage: int | None
    battery_low: bool | None
    battery_charging: bool | None
    battery_faulty: bool | None
    temperature: int | None
    sim_status_label: str | None
    sim_is_deactivated: bool | None
    fw_version: str | None
    modem_fw_version: str | None
    device_status: int | None
    device_status_label: str | None
    tracking: int | None
    regular_ping_interval_min: int | None
    key_battery: int | None
    latitude: float | None
    longitude: float | None
    last_known_location_updated_at: datetime | None
    last_report: MonimotoReport | None
    raw: dict[str, Any]

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "MonimotoDevice":
        keys = data.get("keys") or []
        first_key = keys[0] if keys else {}

        last_known = data.get("last_known_location") or {}
        coords = (
            ((last_known.get("location") or {}).get("gps") or {}).get("coordinates") or {}
        )

        embedded_reports = data.get("reports") or []
        last_report = (
            newest_report([MonimotoReport.from_api(r) for r in embedded_reports])
            if embedded_reports
            else None
        )

        blename = data.get("blename", "")
        return cls(
            device_id=blename or data.get("imei") or data.get("uid") or "unknown",
            blename=blename,
            name=data.get("mm_name") or blename or "Monimoto",
            imei=data.get("imei"),
            iccid=data.get("iccid"),
            uid=data.get("uid"),
            battery_percentage=data.get("battery_percentage"),
            battery_low=data.get("battery_low"),
            battery_charging=data.get("battery_charging"),
            battery_faulty=data.get("battery_faulty"),
            temperature=data.get("temperature"),
            sim_status_label=data.get("sim_status_label"),
            sim_is_deactivated=data.get("sim_is_deactivated"),
            fw_version=data.get("fw_version"),
            modem_fw_version=data.get("modem_fw_version"),
            device_status=data.get("device_status"),
            device_status_label=data.get("device_status_label"),
            tracking=data.get("tracking"),
            regular_ping_interval_min=data.get("regular_ping_interval_min"),
            key_battery=first_key.get("battery"),
            latitude=coords.get("latitude"),
            longitude=coords.get("longitude"),
            last_known_location_updated_at=_dt_from_iso(
                last_known.get("updated_at")
            ),
            last_report=last_report,
            raw={},
        )


def newest_report(reports):
    valid = [r for r in reports if r is not None and r.timestamp is not None]
    return max(valid, key=lambda r: r.timestamp, default=None)


def coordinates(device):
    report = device.last_report
    if report and report.latitude is not None and report.longitude is not None:
        if not device.last_known_location_updated_at or (report.timestamp and report.timestamp >= device.last_known_location_updated_at):
            return report.latitude, report.longitude
    if device.latitude is not None and device.longitude is not None:
        return device.latitude, device.longitude
    return None, None
