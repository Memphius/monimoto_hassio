# Token compatibility and renewal safety (0.1.6 candidate)

## Release gate

Do not install this candidate over a working legacy account. A read with its existing
access token does not demonstrate that the refresh grant will remain authorized.
No authorized vendor client registration has been verified. New login and live
token renewal remain unverified. A valid configuration backup cannot reverse
server-side revocation or rotation.

The token schema (access token, refresh token, ISO expiration), config-entry schema
version and existing entity keys are unchanged. Existing credentials and entry
options are not cleared by the candidate. A valid unexpired legacy token is used
for reads without issuing a refresh solely because setup or restart occurred.
An expired token without vendor-issued credentials cannot be renewed by this candidate.

The successful refreshed token is submitted to HA's config-entry store before the
next request. This is not a guarantee of an immediate durable disk flush. On a
synchronous storage failure, the client retains the new token in memory and retries
local saving, without resending the old token. A crash or lost network response
during rotation remains an irreducible risk without vendor support.

## Offline tests

Fixtures use synthetic tokens and a fake HTTP session. No server, tracker or
production account is contacted. Tests cover legacy reads without writes, expired
legacy credentials, malformed responses, HTTP 401/403/417/429/503, rotation with
new credentials, omitted refresh token, concurrent renewal, saving and reloading
a serialized token, and local save failure. The tests do not validate actual HA
config-entry persistence or Monimoto's server behavior.

## Live validation plan (requires an authorized independent account/test environment)

1. Leave the existing installation and tracker alone. Do not duplicate its tokens.
2. Confirm vendor-issued client credentials and the supported refresh contract.
3. In an isolated HA installation, set up a dedicated test identity. Record only
   sanitized request status, refresh result and timestamps, not tokens or locations.
4. Let the test token expire naturally; verify a single refresh and a successful
   read. Restart and verify the saved token remains usable.
5. Check entity registry compatibility using a synthetic legacy config entry;
   verify the existing entity IDs, device identity and options survive an upgrade.
6. Only after these pass, agree an upgrade window and rollback plan for the
   production account. Monitor normal polling and token rotation for at least 24h.
   A 24h run alone is insufficient if no actual refresh occurs.

Do not force a refresh with the production refresh token from a second process.
See [RFC 9700 section 4.14](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14)
for the general risk of rotation and refresh-token replay; Monimoto's exact
policy has not been confirmed.

## 0.1.8 update

The runtime stops retrying a refresh grant after an ambiguous response, transport failure, or cancellation after the request begins. The guard is in-memory and cannot guarantee safety across a restart. No live token was tested. See [APK research](apk-research-0.1.8.md).
