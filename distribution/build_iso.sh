#!/usr/bin/env bash
# Build archival staging WITNESS_PS5_BD.iso and WITNESS_PS5_USB.tar.gz + SHA-256 sums.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIST="$ROOT/distribution"
BD_STAGING="$DIST/WITNESS_PS5_BD_STAGING"
USB_STAGING="$DIST/WITNESS_PS5_USB"
ISO_OUT="$DIST/WITNESS_PS5_BD.iso"
USB_TAR="$DIST/WITNESS_PS5_USB.tar.gz"

python3 "$DIST/build_packages.py"

if [[ -d "$USB_STAGING" ]]; then
  rm -f "$USB_TAR"
  tar -C "$DIST" -czf "$USB_TAR" WITNESS_PS5_USB
  echo "Created $USB_TAR"
fi

if command -v xorriso >/dev/null 2>&1; then
  rm -f "$ISO_OUT"
  xorriso -as mkisofs -r -J -V "WITNESS_PS5_V1" -o "$ISO_OUT" "$BD_STAGING"
elif command -v hdiutil >/dev/null 2>&1; then
  rm -f "$ISO_OUT"
  hdiutil makehybrid -iso -joliet -default-volume-name "WITNESS_PS5_V1" -o "$ISO_OUT" "$BD_STAGING"
else
  echo "ERROR: Neither xorriso nor hdiutil is available to build ISO." >&2
  exit 1
fi

if command -v shasum >/dev/null 2>&1; then
  (cd "$DIST" && shasum -a 256 "$(basename "$ISO_OUT")" "$(basename "$USB_TAR")" > RELEASE_SHA256SUMS.txt)
elif command -v sha256sum >/dev/null 2>&1; then
  (cd "$DIST" && sha256sum "$(basename "$ISO_OUT")" "$(basename "$USB_TAR")" > RELEASE_SHA256SUMS.txt)
fi

ls -lh "$ISO_OUT" "$USB_TAR" "$DIST/RELEASE_SHA256SUMS.txt"
