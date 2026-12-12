# Game settings and package sources

[Deutsch](UPSTREAM.de.md) · [Back to README](../README.md)

## No One Survived

The two Steam IDs serve different purposes. SteamCMD downloads the dedicated server. The game process receives the game's ID. See the [settings](../src/nos_server/settings.py) and [launch arguments](../src/nos_server/server_process.py).

| Setting | Value |
|---|---|
| SteamCMD | `2329680` |
| `SteamAppId` (Wine) | `1963370` |
| EXE | `WRSH/Binaries/Win64/WRSHServer.exe` |
| Launch arguments | `WRSH -server -stdout -FullStdOutLogOutput` |
| UDP | `7777` (Game), `27015` (Query) |
| `WINEARCH` | `win64` |

These settings were based on the template from [CubeCoders AMP](https://github.com/CubeCoders/AMPTemplates/blob/main/no-one-survived.kvp) ([Ports](https://github.com/CubeCoders/AMPTemplates/blob/main/no-one-survivedports.json), [Updates](https://github.com/CubeCoders/AMPTemplates/blob/main/no-one-survivedupdates.json), [Meta](https://github.com/CubeCoders/AMPTemplates/blob/main/no-one-survivedmetaconfig.json)). The image runs independently of AMP.

## What's in the image?

The [Dockerfile](../Dockerfile) uses `debian:trixie-slim`, stable Wine 11 packages from [WineHQ](https://dl.winehq.org/wine-builds/debian/) and Valve's [SteamCMD](https://developer.valvesoftware.com/wiki/SteamCMD). When investigating an update, you can read the Wine package version and the SHA-256 checksum of the original SteamCMD archive directly from the container.

```bash
docker exec no-one-survived cat /usr/local/share/nos/wine-package-version
docker exec no-one-survived cat /usr/local/share/nos/steamcmd-bootstrap-sha256
```

The [release workflow](../.github/workflows/publish.yml) pins the Debian digest and Wine package version for the build. It records the SteamCMD checksum at download time. SteamCMD updates itself on startup. Packages installed through APT can also change between builds.
