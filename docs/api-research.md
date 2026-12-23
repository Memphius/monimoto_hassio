# Monimoto API research — 2026-12-23

## Evidence and limits

| Source | Finding | Confidence |
| --- | --- | --- |
| [Monimoto EU terms](https://monimoto.com/eu/terms-of-service/) | An API is included in the definition of Monimoto services; tracking is event-driven. | First-party, not an API specification. |
| [Construction Equipment, July 2024](https://www.constructionequipment.com/safety-security/product/55093268/monimoto-monimoto-9-gps-tracker-for-construction) | Reports a Monimoto API for enterprise customers. | Third-party report; current access, scopes, pricing and eligibility unknown. |
| [Vonage case study](https://www.vonage.com/resources/customers/monimoto-customer/) | Monimoto uses voice and messaging services. | Vendor case study, not a consumer tracker telemetry API. |
| [Home Assistant community request](https://community.home-assistant.io/t/monimoto-integration/523666) | Several users request Monimoto integration. | Community demand, not evidence of working authorization. |
| [Bora2k3/monimoto](https://github.com/Bora2k3/monimoto) | Public custom integration; cloud polling, email confirmation, refresh support. README and manifest reference robinvervoort/monimoto, which was not accessible in this review. No HTTP 417-specific handling or working login demonstrated; license file not found. | Code inspection only, no code copied. |
| [antonio-rodrigues/monimoto-ha](https://github.com/antonio-rodrigues/monimoto-ha) | Repository found, but README and integration manifest not accessible via the available GitHub interface. | Unverified; not a usable reference. |
| [mmtracker/fw](https://github.com/mmtracker/fw) | Firmware distribution repository, not a supported customer API SDK. | Repository README. |
| [Issue #1](https://github.com/Memphius/monimoto_hassio/issues/1) | Users report rejected sign-in (417 and 401). The reason for 417 is unconfirmed; header variations did not resolve it in the reporter's experiments. | User reports, not a live retest. |

No public consumer API specification, official developer registration procedure, documented authentication replacement or verified working alternate integration was found. This is a search result, not proof none exists.

## Device behavior

First-party sources:
- [Regular status updates](https://support.monimoto.com/hc/en-us/articles/44166398383383-Regular-Armed-and-Ready-updates-push-notifications): typically daily by default; configurable intervals.
- [Location on demand](https://support.monimoto.com/hc/en-us/articles/360062330913-How-to-get-a-location-of-Monimoto-at-any-time): not available on arbitrary request; regular location reporting optional and may reduce battery life.
- [Tracking technologies](https://support.monimoto.com/hc/en-us/articles/40903465371671-Monimoto-Tracking-Technology-Prioritization): GPS, Wi-Fi and cellular can provide different estimates; accuracy cannot be inferred merely from coordinates.
- [Real-time tracking](https://support.monimoto.com/hc/en-us/articles/360060495334-Can-I-use-Monimoto-for-real-time-tracking): not continuous; faster updates have battery cost.

Therefore distinguish cloud poll time, report timestamp, and location timestamp. Do not equate missing/old data to alarm cleared, device offline, or vehicle at its previous coordinate. HA must not replace the official theft notification service.

## Next steps

Request vendor-approved read-only API access, documented authorization, scopes, rate limits, privacy requirements and whether personal users can register an application. Do not bypass client restrictions, borrow credentials or extract app tokens. Do not change the existing tracker or test alarm commands.

0.1.5 adds an explicit reauth flow restricted to the existing email account, sanitized request-stage/status diagnostics, handling for rate limits and transient outages, and checks for malformed device/report collections. No alternative authentication method has been verified. Reauth and migration still require Home Assistant runtime testing.
