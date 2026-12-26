#!/usr/bin/env bash
# Installer KILLER WIFI: membuat perintah `killer-wifi` yang memanggil repo ini.
# Tidak menjalankan pkg install / apt dan tidak mengubah jaringan.
set -euo pipefail

MARKER="# KILLER WIFI wrapper (dibuat oleh install.sh)"

info() { printf '[killer-wifi] %s\n' "$*"; }
warn() { printf '[killer-wifi] PERINGATAN: %s\n' "$*" >&2; }
die() { printf '[killer-wifi] ERROR: %s\n' "$*" >&2; exit 1; }

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENTRY="$REPO_DIR/killer_wifi.py"
[ -f "$ENTRY" ] || die "killer_wifi.py tidak ditemukan di $REPO_DIR. Jalankan install.sh dari dalam folder repo."

PY_BIN="$(command -v python3 2>/dev/null || true)"
[ -n "$PY_BIN" ] || die "python3 tidak ditemukan. Di Termux jalankan: pkg install python (di Linux: sudo apt install python3)."
PY_BIN="$(cd "$(dirname "$PY_BIN")" && pwd)/$(basename "$PY_BIN")"
if ! "$PY_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 8) else 1)'; then
  die "Butuh Python 3.8 atau lebih baru. Terdeteksi: $("$PY_BIN" --version 2>&1)"
fi

BASH_BIN="$(command -v bash 2>/dev/null || true)"
[ -n "$BASH_BIN" ] || die "bash tidak ditemukan."
BASH_BIN="$(cd "$(dirname "$BASH_BIN")" && pwd)/$(basename "$BASH_BIN")"

if [ -n "${KILLER_WIFI_BIN_DIR:-}" ]; then
  BIN_DIR="$KILLER_WIFI_BIN_DIR"
elif [ -n "${PREFIX:-}" ] && [ -d "${PREFIX}/bin" ]; then
  BIN_DIR="${PREFIX}/bin"
else
  BIN_DIR="${HOME}/.local/bin"
fi

mkdir -p "$BIN_DIR" || die "Tidak bisa membuat folder $BIN_DIR"
BIN_DIR="$(cd "$BIN_DIR" && pwd)"
TARGET="$BIN_DIR/killer-wifi"

if [ -e "$TARGET" ] && ! grep -qF -- "$MARKER" "$TARGET" 2>/dev/null; then
  die "$TARGET sudah ada dan bukan buatan installer ini. Pindahkan/hapus manual, atau set KILLER_WIFI_BIN_DIR ke folder lain."
fi

# Tulis ke file sementara di folder yang sama lalu ganti secara atomik.
TMP_FILE="$(mktemp "$BIN_DIR/.killer-wifi.XXXXXX")"
trap 'rm -f "$TMP_FILE"' EXIT
{
  printf '#!%s\n' "$BASH_BIN"
  printf '%s\n' "$MARKER"
  printf 'exec %q %q "$@"\n' "$PY_BIN" "$ENTRY"
} > "$TMP_FILE"
chmod 755 "$TMP_FILE"
mv -f "$TMP_FILE" "$TARGET"
trap - EXIT

info "Perintah terpasang di: $TARGET"
info "Python : $PY_BIN"
info "Repo   : $REPO_DIR"

IN_PATH=0
case ":${PATH:-}:" in
  *":${BIN_DIR}:"*) IN_PATH=1 ;;
esac

if [ "$IN_PATH" -ne 1 ]; then
  warn "Folder $BIN_DIR belum ada di PATH."
  if [ -n "${PREFIX:-}" ] && [ "$BIN_DIR" = "${PREFIX}/bin" ]; then
    info "Buka sesi Termux baru, lalu jalankan: killer-wifi"
  else
    info "Tambahkan ke ~/.bashrc:"
    printf '\n    export PATH="%s:$PATH"\n\n' "$BIN_DIR"
    info "lalu buka terminal baru atau jalankan: source ~/.bashrc"
  fi
fi

info "Selesai. Coba:"
if [ "$IN_PATH" -eq 1 ]; then
  printf '    killer-wifi --demo --fast\n    killer-wifi --info\n    killer-wifi\n'
else
  printf '    %q --demo --fast\n    %q --info\n' "$TARGET" "$TARGET"
fi
info "Atau tanpa installer: python3 $ENTRY"
info "Bantuan izin Termux:API ada di menu 7 di dalam aplikasi."
