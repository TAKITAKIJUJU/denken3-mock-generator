# C27: owner-only overlay cutover (operator, no implicit deploy)

Use the previously approved C/E/F artifacts; no public/guest scope changes.
Do not run the public deploy helper. Keep the original production entry
and guest dependency graph byte-identical; place the fixed Git owner code
under a separate module namespace and verify the owner shell's CSP.

1. Capture exact active and latest predecessor version, module hashes,
   non-secret settings and type/name inventory for inherited secrets. Save
   independently recoverable owner D1 schema/data and its Time Travel
   reference. Hash and retain the R2 closure for the owner catalog and
   existing attempts. The guest catalog is backed up without touching the
   guest DB. Restore offline and verify the DB and object hashes.
2. Build the actual overlay with `personal-rollout-pack.mjs` and independently
   pinned approvals. Deploy only to the same existing private owner R2.
   Check each key's absence; never overwrite an existing value. Read back
   each new content-addressed object. Stop on any mismatch or ambiguous
   result, and inspect actual resources before retrying.
3. Apply only the checked owner migration `0009_private_study.sql` and seed
   the all-zero pointer if no head exists. Verify the exact unchanged
   base, expected generation, withdrawal state and absence of new history;
   do not recreate or modify existing user/guest data.
4. Use the offline `personal-owner-bundle.mjs` builder for the production
   version candidate. It requires the previous module SHA aggregate and
   the verified overlay SHA from a separate change record, and refuses
   divergent active/latest. Verify the compiled candidate with
   `personal-owner-check.mjs` in Miniflare using separate disposable DBs and
   private backups. Never reuse production cookies or credentials.
5. Upload a new Worker version (not an in-place script replacement).
   Require strict inheritance of all existing bindings; only the two new
   plain-text personal-study bindings are additions. Compare every
   resolved binding and runtime limit to the predecessor with active
   settings still unchanged. If version metadata cannot prove inheritance,
   refuse to deploy it. Do not modify routes, DNS or preview access.
6. With the head still inactive, deploy the verified version; verify guest
   and existing owner sessions remain compatible. Activate with a single
   conditional head update matching the full base/pin/generation.
   Verify readback, then check live guest pages. If no authorized test
   session exists, do not create attempts or submit into the owner's
   learning history; perform the real learner's first check separately.

To stop, compare-and-set the head to its all-zero pointer and advance the
generation while preserving withdrawals. Retain every immutable object and
the compatible Worker and descriptor needed by previously started attempts.
Do not clear or blindly restore the live D1. Roll back code only if it can
read all existing attempts without reenabling withdrawn/retired supply.
