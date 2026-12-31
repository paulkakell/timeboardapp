# TimeboardApp 15.00.01 validation guide

Use [PR #61](https://github.com/paulkakell/timeboardapp/pull/61) for review history. For release evidence, match the commit in RELEASE_MANIFEST.json to the corresponding [Actions run](https://github.com/paulkakell/timeboardapp/actions/workflows/audit.yml). Use the artifacts for that commit.

## Website and 404 handling

- Run `python scripts/sync_docs.py --check` and `python scripts/release_metadata.py --check`. Confirm the shared template generates every header and the current link matches each page.
- Run `python -m pytest tests/test_site_navigation.py tests/test_site_integrity.py`. Verify link order, root-relative assets, accessible controls, complete references and internal destinations.
- With the development requirements and Playwright Chromium installed, run `python scripts/site_smoke.py`. Check every page at 1440 and 390 pixels, including the generated API reference, license, community and 404 pages. The local server also returns the custom HTML with HTTP 404 at a nested missing address. Check the Menu button, keyboard focus, Escape, touch, navigation back to Docs and resizing through the 980-pixel breakpoint.
- After deployment, visit [the website](https://timeboardapp.com/), check the new version, and follow links from a missing address without changing its path first.

## Application and security

- Inspect both Python 3.12 and 3.13 artifacts for test counts, skips, coverage, installed versions and advisory results. Check rollback after retention errors, cancellation after a failed backup, authorization boundaries, stored settings, queue completion, scheduled jobs, OAuth and recurrence.
- Inspect `bandit.json` for low, medium and high findings. Compare `bandit-raw.json` to the four annotations listed in [the security policy](https://github.com/paulkakell/timeboardapp/blob/v15.00.01/SECURITY.md). CI rejects new exceptions. Review CodeQL and dependency alerts for the release commit.
- Inspect the browser artifact for npm audit, static pages, application login, nested tasks, calendar and MCP consent. Verify both normal and MCP-enabled containers start as non-root and pass health and access checks.
- Rehearse production-specific database restoration, external notification delivery, certificates and live client acceptance separately with controlled data.
