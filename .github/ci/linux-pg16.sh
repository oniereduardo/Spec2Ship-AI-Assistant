#!/usr/bin/env bash
# S2S-125 (CI): dentro de un contenedor limpio (root, sin systemd), install.sh deja PostgreSQL 16 con la base spec2ship
# aunque el repositorio del sistema traiga una versión anterior, o Git 2.29 aunque el sistema traiga uno antiguo.
#
#   linux-pg16.sh postgres [versión-antigua]   instala esa versión antes y comprueba que sigue intacta en el 5432
#   linux-pg16.sh git
set -euo pipefail
MODE="${1:-postgres}"
OLD="${2:-}"
cd /src

fail() { printf '::error title=s2s-125::%s\n' "$*"; exit 1; }

if command -v apt-get >/dev/null 2>&1; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq python3 procps >/dev/null
else
  dnf install -y -q python3 procps-ng util-linux >/dev/null
fi

export S2S_INSTALL_LIB=1 ORCH_ROOT=/tmp/orch CI=1 ORCH_ASSUME_YES=1
mkdir -p "$ORCH_ROOT/logs"
set --  # install.sh no debe ver los argumentos de este script como opciones suyas
# shellcheck disable=SC1091
source ./install.sh
APP=/src
LOGS_DIR="$ORCH_ROOT/logs"
prepare_sudo

if [[ "$MODE" == "git" ]]; then
  apt-get install -y -qq git >/dev/null
  echo "Git del sistema: $(git --version)"
  install_tool_pkg git || fail "install_tool_pkg git falló"
  scan_git
  echo "Git tras install.sh: $GIT_VER"
  [[ "$GIT_STATUS" == "ok" ]] || fail "Git $GIT_VER sigue por debajo de $MIN_GIT"
  exit 0
fi

if [[ -n "$OLD" ]]; then
  apt-get install -y -qq "postgresql-$OLD" >/dev/null
  pg_ctlcluster "$OLD" main start
  echo "PostgreSQL antiguo:"; pg_lsclusters
fi

echo "Repositorio del sistema: PostgreSQL $(pg_repo_major "$(detect_pkg_manager)")"
install_tool_pkg postgresql || fail "install_tool_pkg postgresql falló"
scan_postgres
echo "psql: $PG_BIN ($PG_VER)"
[[ "$PG_STATUS" == "ok" ]] || fail "Tras instalar, psql es $PG_VER ($PG_BIN)"

setup_postgres
if [[ "$DB_ENGINE" != "postgresql" ]]; then
  fail "Spec2Ship no quedó en PostgreSQL (${DB_REASON:-?}): $(tail -n 25 "$LOGS_DIR/install-postgresql-setup.log" 2>/dev/null | tr '\n' ' ')"
fi
ver="$(PGUSER="$DB_OWNER" pg_psql -d spec2ship -tAc 'SHOW server_version')"
echo "spec2ship en el puerto $PG_PORT: PostgreSQL $ver"
(( ${ver%%.*} >= 16 )) || fail "La base spec2ship está en PostgreSQL $ver"

if [[ -n "$OLD" ]]; then
  pg_lsclusters
  [[ "$PG_PORT" != "5432" ]] || fail "PostgreSQL 16 debería estar en otro puerto: el 5432 es del $OLD"
  pg_lsclusters --no-header | grep -Eq "^$OLD +main +5432 +online" || fail "PostgreSQL $OLD dejó de estar en marcha en el 5432"
  grep -q "\"pg_port\": $PG_PORT" "$ORCH_ROOT/config.json" || fail "config.json no guarda pg_port=$PG_PORT"
fi
echo "OK: PostgreSQL ${ver%% *} listo para Spec2Ship"
