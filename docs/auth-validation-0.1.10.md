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


### Historical Android archive comparison — 24 December 2026

The owner supplied three older XAPK archives for offline comparison with 2.1.21.
No app was installed or executed. The archives declare the same package name
(com.monimoto.android) and the following build IDs and SHA-256 digests:

| Version | Build | Archive SHA-256 |
| --- | --- | --- |
| 2.1.1 | 86398724 | 3b3e1313f0eabc6e3a3e286034b3d3b8a9bd526aa83a920eb1b9c07790b934d6 |
| 2.1.4 | 90142859 | 3c5502cfba19ee9c8752f9c1a836394daf03ee8a64b08c68e70a95aff9348314 |
| 2.1.12 | 96568348 | c026873e0855918e17d6948de0b47c9d7f19216144b0fb9fedbde6d4a2833b5a |
| 2.1.21 | 109167483 | 9b7b424ebecd29066eca03dcfbabb0360c7e68a05f175e1430f407770b37e0f0 |

All four base APKs contain identical certificate bytes in their v2/v3 signing
blocks (matching certificate SHA-256). This comparison does not cryptographically
validate APK signatures or authenticate the publishing identity.

| Static observation | 2.1.1 | 2.1.4 | 2.1.12 | 2.1.21 |
| --- | --- | --- | --- | --- |
| Octopus service host | present | present | present | present |
| Known unique relative-route literals (25 previously identified) | 23 | 25 | 25 | 25 |
| Login interface declarations | 2 | 2 | 2 | 2 |
| Confirm, refresh and app interface declarations (each) | 1 | 1 | 1 | 1 |
| AuthData / AppData / ChallengeConfirmation / RefreshToken field counts | 4 / 6 / 5 / 1 | same | same | same |
| Firebase Authentication library | 24.0.1 | 24.0.1 | 24.0.1 | 24.0.1 |
| Google Play Integrity library | 1.6.0 | 1.6.0 | 1.6.0 | 1.6.0 |
| reCAPTCHA library | 18.6.1 | 18.6.1 | 18.6.1 | 18.6.1 |
| Named Firebase Remote Config classes | 0 | 3 | 3 | 3 |
| Named remote-config defaults XML | absent | present | present | present |
| Recognized forced-update policy key categories in that XML | not found | 4 (2 Android, 2 iOS) | same | same |

The two additional known route literals in 2.1.4 concern location sharing;
they are not new login routes. DEX method annotations establish that login,
confirmation, refresh and app metadata operations are declared on the same
interface and use the same annotation type within each archive. The recognized
JSON adapter field categories also remain identical across versions. This does
not prove actual request values, runtime ordering, header contracts or
authorization. In particular, app metadata registration was already present
in March, so its existence is not an explanation for a newly introduced 417.

The binary XML defaults resource is byte-identical across 2.1.4, 2.1.12 and
2.1.21 (SHA-256 e03a204b4ba32bc00585879f61f3527c96bb66b394ea9018b3797dfe15eaa718).
The earlier archive still has DEX strings matching broad version-policy
patterns, so absence of the named Remote Config SDK and resource does not prove
absence of all version checks in 2.1.1.

The DEX instruction scan counted 61,063 / 62,054 / 62,113 / 62,435 methods
containing code; SDK-targeting invoke instructions outside the recognizable
Play Integrity and Firebase Authentication namespaces total 22 / 23 / 23 / 24
respectively (including five from the clear-text Monimoto namespace in 2.1.1).
Thus direct SDK references predate the documented July failure; differences in
obfuscation and indirect calls make it impossible to infer a new server-side
attestation requirement from these counts.

[Google's minimum-version Remote Config documentation](https://firebase.google.com/docs/remote-config/use-cases/minimum-version)
explains the general mechanism for client-side mandatory updates. The May
addition is a meaningful correlation with the integration API changelog and
subsequent 417 reports. It does not establish a backend rejection rule, remote
flag values, policy activation dates or the successful iOS client's request.
The strongest remaining diagnosis is changed client acceptance or version
policy, not a newly added login endpoint or a demonstrably new integrity SDK.

No raw APK material, nonpublic client identifiers, credentials, actual
configuration flag values or instructions to falsify client identity are
published. No requests were made to Monimoto, production sessions were not
touched, and no integration version was released.


### HTTP client and authentication sequence follow-up — 24 December 2026

A further offline DEX scan identified methods calling the recognizable OkHttp
request header-builder API. Counts are methods, not headers or network requests.

| Category | 2.1.1 | 2.1.4 | 2.1.12 | 2.1.21 |
| --- | ---: | ---: | ---: | ---: |
| Named OkHttp code | 8 | 8 | 8 | 8 |
| Other/obfuscated code | 13 | 13 | 16 | 16 |
| Total | 21 | 21 | 24 | 24 |
| Of total: recognizable Interceptor or Authenticator ancestry | 12 | 12 | 12 | 12 |

The three additional methods between 2.1.4 and 2.1.12 are in the
unclassified/obfuscated group, not newly identified Interceptor or
Authenticator implementations. This does not establish that these methods
participate in login or that existing interceptors are unchanged.

A bounded reverse direct-call graph within individual DEX files (up to five
calls) found two common callers of the confirmation and app metadata
operations in all four versions. A separate three-call analysis found a
relationship between package-version reads and both operations, and Remote
Config SDK calls in the three later versions. No direct or bounded
version-read relationship with the login operation or recognizable HTTP
header-builder API was identified by that analysis. The graph does not resolve
interface dispatch, cross-DEX callbacks or actual data flow, and common callers
are not proof of runtime execution order. The most useful working model is
an initial login challenge followed by confirmation and related app metadata
handling; any earlier version eligibility check and the exact registration
ordering remain unverified.

The [App Store history](https://apps.apple.com/us/app/monimoto/id1236727834)
lists release 2.8.0 with generic bug-fix notes and earlier versions 2.7.0/2.6.0
with connection-performance improvements. This does not document the iOS
authentication change, server destination, or authorization contract.
[Official Monimoto Business](https://monimoto.com/business/) describes fleet
and user management, location history and battery monitoring, but supplies no
API client registration instructions on the marketing page. The previously
identified Swagger page could not be retrieved via the available public web
retrieval tool. No independently issued client registration procedure has
been verified; this is not evidence that none exists.

**Loopback HTTP emulation:** added tests/test_auth_transport.py with six
tests exercising the candidate's actual aiohttp request implementation
against a synthetic 127.0.0.1 HTTP server. The adapter only maps four
previously reviewed operations to the local server. No real credentials or
vendor requests are used. Python 3.12.16 / aiohttp 3.14.5, 69/69 unit tests passed
locally (63 prior + six new). Scenarios: successful challenge/confirm/read
of an empty account; rejected login (417) before challenge; rejected
confirmation (417); rejected refresh (417); successful synthetic refresh;
rate-limit (429). In every test the server observed no Expect header.
The rejection guard prevents immediate repeats, a valid synthetic legacy
token can still read after rejection, and no replacement token is saved
on explicit rejection. The synthetic server's response logic is a fixture,
not reconstructed Monimoto server behavior; transport is local HTTP, not
a TLS or vendor connectivity test. No Android emulator was available, so
the APKs were not executed. The tests emitted aiohttp deprecation warnings
for BasicAuth and the auth argument; future aiohttp 4 compatibility should
be addressed separately. Runtime HA CI is not asserted from these local
tests.

**Release decision:** further independent real authentication still blocked
on a verified vendor-supported authorization contract. No production code,
installed HA configuration, account, tracker or session was changed; no
live sign-in, device command, registration or token renewal was performed.
