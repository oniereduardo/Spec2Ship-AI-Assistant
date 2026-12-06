"""Repositorio (git local), GitLab sin token y reporte para Basecamp (sin tocar la red)."""
from app.modules.integrations.basecamp_router import parse_report
from app.modules.integrations.repo_router import parse_remote

REPORT = """## 📅 Resumen de Tareas Realizadas — Noviembre 2026

### 🔹 App móvil
* **Implementación del inicio (12 h):** Se corrigió el estado vacío. Se añadió el filtro.
  - Validación de montos

### 🔹 Panel web (comercios)
* **Efecto liquid glass (20 h):** Carrito y hojas.

### 🔹 Herramientas internas
* **Rediseño (40 h):** Apilado.

## ⏱️ Distribución de Esfuerzo
* **No es una tarea (5 h):** x
"""


def test_parse_remote():
    assert parse_remote("https://gitlab.x.com/a/b/c.git") == ("gitlab.x.com", "a/b/c")
    assert parse_remote("git@gitlab.x.com:a/b.git") == ("gitlab.x.com", "a/b")
    assert parse_remote("https://user:tok@gitlab.x.com/a/b") == ("gitlab.x.com", "a/b")


def test_repo_status(client):
    r = client.get("/api/repo/alpha").json()
    assert r["branch"] == "dev"
    assert any(c["path"] == "lib/nuevo.dart" and c["kind"] == "untracked" for c in r["changes"])
    assert r["commits"][0]["subject"] == "feat: inicio de alpha"
    assert r["remotes"][0]["path"] == "grupo/alpha"


def test_gitlab_without_token(client):
    client.patch("/api/settings", json={"gitlab_token": ""})
    assert client.get("/api/repo/alpha/gitlab").json()["configured"] is False


def test_gitlab_token_only_goes_to_configured_host(client):
    client.patch("/api/settings", json={"gitlab_url": "https://gitlab.otro.com", "gitlab_token": "glpat-x"})
    r = client.get("/api/repo/alpha/gitlab").json()
    assert "Ningún remoto" in r["error"]  # el remoto es gitlab.example.com: no se envía el token
    client.patch("/api/settings", json={"gitlab_token": ""})


def test_parse_monthly_report(client):
    # Reglas equivalentes a las de una instalación migrada (antes estaban fijas en el código).
    client.patch("/api/basecamp/config", json={
        "rules": [{"match": ["móvil", "movil"], "group": "App móvil"}, {"match": ["web", "comercios"], "group": "Panel web"}],
        "exclude": ["internas"]})
    out = parse_report(REPORT)
    assert out["month"] == "2026-11" and out["working_days"] == 21
    names = [(s["name"], s["group"], s["include"]) for s in out["sections"]]
    assert names == [("App móvil", "App móvil", True), ("Panel web (comercios)", "Panel web", True),
                     ("Herramientas internas", "", False)]
    first = out["sections"][0]["tasks"][0]
    assert first["titulo"] == "Implementación del inicio" and first["horas"] == 12
    assert first["puntos"] == ["Se corrigió el estado vacío", "Se añadió el filtro", "Validación de montos"]


def test_basecamp_publish_requires_confirmation(client):
    body = {"project_id": 1, "todoset_id": 2, "listas": [{"nombre": "x", "tareas": [{"titulo": "t", "dias": 1}]}], "publish": True}
    assert client.post("/api/basecamp/run", json=body).status_code == 400


def test_task_sprints_and_basecamp_todoset_proposal(client):
    t1 = client.post("/api/tasks", json={"project_id": "alpha", "title": "Con sprint", "sprint": "Sprint 12"}).json()
    t2 = client.post("/api/tasks", json={"project_id": "alpha", "title": "Otro sprint", "sprint": "Sprint 13"}).json()
    assert t1["sprint"] == "Sprint 12"
    filtered = client.get("/api/tasks", params={"project_id": "alpha", "sprint": "Sprint 12"}).json()
    assert [x["id"] for x in filtered] == [t1["id"]]
    assert "Sprint 12" in client.get("/api/tasks/sprints", params={"project_id": "alpha"}).json()
    # Editar sprint con PATCH
    assert client.patch(f"/api/tasks/{t2['id']}", json={"sprint": "Sprint 14"}).json()["sprint"] == "Sprint 14"

    # Guardar todoset por sprint y comprobar que /api/basecamp/draft propone el del sprint elegido
    client.patch("/api/basecamp/config", json={"todoset_id": 999012, "sprint": "Sprint 12"})
    client.patch("/api/basecamp/config", json={"todoset_id": 999014, "sprint": "Sprint 14"})
    art = client.post("/api/artifacts", json={"project_id": "general", "title": "Reporte sprint test", "type": "monthly", "content": REPORT}).json()
    d12 = client.post("/api/basecamp/draft", json={"project_id": "general", "name": art["name"], "sprint": "Sprint 12"}).json()
    d14 = client.post("/api/basecamp/draft", json={"project_id": "general", "name": art["name"], "sprint": "Sprint 14"}).json()
    assert d12["sprint"] == "Sprint 12" and d12["todoset_id"] == 999012
    assert d14["sprint"] == "Sprint 14" and d14["todoset_id"] == 999014
