"""S2S-126 (CI): una conexión sale por la interfaz elegida, sin privilegios de administrador.

    python egress-bind.py linux     # con dos caminos al mismo destino (s2sA y s2sB) preparados por el job
    python egress-bind.py <otro>    # macOS / Windows: atado a la interfaz principal y fallo cerrado

Linux: el destino 10.96.0.1:8899 (un eco en un namespace que devuelve la IP de origen) es alcanzable por s2sA (ruta
preferida, métrica 10) y por s2sB (métrica 500). Atado a s2sB debe salir por s2sB aunque la tabla prefiera s2sA.
"""
from __future__ import annotations

import os
import socket
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "backend"))
from app.modules.integrations import net_interfaces as ni  # noqa: E402


def fail(msg: str) -> None:
    print(f"::error title=s2s-126::{msg}")
    sys.exit(1)


def echo_peer(sock: socket.socket) -> str:
    data = b""
    while not data.endswith(b"\n"):
        chunk = sock.recv(64)
        if not chunk:
            break
        data += chunk
    sock.close()
    return data.decode().strip()


def linux() -> None:
    if os.geteuid() == 0:
        fail("la comprobación debe ejecutarse sin root")
    plain = socket.create_connection(("10.96.0.1", 8899), timeout=5)
    default_src = echo_peer(plain)
    print(f"Sin atar (tabla de rutas): sale con {default_src}")
    if default_src != "10.98.0.1":
        fail(f"la tabla de rutas debería preferir s2sA (10.98.0.1) y salió {default_src}")
    for iface, expected in (("s2sA", "10.98.0.1"), ("s2sB", "10.97.0.1")):
        sock, info = ni.connect("10.96.0.1", 8899, iface, timeout=5)
        seen = echo_peer(sock)
        print(f"Atado a {iface}: {info} · el destino ve {seen}")
        if seen != expected:
            fail(f"atado a {iface} debía salir con {expected} y salió {seen}")
        if info["method"] != "bindtodevice":
            print(f"::warning title=s2s-126::{iface}: SO_BINDTODEVICE sin privilegios no disponible, se usó {info['method']}")


def other() -> None:
    ifaces = [i for i in ni.list_interfaces() if i.up and i.ipv4]
    print("Interfaces:", [i.as_dict() for i in ni.list_interfaces()])
    if not ifaces:
        fail("no hay interfaces activas con IPv4")
    ok = False
    for iface in ifaces:
        try:
            sock, info = ni.connect("github.com", 443, iface.id, timeout=8)
        except ni.EgressError as e:
            print(f"{iface.id}: {e.code} {e.detail}")
            continue
        sock.close()
        print(f"Atado a {iface.id}: {info}")
        if info["local_ip"] not in iface.ipv4:
            fail(f"atado a {iface.id} salió con {info['local_ip']}, que no es suya ({iface.ipv4})")
        ok = True
    if not ok:
        fail("ninguna interfaz pudo conectar con github.com:443 atada")


def fail_closed() -> None:
    try:
        ni.connect("github.com", 443, "s2s-no-existe", timeout=3)
    except ni.EgressError as e:
        if e.code != "interface-missing":
            fail(f"interfaz inexistente: se esperaba interface-missing y salió {e.code}")
        print("Interfaz inexistente: falla cerrado (interface-missing)")
        return
    fail("una interfaz inexistente no debería conectar")


if __name__ == "__main__":
    linux() if (sys.argv[1:] or [""])[0] == "linux" else other()
    fail_closed()
    print("OK: cada conexión sale por la interfaz elegida")
