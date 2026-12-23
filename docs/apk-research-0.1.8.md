# APK research: Monimoto Android 2.1.21

## Evidence and limits

User-supplied third-party XAPK: package com.monimoto.android, version 2.1.21,
version code 109167483. SHA-256 of the supplied archive:
`9b7b424ebecd29066eca03dcfbabb0360c7e68a05f175e1430f407770b37e0f0`.
Publisher signature and current official-store status were not verified.
No installation, execution, network requests, credentials, or app binaries are
included in this repository.

The resource table contains the literal `https://octopus-lb.monimoto.com/`.
Firebase and support-service references also exist; no distinct enterprise API
base URL was established. The application service interface in classes.dex
contains the relative route literals below. HTTP verbs were recovered from
annotation type references and their corresponding verb strings in the HTTP
request-builder bytecode. This is static evidence of the client declaration,
not evidence of server availability, authorization, idempotency, or response
shape. The results are deduplicated by verb and path (31 pairs; login is
declared twice in the interface). No APK implementation or assets were copied.

## Version control

The archive has remote configuration defaults containing Android and iOS
forced-update flags, including development variants. A POST app declaration
uses an AppData model, but its request contract and role in server-side
version enforcement were not established. Neither fact proves that HTTP 417
is caused by a version mismatch. There is no verified public enterprise
authentication contract. Do not copy app credentials, forge app versions,
register a fake mobile client or change the official app's update policy.

0.1.8 retains the last 417 stage, timestamp, and status even after later
requests succeed. Per-stage summaries contain only status, result enum and
timestamp. No headers, payloads, response bodies, endpoint parameters or token
values are recorded. The result remains client_rejected, not a proven
version-related diagnosis.

## Route inventory

| HTTP | Relative route | Candidate treatment |
| --- | --- | --- |
| POST | auth/login | Existing authorization; authorized client credentials only |
| POST | auth/confirm | Existing email-code authorization |
| POST | auth/tokens | Existing refresh; no repeated ambiguous grant |
| GET | devices | Existing read |
| GET | device/{bleName}/reports | Existing read |
| GET | devices/config | Candidate configuration read, contract unverified |
| GET | batteries/{fw} | Candidate firmware-dependent battery metadata; not proof of actual battery telemetry |
| GET | sim/{iccid} | Candidate SIM metadata; privacy-sensitive identifier; not requested |
| GET | user | Account data, not needed for polling |
| GET | device/{bleName}/check | Semantics unclear; may cause device activity; not requested |
| GET | device/{bleName}/location/sharing | Sharing data / privacy sensitive; not requested |
| GET | firmware/cdn/{hw_version}/{diagnostic} | Firmware/diagnostic route; not needed for polling |
| POST | app | App registration or metadata hypothesis; not called |
| POST | auth/register | Account registration; excluded |
| POST | batteries/check | Semantics unclear; excluded |
| POST | device | Device registration; excluded |
| POST | device/{bleName}/alarm | Existing disabled-by-default command; never tested live |
| POST | device/{bleName}/snooze | Existing disabled-by-default command; never tested live |
| POST | device/{bleName}/track | Existing disabled-by-default command; never tested live |
| POST | device/{bleName}/key | Key modification candidate; excluded |
| POST | device/{bleName}/photo | Photo submission candidate, NOT a photo download; excluded |
| POST | device/{bleName}/location/sharing | Location sharing mutation; excluded |
| PUT | device/{bleName} | Device modification candidate; excluded |
| PUT | device/{bleName}/key/{id} | Key modification; excluded |
| PUT | user | Account modification; excluded |
| PUT | user/terms | Account terms change; excluded |
| DELETE | device/{bleName} | Device removal; excluded |
| DELETE | device/{bleName}/key/{id} | Key removal; excluded |
| DELETE | device/{bleName}/location/sharing/{id} | Sharing removal; excluded |
| DELETE | device/{bleName}/reports/location | Location-report removal, NOT a read; excluded |
| DELETE | user | Account removal; excluded |

No new read or write requests have been enabled. A GET declaration alone does
not prove a request is safe or authorized. The runtime route guard permits only
existing login/confirm/refresh, device/report reads and existing opt-in commands.
User-specific data (photos, individual keys, extra GPS and sharing data) cannot be
promised based on these declarations alone.

## Session safety

No production credentials were read, copied, refreshed or replaced. Tests use
synthetic HTTP responses. Following an ambiguous refresh outcome (transport
failure, malformed token response, 5xx, cancellation after starting the request),
the client stops automated refresh attempts in that runtime, rather than replaying
a possibly consumed refresh token. Existing valid access tokens may still be read
until rejected or expired. This guard is in-memory; a restart does not establish
the previous grant outcome. If this condition occurs, do not reload repeatedly;
seek vendor guidance. No guarantee of recovery from server-side revocation is
possible. Live authentication and migration remain release gates.
