from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
import httpx

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"

DEFAULT_LAT = 12.9917
DEFAULT_LON = 78.1772
DEFAULT_LOCATION_NAME = "Bangarapet / Kolar, Karnataka"

KNOWN_LOCATIONS: dict[str, tuple[float, float, str]] = {
    "bangarapet": (12.9917, 78.1772, "Bangarapet, Kolar, Karnataka"),
    "ಬಂಗಾರಪೇಟೆ": (12.9917, 78.1772, "Bangarapet, Kolar, Karnataka"),
    "kolar": (13.1362, 78.1291, "Kolar, Karnataka"),
    "ಕೋಲಾರ": (13.1362, 78.1291, "Kolar, Karnataka"),
    "कोलार": (13.1362, 78.1291, "Kolar, Karnataka"),
    "கோலார்": (13.1362, 78.1291, "Kolar, Karnataka"),
    "bengaluru": (12.9716, 77.5946, "Bengaluru, Karnataka"),
    "bangalore": (12.9716, 77.5946, "Bengaluru, Karnataka"),
    "ಬೆಂಗಳೂರು": (12.9716, 77.5946, "Bengaluru, Karnataka"),
    "बेंगलुरु": (12.9716, 77.5946, "Bengaluru, Karnataka"),
    "பெங்களூர்": (12.9716, 77.5946, "Bengaluru, Karnataka"),
    "mysuru": (12.2958, 76.6394, "Mysuru, Karnataka"),
    "mysore": (12.2958, 76.6394, "Mysuru, Karnataka"),
    "ಮೈಸೂರು": (12.2958, 76.6394, "Mysuru, Karnataka"),
    "hubballi": (15.3647, 75.1240, "Hubballi, Karnataka"),
    "hubli": (15.3647, 75.1240, "Hubballi, Karnataka"),
    "ಹುಬ್ಬಳ್ಳಿ": (15.3647, 75.1240, "Hubballi, Karnataka"),
    "tumakuru": (13.3379, 77.1173, "Tumakuru, Karnataka"),
    "chikkaballapur": (13.4355, 77.7315, "Chikkaballapur, Karnataka"),
    "mandya": (12.5218, 76.8951, "Mandya, Karnataka"),
    "hassan": (13.0033, 76.1004, "Hassan, Karnataka"),
}


@dataclass
class WeatherReport:
    location_name: str
    temperature_c: float
    rain_probability: int
    wind_speed_kmh: float
    advisory: str
    spray_safe: bool
    suggested_window: str
    source: str = "Open-Meteo Live Weather"


async def _resolve_coordinates(
    client: httpx.AsyncClient, location: Optional[str]
) -> tuple[float, float, str]:
    if not location or not location.strip():
        return DEFAULT_LAT, DEFAULT_LON, DEFAULT_LOCATION_NAME

    cleaned = location.strip().lower()
    for key, coords in KNOWN_LOCATIONS.items():
        if key in cleaned:
            return coords

    try:
        resp = await client.get(
            OPEN_METEO_GEOCODE_URL,
            params={
                "name": location.strip(),
                "count": 1,
                "language": "en",
                "format": "json",
                "countryCode": "IN",
            },
            timeout=5.0,
        )
        resp.raise_for_status()
        results = resp.json().get("results") or []
        if results:
            top = results[0]
            name_parts = [top.get("name"), top.get("admin1")]
            display_name = ", ".join(p for p in name_parts if p)
            return float(top["latitude"]), float(top["longitude"]), display_name or location.strip()
    except Exception:
        pass

    return DEFAULT_LAT, DEFAULT_LON, DEFAULT_LOCATION_NAME


def _build_advisory(rain_prob: int, wind_speed: float, temp_c: float) -> tuple[str, bool, str]:
    if rain_prob >= 40:
        return (
            f"Avoid spraying today ({rain_prob}% rain chance in the next 6 hours); wait for a dry 4-to-6 hour window.",
            False,
            "Tomorrow 6:00 AM - 9:00 AM (if dry)",
        )
    if wind_speed > 15.0:
        return (
            f"Hold spraying now due to strong wind ({wind_speed:.0f} km/h); spray during calm early morning hours.",
            False,
            "Tomorrow 6:00 AM - 8:30 AM",
        )
    if temp_c >= 34.0:
        return (
            "Weather is dry and calm, but avoid midday heat; spray in the late afternoon or early morning.",
            True,
            "Today 4:30 PM - 6:00 PM",
        )
    return (
        "Good weather for spraying and field work: low rain risk and calm winds. Prefer 6-9 AM or 4-6 PM.",
        True,
        "Today 4:00 PM - 6:00 PM",
    )


async def get_weather(location: Optional[str] = None) -> WeatherReport:
    """Fetch live weather from Open-Meteo and generate a 1-line farming/spraying advisory."""
    async with httpx.AsyncClient() as client:
        lat, lon, display_name = await _resolve_coordinates(client, location)
        resp = await client.get(
            OPEN_METEO_FORECAST_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,precipitation_probability,wind_speed_10m",
                "hourly": "precipitation_probability",
                "forecast_days": 1,
                "timezone": "Asia/Kolkata",
            },
            timeout=8.0,
        )
        resp.raise_for_status()
        data = resp.json()

    current = data.get("current", {})
    temp_c = float(current.get("temperature_2m", 26.0))
    wind_kmh = float(current.get("wind_speed_10m", 8.0))
    current_rain = current.get("precipitation_probability")

    hourly_probs = (data.get("hourly") or {}).get("precipitation_probability") or []
    next_window_probs = [int(p) for p in hourly_probs[:6] if p is not None]
    rain_prob = int(current_rain) if current_rain is not None else 0
    if next_window_probs:
        rain_prob = max(rain_prob, max(next_window_probs))

    advisory, spray_safe, suggested_window = _build_advisory(rain_prob, wind_kmh, temp_c)

    return WeatherReport(
        location_name=display_name,
        temperature_c=round(temp_c, 1),
        rain_probability=rain_prob,
        wind_speed_kmh=round(wind_kmh, 1),
        advisory=advisory,
        spray_safe=spray_safe,
        suggested_window=suggested_window,
    )
