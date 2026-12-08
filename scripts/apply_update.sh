#!/usr/bin/env bash
# Aplica una actualización previamente descargada (tag git) de forma desacoplada y reinicia el backend.
set -euo pipefail

APP_ROOT="${1:?Falta APP_ROOT}"
ORCH_ROOT="${2:?Falta ORCH_ROOT}"
TAG="${3:?Falta TAG}"
OLD_PID="${4:-}"
STATE_FILE="$ORCH_ROOT/update_state.json"

set_state() {
  local status="$1" progress="$2" step="$3" err="${4:-}"
  python3 - "$STATE_FILE" "$status" "$progress" "$step" "$err" <<'PY'
import json, sys
from pathlib import Path

sf, status, progress, step, err = sys.argv[1:6]
p = Path(sf)
data = {}
if p.is_file():
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        data = {}
data["status"] = status
data["progress"] = int(progress)
data["step"] = step
if err:
    data["error"] = err
log = list(data.get("steps_log") or [])
if step and (not log or log[-1] != step):
    log.append(step)
data["steps_log"] = log[-12:]
tmp = p.with_suffix(".tmp")
tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
tmp.replace(p)
PY
}

on_err() {
  set_state "error" 0 "Error al aplicar la actualización" "Revisa $ORCH_ROOT/logs/update.log"
  exit 1
}
trap on_err ERR

cd "$APP_ROOT"

# Se recuerda la rama antes de anclar la instalación al tag: orch-update vuelve a ella para seguir con git pull.
if branch="$(git symbolic-ref --quiet --short HEAD 2>/dev/null)"; then
  git config spec2ship.branch "$branch"
fi

set_state "applying" 25 "Aplicando archivos de la versión ${TAG}…"
git checkout --detach --force "refs/tags/$TAG"

set_state "applying" 50 "Actualizando dependencias del backend…"
if [[ -x "$APP_ROOT/backend/.venv/bin/pip" ]]; then
  "$APP_ROOT/backend/.venv/bin/pip" install -q -r "$APP_ROOT/backend/requirements.txt"
fi

if [[ -d "$APP_ROOT/frontend" ]] && command -v npm >/dev/null 2>&1; then
  set_state "applying" 75 "Compilando interfaz web…"
  cd "$APP_ROOT/frontend"
  # npm ci siempre: la versión nueva puede traer dependencias nuevas y npm ci no reescribe package-lock.json.
  npm ci --no-audit --no-fund >/dev/null
  npm run build >/dev/null
  cd "$APP_ROOT"
fi

set_state "restarting" 92 "Reiniciando servidor de Spec2Ship…"
sleep 0.6

if [[ -n "$OLD_PID" ]] && kill -0 "$OLD_PID" 2>/dev/null; then
  kill "$OLD_PID" 2>/dev/null || true
  for _ in $(seq 1 20); do
    kill -0 "$OLD_PID" 2>/dev/null || break
    sleep 0.25
  done
fi

set_state "up_to_date" 100 "Actualización completada"
bash "$APP_ROOT/start.sh" --api
