# C28: one study entry, unchanged dataset authority

This is an offline release candidate, not a command to deploy. No live history
is read by any local test. Use / for ordinary usage; registration and access-key
entry are not required for the public catalog. A valid existing private session
routes to the same screen and obtains only what the existing C27 grants allow.
The old /private-login remains optional in History for established access.
Guest and private history storage and identities are intentionally not merged.

## Security and compatibility contract

- Keep the C27 guest handler, material rules, owner handler, D1, R2, cookies,
  existing identity/recovery rules, catalog pins, and head authoritative.
  When both cookies are present, the original verified private-session test
  takes priority. The stable C27 owner identity and current head still gate
  the additional materials. Header, URL, IP, UA, and local storage grant
  nothing. There is no new credential or cookie.
- The common HTML contains UI code, never answer keys or an embedded catalog.
  API and shell replies are private/no-store, and Vary includes Cookie
  (API also varies on the view-scope marker). The bootstrap catalog response
  sets the marker for later API calls. It is learned from the actual
  same-origin response, not the first document (a cross-site entry can omit
  a Strict cookie). A mismatched marker returns the same generic 409 before
  any downstream action. Legacy clients without a marker still use the
  unmodified server-side ownership checks. The lightweight GET
  /api/view-scope uses the same check; Back/Forward cached tabs revalidate.
- The isolated rights inventory is not a release grant. The public candidate
  manifest is empty and not imported into the runtime. Do not copy the private
  overlay into guest R2 or change the strict guest catalog validation. No
  approved E/F category is implicitly authorized for D, no law practice is
  added, and no second C set is created.

## Reproduce the candidate offline

Use the exact C27 predecessor modules/metadata, the protected change record
and independent pins. The original full C27 module inventory was measured at
`5bcfa6cfa7aec9ef95094b11a1ee0bb668897630eaa23309064d86e82e14e683`.
Confirm an apparently newer active version before reusing the candidate.

```sh
cd online
ACTIVE_MODULES_SHA256=<reviewed-predecessor-inventory-sha> \
  PYTHON=<project-python> node unified-entry-bundle.mjs \
  <exact-C27-modules.json> <C27-metadata.json> <fresh-private-output-dir>
```

The C28 bundle changes entry.mjs and its owner wrapper, adds unified-entry.mjs,
and keeps the other 28 modules byte-identical. All 18 current bindings must
inherit their exact values from the active C27 version. There is no new binding,
head update or migration. Never copy a test authentication key into a Worker
version.

## Only after a separate deployment authorization

1. Confirm the active/latest versions, exact predecessor module hashes, public
   route, protected R2, both catalog pins, owner-addendum head/withdrawals and
   existing CPU limit. Preserve the current compatible C27 version and backup.
   If version, head or binding checks differ from the approved release record,
   stop; don't overwrite another deployment or reactivate old supply.
2. Prepare an inactive Worker version with strict inheritance from that exact
   predecessor, validate all 31 module hashes, binding values/types/secret names
   and runtime settings before deployment. Don't read/export secret values.
   Validate the candidate with isolated copies and disposable sessions.
3. Deploy only the UI/entry version to the existing host. Keep D1 head, D1/R2,
   DNS, previews, guest scope, rights and registration status unchanged. Read back
   the live version and no D1/CAS changes; check ordinary keyless pages and
   existing authorized access without making a live test attempt.
4. Revert an incompatible UI to the **C27 version with compatible owner overlay
   support**, not the old pre-C27 version. Keep the current head, withdrawals,
   catalogs and materials unchanged; verify old/pinned resumes, do not delete
   objects or reset D1. Only use the separate guarded stop procedure for a real
   material incident, and retain the descriptor for existing attempts.
