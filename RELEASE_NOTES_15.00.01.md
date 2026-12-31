# TimeboardApp 15.00.01

December 31, 2026 · Previous release [v15.00.00](https://github.com/paulkakell/timeboardapp/releases/tag/v15.00.00) · [Upgrade guide](https://timeboardapp.com/docs/deployment.html#upgrade)

## Website

The same nine links appear on every page, including the generated reference and the page shown for a missing address. On a phone, open **Menu** to reach the same destinations as on desktop. Press Escape to close the menu and return focus to its button. The links remain available when JavaScript is disabled.

## Security and maintenance

- Include the [single-pass duration parser](https://github.com/paulkakell/timeboardapp/pull/60) that followed 15.00.00. Each recurrence field still accepts up to 255 characters.
- Address 29 silent exception handlers and 11 credential-related Bandit warnings. Preserve existing settings keys, OAuth values and both webhook header names. Remove the unused token from newly seeded demo notifications.
- Cancel an administrator purge if its safety backup fails. Roll back a failed scheduled cleanup of archived tasks and cleared notifications together. Report incomplete validation cleanup and stop using a session if rollback fails.
- Require Bandit checks at every severity level. A second scan with suppressions disabled verifies the four pre-existing, individually reviewed exceptions. No new exceptions were added.
- Test the shared header on desktop and mobile, including keyboard and touch interaction, a nested missing URL and resizing across the menu breakpoint.

## Upgrade

There is no database migration from 15.00.00. For older installations, read the [15.00.00 migration notes](https://github.com/paulkakell/timeboardapp/blob/v15.00.00/RELEASE_NOTES_15.00.00.md) for administrator recovery, database and SMTP changes.

Back up the complete SQLite database and settings consistently. Save the previous image, environment, signing keys and local Compose changes. Confirm that the backup directory is writable. Use a clean source checkout with the correct private data directory.

```sh
git fetch origin --tags
git switch --detach v15.00.01
docker compose config -q
docker compose up -d --build --force-recreate timeboardapp
curl -fsS http://127.0.0.1:8888/healthz
```

Adjust the port as needed. Verify version 15.00.01, sign-in, recurring tasks, scheduled jobs and controlled notification delivery. The public documentation updates separately. A source release does not upgrade running containers.

## Rollback

Stop writes and preserve current data and settings. Return to the 15.00.00 image with the matching configuration and verify access and jobs before resuming writes. This removes the newer parser and cleanup safeguards. Restore a database snapshot only after reconciling changes made since that backup, including password changes and revocations.

## Commit notes

```text
Release TimeboardApp 15.00.01

Share website navigation across all pages, including nested 404 responses.
Handle database, notification and maintenance failures explicitly.
Check all Bandit severity levels and preserve the single-pass duration parser.
```
