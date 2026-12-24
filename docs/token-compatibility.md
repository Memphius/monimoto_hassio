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

## 0.1.9 update

An optional boolean `refresh_pending` is written into the existing HA config
entry before dispatching a renewal request (after credentials and cooldown
checks). Successful renewal submits the new token and clears the marker in the
same config-entry update. The marker is retained on ambiguous errors; a new
client honors a stored pending marker. Explicit 400/401/403/417/422/429 responses
clear it, under the assumption that these indicate rejection. A marker storage
failure blocks further automatic renewal. A valid unexpired access token can
still be used for reads. Explicit successful reauthorization clears the marker.

Legacy entries without the marker load unchanged, and there is no config-entry
schema version bump or initial write. HA schedules config-entry disk saving;
this is not a transactional disk journal. Abrupt termination before the
scheduled save, restoring an old backup, or a server-side rotation outside the
client can still cause loss of a session. Do not copy production credentials for
testing. The new isolated HA lifecycle test checks setup, registry stability,
reload, unload, and no refresh on an unexpired synthetic legacy token.


## 0.1.10 update

A separate local authentication guard pauses authentication for at least two
hours after a 417 response and honors 429 Retry-After cooldowns. It is shared
between clients recreated in a single HA setup flow, so editing input does
not cause repeated rejected requests. The guard checks before starting a
refresh-pending write. A previously valid bearer token is not deleted by the
guard; already-authorized reads can still proceed subject to the normal
request policy. The guard is in-memory and expires or disappears on a new
flow or process restart. It is not proof of vendor rate-limit behavior, not a
workaround, and not a guarantee of continued access.

The explicit refresh-pending marker from 0.1.9 is unchanged. No production
credential was accessed or used to validate the new code.
