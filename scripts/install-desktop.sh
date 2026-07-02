#!/usr/bin/env sh
set -eu

usage() {
  cat <<'EOF'
Blob Desktop installer prototype.

Usage:
  scripts/install-desktop.sh --from-source

Future hosted shape:
  curl -fsSL https://<blob-site>/install.sh | sh

This prototype can build the desktop app from an existing repository checkout.
Hosted artifact download is intentionally not enabled until releases, checksums,
and signing exist.
EOF
}

detect_platform() {
  os="$(uname -s | tr '[:upper:]' '[:lower:]')"
  arch="$(uname -m)"

  case "$arch" in
    x86_64 | amd64) arch="x64" ;;
    arm64 | aarch64) arch="arm64" ;;
  esac

  case "$os" in
    linux | darwin)
      printf '%s-%s\n' "$os" "$arch"
      ;;
    mingw* | msys* | cygwin*)
      echo "windows-$arch"
      ;;
    *)
      echo "unknown-$arch"
      ;;
  esac
}

install_from_source() {
  if [ ! -f "package.json" ] || [ ! -f "apps/desktop/package.json" ]; then
    echo "Run this from the Blob repository root." >&2
    exit 1
  fi

  echo "Installing Blob Desktop workspace dependencies..."
  npm install

  echo "Building Blob Desktop..."
  npm run desktop:build

  cat <<'EOF'

Blob Desktop built from source.

Start the Blob API:
  python3 -m server.assistant_api.http

Run the renderer:
  npm run desktop:dev

Run Electron against that renderer:
  BLOB_DESKTOP_DEV_SERVER_URL=http://127.0.0.1:5174 npm --workspace apps/desktop run electron
EOF
}

main() {
  if [ "${1:-}" = "--help" ] || [ "${1:-}" = "-h" ]; then
    usage
    exit 0
  fi

  platform="$(detect_platform)"
  echo "Detected platform: $platform"

  if [ "${1:-}" = "--from-source" ]; then
    install_from_source
    exit 0
  fi

  usage
  exit 1
}

main "$@"
