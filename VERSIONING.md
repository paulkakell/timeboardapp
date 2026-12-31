# Versioning and release procedure

## Version identity

The authoritative version is `APP_VERSION` in `app/version.py`. Use two digits for each component (release.feature.fix). The current fix release advances from `15.00.00` to [15.00.01](RELEASE_NOTES_15.00.01.md). Its Git tag is `v15.00.01`. The npm manifests use `15.0.1`.

A change to the release component can introduce breaking behavior. Document migration and rollback steps with the change. A feature release adds compatible capabilities and a fix release preserves the interface. See the [15.00.00 release notes](RELEASE_NOTES_15.00.00.md) for the administrator recovery change, notification fields and recurrence limits.

## Prepare a release

1. Update `APP_VERSION`, `release.json` (date, previous version, classification and PR), both npm manifest roots, the Docker OCI version label, and the Compose image tag.
2. Add a classified changelog entry, `RELEASE_NOTES_<version>.md`, validation guidance, rollback requirements, and copyable commit notes. Preserve historical reports and tags.
3. Update current README/website source-version notices. Run `python scripts/sync_docs.py`, then `python scripts/release_metadata.py`. These generate route/dependency metadata, the sitemap, an accessible local version badge, and consistent badge blocks in the README and every website HTML page.
4. Run `python -m pytest -q`, `python scripts/sync_docs.py --check`, and `python scripts/release_metadata.py --check`. CI repeats the full suite on Python 3.12/3.13 plus audits, browser checks, and a fresh container build.
5. Merge only the checked PR head. All pushes to `main` still run full CI. After those checks, a read-only release-intent job compares the literal application versions at the push event's `before` and `after` commits. If the version increased, the gated write-capable release job publishes `v<APP_VERSION>` at the exact checked commit with source archives, notes, and a checksum manifest. If the version is unchanged, publication is skipped; no existing tag or asset is inspected for replacement or modified. Source commits after a published release remain unreleased until a new version is assigned. A conflicting tag, incomplete release, non-ancestor push history, version decrease, or stale main branch still blocks a release attempt. Existing releases are never overwritten.

## Release-intent examples and recovery

- Ordinary push: deleting historical documentation while keeping `APP_VERSION = "00.13.01"` runs all CI checks and emits `publish=false`. No release is requested.
- New release: a push that advances `00.13.01` to `00.13.02` emits `publish=true`, including when the version change is followed by release-note commits within that same push. Update all release metadata before merging.
- Explicit retry: select `workflow_dispatch` on `main` to request publication after all checks. A release already published at that exact commit is a no-op. A tag pointing elsewhere is still an error; assign a new version instead of moving or deleting the tag.
- Initial publication or missing history: a zero/missing `before` commit is not guessed. Use a reviewed explicit manual run for initial publication. The intent and publication checkouts use full history (`fetch-depth: 0`) so normal push ranges are available.
- `python scripts/publish_release.py --plan` performs no GitHub API calls or writes. In a main-branch Actions context it appends a literal `publish=true` or `publish=false` to `GITHUB_OUTPUT`. Invoking the publisher without `--plan` repeats the same intent check before any publication API calls.

The historical failed job in run 36261828606 correctly refused to move `v00.13.00`; the defect was requesting publication for a later unchanged-version push. Re-running that historical job executes its original commit, not this correction. Keep the old run as evidence and use the new checked workflow after this patch is merged.

The publisher uses only the scoped Actions token, reads tracked files through `git archive`, and never includes local settings, databases, or working-directory secrets. Only its job has `contents: write`; PR validation cannot publish. This publishes source, not a registry image or a running application.

## Badge semantics

The local source-version badge derives from `APP_VERSION` and links to the exact release tag. The live CI badge explicitly selects `branch=main&event=push`; it must not display another branch's result or a hardcoded passing image. Python badges describe tested runtimes, not every supported interpreter. Separate **private GPT Actions** and **native MCP (opt-in)** badges describe available interfaces; they do not claim live ChatGPT acceptance or integration certification. The MIT badge links to the tracked license. No static vulnerability-free or coverage claim is used.

## Historical MCP preview

The fixed `mcp-issuer-test.1` tag and assets remain at their original tested
commit. Its one-time branch publication job was retired for the main merge so
later commits cannot try to republish that fixed tag. The historical publisher
and its safety tests remain in source. Current numbered patches use the normal
checked main-branch release process, not the preview publisher.

## Rollback

For 15.00.01, keep the 15.00.00 image, settings and a consistent database backup. No schema change separates these builds. To revert, stop writes, preserve current data, restore the previous image and check login, reminders and notification delivery. The earlier version lacks the single-pass duration parser and the additional purge safeguards. Do not restore an older database over new writes.

For 15.00.00, preserve the 00.14.01 image and a consistent backup of the full SQLite database, settings, environment and signing keys. The upgrade adds optional notification routing and display fields. The earlier code cannot use those settings. Before reverting, stop writes and preserve a second snapshot so recent changes can be reconciled. Restore the earlier image and matching state together, then check login, task schedules and notification routing. Reverting the database may also undo password changes and revocations. Review credentials and active connections before reopening access.

### Earlier releases

For 00.14.01, retain the 00.14.00 image and consistent database/settings backup.
There is no additional schema migration or signing-key change. A rollback removes
issuer identification and can prevent new stable-callback ChatGPT connections;
it does not undo task edits. Preserve exact callback overrides already in use.


For 00.14.00, retain `v00.13.02`, the old running image, and a consistent full database/settings backup before upgrading. MCP creates five additive tables only when enabled; the older source ignores those tables. Setting `TIMEBOARDAPP_MCP_ENABLED=false` and recreating the container disables the MCP/OAuth routes without undoing task mutations. Revoke connections before disabling if later re-enablement must require consent again. JSON task exports omit OAuth state and retry history, so they are not substitutes for the full backup. See `MCP_TESTING.md` for account, credential, and schema details.

For upgrades crossing the 00.13.00 authentication change, retain `v00.12.03`, its release artifacts, the old running image, and a matching pre-upgrade database plus settings backup. A source revert does not roll back running containers or migrated password hashes. For a source rollback, revert the merge commit with `git revert -m 1 <merge-sha>` on a new reviewed branch, assign a new forward-moving release version, and do not move existing tags. For an application rollback, restore the old image and matching data together after preserving and reconciling any post-upgrade writes. Test this on staging before production. Historical release notes preserve the separate community/workflow rollback guidance for 00.13.02.
