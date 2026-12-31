# TimeboardApp 15.00.00

December 31, 2026 · Previous version 00.14.01 · [Upgrade guide](https://timeboardapp.com/docs/deployment.html#upgrade)

## What changed

- **Notification tags** ([#15](https://github.com/paulkakell/timeboardapp/issues/15)). Open **Profile → Notifications** and edit a service. Choose an existing task tag or type a new one. A friendly name changes how its badge appears to you. Filters, copied tags and outgoing tag lists retain the stored value. The generated service tag still works. A service matching both tags receives one event per change.
- **Nested subtasks** ([#33](https://github.com/paulkakell/timeboardapp/pull/33)). The editor groups each branch under its parent. Follow parent links and use authorized controls on desktop and mobile. A validation error preserves the task hierarchy.
- **Security and maintenance.** Desktop and mobile view switches use local return paths. Duration parsing rejects malformed input. The release updates Python dependencies, vendored Bootstrap and FullCalendar assets, the container base and build tooling. Dependency auditing now runs in the development and CI environments.

## Breaking changes and migration

**Administrator recovery.** Replace scripts that use `--password`, `--print` or an automatically generated recovery password. The local command now prompts twice without echoing input. Use at least eight characters and at most 1,024 UTF-8 bytes. First-run setup still uses the private initial password file.

```sh
docker compose exec timeboardapp python -m app.cli reset-admin
```

For automation, supply a single line from a protected file on the host. Check the account name before using the optional `--username` argument because this command can create or promote an administrator.

```sh
docker compose exec -T timeboardapp python -m app.cli reset-admin --password-stdin < /protected/password-file
```

**Recurrence.** Limit each of `recurrence_interval` and `recurrence_times` to 255 characters. Check clients that submit unusually long values or descriptions alongside durations. Use a duration such as `1h 30m` without explanatory text.

**TLS.** SMTP with STARTTLS and HTTPS notifications require TLS 1.2 or newer and verify the server certificate and hostname. If the SMTP server uses a private certificate authority, install the CA in the container’s system trust store before switching versions. Check delivery with a controlled recipient.

**Data.** On startup SQLite gains two optional notification service columns, `routing_tag` and `tag_label`. Existing services retain their generated tags. The notification API and JSON backup format include both settings. Review matching tasks before sending notifications to an external provider.

**Backup integrity.** An import stops if its safety backup fails. The importer rejects malformed or duplicate notification records and rolls back storage failures. Older backups can omit optional notification sections. If Timeboard cannot read its outbound policy it stops external delivery until configuration is restored.

## Upgrade and verify

Stop writes long enough to take a consistent backup of the full SQLite database and settings. Preserve the previous image, signing keys, environment and local Compose changes. JSON exports omit MCP authorization and retry state. Use a clean checkout with the correct private data directory.

```sh
git fetch origin --tags
git switch --detach v15.00.00
docker compose config -q
docker compose up -d --build --force-recreate timeboardapp
curl -fsS http://127.0.0.1:8888/healthz
```

Adjust the host port if needed. Confirm version `15.00.00`, then verify sign-in, nested subtasks, recurrence and notification delivery. Native MCP remains experimental and disabled by default. Preserve any exact OAuth callback overrides. Upgrades from before 00.13.00 also require the earlier [authentication migration](https://timeboardapp.com/docs/deployment.html). Check the workflow run recorded in `RELEASE_MANIFEST.json` for build and audit evidence. Installing the source is a separate step from publishing the release.

## Rollback

Stop writes and preserve the latest state. Reconcile task edits, credential changes and revocations made since the backup. Restore the matching earlier image, settings and database together. Version 00.14.01 cannot use the new notification settings. Verify login, connection permissions and delivery before reopening access.

## Commit notes

```text
Release TimeboardApp 15.00.00

Protect administrator recovery and notification TLS.
Limit recurrence input and keep view switches local.
Support existing notification tags, friendly labels and nested subtask controls.
Refresh dependencies, release checks, installation instructions and website guides.
```
