# Security policy

[Deutsch](SECURITY.de.md)

## Reporting a vulnerability

Use GitHub's private vulnerability reporting under **Security → Report a vulnerability**. Do not open a public issue containing vulnerability details.

If private reporting is unavailable, a public issue may be used only to request a private contact method. Do not include technical details, proof-of-concept material or sensitive data in that issue.

Never include passwords, access tokens, private keys, save files or unredacted private network information in a report.

## Supported versions

Security fixes target the default branch and the latest published image release.

## Container settings

- Use Docker secrets or `_FILE` variables for passwords.
- Keep `WAKE_SOURCE_POLICY=private` or restrict source networks with `allowlist`.
- Keep the Docker socket out of the container and leave privileged mode disabled.
- Pin the image to a full version tag or digest.
- Keep [backups](docs/BACKUP-RESTORE.md) of `/data/saved` off the Docker host and test restoring them.
