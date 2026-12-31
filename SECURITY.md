# Security policy

Report suspected vulnerabilities privately to the repository owner. Use GitHub private vulnerability reporting when enabled; otherwise establish a private reporting channel before sharing exploit details. Never include live access tokens, passwords, or private task data in public issues.

Current source uses Argon2id migration, credential-bound sessions/JWTs, CSRF protection, owner-scoped integration tokens, restricted outbound notification transport, private atomic credential/backup files, non-root containers, and dependency locks. These controls do not certify a deployment as secure.

Version 15.00.01 includes experimental native MCP and per-user OAuth, disabled by default. Enable it only with an HTTPS application origin and exact OAuth callback allowlist. Access is scoped to the connected account's tasks, including for administrators; assignment transfers only owned, active, standalone tasks to eligible users. Never weaken callback matching, resource binding, scope checks, ownership checks, or browser CSRF protection to troubleshoot a connection. The existing private GPT Actions tokens and native MCP OAuth credentials are separate and cannot be substituted for each other.

Use **Profile → Connected applications** to revoke an MCP connection. Disabling MCP hides its endpoints but does not revoke stored connections; revoke first if later re-enablement should require fresh consent. Password changes and signing-key rotation invalidate relevant access. Protect full SQLite/settings backups because they preserve OAuth state and retry records. JSON exports omit that state and cannot preserve MCP retry protection. See [MCP_TESTING.md](MCP_TESTING.md#authentication-and-storage) for lifetime, replay, storage, and rollback details.

Operate behind HTTPS and a narrowly trusted proxy. Protect/encrypt the database and backups, restrict inbound/outbound network access, configure shared edge rate limits where needed, and run one application scheduler process unless job coordination is implemented. Do not enable public demo mode on real data.

## Administrator recovery

The local reset command reads the password from a hidden prompt or through `--password-stdin` in a noninteractive session. Follow [the recovery procedure](README.md#administrator-recovery). Keep the first-run credential file and any automated reset inputs private. Rotate credentials if earlier commands left copies in logs or shell history.

## Notifications and TLS

SMTP with STARTTLS and outbound HTTPS notification requests use the system trust store, check the certificate and hostname, and require TLS 1.2 or newer. Install internal CA certificates in the container trust store before using private SMTP servers. Review the tasks that share a tag before routing it to an external provider. Friendly names affect display only. Outgoing notifications can include the original task data and tags.

## Release verification

Run dependency audits in a development or CI environment with the full lockfiles. Review the [current validation guide](VALIDATION_REPORT_15.00.01.md) and the GitHub Actions run for the exact deployed commit. [AUDIT_REPORT.md](AUDIT_REPORT.md) records the historical 00.13.00 review. The supported container/test matrix is documented in README; unreviewed dependency major upgrades and unsupported historical builds are not covered by the maintenance validation. Local MCP protocol and browser tests do not establish live ChatGPT compatibility or provider delivery. Public HTTPS and live ChatGPT login, refresh, isolation, and revocation remain operator acceptance checks.


## Static analysis

CI runs Bandit at low severity and above. A second scan uses `--ignore-nosec` and records the unfiltered JSON. The checker in `scripts/check_bandit_exceptions.py` verifies the four existing, rule-specific annotations. They cover the container bind address, the public demo login, a fixed SendGrid HTTPS URL and escaped link markup. Review any change to those lines. New warnings and new exceptions fail CI.
