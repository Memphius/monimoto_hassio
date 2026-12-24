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

## Additional research (0.1.7)

- [EU Data Act](https://digital-strategy.ec.europa.eu/en/policies/data-act) and [Regulation (EU) 2023/2854](https://eur-lex.europa.eu/eli/reg/2023/2854/oj): the EU rules on access to connected-product data have applied since 12 September 2025. Ask Monimoto for its user data access procedure and whether an authorized read-only programmatic interface is available. The law includes conditions and exemptions (notably Article 7 for qualifying enterprises); applicability to Monimoto and a particular product has not been determined. It does not establish that the existing app API is open for third-party clients.
- [Monimoto privacy policy](https://monimoto.com/eu/privacy-policy/): describes a personal data portability request. An export would not itself establish a live supported API or refresh mechanism.
- [Home Assistant Companion notification sensors](https://companion.home-assistant.io/docs/core/sensors/#notification-sensors): Android can expose the latest app notification via an explicit allow list and user-granted notification access. This is a possible supplementary notification-only route, not a cloud API replacement. An owner should allow-list only Monimoto, protect recorder data, and keep the original app's alerts enabled. No Android/iOS device was configured or tested. No claim is made that every Monimoto alarm or status event is forwarded.
- [Monimoto 9 official manual](https://monimoto.com/uploads/mm9-user-manual.pdf): event-driven tracker, not a continuously reporting GPS feed.
- Further repository search returned the previously identified integrations and unrelated projects or firmware mirrors. The dev branch of antonio-rodrigues/monimoto-ha did not return verifiable code search results. No additional documented client registration, supported refresh grant or public API was verified.

The vendor inquiry now requests the Data Act data-access procedure and asks for an independent test identity. It has not been sent. No production token was read, copied, refreshed or replaced during this investigation.

## 0.1.8 static APK review

[Complete route inventory and version-control findings](apk-research-0.1.8.md). The existing base host is confirmed in the supplied archive; no enterprise API address or supported alternative authentication contract was found.


## 0.1.10 follow-up — 2026-12-24

- [Official Monimoto Business](https://monimoto.com/business/) and [UK Business portal feature description](https://monimoto.com/uk/business/) describe fleet management, location history, daily location and battery data, account/user management and email updates. Public marketing pages do not provide concrete API requests or authentication documentation.
- [THE PACK, July 2024](https://thepack.news/monimoto-launched-their-newest-advancement-in-anti-theft-gps-tracking-technology/) independently describes B2B adaptation of Monimoto's API/backend. The article provides a business contact, not an API specification. Together with the Construction Equipment report, it supports asking for enterprise API documentation.
- [Monimoto login troubleshooting, updated December 8, 2026](https://support.monimoto.com/hc/en-us/articles/44369586744087-Troubleshooting-Account-Login-and-Authentication-Issues) advises using the current app, keeping the OTP screen open, waiting after repeated failed logins, and avoiding duplicate accounts with different sign-in methods.
- [Multiple-phone login, updated December 10, 2026](https://support.monimoto.com/hc/en-us/articles/1500001886021-Can-I-receive-notifications-and-phone-calls-to-multiple-phones) confirms the same account can sign into multiple phones, with push notifications on each and calls to one registered phone number. [New-phone instructions](https://support.monimoto.com/hc/en-us/articles/44546016811543-I-changed-my-smartphone-What-do-I-need-to-do-to-make-sure-Monimoto-works) explain that pairing again is unnecessary.
- The [HTTP standard](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.18) defines 417 as an unmet Expect-header condition. The historical integration did not explicitly set that header; the candidate now explicitly disables 100-continue and refuses inherited Expect headers. The reported Monimoto update-app message is application-level evidence only, not a confirmed attestation requirement.
- The [European Commission Data Act explainer](https://digital-strategy.ec.europa.eu/en/factpages/data-act-explained) is another reason to ask for a supported data-access procedure; it does not establish access to a specific private endpoint.

No public enterprise API specification, base URL, headers, request examples or consumer-to-enterprise account mapping were verified. No live authentication attempt or production token renewal was performed.
