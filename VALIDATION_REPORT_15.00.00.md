# TimeboardApp 15.00.00 validation guide

Use the [release pull request](https://github.com/paulkakell/timeboardapp/pull/58) for pre-merge results. For the published source, match the commit and workflow URL in `RELEASE_MANIFEST.json` to the [GitHub Actions run](https://github.com/paulkakell/timeboardapp/actions/workflows/audit.yml). A passing check on an earlier commit does not validate later changes. This guide records what to check. Results, warnings, skipped steps and advisory counts belong to the corresponding run.

## Release checks

| Area | Evidence to inspect |
| --- | --- |
| Python 3.12 and 3.13 | Install both hashed locks, run `pip check` and the full pytest suite, and inspect JUnit and coverage artifacts for both runtimes. |
| Security controls | Check local-only view changes, recurrence field boundaries, hidden and noninteractive administrator recovery, TLS settings, token revocation, session protections and owner isolation. |
| Notifications | Check generated and existing tags separately and together, friendly labels, user isolation, changes to a service, deletion, schema upgrade and JSON round trips. |
| Nested tasks | Check branch ordering, parent links, validation errors and permission-dependent actions on desktop and mobile. |
| Dependencies and static analysis | Inspect the Python audit, npm audit, Bandit results and GitHub code-scanning alerts at the checked revision. Review any exceptions against the installed versions and actual runtime configuration. |
| Application and website | Verify generated routes, package reference, release badges, internal links, vendored files, licenses, browser smoke tests and the isolated OAuth callback. |
| Container | Check a clean build, matching revision and version labels, non-root startup with a read-only root, health and isolated MCP discovery and authentication. |

## Operator acceptance

Use a private staging copy with controlled test accounts and synthetic data. Keep production passwords, task content, OAuth state and provider secrets out of uploaded evidence.

1. Upgrade from 00.14.01 with a consistent backup. Verify `/healthz`, login and previously configured notifications. Test a rollback with the matching prior image and database.
2. Reset a staging administrator interactively and with protected input. Confirm that no password appears in command output. Verify that the previous credentials no longer work.
3. Send a test message through an approved provider. Check the SMTP hostname and private CA trust if applicable. Confirm matching on the intended account and the correct tag when two services share a tag.
4. Verify reverse-proxy HTTPS, accepted request sizes and rate limits. For enabled MCP, test registration, consent, cancellation, a disposable task, refresh and disconnection with the intended client.
5. After website publication, check [the homepage](https://timeboardapp.com/), [upgrade guide](https://timeboardapp.com/docs/deployment.html#upgrade) and [API reference](https://timeboardapp.com/docs/reference.html) for 15.00.00.

The release workflow publishes source archives and checksums. Provider delivery, public TLS, production database recovery, live client acceptance and the security of an installed instance require independent verification.
