# Release gates — 0.1.9 candidate

Status: development only. No HACS release or production update.

## Checks

- Unit tests cover the existing route policy, legacy token reads, HTTP errors,
  privacy, localization and the restart-aware refresh marker.
- Separate HA lifecycle CI uses a pinned testing dependency and fake session.
  It creates a synthetic legacy config entry and checks registry identity across
  reload. It is not a test of migration of an actual production instance.
- No new APK routes are enabled. See the route inventory in
  [APK research](apk-research-0.1.8.md).
- Existing config version, token structure and unique ID formulas remain unchanged.
  An optional config-entry marker is additive; read-only setup does not add it.
- Config-entry updates do not guarantee immediate durable disk writes; see
  [token compatibility](token-compatibility.md).

## Required before 0.2.0

1. Obtain vendor-confirmed independent client credentials and refresh contract.
2. On a separate authorized account, test new login, naturally expiring token,
   rotation, config-entry restart, and regular read-only polling.
3. Run at least 24 hours of normal polling and observe a successful renewal.
4. Verify legacy entity IDs and options in an isolated migration test, and review
   remaining issues, documentation and secrets. Never test using a duplicate of
   a production refresh token. Keep the official Monimoto alarm app active.
5. Obtain explicit production upgrade and release approval. A backup does not
   undo server-side token revocation.

Missing vendor authorization is a release blocker, not a reason to bypass HTTP
417 or emulate app registration. No tracker command is needed for these tests.
