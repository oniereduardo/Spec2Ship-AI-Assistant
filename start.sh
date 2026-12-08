#!/usr/bin/env bash
# Arranca el backend de Spec2Ship Project Assistant en segundo plano (sirve también el panel compilado).
#   ./start.sh                    solo backend → http://127.0.0.1:$ORCH_PORT (por defecto 8000)
#   ./start.sh --dev              además el servidor de desarrollo del panel (Vite, :5173)
#   ./start.sh --open             abre el panel web en el navegador al terminar
#   ./start.sh --preflight-only   ejecuta solo la validación previa (CA-06) sin levantar servicios
# --api se acepta por compatibilidad (equivale a la opción por defecto).
# El código vive en este repositorio; los datos del usuario en $ORCH_ROOT (por defecto ~/.ai-orchestrator).
set -euo pipefail

APP="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$APP/bin/_env.sh"

# Colores ANSI (definidos antes de cualquier función)
if [[ -t 1 ]]; then
  C_RED=$'\033[0;31m'; C_GREEN=$'\033[0;32m'; C_YELLOW=$'\033[0;33m'
  C_CYAN=$'\033[0;36m'; C_NC=$'\033[0m'
else
  C_RED=''; C_GREEN=''; C_YELLOW=''; C_CYAN=''; C_NC=''
fi

# Cabecera de marca (isotipo + «S2S Project Assistant»)
# >>> s2s-banner (generado por scripts/brand/terminal_banner.py --write; no editar a mano)
S2S_BANNER_ROWS=(
  '0--0--2a-3a-3a-1ab3b-3b-3b-3b-3b-1bc3c-3c-3c-3c-3c-1cd3d-3d-3d-2d-'
  '2a-3a-3a-1ab3b-3b-3b-3b-3b-1bc1cW3W-3W-1cW3c-1cd3d-3d-3d-3d-1de3e-3e-2e-'
  '3a-1ab3b-3b-3b-3b-3b-1bc3c-3c-3c-1WL1WL1cd3d-3d-3d-3d-1de3e-3e-3e-3e-3e-0--0--0--0--2--3--3--3--3--3--3--2--0--0--2a-3a-3a-1ab3b-3b-1bc2c-0--0--2--3--3--3--3--3--3--2--'
  '3b-3b-3b-3b-3b-1bc3c-1cW1cW1cW1cW1LW1LW1dW1dW1dW1dW3e-3e-3e-3e-3e-1ef3f-0--0--0--0--3--3--0--0--0--0--1--1--0--0--1a-1a-0--0--0--0--3c-1cd0--0--3--3--0--0--0--0--1--1--'
  '3b-3b-1bW1bW3c-3c-3W-3W-3W-3W-3W-3W-3W-3W-3W-3W-3W-3W-3e-3e-1eW1fW3f-3f-0--0--0--0--3--3--0--0--0--0--0--0--0--0--0--0--0--0--0--0--3d-3d-0--0--3--3--'
  '3b-1bc1Wc1Wc1cL3c-3W-3W-3W-1Wd1Wd3W-3W-1We1We3W-3W-3W-1ef1fL1Wf1Wf3f-3f-0--0--0--0--1--3--3--3--3--3--3--2--0--0--2c-3c-3c-1cd3d-3d-1de1e-0--0--1--3--3--3--3--3--3--2--'
  '3c-3c-3c-3c-3W-3W-3W-3W-3W-3d-1de3W-3W-3e-3e-3W-3W-3W-3W-3W-3f-3f-1fg3g-0--0--0--0--0--0--0--0--0--0--3--3--0--0--3c-1cd0--0--0--0--0--0--0--0--0--0--0--0--0--0--3--3--'
  '3c-3c-3c-1cd1WL1Wd3W-3W-3W-1eW1eW3W-3W-1eW1eW3W-3W-3W-1Wf1WL1fg3g-3g-3g-0--0--0--0--2--2--0--0--0--0--3--3--0--0--3d-3d-0--0--0--0--0--0--0--0--2--2--0--0--0--0--3--3--'
  '3c-1cd3W-3W-3d-3d-3W-3W-3W-3W-3W-3W-3W-3W-3W-3W-3W-3W-1fg3g-3W-3W-3g-3g-0--0--0--0--1--3--3--3--3--3--3--1--0--0--1de3e-3e-3e-1ef3f-3f-1fg0--0--1--3--3--3--3--3--3--1--'
  '3d-3d-3d-3d-1de3e-3e-1We1We1We1Wf1Wf1Wf1Wf1Wf1Wf1Wg3g-3g-3g-3g-3g-1gh3h-'
  '1d-3d-1de3e-3e-3e-3e-3e-1ef3f-3f-3f-3f-3f-1fg3g-3g-3g-3g-3g-1gh3h-3h-1h-0--0--0--0--Pa-0a-Ra-0a-Oa-0b-Jb-0b-Eb-0c-Cc-0c-Tc-0d-0d-0d-Ad-0e-Se-0e-Se-0f-If-0f-Sf-0g-Tg-0g-Ag-0h-Nh-0h-Th-'
  '0--0--1e-3e-3e-3e-1ef3f-3f-3f-3f-3f-1fg3g-3g-3g-3g-3g-1gh3h-3h-1h-'
)
S2S_BANNER_WIDTH=61
s2s_banner_color() {
  case "$1" in
    a) S2S_TC='147;147;248'; S2S_C256=105 ;;
    b) S2S_TC='138;138;243'; S2S_C256=105 ;;
    c) S2S_TC='130;130;237'; S2S_C256=105 ;;
    d) S2S_TC='121;121;232'; S2S_C256=104 ;;
    e) S2S_TC='112;112;227'; S2S_C256=62 ;;
    f) S2S_TC='103;103;222'; S2S_C256=62 ;;
    g) S2S_TC='95;95;216'; S2S_C256=62 ;;
    h) S2S_TC='86;86;211'; S2S_C256=62 ;;
    W) S2S_TC='255;255;255'; S2S_C256=231 ;;
    L) S2S_TC='228;228;250'; S2S_C256=255 ;;
  esac
}
# Pinta la cabecera centrada. Solo en una terminal con color (no en logs, tuberías ni con NO_COLOR).
# ORCH_BANNER=truecolor|256|off fuerza el modo; COLUMNS fija el ancho (tests).
s2s_banner_sgr() {
  local f b
  if [ "$1" = "-" ]; then f=39; else
    s2s_banner_color "$1"
    if [ "$3" = truecolor ]; then f="38;2;$S2S_TC"; else f="38;5;$S2S_C256"; fi
  fi
  if [ "$2" = "-" ]; then b=49; else
    s2s_banner_color "$2"
    if [ "$3" = truecolor ]; then b="48;2;$S2S_TC"; else b="48;5;$S2S_C256"; fi
  fi
  S2S_SGR=$'\033'"[${f};${b}m"
}
s2s_banner() {
  local mode="${ORCH_BANNER:-}" cols pad row out cur g fg bg i n
  if [ -z "$mode" ]; then
    if [ ! -t 1 ] || [ -n "${NO_COLOR:-}" ] || [ "${TERM:-dumb}" = dumb ]; then return 0; fi
    case "${COLORTERM:-}" in truecolor|24bit) mode=truecolor ;; *) mode=256 ;; esac
  fi
  if [ "$mode" = off ]; then return 0; fi
  cols="${COLUMNS:-}"
  if [ -z "$cols" ]; then cols=$(tput cols 2>/dev/null || echo 80); fi
  pad=$(( (cols - S2S_BANNER_WIDTH) / 2 ))
  if [ "$pad" -lt 0 ]; then pad=0; fi
  printf '\n'
  for row in "${S2S_BANNER_ROWS[@]}"; do
    out=""; cur=""; n=${#row}; i=0
    while [ "$i" -lt "$n" ]; do
      g=${row:$i:1}; fg=${row:$((i + 1)):1}; bg=${row:$((i + 2)):1}
      if [ "$fg$bg" != "$cur" ]; then s2s_banner_sgr "$fg" "$bg" "$mode"; out="${out}${S2S_SGR}"; cur="$fg$bg"; fi
      # Llaves obligatorias: bash 3.2 lee los bytes de ▀ como parte del nombre si se escribe $out▀
      case "$g" in 0) out="${out} " ;; 1) out="${out}▀" ;; 2) out="${out}▄" ;; 3) out="${out}█" ;; *) out="${out}${g}" ;; esac
      i=$((i + 3))
    done
    printf '%*s\033[1m%s\033[0m\n' "$pad" '' "$out"
  done
  printf '\n'
}
# <<< s2s-banner

DEV=0
OPEN_PANEL=0
PREFLIGHT_ONLY=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dev)            DEV=1; shift ;;
    --api)            shift ;;
    --open)           OPEN_PANEL=1; shift ;;
    --preflight-only) PREFLIGHT_ONLY=1; shift ;;
    -h|--help)
      cat <<'HELP'
Uso: ./start.sh [--dev] [--api] [--open] [--preflight-only]
  --dev             arranca también el servidor Vite de desarrollo (:5173)
  --open            abre el panel web al verificar la salud del backend
  --preflight-only  valida install_state.json y requisitos sin iniciar servicios
HELP
      exit 0 ;;
    *) printf 'Opción desconocida: %s\n' "$1" >&2; exit 2 ;;
  esac
done

STATE_DIR="${ORCH_STATE_DIR:-$HOME/.local/state/orquestador}"
STATE_FILE="$STATE_DIR/install_state.json"

detect_os() {
  case "${OSTYPE:-}" in
    darwin*) printf 'Darwin' ;;
    linux*)  printf 'Linux' ;;
    *) command -v uname >/dev/null 2>&1 && uname -s || printf 'Unix' ;;
  esac
}
OS_NAME="$(detect_os)"

version_gte() {
  local a="${1:-}" b="${2:-}"
  [[ -n "$a" ]] || return 1
  local a1=0 a2=0 a3=0 b1=0 b2=0 b3=0
  if [[ "$a" =~ ([0-9]+)(\.([0-9]+))?(\.([0-9]+))? ]]; then
    a1="${BASH_REMATCH[1]:-0}"; a2="${BASH_REMATCH[3]:-0}"; a3="${BASH_REMATCH[5]:-0}"
  else
    return 1
  fi
  if [[ "$b" =~ ([0-9]+)(\.([0-9]+))?(\.([0-9]+))? ]]; then
    b1="${BASH_REMATCH[1]:-0}"; b2="${BASH_REMATCH[3]:-0}"; b3="${BASH_REMATCH[5]:-0}"
  else
    return 1
  fi
  (( 10#$a1 > 10#$b1 )) && return 0
  (( 10#$a1 < 10#$b1 )) && return 1
  (( 10#$a2 > 10#$b2 )) && return 0
  (( 10#$a2 < 10#$b2 )) && return 1
  (( 10#$a3 >= 10#$b3 ))
}

is_yes() {
  local raw="${1:-}" def="${2:-S}"
  raw="${raw#"${raw%%[![:space:]]*}"}"
  raw="${raw%"${raw##*[![:space:]]}"}"
  if [[ -z "$raw" ]]; then [[ "$def" == "S" ]]; return; fi
  case "$raw" in
    s|S|si|SI|Si|sI|sí|SÍ|Sí|y|Y|yes|YES|Yes) return 0 ;;
    *) return 1 ;;
  esac
}

find_python_bin() {
  local c ver
  for c in python3 python3.14 python3.13 python3.12 python3.11; do
    command -v "$c" >/dev/null 2>&1 || continue
    ver="$("$c" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")' 2>/dev/null || true)"
    if version_gte "$ver" "3.11.0"; then
      printf '%s' "$c"
      return 0
    fi
  done
  return 1
}

check_node_ok() {
  command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1 || return 1
  local raw
  raw="$(node -v 2>/dev/null || true)"
  version_gte "${raw#v}" "18.0.0"
}

check_postgres_ok() {
  if command -v psql >/dev/null 2>&1 || command -v pg_isready >/dev/null 2>&1; then
    return 0
  fi
  local p
  for p in /opt/homebrew/opt/postgresql@16/bin/psql /usr/local/opt/postgresql@16/bin/psql /usr/lib/postgresql/16/bin/psql; do
    [[ -x "$p" ]] && return 0
  done
  return 1
}

# Lectura robusta de install_state.json (usa Python si existe; fallback puro grep/regex si falta Python)
read_state_flags() {
  ST_WSL_PENDING=false
  ST_AUTOSTART_CLEANUP=false
  ST_SEL_PYTHON=true
  ST_SEL_NODE=false
  ST_SEL_GIT=false
  ST_SEL_POSTGRES=false

  [[ -f "$STATE_FILE" ]] || return 0
  local py_helper=""
  py_helper="$(find_python_bin || true)"
  if [[ -n "$py_helper" ]]; then
    local kv
    kv="$("$py_helper" - "$STATE_FILE" <<'PY' 2>/dev/null || true
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
except Exception:
    sys.exit(0)
sel = d.get("selected_tools") or {}
def b(v): return "true" if bool(v) else "false"
print(f"ST_WSL_PENDING={b(d.get('wsl_pending_reboot', False))}")
print(f"ST_AUTOSTART_CLEANUP={b(d.get('auto_start_pending_cleanup', False))}")
print(f"ST_SEL_PYTHON={b(sel.get('python', True))}")
print(f"ST_SEL_NODE={b(sel.get('node', False))}")
print(f"ST_SEL_GIT={b(sel.get('git', False))}")
print(f"ST_SEL_POSTGRES={b(sel.get('postgresql', False))}")
PY
)"
    [[ -n "$kv" ]] && eval "$kv"
    return 0
  fi

  # Fallback sin Python (e.g. al probar la detección de Python faltante en pre-flight)
  local content
  content="$(<"$STATE_FILE")"
  [[ "$content" =~ \"wsl_pending_reboot\"[[:space:]]*:[[:space:]]*true ]] && ST_WSL_PENDING=true
  [[ "$content" =~ \"auto_start_pending_cleanup\"[[:space:]]*:[[:space:]]*true ]] && ST_AUTOSTART_CLEANUP=true
  [[ "$content" =~ \"python\"[[:space:]]*:[[:space:]]*false ]] && ST_SEL_PYTHON=false
  [[ "$content" =~ \"node\"[[:space:]]*:[[:space:]]*true ]] && ST_SEL_NODE=true
  [[ "$content" =~ \"git\"[[:space:]]*:[[:space:]]*true ]] && ST_SEL_GIT=true
  [[ "$content" =~ \"postgresql\"[[:space:]]*:[[:space:]]*true ]] && ST_SEL_POSTGRES=true
}

update_state_bool() {
  local key="$1" val="$2"
  [[ -f "$STATE_FILE" ]] || return 0
  local py_helper=""
  py_helper="$(find_python_bin || true)"
  [[ -n "$py_helper" ]] || return 0
  "$py_helper" - "$STATE_FILE" "$key" "$val" <<'PY' 2>/dev/null || true
import json, sys
from datetime import datetime, timezone
path, key, raw_val = sys.argv[1], sys.argv[2], sys.argv[3]
data = json.load(open(path, encoding="utf-8"))
data[key] = (raw_val.lower() == "true")
data["timestamp"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
with open(path, "w", encoding="utf-8") as fh:
    json.dump(data, fh, indent=2, ensure_ascii=False)
PY
}

register_oneshot_autostart() {
  if [[ "$OS_NAME" == "Darwin" ]]; then
    local plist_dir="$HOME/Library/LaunchAgents"
    local plist="$plist_dir/com.spec2ship.orchestrator.autostart.plist"
    mkdir -p "$plist_dir"
    cat > "$plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.spec2ship.orchestrator.autostart</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/env</string>
    <string>bash</string>
    <string>$APP/start.sh</string>
    <string>--open</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
</dict>
</plist>
EOF
    launchctl load "$plist" 2>/dev/null || true
  else
    local unit_dir="$HOME/.config/systemd/user"
    local unit="$unit_dir/orchestrator-autostart.service"
    mkdir -p "$unit_dir"
    cat > "$unit" <<EOF
[Unit]
Description=Spec2Ship Project Assistant One-Shot Auto-Start

[Service]
Type=oneshot
ExecStart=/usr/bin/env bash "$APP/start.sh" --open

[Install]
WantedBy=default.target
EOF
    systemctl --user daemon-reload 2>/dev/null || true
    systemctl --user enable orchestrator-autostart.service 2>/dev/null || true
  fi
}

cleanup_oneshot_autostart() {
  if [[ "$OS_NAME" == "Darwin" ]]; then
    local plist="$HOME/Library/LaunchAgents/com.spec2ship.orchestrator.autostart.plist"
    if [[ -f "$plist" ]]; then
      launchctl unload "$plist" 2>/dev/null || true
      rm -f "$plist"
      printf '%s✓ Tarea temporal de auto-arranque eliminada tras el reinicio.%s\n' "$C_GREEN" "$C_NC"
    fi
  else
    local unit="$HOME/.config/systemd/user/orchestrator-autostart.service"
    if [[ -f "$unit" ]]; then
      systemctl --user disable orchestrator-autostart.service 2>/dev/null || true
      rm -f "$unit"
      systemctl --user daemon-reload 2>/dev/null || true
      printf '%s✓ Servicio temporal de auto-arranque eliminado tras el reinicio.%s\n' "$C_GREEN" "$C_NC"
    fi
  fi
}

# ============================================================================
# CA-06: Pre-flight check contra install_state.json y herramientas requeridas
# ============================================================================

preflight_check() {
  if [[ ! -f "$STATE_FILE" ]]; then
    # Modo retrocompatible: instalaciones sin install_state.json solo validan Python >= 3.11 o venv existente
    if [[ ! -x "$APP/backend/.venv/bin/uvicorn" ]] && ! find_python_bin >/dev/null 2>&1; then
      printf '%s✗ Pre-flight check fallido: falta Python 3.11 o superior.%s\n' "$C_RED" "$C_NC" >&2
      return 1
    fi
    return 0
  fi

  read_state_flags

  # 1) Limpiar auto-arranque temporal tras reinicio completado
  if [[ "$ST_AUTOSTART_CLEANUP" == "true" && "$ST_WSL_PENDING" != "true" ]]; then
    cleanup_oneshot_autostart
    update_state_bool "auto_start_pending_cleanup" "false"
  fi

  # 2) Bloquear arranque si hay un reinicio pendiente (wsl_pending_reboot=true)
  if [[ "$ST_WSL_PENDING" == "true" ]]; then
    printf '\n%s⚠ ARRANQUE BLOQUEADO: hay un reinicio pendiente de WSL/sistema (wsl_pending_reboot=true).%s\n' "$C_YELLOW" "$C_NC" >&2
    printf '  Reinicia el equipo antes de iniciar Spec2Ship Project Assistant.\n' >&2
    if [[ "$PREFLIGHT_ONLY" == "0" && -t 0 && -z "${CI:-}" && "${ORCH_NON_INTERACTIVE:-0}" != "1" ]]; then
      printf '  ¿Deseas reiniciar ahora y programar el auto-arranque temporal de Spec2Ship? [S/n] '
      local ans=""
      read -r ans || ans=""
      if is_yes "$ans" "S"; then
        update_state_bool "wsl_pending_reboot" "false"
        update_state_bool "auto_start_pending_cleanup" "true"
        register_oneshot_autostart
        printf '%s→ Reiniciando el equipo…%s\n' "$C_CYAN" "$C_NC"
        if [[ "$OS_NAME" == "Darwin" ]]; then
          osascript -e 'tell app "System Events" to restart' 2>/dev/null || sudo shutdown -r now
        else
          sudo reboot
        fi
        exit 0
      fi
    fi
    printf '%s✗ Arranque detenido hasta completar el reinicio pendiente.%s\n' "$C_RED" "$C_NC" >&2
    return 1
  fi

  # 3) Validar herramientas seleccionadas en install_state.json
  local missing=()
  if [[ "$ST_SEL_PYTHON" == "true" ]] && ! find_python_bin >/dev/null 2>&1; then
    missing+=("Python >= 3.11")
  fi
  if [[ "$ST_SEL_NODE" == "true" ]] && ! check_node_ok; then
    missing+=("Node.js >= 18 + npm")
  fi
  if [[ "$ST_SEL_GIT" == "true" ]] && ! command -v git >/dev/null 2>&1; then
    missing+=("Git")
  fi
  if [[ "$ST_SEL_POSTGRES" == "true" ]] && ! check_postgres_ok; then
    missing+=("PostgreSQL (psql / pg_isready)")
  fi

  if [[ ${#missing[@]} -gt 0 ]]; then
    printf '\n%s✗ Pre-flight check fallido: faltan herramientas requeridas seleccionadas en install_state.json:%s\n' "$C_RED" "$C_NC" >&2
    local m
    for m in "${missing[@]}"; do
      printf '  - %s\n' "$m" >&2
    done
    printf '%s  Ejecuta de nuevo install.sh para instalar o reparar las dependencias faltantes.%s\n' "$C_YELLOW" "$C_NC" >&2
    return 1
  fi

  return 0
}

if ! preflight_check; then
  exit 1
fi
if [[ "$PREFLIGHT_ONLY" == "1" ]]; then
  printf '%s✓ Pre-flight check completado sin bloqueos.%s\n' "$C_GREEN" "$C_NC"
  exit 0
fi
if [[ -z "${ORCH_BANNER_SHOWN:-}" ]]; then
  s2s_banner
fi

# ============================================================================
# Arranque del backend FastAPI y frontend Vite (si --dev)
# ============================================================================

LOGS="$ORCH_ROOT/logs"; mkdir -p "$LOGS"

cd "$APP/backend"
if [[ ! -x .venv/bin/uvicorn ]]; then
  PY="$(find_python_bin || true)"
  if [[ -z "$PY" ]]; then
    echo "✗ Hace falta Python 3.11 o superior para crear el entorno virtual." >&2
    exit 1
  fi
  echo "→ Creando entorno Python con ${PY}…"
  "$PY" -m venv .venv && .venv/bin/pip install -q --upgrade pip && .venv/bin/pip install -q -r requirements.txt
fi

# S2S-117: con el backend parado, elige la base y, si PostgreSQL está vacío y SQLite tiene datos, los copia
# (SQLite se conserva). Si algo falla sigue con SQLite y el panel explica por qué (Ajustes › Sistema).
if [[ -z "${ORCH_USE_SQLITE:-}" && -z "${ORCH_DATABASE_URL:-}" ]] && ! port_in_use "$ORCH_PORT"; then
  db_json="$(.venv/bin/python -m app.db.migration auto | tail -n 1)" || db_json=""
  db_pick="$(printf '%s' "$db_json" | .venv/bin/python -c '
import json, sys
try:
    d = json.loads(sys.stdin.read() or "{}")
except ValueError:
    d = {}
url = d.get("url", "") if d.get("engine") == "postgresql" else ""
quiet = d.get("reason") in ("", None, "no-server", "forced")
print(url + "\t" + ("" if url or quiet else d.get("message", "")))
' 2>/dev/null || true)"
  db_url="${db_pick%%$'\t'*}"
  db_msg="${db_pick#*$'\t'}"
  if [[ -n "$db_url" ]]; then
    export ORCH_DATABASE_URL="$db_url"
    echo "• Base de datos: PostgreSQL (spec2ship)"
  elif [[ -n "$db_msg" ]]; then
    echo "⚠ Spec2Ship usa SQLite: ${db_msg}. Resuélvelo en el panel: Ajustes › Sistema › Base de datos." >&2
  fi
fi

if port_in_use "$ORCH_PORT"; then
  echo "• Backend ya escuchando en :$ORCH_PORT"
else
  nohup .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$ORCH_PORT" --timeout-graceful-shutdown 3 >"$LOGS/backend.log" 2>&1 &
  echo $! >"$LOGS/backend.pid"
  echo "✓ Backend  → http://127.0.0.1:$ORCH_PORT  (docs: /docs)"
fi

if [[ $DEV == 1 ]]; then
  cd "$APP/frontend"
  [[ -d node_modules ]] || { echo "→ Instalando dependencias del frontend…"; npm ci --no-audit --no-fund >/dev/null; }
  if port_in_use 5173; then
    echo "• Frontend ya escuchando en :5173"
  else
    nohup npm run dev >"$LOGS/frontend.log" 2>&1 &
    echo $! >"$LOGS/frontend.pid"
    echo "✓ Frontend → http://localhost:5173"
  fi
fi

for _ in $(seq 1 20); do curl -fsS "$ORCH_API/api/health" >/dev/null 2>&1 && break; sleep 0.5; done
if curl -fsS "$ORCH_API/api/health" >/dev/null 2>&1; then
  echo "✓ API saludable"
  # Con «if» y no con «[[ … ]] && …»: como última orden, esa forma devolvía 1 sin --open y el script terminaba en error
  if [[ "$OPEN_PANEL" == "1" ]]; then open_url "$ORCH_API/"; fi
else
  echo "✗ La API no respondió; revisa $LOGS/backend.log" >&2
  exit 1
fi
exit 0
