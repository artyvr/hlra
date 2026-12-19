#!/usr/bin/env bash
# HLRA installer (no Docker).
# Installs Python dependencies into a local venv, prepares .env/data,
# and optionally installs system packages needed for RDP sessions.
#
# Usage:
#   ./scripts/install.sh [options]
#
# Options:
#   --dir PATH         Install/use this project directory (default: repo root)
#   --port PORT        Port to write into .env when creating it (default: 8000)
#   --with-systemd     Install and enable a systemd service (requires root)
#   --service-user U   User to run the systemd service as (default: SUDO_USER/current)
#   --no-rdp-deps      Skip installing system packages for RDP (xvfb/x11vnc/freerdp)
#   --dev              Install dev dependencies (ruff/pytest) too
#   -h, --help         Show this help

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
INSTALL_DIR="${REPO_DIR}"
PORT="8000"
WITH_SYSTEMD="false"
SERVICE_USER="${SUDO_USER:-${USER:-$(id -un)}}"
INSTALL_RDP_DEPS="true"
DEV="false"

usage() {
  sed -n '2,18p' "$0"
}

log() { printf '\033[1;32m[hlra]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[hlra]\033[0m %s\n' "$*" >&2; }
err() { printf '\033[1;31m[hlra]\033[0m %s\n' "$*" >&2; exit 1; }

need_cmd() { command -v "$1" >/dev/null 2>&1; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) INSTALL_DIR="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --with-systemd) WITH_SYSTEMD="true"; shift ;;
    --service-user) SERVICE_USER="$2"; shift 2 ;;
    --no-rdp-deps) INSTALL_RDP_DEPS="false"; shift ;;
    --dev) DEV="true"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) err "Unknown option: $1 (use --help)" ;;
  esac
done

[[ -f "${INSTALL_DIR}/pyproject.toml" ]] || err "pyproject.toml not found in ${INSTALL_DIR}. Run from the repo or pass --dir."
INSTALL_DIR="$(cd -- "${INSTALL_DIR}" && pwd)"
cd "${INSTALL_DIR}"

if [[ "$(uname -s)" != "Linux" ]]; then
  warn "This installer targets Linux. On other OSes install Python 3.11+ deps manually."
fi

SUDO=""
if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  if need_cmd sudo; then SUDO="sudo"; fi
fi

install_rdp_deps() {
  [[ "$INSTALL_RDP_DEPS" == "true" ]] || { log "Skipping RDP system packages (--no-rdp-deps)."; return; }
  if ! need_cmd apt-get && ! need_cmd dnf && ! need_cmd pacman; then
    warn "No supported package manager found. Install x11vnc, xvfb/Xvfb and freerdp manually for RDP support."
    return
  fi
  if [[ -z "$SUDO" && "${EUID:-$(id -u)}" -ne 0 ]]; then
    warn "No root privileges; skipping system packages. Re-run with sudo for RDP support."
    return
  fi

  if need_cmd apt-get; then
    log "Installing RDP system packages (apt)..."
    $SUDO apt-get update
    $SUDO apt-get install -y --no-install-recommends ca-certificates x11vnc xvfb xfonts-base \
      || true
    # freerdp package name differs across Debian/Ubuntu versions.
    if ! $SUDO apt-get install -y --no-install-recommends freerdp3-x11; then
      $SUDO apt-get install -y --no-install-recommends freerdp2-x11
    fi
  elif need_cmd dnf; then
    log "Installing RDP system packages (dnf)..."
    $SUDO dnf install -y xorg-x11-server-Xvfb x11vnc xorg-x11-fonts-misc freerdp
  elif need_cmd pacman; then
    log "Installing RDP system packages (pacman)..."
    $SUDO pacman -Sy --noconfirm --needed xorg-server-xvfb x11vnc xorg-fonts-misc freerdp
  fi

  # Normalize binary name expected by HLRA.
  if ! need_cmd xfreerdp3 && need_cmd xfreerdp; then
    if [[ -n "$SUDO" || "${EUID:-$(id -u)}" -eq 0 ]]; then
      log "Creating xfreerdp3 symlink -> $(command -v xfreerdp)"
      $SUDO ln -sf "$(command -v xfreerdp)" /usr/local/bin/xfreerdp3
    fi
  fi
}

pick_python() {
  for c in python3.12 python3.11 python3 python; do
    if need_cmd "$c"; then
      if "$c" - <<'PY' >/dev/null 2>&1
import sys
raise SystemExit(0 if sys.version_info >= (3, 11) else 1)
PY
      then
        echo "$c"
        return 0
      fi
    fi
  done
  return 1
}

install_python_deps() {
  local py
  py="$(pick_python)" || err "Python 3.11+ is required."
  log "Using Python: $($py -V)"

  if need_cmd uv; then
    log "Installing Python dependencies with uv (frozen)..."
    uv venv --python "$py" .venv
    if [[ "$DEV" == "true" ]]; then
      uv sync --frozen --extra dev
    else
      uv sync --frozen --no-dev
    fi
  else
    log "uv not found; using python -m venv + pip."
    "$py" -m venv .venv
    .venv/bin/python -m pip install --upgrade pip
    if [[ -f requirements.txt && "$DEV" != "true" ]]; then
      .venv/bin/python -m pip install -r requirements.txt
      .venv/bin/python -m pip install -e . --no-deps
    elif [[ "$DEV" == "true" ]]; then
      .venv/bin/python -m pip install -e ".[dev]"
    else
      .venv/bin/python -m pip install -e .
    fi
  fi
}

prepare_env() {
  mkdir -p data
  if [[ ! -f .env ]]; then
    log "Creating .env from .env.example..."
    cp .env.example .env
    # Generate a random secret key.
    local secret
    secret="$(${INSTALL_DIR}/.venv/bin/python - <<'PY'
import secrets
print(secrets.token_urlsafe(48))
PY
)"
    if need_cmd sed; then
      sed -i "s|^HLRA_SECRET_KEY=.*|HLRA_SECRET_KEY=${secret}|" .env
      sed -i "s|^HLRA_PORT=.*|HLRA_PORT=${PORT}|" .env
      # Make the default local DB path absolute to this install dir.
      sed -i "s|^HLRA_DATABASE_URL=.*|HLRA_DATABASE_URL=sqlite+aiosqlite:///${INSTALL_DIR}/data/hlra.db|" .env
    fi
    warn "Created .env with a generated HLRA_SECRET_KEY. Review admin credentials before exposing the service."
  else
    log ".env already exists; leaving it unchanged."
  fi
}

install_systemd() {
  [[ "$WITH_SYSTEMD" == "true" ]] || return
  need_cmd systemctl || err "--with-systemd requested but systemctl is not available."
  [[ -n "$SUDO" || "${EUID:-$(id -u)}" -eq 0 ]] || err "--with-systemd requires root privileges."

  local unit=/etc/systemd/system/hlra.service
  log "Writing systemd unit: ${unit}"
  cat <<UNIT | $SUDO tee "$unit" >/dev/null
[Unit]
Description=HLRA - Home Local Remote Access
After=network.target

[Service]
Type=simple
User=${SERVICE_USER}
WorkingDirectory=${INSTALL_DIR}
Environment=HLRA_HOST=0.0.0.0
Environment=HLRA_PORT=8000
EnvironmentFile=-${INSTALL_DIR}/.env
ExecStart=${INSTALL_DIR}/.venv/bin/python -m uvicorn app.main:app --host \${HLRA_HOST} --port \${HLRA_PORT}
Restart=on-failure
RestartSec=3
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
UNIT

  $SUDO systemctl daemon-reload
  $SUDO systemctl enable --now hlra.service
  log "systemd service enabled and started (hlra.service)."
}

print_next_steps() {
  cat <<EOF

HLRA installed in: ${INSTALL_DIR}

Run manually:
  cd "${INSTALL_DIR}"
  set -a; source .env; set +a
  .venv/bin/python -m uvicorn app.main:app --host "\${HLRA_HOST:-0.0.0.0}" --port "\${HLRA_PORT:-8000}"

Then open:
  http://localhost:${PORT}

Notes:
  - SSH/VNC work without extra system packages.
  - RDP requires: xfreerdp3 (or freerdp2-x11 + symlink), x11vnc, Xvfb.
  - Change HLRA_ADMIN_PASSWORD and keep HLRA_SECRET_KEY private.
EOF
  if [[ "$WITH_SYSTEMD" == "true" ]]; then
    echo "  - Service status: sudo systemctl status hlra.service"
  fi
}

log "HLRA no-Docker installer"
install_rdp_deps
install_python_deps
prepare_env
install_systemd
print_next_steps
