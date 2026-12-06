"""Emparejamiento del panel (#728): la confirmación de acciones exige una cookie que solo obtiene quien ve el código
en su pantalla; el token Bearer (que tienen los agentes) no basta y deja de entregarse por un GET abierto."""
import io

import pytest

from app.core import panel_session as ps


@pytest.fixture()
def codes(monkeypatch, client):
    seen = []
    monkeypatch.setattr(ps, "_deliver", lambda code: seen.append(code) or "dialog")
    monkeypatch.setattr(ps, "START_COOLDOWN", 0)
    yield seen
    client.cookies.clear()
    ps.revoke_all()
    ps._pending.clear()


def test_pairing_flow_attempts_and_expiry(client, codes):
    no_token = {"Authorization": ""}
    r = client.post("/api/panel/pair/start", headers=no_token)  # un navegador nuevo no tiene la clave
    assert r.status_code == 200 and r.json()["delivered"] == "dialog" and codes[-1] not in r.text
    for left in (4, 3, 2, 1):
        r = client.post("/api/panel/pair/complete", json={"code": "x"}, headers=no_token)
        assert r.status_code == 403 and f"quedan {left}" in r.json()["detail"]
    assert "Demasiados" in client.post("/api/panel/pair/complete", json={"code": "x"}).json()["detail"]
    assert client.post("/api/panel/pair/complete", json={"code": codes[-1]}).status_code == 410  # quemado

    client.post("/api/panel/pair/start")
    ps._pending["expires"] = 0
    assert client.post("/api/panel/pair/complete", json={"code": codes[-1]}).status_code == 410

    client.post("/api/panel/pair/start")
    r = client.post("/api/panel/pair/complete", json={"code": codes[-1]})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api" in cookie
    assert codes[-1] not in (ps.STORE.read_text() + r.text)  # ni el código ni la sesión en claro
    token = r.cookies.get(ps.COOKIE)
    assert token not in ps.STORE.read_text()
    client.cookies.clear()
    assert client.post("/api/panel/pair/complete", json={"code": codes[-1]}).status_code == 410  # un solo uso


def test_cookie_replaces_the_token_and_hides_it(client, codes):
    assert "token" in client.get("/api/settings").json()  # primer arranque: sin sesiones, como antes
    client.post("/api/panel/pair/start")
    token = client.post("/api/panel/pair/complete", json={"code": codes[-1]}).cookies.get(ps.COOKIE)
    client.cookies.clear()
    paired = {"Cookie": f"{ps.COOKIE}={token}"}

    assert "token" not in client.get("/api/settings").json()  # ya no la da a cualquiera
    assert "token" in client.get("/api/settings", headers=paired).json()
    assert client.get("/api/panel/session").json() == {"paired": False, "sessions": 1, "session_days": ps.SESSION_DAYS}
    assert client.get("/api/panel/session", headers=paired).json()["paired"] is True

    # El navegador emparejado escribe sin Bearer; sin cookie ni Bearer, no.
    assert client.patch("/api/settings", json={"poll_s": 3}, headers={**paired, "Authorization": ""}).status_code == 200
    assert client.patch("/api/settings", json={"poll_s": 3}, headers={"Authorization": ""}).status_code == 401
    assert client.post("/api/panel/sessions/revoke", headers={"Authorization": ""}).status_code == 401

    assert client.post("/api/panel/sessions/revoke").json()["revoked"] == 1
    assert client.get("/api/panel/session", headers=paired).json()["paired"] is False
    assert "token" in client.get("/api/settings").json()


def test_start_is_rate_limited_and_needs_a_channel(client, monkeypatch):
    monkeypatch.setattr(ps, "_last_start", 0.0)
    monkeypatch.setattr(ps, "_deliver", lambda code: None)
    r = client.post("/api/panel/pair/start")
    assert r.status_code == 503 and "terminal" in r.json()["detail"]
    monkeypatch.setattr(ps, "_deliver", lambda code: "terminal")
    assert client.post("/api/panel/pair/start").json()["delivered"] == "terminal"
    assert client.post("/api/panel/pair/start").status_code == 429
    ps._pending.clear()


@pytest.mark.parametrize("system,env,tool", [("Darwin", {}, "osascript"), ("Windows", {}, "powershell"),
                                             ("Linux", {"DISPLAY": ":0"}, "zenity")])
def test_the_code_never_goes_in_argv(monkeypatch, system, env, tool):
    calls = []

    class FakePopen:
        def __init__(self, argv, stdin=None, **kw):
            self.stdin = io.BytesIO()
            self.stdin.close = lambda: calls.append((argv, self.stdin.getvalue().decode()))

    monkeypatch.setattr(ps.platform, "system", lambda: system)
    monkeypatch.setattr(ps.shutil, "which", lambda name: f"/usr/bin/{name}" if name == tool else None)
    monkeypatch.setattr(ps.subprocess, "Popen", FakePopen)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert ps._dialog("482915") is True
    argv, stdin = calls[-1]
    assert argv[0] == tool and "482915" not in " ".join(argv) and "482915" in stdin
    assert "\\u00" not in stdin and "Código" in stdin  # acentos tal cual: AppleScript no entiende \\uXXXX
