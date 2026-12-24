# Testing locally

[Deutsch](LOCAL-CI.de.md) · [Back to README](../README.md)

## Test your working tree

On Linux, use Python 3.13, the [development tools](../requirements-dev.txt) and Bash. Run the checks as a regular user from the project root.

```bash
make check
```

The [Makefile](../Makefile) runs Ruff, mypy, Python and shell tests, and `compileall`. The [simulated Linux server](../tests/test_native_game.py) checks that the listener and game can take turns using one local UDP port. This needs no Wine installation or game download.

## Test the last commit with Docker

[run-local-ci.ps1](../scripts/run-local-ci.ps1) creates a temporary Git worktree at **`HEAD`**. Uncommitted edits and new files outside that commit are absent from this run. You'll need PowerShell 7, Git and Docker with Linux containers, Buildx and Compose v2.

```powershell
pwsh -NoProfile -File ./scripts/run-local-ci.ps1
```

The script checks Python and shell code, renders the Compose and Portainer templates and builds the AMD64 image. The smoke test imports the supervisor, starts SteamCMD and creates a Wine prefix under Xvfb. The local image remains available as `no-one-survived-server:ci`.

## Test with the dedicated server

```powershell
pwsh -NoProfile -File ./scripts/run-local-ci.ps1 -NoCache -FullRuntime
```

This run downloads several gigabytes into a separate Docker volume. It wakes the server on the query port and waits for an A2S reply. After a minute with no players, the game must stop automatically and the listener must reclaim both ports. The second wake uses the game port. After another A2S reply, the test runs `nosctl sleep` and waits for both UDP ports again. Published ports bind to `127.0.0.1`. The test doesn't join the game with a client.

| Switch | Effect |
|---|---|
| `-NoCache` | Build the image without the Docker layer cache. |
| `-Integration` | Install, wake and stop the dedicated server. |
| `-FullRuntime` | Check both wake ports, A2S, automatic sleep and manual sleep. |
| `-Audit` | Check Python development tools with `pip-audit`. |
| `-KeepWorktree` | Retain the temporary worktree for debugging. |

## What runs on GitHub

The [publish workflow](../.github/workflows/publish.yml) builds and scans the image before pushing it to GHCR. A Git tag such as `v0.1.7` produces the image tag `0.1.7`. Stable versions can also advance `latest` and the minor version tag. A tag push creates a GitHub release linking to the [changelog](../CHANGELOG.md) at that commit. A manual run on a branch publishes an image tagged with the commit SHA.

The [Trivy check](../scripts/check-image-vulnerabilities.sh) requires a Debian package scan. It blocks publication for HIGH or CRITICAL findings with an available fix. Review CRITICAL findings without a fix manually. The log counts affected packages for each advisory but lists each recognized CVE or GHSA ID only once per message. The full report stays on the runner.
