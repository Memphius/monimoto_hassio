# Authentication validation plan — 0.1.10

Development candidate only. No production upgrade or stable release.

## Offline validation

- Confirm the client never requests Expect: 100-continue, refuses inherited Expect headers and keeps TLS validation enabled and redirects disabled.
- Simulate 401, 403, 417, 429, 5xx and timeouts with fake responses.
- Classify a known update-app error without retaining body contents. Cap inspection at 4096 bytes; other/oversized/non-JSON results are categorical.
- Confirm a 417 pauses further authentication attempts for at least two hours, including a recreated client inside the same setup flow. Confirm 429 preserves Retry-After across edits in that flow.
- Test that an already valid bearer token can still read after a client rejection and that a blocked refresh writes no additional pending marker.
- Verify isolated synthetic legacy setup/reload and config-flow rejection handling in HA CI. No real API requests.

## Manual official-app comparison (test account recommended)

1. Record the current HA entry state, latest recorded report timestamp and recent integration errors locally; retain the working entry and primary official app.
2. On another owner-controlled phone or supported tablet, install/update the official app from its store. Record platform and app version. Use the same sign-in method as the primary account, not a different email/phone/Apple account.
3. Request one verification code and remain on the entry screen. Enter it yourself; never share the code.
4. Record only whether challenge, confirmation and device listing succeeded, and the categorical error if any. Do not re-pair or reset the tracker, change alarm settings, expose identifiers or copy tokens.
5. Check on the primary phone and HA that the existing session and alarm app remain available. A successful sign-in on another device does not guarantee every session remains valid.
6. If login fails, stop and wait as advised by vendor support; do not make automated retries.

A successful official-app login plus historical 417 from this integration supports an account-versus-client distinction, but it does not identify a missing header or prove simultaneous session validity.

## Vendor documentation needed

- A supported enterprise or owner API base URL and current OpenAPI/Swagger/request documentation.
- Independent read-only client registration, permitted account types, scope and refresh lifetime/rotation contract, rate limits, test/sandbox account.
- Whether an already-paired consumer tracker can be read with consent without changing subscription, pairing or existing app sessions.
- Machine-readable data access procedure for connected-product owners, where applicable.

See [vendor request draft](vendor-api-request.md), [research evidence](api-research.md) and [existing release gates](release-gates-0.1.9.md). No supported replacement authentication route has been verified.

## Paired manual test — 24 December 2026

A newly created, separate test account with no paired tracker or subscription was used by the owner.

| Step | Evidence | Result |
| --- | --- | --- |
| New sign-in via installed legacy HA integration | HA system log at 10:33:46 UTC | Login request rejected with HTTP 417; server classified the response as unauthorized with an update-app message. |
| Sign-in using the same test account in the official app | Owner report | Email verification code received and login succeeded. |
| Existing HA integration | Read-only HA config-entry inspection after both tests | One existing Monimoto entry remains loaded. |

This reproduces Issue #1 in an independent account and supports a client/request-specific authentication rejection rather than a general inability of this account to sign in. The owner subsequently identified the successful official app as iOS 2.8.0 (build 3276). Apple's public version history corroborates version 2.8.0, but not the reported build number. The network exchange was not observed; it is not established which header, credential, app version, endpoint or attestation condition differs. No claim is made about device retrieval or refresh for the unpaired test account. The installed legacy flow, not the 0.1.10 candidate, was tested. No production token was accessed, copied or deliberately refreshed, and no existing config entry was changed or reloaded. Do not retry the rejected legacy login automatically.

Next: request the supported authentication contract from Monimoto, then validate the independent test-account lifecycle before any production upgrade.

### Version reference verification

- [Apple App Store](https://apps.apple.com/us/app/monimoto/id1236727834) lists iOS version 2.8.0 as a recent release; its notes do not document the authentication contract.
- [Google Play](https://play.google.com/store/apps/details?id=com.monimoto.android&gl=us) lists an Android update dated 15 December 2026.
- [APKPure mirror](https://apkpure.net/monimoto/com.monimoto.android) lists Android 2.1.21 dated 17 December 2026. Its published SHA-256 matches the archive hash documented in [APK research](apk-research-0.1.8.md). This confirms consistency with the mirror listing, not authenticity or the developer's signing certificate.
- iOS and Android are separately versioned platforms. The successful iOS test cannot establish that the Android client sends the same requests, has the same version policy or uses the same server-side credential scheme.


### Android dependency comparison — 24 December 2026

The previously supplied Android 2.1.21 archive was rechecked offline; its SHA-256
still matches the recorded mirror digest. Both DEX files were inspected, without
executing the app. Package metadata identifies Firebase Authentication 24.0.1,
Firebase Auth Interop 20.0.0, and Google Play Integrity 1.6.0. Named classes for
Firebase Installations, Cloud Messaging and Remote Config are also present.

A DEX instruction-width-aware scan counted 62,435 methods containing bytecode
and found references to the Play Integrity SDK from 24 invoke instructions in
classes outside the recognizable Play Integrity and Firebase Authentication
namespaces. There were no direct invoke instructions targeting that SDK from the
clear-text Monimoto package namespace. This is not a complete call graph:
obfuscated classes cannot be attributed reliably, and indirect or reflective
calls are not excluded. These counts do not establish use during sign-in, a
specific attestation requirement, or the cause of the 417.

The [Firebase Auth 24.0.1 dependency listing](https://mvnrepository.com/artifact/com.google.firebase/firebase-auth/24.0.1/dependencies)
includes Play Integrity, and [Firebase's phone authentication documentation](https://firebase.google.com/docs/auth/android/phone-auth)
describes its use for app verification. Therefore the dependency alone is not
evidence of a Monimoto-specific enforcement policy. [Android documentation](https://developer.android.com/google/play/integrity/overview)
describes the general protection mechanism. Android evidence does not establish
the corresponding implementation on iOS.

The static interface declares separate login, challenge confirmation, token
renewal and app-metadata operations. The exact runtime ordering and whether app
metadata is required before login have not been verified. In particular, the
successful iOS email-code challenge does not prove a distinct registration
request or a particular credential or header is required.

Release decision unchanged: no verified supported independent authentication
contract; do not activate the unverified app operation or automate another
rejected login. Request clarification from the vendor whether a supported
read-only integration can register a client independently, whether client
verification applies to it, and whether the existing email-code flow is
supported for that client type. No APK bytes, credentials, personal information,
proprietary implementation, live requests or production state changes are
included in this research.


### App metadata operation — additional offline inspection

A targeted inspection of the JSON adapter for the AppData model identified
field-name categories for application version/build, operating system/platform,
push registration, and user/account-related metadata. This is static model
evidence, not a captured request. It supports the hypothesis that POST app
registers or updates app metadata and push notification delivery. It is not
proof that the operation initializes authentication or is required before
login. A push registration operation can change server-side account state.

The app model appears as an argument in one DEX method declaration; no separate
string argument is declared there. Authentication could still be attached
through the HTTP client, so the absence of that argument proves neither an
anonymous nor an authenticated contract. No live POST was sent: the test account
does not have an independently authorized API session and the production
session must remain untouched. No field values or proprietary implementation
are included here.

General context: [Firebase Cloud Messaging registration documentation](https://firebase.google.com/docs/cloud-messaging/manage-tokens)
and [Monimoto's alarm notification documentation](https://support.monimoto.com/hc/en-us/articles/1500001977022-Will-Monimoto-sound-an-alarm).
Neither documents the Monimoto POST app contract.


### HTTP 417 history and transport isolation — 24 December 2026

- [Independent integration commit 2116842](https://github.com/Bora2k3/monimoto/commit/2116842dbcaf33bcc6cf43e8659155e590b6feee)
  on 28 May 2026 explicitly addresses HTTP 417 at sign-in by changing client
  identification. A subsequent commit that day changes version/platform
  metadata. Neither available commit message establishes a successful live
  sign-in; the pull request details were not accessible. Do not copy mobile
  identity or credentials.
- The [Android version history](https://apkpure.net/monimoto/com.monimoto.android/versions)
  records 2.1.4 on 9 May (API and security changes), 2.1.12 on 25 July
  (security/stability changes), and 2.1.16 on 2 October (login screen changes).
  The public [iOS version history](https://apps.apple.com/us/app/monimoto/id1236727834)
  lists 2.4.2 on 25 July. The same day is the creation date of
  [Issue #1](https://github.com/Memphius/monimoto_hassio/issues/1). This temporal
  association is not proof of a server-side rollout, and the May commit
  establishes that a 417 was considered earlier than the July issue.
- [Official Monimoto support guidance](https://support.monimoto.com/hc/en-us/articles/44369586744087-Troubleshooting-Account-Login-and-Authentication-Issues)
  dated 8 December mentions outdated app releases and temporary login locks;
  it does not document the API error contract.

**Offline transport check:** extracted the exact legacy email-login method from
installed revision 9b21f228c755ca656fc120d7c9bf2e78ab91ea9e, replaced the
client/account identity with synthetic values and sent it only to a loopback
HTTP server using aiohttp 3.14.5 and a default ClientSession. The server observed
POST, HTTP/1.1, JSON, and no Expect header. A mock HTTP 417 JSON response with
the update-app message reproduced the integration's exception. No connections
to Monimoto were made. The legacy config flow uses HA's shared session and
neither it nor the login method explicitly supplies Expect. This lowers the
likelihood of a conventional [RFC 9110 Expect failure](https://www.rfc-editor.org/rfc/rfc9110.html#name-417-expectation-failed)
but does not exclude behavior from production session configuration or
intermediaries that were not captured.

**Android model comparison:** a targeted DEX inspection of JSON adapters
identified four fields in the current AuthData model, covering email, phone,
account identity and locale/language, the same semantic categories present in
the historical HA email-login payload. The challenge and refresh model classes
still exist (five and one declared fields respectively). No explicit
app-version or attestation category was found within AuthData. This checks model
categories, not actual values, transport headers, interceptors, server policy
or iOS implementation, and is not proof of a complete authentication contract.

Working diagnosis: the evidence favors application-level rejection of a
legacy client or its authorization/metadata over a standard Expect failure,
basic connectivity failure, tracker subscription issue, or absent additional
login-body field. The independent official-app test establishes a working
account, not a supported independent API credential. The exact server-side
condition remains unverified. No production tokens, requests or settings were
changed.
