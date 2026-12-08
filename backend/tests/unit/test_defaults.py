"""Instalación nueva: contenido inicial neutro y sin acciones específicas de un equipo."""
import os
import re
from pathlib import Path

import pytest

from app.core.config import APP_ROOT
from app.shared import defaults

def _private_terms() -> list[str]:
    """Términos privados del usuario (nombres de su empresa o proyectos) que no deben aparecer en el producto.

    Se leen de ORCH_PRIVATE_TERMS (separados por comas) o de ~/.ai-orchestrator/private-terms.txt, nunca del
    repositorio, para no publicar la propia lista.
    """
    env = os.environ.get("ORCH_PRIVATE_TERMS")
    if env:
        return [t.strip() for t in env.split(",") if t.strip()]
    f = Path(os.environ.get("ORCH_REAL_HOME") or Path.home()) / ".ai-orchestrator" / "private-terms.txt"
    if f.exists():
        return [l.strip() for l in f.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    return []


def test_seed_creates_missing_and_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.setattr(defaults, "ORCH_ROOT", tmp_path)
    created = defaults.seed()
    assert set(created) == {
        "core-rules/", "skills/", "ORCHESTRATOR.md", "mcps/mcps.json",
        "templates/flutter-clean/", "templates/spring-boot-modulo/",
        "templates/react-vite-feature/", "templates/python-fastapi-module/",
        "templates/node-express-module/", "templates/go-clean-package/",
    }
    assert (tmp_path / "core-rules" / "00-orchestrator-protocol.md").exists()
    assert len([d for d in (tmp_path / "skills").iterdir() if d.is_dir()]) == 14
    (tmp_path / "ORCHESTRATOR.md").write_text("mío")
    assert defaults.seed() == []  # segunda vez: nada que crear
    assert (tmp_path / "ORCHESTRATOR.md").read_text() == "mío"


def test_seed_adds_new_defaults_to_an_existing_install_once(tmp_path, monkeypatch):
    """S2S-107 · CA-07: una instalación anterior recibe la regla 05 y la skill task-classification sin tocar lo suyo;
    lo que el usuario borre después no vuelve."""
    monkeypatch.setattr(defaults, "ORCH_ROOT", tmp_path)
    (tmp_path / "core-rules").mkdir()
    (tmp_path / "skills" / "mia").mkdir(parents=True)
    mine = tmp_path / "core-rules" / "00-orchestrator-protocol.md"
    mine.write_text("mi protocolo")
    (tmp_path / "core-rules" / "99-propia.md").write_text("propia")
    created = defaults.seed()
    assert "core-rules/05-task-classification-standard.md" in created
    assert "skills/task-classification" in created
    assert "core-rules/00-orchestrator-protocol.md" not in created
    assert mine.read_text() == "mi protocolo" and (tmp_path / "core-rules" / "99-propia.md").read_text() == "propia"
    assert (tmp_path / "skills" / "task-classification" / "SKILL.md").exists()
    # Solo las novedades: las reglas y skills de serie anteriores que faltan las borró el usuario y no vuelven
    assert {c for c in created if c.startswith(("core-rules", "skills"))} == {
        "core-rules/05-task-classification-standard.md", "skills/task-classification",
        "core-rules/06-multi-agent-coordination-standard.md"}  # 06: S2S-108
    assert not (tmp_path / "skills" / "flutter-dio").exists()
    # El usuario borra la regla 05: no vuelve en el siguiente arranque
    (tmp_path / "core-rules" / "05-task-classification-standard.md").unlink()
    assert "core-rules/05-task-classification-standard.md" not in defaults.seed()
    assert not (tmp_path / "core-rules" / "05-task-classification-standard.md").exists()


def test_defaults_have_no_personal_data():
    terms = _private_terms()
    if not terms:
        pytest.skip("sin lista de términos privados (ORCH_PRIVATE_TERMS o ~/.ai-orchestrator/private-terms.txt)")
    PERSONAL = re.compile("|".join(re.escape(t) for t in terms), re.I)
    REPO_URL = re.compile(r"https://(?:raw\.githubusercontent|github)\.com/[^/\s]+/(?:AI-Orquestor|Spec2Ship-AI-Assistant|Spec2Ship-Project-Assistant)(?:\.git)?", re.I)
    COPYRIGHT_LINE = re.compile(
        r"^(?:#|//|>)?\s*(?:Required Notice:\s*)?Copyright\s*\(c\)\s*\d{4}[^\n]*$|^Enterprise License issued by[^\n]*$",
        re.I | re.M,
    )
    skip = {".git", "node_modules", ".venv", "dist", "__pycache__"}
    roots = [APP_ROOT / p for p in ("defaults", "docs", "backend/app", "frontend/src", "CHANGELOG.md", "CONTRIBUTING.md", "README.md", "README.en.md")]
    hits = []
    for target in roots:
        files = [target] if target.is_file() else (f for f in target.rglob("*") if f.is_file())
        for f in files:
            if any(s in f.parts for s in skip):
                continue
            txt = REPO_URL.sub("", f.read_text(encoding="utf-8", errors="ignore"))
            txt = COPYRIGHT_LINE.sub("", txt)
            if PERSONAL.search(txt):
                hits.append(str(f.relative_to(APP_ROOT)))
    assert hits == []


def test_team_specific_actions_are_gone(client):
    ids = {a["id"] for a in client.get("/api/actions").json()}
    assert not ids & {"sync-swagger", "import-workflow", "migrate", "cleanup-plan"}
    assert client.post("/api/actions/import-workflow", json={"project_id": "alpha"}).status_code in (404, 405)
    assert client.get("/api/actions/cleanup-plan").status_code in (404, 405)
