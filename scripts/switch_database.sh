#!/usr/bin/env bash
# S2S-117: reinicia Spec2Ship desde el panel tras guardar las credenciales de PostgreSQL. start.sh crea la base y copia
# los datos de SQLite (python -m app.db.migration auto). El progreso queda en db_switch.json, que el panel consulta.
set -euo pipefail

APP_ROOT="${1:?Falta APP_ROOT}"
ORCH_ROOT="${2:?Falta ORCH_ROOT}"
OLD_PID="${3:-}"
STATE_FILE="$ORCH_ROOT/db_switch.json"

set_state() {
  python3 -c '
import json, sys
from datetime import datetime, timezone
from pathlib import Path
path, status, step, err = sys.argv[1:5]
p = Path(path)
tmp = p.with_suffix(".tmp")
data = {"status": status, "step": step, "error": err, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
tmp.replace(p)
' "$STATE_FILE" "$1" "$2" "${3:-}"
}

on_err() {
  set_state "error" "" "Revisa ${ORCH_ROOT}/logs/db_switch.log"
  exit 1
}
trap on_err ERR

set_state "restarting" "Reiniciando Spec2Ship para pasar a PostgreSQL…"
sleep 0.6
if [[ -n "$OLD_PID" ]] && kill -0 "$OLD_PID" 2>/dev/null; then
  kill "$OLD_PID" 2>/dev/null || true
  for _ in $(seq 1 20); do
    kill -0 "$OLD_PID" 2>/dev/null || break
    sleep 0.25
  done
fi
set_state "done" ""
bash "$APP_ROOT/start.sh" --api
