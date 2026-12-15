# Owner-only supply rollout: operator checklist

This describes a later, separately authorized release. Do not run the public
`online/deploy.mjs` for it: that CLI builds the public entry and manages live
routes/bindings. This change must not create or alter DNS, custom domains, the
guest configuration, or any public R2 access. Do not execute the production
steps based solely on this document.

## Inventory and prerequisites

- Read the active Worker version and the custom domain. Record the active
  version, current owner and guest binding identities, exact existing owner
  and guest catalog pins, and approved artifact digest in a private change
  record. Redact credentials, cookies, recovery IDs, catalog contents and
  user history from console/logs; the read-only inventory need not inspect
  any real history data.
- Retain the existing `guestHandler` production entry and its owner
  authentication. Pin the existing owner base independently of the addendum;
  preserve the guest DB, bank, catalog, authorization and rate limit bindings.
  Verify the owner bank and guest bank are separate and neither has a public
  access domain. Do not use an isolated testing key, anonymous browser
  identity, a public URL for R2, or install a route for workers.dev previews.
- Verify educational reuse scope and original/modified attribution. The
  [official reuse FAQ](https://www.shiken.or.jp/shiken/faq/faq08/000082.html)
  says published papers may be used for education without permission or fee
  under its conditions and requests usage details by email; resolve whether
  any notice is required for this particular owner-only rollout before release.
  Do not notify an external recipient without the owner's separate approval.
- Run the exact version and scope privately first, on a dedicated disposable
  copy. Never put server credentials, owner material, approvals with problem
  contents, or learner history in Git. Existing C, E and F are not evidence
  for calibrated D, and no other scope is inherited.

## Back up before touching the live system

1. Start a limited maintenance window with explicitly authorized access.
   Take the owner D1 [Time Travel bookmark](https://developers.cloudflare.com/d1/reference/time-travel/)
   if supported and a private offline D1 export. Get only the necessary
   read/write permissions. Export the state of the overlay head and all
   withdrawal rows (or record that the tables do not exist).
2. Preserve the active deployment, exact owner/guest catalog manifests, and
   all immutable objects referenced by present or historical attempts
   (including the separately stored generated bodies still retained).
   The D1 backup is not a substitute for backing up object data.
3. Restore to an isolated copy. Check foreign keys and database integrity;
   compare record counts and digests for attempts, saved answers, grades,
   analysis and skills; resume one saved synthetic attempt on that copy.
   Don't put real backup data on a public test host.

## Stage and enable (only with separate permission)

1. Prepare the owner overlay in a private filesystem using the read-only
   copy of the exact current owner catalog and the selected, approved C/E/F
   material. No merge into, replacement of, or upload to the guest catalog.
   Reject owner manifest changes, duplicate/existing identifiers, a stale
   base digest, any object digest mismatch, or a missing required object.
   Use the offline packer (it does not contact Cloudflare):

   ```sh
   umask 077
   cd online
   CATALOG="$OWNER_BASE_PIN" SETS_PIN="$CHECKED_SETS_PIN" BANK_PIN="$CHECKED_BANK_PIN" \
     node personal-rollout-pack.mjs "$EXACT_OWNER_BASE_JSON" "$CHECKED_SETS_JSON" \
       "$CHECKED_BANK_JSON" "$NEW_PRIVATE_OUTPUT_DIR"
   ```

   Inspect the printed counts, `overlay.sha256`, and immutable `objects/`
   output. The legacy manifest is not in the upload set. Store the verified
   old version and overlay descriptor separately.
2. Copy only the new immutable objects to the existing private owner bank.
   If a digest already exists, verify its bytes rather than overwriting it.
   Read back and validate every new digest and binding type. Abort if any
   private object becomes reachable via r2.dev or a public custom domain.
3. Apply only the additive owner D1 migration (no SQL touching old sessions
   or grading rows). Do not touch guest D1. Deploy the reviewed code with the
   original bindings, old catalog pins and the new feature disabled first.
   [Worker versions](https://developers.cloudflare.com/workers/versions-and-deployments/)
   do not capture D1 or R2 state; record both generations independently.
4. Confirm guest and existing owner behaviors, old resumes/reviews and
   history. Set the trusted operator's new overlay configuration and use
   the release tool's conditional owner D1 head update. Check the exact
   expected prior head and generation; a failed condition is a stop, not a
   reason to overwrite the head. Never accept a pointer supplied by URL,
   HTTP JSON, cookies, a learner, or guest bindings.
   The audited configuration is `PERSONAL_STUDY_MODE=owner-v1` plus
   `PERSONAL_STUDY_PIN=<overlay digest>` on the existing owner-handler
   deployment, not the testing flags. After applying owner-only migration
   `0009_private_study.sql`, initialize a missing head under an inactive
   all-zero digest with generation 1 and an empty withdrawal list; check
   that the insert affected exactly one row. If a row already exists, don't
   reinitialize it. Set the staged active digest with an exact
   `WHERE id=1 AND catalog=? AND cpin=? AND generation=?` guard and
   increment generation exactly once. Check one affected row; read back
   to confirm the digest and unchanged withdrawal list. This migration
   doesn't support a cross-base rebase: if the existing owner base pin
   changes, stop and rehearse the new configuration rather than resetting
   the study head.
5. Smoke only with an agreed test session, not the owner's real history:
   owner catalog list, new C and E/F selection, one save/reload, test
   submission, and old reviews. Confirm no guest/unauthenticated item or
   answer visibility, no terms change, no unexpected spend and no DNS change.
   Regenerate the sanitized release note after this live smoke. A loopback
   rehearsal is not a live smoke.

## Stop new supply without losing history

- Disable the additive head with the guarded operator operation first. Retain
  the running code, archive manifest and all immutable objects required by
  started sessions. Do not delete an object to turn off discovery. On an
  item/edition rights or validity issue, withdraw its applicable approval
  and archive the old version for already-started/completed access only as
  allowed. Never reactivate a withdrawn or retired version from a backup.
  For a full stop set the digest to 64 zeroes and advance generation with
  the same exact guard; do not delete the row or unbind the descriptor that
  already-started owner practice uses to resolve historical versions.
- Verify legacy and started private sessions still resume/review; compare
  submitted history and analysis without retaining actual learning data in
  logs. A pre-feature Worker rollback may not understand new frozen versions;
  prefer deactivation with current compatible code until backward reads are
  verified. Never rewind a live D1 simply to revert the new supply.
- On missing CAS, conflicting active head/generation, scope mismatch,
  answer exposure, non-reproducible grade, or unexpected owner/guest
  change: stop, keep the approved previous states immutable, and investigate
  on a copy. The default safe state is no new supply; delayed activation
  must not break old sessions.
