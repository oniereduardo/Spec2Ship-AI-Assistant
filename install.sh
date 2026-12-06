#!/usr/bin/env bash
# Instalador de Spec2Ship AI Assistant para macOS y Linux.
#
#   curl -fsSL https://raw.githubusercontent.com/oniereduardo/Spec2Ship-AI-Assistant/main/install.sh | bash
#
# Opciones (variables de entorno o argumentos):
#   ORCH_ROOT=~/.ai-orchestrator   carpeta de datos (el código va en $ORCH_ROOT/app)
#   ORCH_REPO=<url git>            repositorio a clonar
#   ORCH_PORT=8000                 puerto del backend (se guarda en config.json)
#   --branch <rama>                rama a instalar (por defecto main)
#   --no-start                     no arrancar ni abrir el panel al terminar
#   --no-path                      no añadir $ORCH_ROOT/bin al PATH
set -euo pipefail

ORCH_ROOT="${ORCH_ROOT:-$HOME/.ai-orchestrator}"
ORCH_REPO="${ORCH_REPO:-https://github.com/oniereduardo/Spec2Ship-AI-Assistant.git}"
BRANCH="main"; START=1; ADD_PATH=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    --branch) BRANCH="$2"; shift 2 ;;
    --no-start) START=0; shift ;;
    --no-path) ADD_PATH=0; shift ;;
    -h|--help)
      cat <<'HELP'
Instalador de Spec2Ship AI Assistant para macOS y Linux.
Opciones:
  ORCH_ROOT=~/.ai-orchestrator   carpeta de datos (el código va en $ORCH_ROOT/app)
  ORCH_REPO=<url git>            repositorio a clonar
  ORCH_PORT=8000                 puerto del backend (se guarda en config.json)
  --branch <rama>                rama a instalar (por defecto main)
  --no-start                     no arrancar ni abrir el panel al terminar
  --no-path                      no añadir $ORCH_ROOT/bin al PATH
HELP
      exit 0 ;;
    *) echo "Opción desconocida: $1" >&2; exit 2 ;;
  esac
done
APP="$ORCH_ROOT/app"

say() { printf '%s\n' "$*"; }
fail() { printf '✗ %s\n' "$*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || fail "Falta $1. $2"; }
# Ejecuta un paso sin ruido; si falla, enseña el final de su salida y dónde está completa (antes se perdía).
step() {
  local tmp="${TMPDIR:-/tmp}" log
  log="$(mktemp "${tmp%/}/s2s-install.XXXXXX")"
  if ! "$@" >"$log" 2>&1; then
    tail -n 30 "$log" >&2
    fail "Falló: $* (salida completa en $log)"
  fi
  rm -f "$log"
}

say "🛰  Instalando Spec2Ship AI Assistant en $ORCH_ROOT"

# --- Requisitos -------------------------------------------------------------
need git "Instálalo desde https://git-scm.com"
need node "Instala Node.js 18 o superior (https://nodejs.org)"
need npm "Viene con Node.js (https://nodejs.org)"
# En macOS «python3» suele ser el 3.9 de Xcode aunque Homebrew tenga uno moderno: se prueban también los versionados.
PY=""
for c in python3 python3.14 python3.13 python3.12 python3.11; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [[ -z $PY ]]; then
  if command -v python3 >/dev/null 2>&1; then have=" (tienes $(python3 -V 2>&1))"; else have=""; fi
  if [[ "$(uname -s)" == "Darwin" ]]; then hint="brew install python, o https://www.python.org/downloads/"; else hint="https://www.python.org/downloads/ o el gestor de paquetes de tu sistema"; fi
  fail "Hace falta Python 3.11 o superior${have}. Instálalo: ${hint}."
fi
node -e 'process.exit(parseInt(process.versions.node) >= 18 ? 0 : 1)' \
  || fail "Hace falta Node.js 18 o superior (tienes $(node -v))."
"$PY" -c 'import venv' 2>/dev/null || fail "Falta el módulo venv de Python (en Debian/Ubuntu: sudo apt install python3-venv)."

# --- Código -----------------------------------------------------------------
mkdir -p "$ORCH_ROOT"
if [[ -d "$APP/.git" ]]; then
  say "→ Actualizando el código existente…"
  git -C "$APP" fetch --quiet origin "$BRANCH"
  git -C "$APP" checkout --quiet "$BRANCH"
  git -C "$APP" pull --ff-only --quiet
elif [[ -e "$APP" ]]; then
  fail "$APP existe y no es un repositorio git; muévelo o bórralo antes de instalar."
else
  say "→ Descargando el código…"
  git clone --quiet --branch "$BRANCH" "$ORCH_REPO" "$APP"
fi

# --- Dependencias -----------------------------------------------------------
say "→ Preparando el backend (Python)…"
if [[ ! -x "$APP/backend/.venv/bin/python" ]]; then step "$PY" -m venv "$APP/backend/.venv"; fi
step "$APP/backend/.venv/bin/pip" install --upgrade pip
step "$APP/backend/.venv/bin/pip" install -r "$APP/backend/requirements.txt"

say "→ Compilando el panel web…"
(
  cd "$APP/frontend"
  step npm ci --no-audit --no-fund
  step npm run build
)

# --- Lanzadores en la carpeta de datos -------------------------------------
mkdir -p "$ORCH_ROOT/bin"
for f in orch orch-open orch-test orch-update; do
  cat > "$ORCH_ROOT/bin/$f" <<EOF
#!/usr/bin/env bash
# Lanzador: el código vive en $APP (repositorio de Spec2Ship AI Assistant).
ROOT="\$(cd "\$(dirname "\${BASH_SOURCE[0]}")/.." && pwd)"
export ORCH_ROOT="\${ORCH_ROOT:-\$ROOT}"
exec "\$ROOT/app/bin/$f" "\$@"
EOF
  chmod +x "$ORCH_ROOT/bin/$f"
done
for f in start.sh stop.sh; do
  cat > "$ORCH_ROOT/$f" <<EOF
#!/usr/bin/env bash
# Lanzador: el código vive en $APP (repositorio de Spec2Ship AI Assistant).
ROOT="\$(cd "\$(dirname "\${BASH_SOURCE[0]}")" && pwd)"
export ORCH_ROOT="\${ORCH_ROOT:-\$ROOT}"
exec "\$ROOT/app/$f" "\$@"
EOF
  chmod +x "$ORCH_ROOT/$f"
done

# --- Puerto -----------------------------------------------------------------
if [[ -n "${ORCH_PORT:-}" ]]; then
  "$APP/backend/.venv/bin/python" - "$ORCH_ROOT/config.json" "$ORCH_PORT" <<'PY'
import json, os, sys
path, port = sys.argv[1], int(sys.argv[2])
try:
    cfg = json.load(open(path, encoding="utf-8"))
except (OSError, ValueError):
    cfg = {}
cfg["port"] = port
with open(path, "w", encoding="utf-8") as fh:
    json.dump(cfg, fh, indent=2, ensure_ascii=False)
os.chmod(path, 0o600)
PY
  say "→ Puerto $ORCH_PORT guardado en $ORCH_ROOT/config.json"
fi

# --- PATH -------------------------------------------------------------------
if [[ $ADD_PATH == 1 ]]; then
  line="export PATH=\"$ORCH_ROOT/bin:\$PATH\"  # Spec2Ship AI Assistant"
  added=""
  for rc in "$HOME/.zshrc" "$HOME/.bashrc"; do
    [[ -f "$rc" ]] || continue
    grep -qE "# (AI Orchestrator|Spec2Ship AI Orquestor|Spec2Ship AI Assistant)" "$rc" || { printf '\n%s\n' "$line" >> "$rc"; added="$added $rc"; }
  done
  if [[ -z "$added" && ! -f "$HOME/.zshrc" && ! -f "$HOME/.bashrc" ]]; then
    if [[ "$(basename "${SHELL:-}")" == "zsh" || "$(uname -s)" == "Darwin" ]]; then
      printf '%s\n' "$line" >> "$HOME/.zshrc"; added=" $HOME/.zshrc"
    else
      printf '%s\n' "$line" >> "$HOME/.profile"; added=" $HOME/.profile"
    fi
  fi
  [[ -n "$added" ]] && say "→ Añadido $ORCH_ROOT/bin al PATH en:$added (abre una terminal nueva para usar «orch»)."
fi

say "✓ Spec2Ship AI Assistant $(cat "$APP/VERSION" 2>/dev/null) instalado"
say "  Código: $APP"
say "  Datos:  $ORCH_ROOT"

# --- Arranque ---------------------------------------------------------------
if [[ $START == 1 ]]; then
  ORCH_ROOT="$ORCH_ROOT" "$APP/start.sh"
  source "$APP/bin/_env.sh"; url="$ORCH_API/"
  open_url "$url"
  say "→ Panel: $url (el asistente de primer uso te guiará)"
fi
