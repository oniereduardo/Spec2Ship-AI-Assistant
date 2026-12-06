#!/usr/bin/env bash
# Detiene el backend (y el frontend de desarrollo) arrancados con start.sh.
#   ./stop.sh         detiene backend (:8000) y frontend dev (Vite, :5173)
#   ./stop.sh --api   detiene solo el backend (:8000), dejando Vite (:5173) intacto
APP="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$APP/bin/_env.sh"

API_ONLY=0
[[ "${1:-}" == "--api" ]] && API_ONLY=1

SERVICES=(backend)
[[ $API_ONLY == 0 ]] && SERVICES+=(frontend)

for svc in "${SERVICES[@]}"; do
  pidfile="$ORCH_ROOT/logs/$svc.pid"
  if [[ -f "$pidfile" ]]; then
    pid="$(cat "$pidfile")"
    pkill -P "$pid" 2>/dev/null || true
    kill "$pid" 2>/dev/null && echo "✓ $svc detenido" || echo "• $svc no estaba corriendo"
    rm -f "$pidfile"
  fi
done
# Por si se arrancaron a mano o con el arranque automático
pkill -f "uvicorn app.main:app --host 127.0.0.1 --port $ORCH_PORT" 2>/dev/null || true
if [[ $API_ONLY == 0 ]]; then
  pkill -f "$APP/frontend/node_modules/.bin/vite" 2>/dev/null || true
fi
# Espera a que los puertos queden libres (uvicorn tarda en cerrar las conexiones SSE abiertas).
for port in "$ORCH_PORT"; do
  for _ in $(seq 1 20); do port_in_use "$port" || break; sleep 0.5; done
  pids="$(port_pids "$port")"
  [[ -n "$pids" ]] && { kill -9 $pids 2>/dev/null; echo "• puerto $port forzado a cerrar"; }
done
true
