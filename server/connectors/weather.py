from __future__ import annotations

import json
from dataclasses import dataclass, field
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .services import (
    ActionParameter,
    ServiceAction,
    ServiceRequest,
    ServiceResult,
    ServiceResultStatus,
)

# Open-Meteo is a free, keyless public weather API. Because it needs no user
# account or credential, weather is offered as a global capability that just
# works (see ConnectorPolicyGate.internal_services) rather than something the
# user has to "connect".
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

WEATHER_ACTIONS: tuple[ServiceAction, ...] = (
    ServiceAction(
        name="current",
        description="Get the current weather for a place. No API key required.",
        requires_approval=False,
        parameters=(
            ActionParameter(
                name="location",
                type="string",
                required=True,
                description="City, region, or other place name.",
            ),
        ),
    ),
)

# WMO weather interpretation codes -> short description.
_WEATHER_CODES = {
    0: "clear sky",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "fog",
    48: "rime fog",
    51: "light drizzle",
    53: "drizzle",
    55: "dense drizzle",
    61: "light rain",
    63: "rain",
    65: "heavy rain",
    66: "freezing rain",
    67: "heavy freezing rain",
    71: "light snow",
    73: "snow",
    75: "heavy snow",
    77: "snow grains",
    80: "light showers",
    81: "showers",
    82: "violent showers",
    85: "snow showers",
    86: "heavy snow showers",
    95: "thunderstorm",
    96: "thunderstorm with hail",
    99: "thunderstorm with heavy hail",
}


@dataclass
class WeatherConnector:
    name: str = "weather"
    actions: tuple[ServiceAction, ...] = field(default_factory=lambda: WEATHER_ACTIONS)

    def run(self, request: ServiceRequest) -> ServiceResult:
        if request.action_name != "current":
            return ServiceResult(
                summary=f"Unknown weather action: {request.action_name}.",
                status=ServiceResultStatus.UNSUPPORTED_ACTION,
            )

        location = str(request.parameters.get("location") or "").strip()
        if not location:
            return ServiceResult(
                summary="Weather needs a location.",
                status=ServiceResultStatus.MISSING_INPUT,
            )

        try:
            place = _geocode(location)
        except Exception as exc:  # network/parse errors are surfaced, not hidden
            return ServiceResult(
                summary=f"Weather lookup failed: {exc}",
                status=ServiceResultStatus.FAILED,
            )

        if place is None:
            return ServiceResult(
                summary=f"Could not find a place called {location!r}.",
                status=ServiceResultStatus.NO_RESULTS,
            )

        try:
            current = _current_weather(place["latitude"], place["longitude"])
        except Exception as exc:
            return ServiceResult(
                summary=f"Weather lookup failed: {exc}",
                status=ServiceResultStatus.FAILED,
            )

        code = _as_int(current.get("weather_code"))
        description = _WEATHER_CODES.get(code, "unknown conditions")
        temperature = current.get("temperature_2m")
        wind = current.get("wind_speed_10m")
        humidity = current.get("relative_humidity_2m")

        return ServiceResult(
            summary=f"{place['label']}: {description}, {temperature}°C",
            data={
                "location": place["label"],
                "description": description,
                "temperature_c": temperature,
                "wind_speed": wind,
                "humidity": humidity,
                "weather_code": code,
            },
        )


def _http_json(url: str, params: dict[str, object]) -> dict:
    full_url = f"{url}?{urlencode(params)}"
    http_request = Request(full_url, headers={"User-Agent": "blob-assistant"})
    with urlopen(http_request, timeout=10) as response:  # noqa: S310 (public API)
        return json.loads(response.read().decode("utf-8"))


def _geocode(name: str) -> dict | None:
    payload = _http_json(
        GEOCODE_URL,
        {"name": name, "count": 1, "language": "en", "format": "json"},
    )
    results = payload.get("results") or []
    if not results:
        return None

    top = results[0]
    label_parts = [top.get("name")]
    if top.get("country"):
        label_parts.append(top["country"])
    return {
        "latitude": top["latitude"],
        "longitude": top["longitude"],
        "label": ", ".join(part for part in label_parts if part),
    }


def _current_weather(latitude: object, longitude: object) -> dict:
    payload = _http_json(
        FORECAST_URL,
        {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
        },
    )
    current = payload.get("current")
    return current if isinstance(current, dict) else {}


def _as_int(value: object) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return -1
