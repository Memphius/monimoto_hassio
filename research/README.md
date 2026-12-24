# Monimoto authentication research — 0.1.11

This is a separate, challenge-only test component, not a production release.
It intentionally does not change the normal `monimoto` integration. There is
no supported independent client registration contract verified at the time
of writing. Credentials issued by Monimoto for an independent client are
required; this build does not use mobile app credentials or substitute
mobile app identity.

## Request profiles

| Profile | Change relative to baseline |
| --- | --- |
| baseline | JSON request with the standard aiohttp identity |
| client_identity | Adds an honest Monimoto HA research User-Agent including 0.1.11 |
| accept_json | Explicit JSON Accept / Content-Type; aiohttp already supplies the latter with JSON |

Only the existing login challenge operation is implemented. No guessed
mobile-app version fields, custom vendor identity headers, account creation,
registration, code confirmation, token exchange, device reads or commands
are included. A separate account alone is not a substitute for permitted
independent API client credentials. An HTTP 200 / challenge does not prove
authentication can be completed.

## Optional manual installation (not HACS or an upgrade)

1. Obtain independently issued client credentials and use a separate
   test account (no real tracker). Do not use any existing HA tokens.
2. On a separate HA test instance if possible, back up configuration and
   copy only `research/custom_components/monimoto_auth_research/` as
   `/config/custom_components/monimoto_auth_research/`. Never overwrite
   `/config/custom_components/monimoto/`. A configuration check and HA
   restart may be needed. Installation and restart are not performed by this
   research branch.
3. Add **Monimoto Authentication Research** in Settings > Devices &
   services. Enter the test account and independent client ID/secret locally,
   select a single profile, and explicitly confirm one challenge request.
   If a verification email arrives, do not share or forward it; this
   component does not offer a confirmation step.
4. Record only profile, HTTP status and categorical result. Do not copy
   request/response data or client credentials. If rejected, stop.
5. The component reserves a global two-hour cooldown **before** sending a
   request, records only the next allowed time in HA storage, and extends
   the cooldown for longer Retry-After values. Do not clear the cooldown
   to force more attempts. No integration entry or token is created.

The source is isolated from HACS installation under the research directory.
Deleting the separate component folder after the research and performing a
planned restart removes it; never delete the production component. The
cooldown storage contains a timestamp, not account details.

## Offline validation

Run `python -m unittest discover -s tests -v` from the repository root.
Local Python 3.12.16 / aiohttp 3.14.5: 82 tests passed (69 previous and 13
research tests). The research tests run real HTTP only against a local
127.0.0.1 synthetic server; they verify header differences, bounded response
categories, no redirect, no Expect, challenge-value privacy and the
cooldown using a synthetic store. The actual HA configuration flow and
persistent HA Store have not been run on a live or test HA instance.
No real vendor requests were made. A mock HTTP 417 is not a reproduction
of server-side policy. No actual fix for live 417 has been verified.

## Prior real observations (24 December 2026)

The existing installed integration reproduced HTTP 417 with the
update-app message during an independent-account test; the official iOS
app can authenticate. Repeating the unchanged integration gave the same
status. No account identifiers or private telemetry are kept here.
The research profiles are for comparing authorized client behavior, not
bypassing server acceptance requirements.
