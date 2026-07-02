# Desktop Install

The public desktop install target should be one command per shell family.

For Linux and macOS:

```bash
curl -fsSL https://<blob-site>/install.sh | sh
```

For Windows PowerShell:

```powershell
irm https://<blob-site>/install.ps1 | iex
```

Use one product and one desktop codebase. The installer chooses the platform
artifact; it does not imply separate Linux, Windows, and macOS apps.

## Target Installer Behavior

The hosted `install.sh` should:

1. Detect OS and CPU architecture.
2. Choose the latest signed Blob Desktop artifact.
3. Download the artifact and checksum.
4. Verify the checksum before install.
5. Install into a user-owned location by default.
6. Create a launcher entry when the OS supports it.
7. Print the local server command if Blob server is not running yet.

Expected first artifacts:

- Linux x64/arm64: AppImage or tarball under `~/.local/bin`.
- macOS arm64/x64: notarized `.dmg` or `.zip` into `/Applications` or
  `~/Applications`.
- Windows x64/arm64: signed installer through `install.ps1`.

## Prototype Script

The repository includes `scripts/install-desktop.sh` as the future hosted
`install.sh` shape. For now it supports source installs from this repository and
prints a clear message when hosted release artifacts are not configured.

Local source install:

```bash
scripts/install-desktop.sh --from-source
```

Do not curl-pipe unreviewed scripts during development. The curl command is the
public distribution goal once artifacts, checksums, signing, and the real domain
exist.
