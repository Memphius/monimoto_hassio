# Monimoto for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Unofficial community integration for Monimoto trackers. Not endorsed by Monimoto.

> **Development branch / 0.1.10 candidate — not ready for deployment.** New sign-ins have been reported rejected with HTTP 417 ([issue #1](https://github.com/Memphius/monimoto_hassio/issues/1)). No supported public API or authorized replacement login mechanism has been verified. This candidate intentionally removes embedded app credentials; legacy sessions may stop working at token expiry. Do not replace a working installation until authorized authentication and Home Assistant runtime tests pass.

## How it works

The integration polls JSON cloud endpoints, not website HTML. It reads devices and recent reports and uses the newest timestamped report. The initial history lookback is seven days; subsequent queries use a small overlap with the last known report. Default interval: 900 seconds (minimum 900). This does **not** make a sleeping tracker send location updates. A successful cloud poll is not proof that the tracker is online, armed or reporting current position.

## Available entities

- Tracker and key battery, temperature, SIM status, firmware and device status.
- Latest message, report timestamp, last known location timestamp, ping interval and GSM level (when provided).
- Battery low/charging/fault, SIM deactivated and tracking enabled.
- Modem firmware, last successful cloud poll and last GPS fix timestamp (new diagnostics).
- Last known GPS tracker; duplicate latitude/longitude and IMEI/ICCID sensors are disabled by default for new installs.
- Refresh button. Tracker commands (tracking, snooze, alarm) are disabled by default and untested in this candidate. The existing snooze-duration number is a local helper only, not a command.

Missing values are unknown, not false. Location is last-known and may be stale. GPS coordinates and their timestamp come from the same observation; recent status messages do not refresh that timestamp. WiFi/cellular location messages are not evidence of GPS coordinates. A previous valid GPS fix can be preserved in memory between successful polls; after restart it depends on data returned by the API. Do not rely on Home Assistant as a substitute for the official theft alert or app.

## Languages

Configuration, options and entity labels are available in English, Dutch, German, French and Spanish. API-provided messages and device status values are kept unchanged; action descriptions, examples and documentation use English. Existing entity IDs and unique ID formulas are retained. The localized UI has not yet been tested in a live Home Assistant instance.

## Installation (once a supported release is validated)

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Memphius&repository=monimoto_hassio&category=integration)

1. Open HACS and add this repository as a custom Integration.
2. Install a validated release and restart Home Assistant.
3. Settings → Devices & services → Add integration → Monimoto.
4. Only use API client credentials explicitly issued by Monimoto for your use. If no such credentials are available, stop; do not extract credentials from the official app. The legacy Basic-auth protocol is retained only as an unverified compatibility path.

Manual installation: copy `custom_components/monimoto` into your HA configuration directory's `custom_components/` folder, restart and add the integration. Back up before upgrading. Minimum HA version needs runtime validation; do not treat the current HACS metadata as a verified compatibility guarantee.

## Diagnostics and privacy

Open Settings → Devices & services → Monimoto → three-dot menu → Download diagnostics. The candidate exports counts, poll interval, request-stage enum, HTTP status, cooldown and credential-presence flags only. No raw response bodies or headers are exported. The 0.1.10 candidate can classify a bounded HTTP 417 JSON error as an update-app message without exporting the text. Do not upload raw cloud payloads, coordinates, serials, email, tokens or logs containing credentials. Existing registry entries, prior recorder history and backups are not erased by an upgrade. Existing enabled private sensors should be disabled manually if not needed; consider Recorder exclusions for location entities. Home Assistant stores config-entry credentials locally; protect backups.

## Authentication research

See [research findings and sources](docs/api-research.md). A trade publication reported an enterprise API, but the availability of supported personal API credentials is unconfirmed. The documented behavior of the official app is not an API specification. The 0.1.5 candidate differentiates HTTP 401, 403, 417, 429 and server failures, honors a rate-limit cooldown in the current client, and offers explicit reauthorization of the same account. Do not treat this as a solution to HTTP 417.

## APK research (0.1.8)

See [static Android route inventory and version-control findings](docs/apk-research-0.1.8.md). Additional routes are not enabled. The location-report path discovered in the app uses DELETE, and the photo path uses POST; neither is an allowed read. A route guard and additional token/HTTP 417 diagnostics protect the candidate without impersonating the official app.

## Upgrade safety and token renewal

See [token compatibility and test policy](docs/token-compatibility.md). A working 0.1.3 should remain installed until an authorized refresh mechanism and an isolated HA runtime upgrade are validated. The candidate reads the existing token schema without rewriting the entry during successful setup, keeps existing entity keys, and saves a validated renewed token before subsequent reads. A network failure or rejected response leaves the local token unchanged; this does not prove that the server did not revoke it. Do not copy a production refresh token to another client. No live renewal has been performed. The 0.1.9 candidate adds a config-entry pending-refresh marker and a separate isolated HA lifecycle CI test with synthetic credentials and responses. See the [release checklist](docs/release-gates-0.1.9.md).

## Optional notification-only alternative

On Android, the official Home Assistant Companion app can expose notifications from an explicitly allow-listed application. This may provide supplemental events without a direct Monimoto API client. It cannot replace tracker polling, guarantee delivery or supply missing telemetry; it is not an iOS equivalent. See [research notes](docs/api-research.md#additional-research-017). No notification listener is installed or enabled by this integration.

## Examples

- [Low tracker battery notification blueprint](blueprints/battery_low.yaml) (select your own sensor and notification action).
- [Stale tracker report notification blueprint](blueprints/stale_report.yaml) (choose a threshold longer than the configured tracker check-in interval).
- [Native dashboard example](examples/dashboard.yaml) (replace example entity IDs with your own).

## 0.1.10 authentication investigation

The [login validation plan](docs/auth-validation-0.1.10.md) records evidence and safe test steps. The official Business pages describe fleet data and access management, but do not publish an API base URL, request examples, authentication specification or developer registration. Published enterprise API reports are a reason to request documentation, not permission to assume app and enterprise credentials are interchangeable.

The candidate explicitly disables HTTP Expect/100-continue and rejects an inherited Expect header before making a request. HTTP 417 remains a client rejection, not proof of a particular version or attestation mechanism. An allowlisted error category distinguishes the known update-app message from other or unreadable replies. Once HTTP 417 is received, the authentication guard pauses further login/confirmation/refresh calls for at least two hours during the current client or setup flow. Edits to credentials within that flow do not clear it. Ordinary already-authorized reads are not blocked by this guard alone. HTTP 429 honors the existing rate-limit policy (including longer Retry-After values) across edits in that flow. These are local safeguards, not Monimoto's documented lockout duration; a new flow or restart does not preserve the guard.

A separate official-app sign-in on an unused phone or supported tablet can test the owner's login without deleting the working HA entry. A successful app sign-in cannot prove availability of independent API credentials. Keep the official alarm app active. Do not copy tokens or complete any production API reauthentication as a diagnostic.

## Development and release

Mock API tests: `python -m unittest discover -s tests -v` (requires aiohttp). GitHub Actions also runs HACS, hassfest and a separate HA lifecycle smoke test. A green check is not a live authentication or tracker test. Before release: obtain supported client authentication, test fresh setup, restart and refresh, check existing entity migrations, test multiple trackers and complete a 24-hour read-only soak. No live tracker commands are required for these checks.

MIT license applies to repository code to the extent owned by its contributors. See [Third-party notices](THIRD_PARTY_NOTICES.md). Monimoto branding, app assets, cloud data and services are not licensed by this repository.
