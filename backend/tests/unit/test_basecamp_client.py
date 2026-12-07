"""Publicación en Basecamp desde el backend, contra un Basecamp simulado (sin red ni scripts externos)."""
import io
import json
import re
import urllib.error

import pytest

from app.modules.integrations import basecamp_client as bc
CREDS = {"client_id": "id", "client_secret": "secret", "refresh_token": "refresh"}


class FakeBasecamp:
    """Simula launchpad (token) y la API 3 de Basecamp; guarda cada petición."""

    def __init__(self, lists=None, todos=None, page_size=None):
        self.lists = lists or []            # listas (o grupos) existentes
        self.todos = todos or {}            # {list_id: [{"content", "completed"}]}
        self.page_size = page_size
        self.calls: list[tuple[str, str, dict | None, dict]] = []
        self.next_id = 900

    def _resp(self, data, link=""):
        r = io.BytesIO(json.dumps(data).encode() if data is not None else b"")
        r.headers = {"Link": link}
        r.__enter__ = lambda *_: r
        r.__exit__ = lambda *_: False
        return r

    def __call__(self, req, timeout=None):
        url, method = req.full_url, req.get_method()
        body = json.loads(req.data) if req.data and method == "POST" and "launchpad" not in url else None
        self.calls.append((method, url, body, dict(req.header_items())))
        if "launchpad.37signals.com" in url:
            return self._resp({"access_token": "tok"})
        path = re.sub(r"^https://3\.basecampapi\.com/\d+/", "", url)
        if path == "my/profile.json":
            return self._resp({"id": 7, "name": "Ana"})
        if method == "GET" and (path.endswith("/todolists.json") or path.endswith("/groups.json") or "page=" in path):
            if self.page_size and "page=2" not in path:
                return self._resp(self.lists[:self.page_size], f'<{url}?page=2>; rel="next"')
            return self._resp(self.lists[self.page_size:] if self.page_size else self.lists)
        if method == "GET" and "/todos.json" in path:
            lid = int(path.split("/todolists/")[1].split("/")[0])
            done = "completed=true" in path
            return self._resp([t for t in self.todos.get(lid, []) if t.get("completed", False) == done])
        if method == "POST" and (path.endswith("/todolists.json") or path.endswith("/groups.json")):
            self.next_id += 1
            item = {"id": self.next_id, "name": body["name"], "app_url": f"https://3.basecamp.com/x/{self.next_id}"}
            self.lists.append(item)
            return self._resp(item)
        if method == "POST" and path.endswith("/todos.json"):
            return self._resp({"id": 1})
        raise AssertionError(f"petición inesperada {method} {url}")

    def posts(self):
        return [(re.sub(r"^https://3\.basecampapi\.com/\d+", "", u), b) for m, u, b, _ in self.calls
                if m == "POST" and "launchpad" not in u]


DATA = {"project_id": 42, "todoset_id": 11, "account_id": 5305,
        "listas": [{"nombre": "App móvil", "tareas": [
            {"titulo": "Pago con QR", "horas": 16, "puntos": ["Lector", "Validación"]},
            {"titulo": "Ajustes", "horas": 8, "puntos": []}]}]}


def test_preview_reads_but_never_writes(monkeypatch):
    fake = FakeBasecamp()
    monkeypatch.setattr(bc.urllib.request, "urlopen", fake)
    out = bc.publish(DATA, CREDS, publicar=False)
    assert "VISTA PREVIA" in out and "asignado a Ana" in out
    assert "■ Lista «App móvil» — nueva — 3 días" in out and "+ Pago con QR — Tiempo Plan: 2 días" in out
    assert "      · Lector" in out
    assert fake.posts() == []  # nada escrito
    ua = {h.lower(): v for h, v in fake.calls[1][3].items()}["user-agent"]
    assert ua == bc.DEFAULT_USER_AGENT and "novabank" not in ua.lower()


def test_publish_creates_list_and_todos_assigned_to_token_owner(monkeypatch):
    fake = FakeBasecamp()
    monkeypatch.setattr(bc.urllib.request, "urlopen", fake)
    out = bc.publish({**DATA, "user_agent": "Mi equipo (yo@example.com)"}, CREDS, publicar=True)
    posts = fake.posts()
    assert posts[0] == ("/buckets/42/todosets/11/todolists.json", {"name": "App móvil"})
    todo = posts[1][1]
    assert posts[1][0] == "/buckets/42/todolists/901/todos.json"
    assert todo["content"] == "Pago con QR" and todo["assignee_ids"] == [7]
    assert "<li>Lector</li>" in todo["description"] and "Tiempo Plan: 2 días" in todo["description"]
    assert len(posts) == 3 and "PUBLICANDO" in out and "→ https://3.basecamp.com/x/901" in out
    assert {h.lower(): v for h, v in fake.calls[1][3].items()}["user-agent"] == "Mi equipo (yo@example.com)"


def test_publish_is_idempotent_and_uses_groups_inside_a_list(monkeypatch):
    fake = FakeBasecamp(lists=[{"id": 55, "name": "App móvil", "app_url": "u"}],
                        todos={55: [{"content": "Pago con QR", "completed": True}]})
    monkeypatch.setattr(bc.urllib.request, "urlopen", fake)
    out = bc.publish({**DATA, "lista_id": 3}, CREDS, publicar=True)
    assert "■ Grupo «App móvil» — ya existe" in out and "= Pago con QR (ya publicada, se omite)" in out
    assert fake.posts() == [("/buckets/42/todolists/55/todos.json",
                             {"content": "Ajustes", "description": "<ul></ul><p>Tiempo Plan: 1 día</p>", "assignee_ids": [7]})]
    assert any("/todolists/3/groups.json" in u for _, u, _, _ in fake.calls)


def test_follows_pagination(monkeypatch):
    fake = FakeBasecamp(lists=[{"id": 1, "name": "Otra"}, {"id": 2, "name": "App móvil", "app_url": "u"}], page_size=1)
    monkeypatch.setattr(bc.urllib.request, "urlopen", fake)
    assert "— ya existe —" in bc.publish(DATA, CREDS)


def test_clear_errors_without_account_credentials_or_access(monkeypatch):
    with pytest.raises(bc.BasecampError, match="cuenta de Basecamp"):
        bc.publish({**DATA, "account_id": None}, CREDS)
    with pytest.raises(bc.BasecampError, match="credenciales"):
        bc.publish(DATA, {**CREDS, "refresh_token": ""})

    def denied(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, "no", {}, None)
    monkeypatch.setattr(bc.urllib.request, "urlopen", denied)
    with pytest.raises(bc.BasecampError, match="rechazó las credenciales"):
        bc.publish(DATA, CREDS)


def test_api_run_uses_builtin_client_without_script(client, monkeypatch):
    from app.modules.integrations import service as integrations
    fake = FakeBasecamp()
    monkeypatch.setattr(bc.urllib.request, "urlopen", fake)
    monkeypatch.setattr(integrations, "basecamp_credentials", lambda: {**CREDS, "source": "store"})
    client.patch("/api/basecamp/config", json={"account_id": 5305})
    st = client.get("/api/basecamp/status").json()
    assert st["engine"] == "builtin" and st["account_ok"] and "script" not in st
    body = {"project_id": 42, "todoset_id": 11, "month": "2026-11",
            "listas": [{"nombre": "Web", "tareas": [{"titulo": "Panel", "dias": 2, "puntos": ["a"]}]}]}
    r = client.post("/api/basecamp/run", json=body)
    assert r.status_code == 200 and "VISTA PREVIA" in r.json()["output"] and fake.posts() == []
    r = client.post("/api/basecamp/run", json={**body, "publish": True, "confirm": True})
    assert r.status_code == 200 and r.json()["published"] and len(fake.posts()) == 2
    client.patch("/api/basecamp/config", json={"account_id": 0})


def test_old_script_setting_is_dropped():
    from app.core import settings
    cfg = {"basecamp": {"script": "~/x/basecamp_tareas.py", "rules": [], "project_id": 1}}
    assert settings._migrate(cfg, True) and "script" not in cfg["basecamp"]
    assert "script" not in settings.DEFAULTS["basecamp"]
