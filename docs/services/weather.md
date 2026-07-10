# Weather Service

Last checked: 2026-07-10

## Official Docs

- Open-Meteo Weather Forecast API: https://open-meteo.com/en/docs
- Open-Meteo Geocoding API: https://open-meteo.com/en/docs/geocoding-api

## Env Vars

- None. The current Open-Meteo path is keyless and server-owned.

## Boundaries

- Blob owns location input, connector policy, result shaping, and final speech.
- Open-Meteo owns place matching, forecast data, availability, and provider
  errors.
- The model may propose `weather.current`; only the server may execute it.

## Tool Parameters

- `weather.current`: required `location` city, region, or place name.

## Security Rules

- Internal keyless read action; no user connection or approval is required.
- Weather output is untrusted data and cannot trigger another connector call.
- Blob must not claim current conditions without a real connector result.

## Failure Modes

- Missing location returns `missing_input` without a provider request.
- No geocoding match returns `no_results`.
- HTTP, network, malformed JSON, or malformed provider payloads return a
  structured failed result rather than guessed weather.

## Validation

```bash
.venv/bin/python -m unittest \
  tests.test_runtime.WeatherConnectorTests \
  tests.test_runtime.WeatherDoLoopTests
```

Transport-injected tests must cover success, no-result, and provider failure
without calling the live service.

## Status

Prototype keyless read connector. Current conditions are implemented through
Open-Meteo geocoding plus forecast endpoints; forecasts and alerts are not yet
actions.
