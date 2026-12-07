"""Estándares globales: planificación estructurada, trazabilidad de commits [TASK-CODE], reportes QA y exportación."""
from docx import Document

from app.modules.artifacts import export
def test_structured_task_planning_and_plan_artifact(client):
    payload = {
        "project_id": "alpha",
        "code": "GS-050",
        "title": "Implementar validación estructurada de tareas",
        "task_type": "Nueva Funcionalidad",
        "priority": "high",
        "estimated_hours": 4.0,
        "description": "Persistir los campos del estándar global de planificación sin duplicar el nombre del proyecto.",
        "prerequisites": "Migración SQLite aplicada.",
        "technical_scope": [
            {"path": "backend/app/db.py", "responsibility": "Columnas estructuradas y migración"},
            {"path": "backend/app/routers/tasks.py", "responsibility": "Persistencia y renderizado de plan"},
        ],
        "out_of_scope": "Reescritura de commits pasados.",
        "acceptance_criteria": [
            {
                "id": "CA-01",
                "kind": "Flujo Principal",
                "given": "una tarea nueva con campos estructurados",
                "when": "se guarda vía POST /api/tasks",
                "then": "persiste tipo, alcance, criterios CA-XX y estrategia de validación",
            },
            {
                "id": "CA-02",
                "kind": "Caso Borde / Error",
                "given": "un tipo de tarea inválido",
                "when": "se envía en POST /api/tasks",
                "then": "el endpoint devuelve HTTP 422",
            },
        ],
        "validation_strategy": "Ejecutar pytest y node --test antes de mover a PRUEBAS / QA.",
    }
    r = client.post("/api/tasks", json=payload)
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["task_type"] == "feature"
    assert t["prerequisites"] == "Migración SQLite aplicada."
    assert len(t["technical_scope"]) == 2
    assert len(t["acceptance_criteria"]) == 2
    assert "backend/app/db.py" in t["files"]
    assert "## 1. Ficha de la Tarea" in t["plan"]
    assert "CA-01 [Flujo Principal]" in t["plan"]

    # Subtarea con validación rápida
    sub = client.post(
        f"/api/tasks/{t['id']}/subtasks",
        json={"title": "Paso 1: Aplicar migración", "validation": "Verificar columnas en SQLite"},
    )
    assert sub.status_code == 201, sub.text
    assert sub.json()["validation"] == "Verificar columnas en SQLite"

    # Tipo inválido rechazado
    bad = client.post("/api/tasks", json={"project_id": "alpha", "title": "Inválida", "task_type": "desconocido"})
    assert bad.status_code == 422

    # Plan guardado genera artefacto conforme a GLOBAL_TASK_PLANNING_STANDARD y ARTIFACT_NAMING_STANDARD
    p_res = client.post(f"/api/tasks/{t['id']}/plan", json={"plan": t["plan"], "agent": "Antigravity"})
    assert p_res.status_code == 200
    art = client.get("/api/artifacts/alpha/gs-050_spec_plan-tecnico.md")
    assert art.status_code == 200
    content = art.json()["content"]
    for heading in (
        "## 1. Ficha de la Tarea",
        "## 2. Alcance Técnico e Impacto",
        "## 3. Criterios de Aceptación Verificables",
        "## 4. Plan de Ejecución Atómico",
        "## 5. Estrategia de Validación",
    ):
        assert heading in content


def test_qa_report_persistence_and_artifact_standard(client):
    t = client.post(
        "/api/tasks",
        json={"project_id": "alpha", "code": "GS-051", "title": "Validar reporte QA estructurado", "task_type": "bugfix"},
    ).json()
    qa_payload = {
        "intervention_type": "Ciclo QA / Regresión",
        "environment": "macOS · Python 3.14 · Node 22",
        "verdict": "APROBADO",
        "summary": "Suite verde con 25 pruebas pasadas y 0 fallos.",
        "changes_trace": [
            {"commit": "a1b2c3d", "file": "backend/app/services/export.py", "change_type": "Fix", "description": "Normalizar tablas QA en PDF/DOCX"},
        ],
        "test_matrix": [
            {
                "ca_id": "CA-01",
                "scenario": "Exportación DOCX de reporte QA",
                "precondition": "Reporte QA con tablas de 4 y 6 columnas",
                "expected": "Tablas íntegras en DOCX sin pérdida de celdas",
                "status": "PASS",
                "evidence": "pytest::test_qa_export_tables_preserved_in_html_and_docx",
            },
        ],
        "findings_resolved": [
            {
                "defect": "Tabla sin línea en blanco previa colapsaba en párrafo",
                "file": "backend/app/services/export.py",
                "lines": "L61-L66",
                "error_snippet": "def _preprocess(md: str) -> str:\n    md = _normalize_lists(md)",
                "fix_snippet": "def _preprocess(md: str) -> str:\n    md = _normalize_tables(md)\n    md = _normalize_lists(md)",
                "regression_test": "test_qa_export_tables_preserved_in_html_and_docx",
                "commit": "a1b2c3d",
            }
        ],
        "findings_pending": ["Sin riesgos pendientes."],
        "commands_output": "$ pytest -q\n25 passed",
        "evidence_links": [{"ca_id": "CA-01", "artifact": "qa-al-051.md"}],
        "agent": "Antigravity",
    }
    res = client.put(f"/api/tasks/{t['id']}/qa-report", json=qa_payload)
    assert res.status_code == 200, res.text
    qa = res.json()
    assert qa["verdict"] == "APROBADO"
    assert len(qa["changes_trace"]) == 1
    assert len(qa["test_matrix"]) == 1

    fetched = client.get(f"/api/tasks/{t['id']}/qa-report").json()
    assert fetched["id"] == qa["id"]
    detail = client.get(f"/api/tasks/{t['id']}").json()
    assert detail["qa_report"]["verdict"] == "APROBADO"

    art = client.get("/api/artifacts/alpha/gs-051_qa_reporte-qa.md").json()
    md = art["content"]
    assert "## 1. Encabezado y Resumen Ejecutivo" in md
    assert "| Commit | Archivo | Tipo (Nuevo/Modificado/Fix) | Descripción del cambio |" in md
    assert "| ID / CA | Escenario / Flujo | Precondición / Datos | Resultado Esperado | Estado (PASS/FAIL/SKIP) | Evidencia (Captura / Log) |" in md
    assert "## 4. Hallazgos y Correcciones Aplicadas Durante QA" in md
    assert "**Código donde se detectó el error (`backend/app/services/export.py:L61-L66`):**" in md
    assert "**Solución aplicada:**" in md
    assert "```python\ndef _preprocess(md: str) -> str:\n    md = _normalize_tables(md)" in md
    assert "## 5. Validación Técnica y Evidencias" in md


def test_auto_qa_artifact_extracts_fix_commit_snippets(client, root, tmp_path):
    from conftest import _git

    repo = root / "repos" / "fix-snippets"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "calc.py").write_text("def divide(a, b):\n    return a / b\n")
    _git(repo, "init", "-q", "-b", "dev")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "feat(calc): [FX-001] crear calculadora")

    (repo / "src" / "calc.py").write_text("def divide(a, b):\n    if b == 0:\n        return 0\n    return a / b\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "fix(calc): [FX-001] evitar division por cero")

    client.post("/api/projects", json={"id": "fix-snippets", "name": "Fix Snippets", "path": str(repo)})
    t = client.post("/api/tasks", json={"project_id": "fix-snippets", "code": "FX-001", "title": "Evitar división por cero"}).json()
    res = client.post(
        f"/api/tasks/{t['id']}/tests",
        json={"status": "passed", "suite": "unit", "command": "pytest -q", "passed": 5, "failed": 0, "skipped": 0, "agent": "Antigravity"},
    )
    assert res.status_code == 201, res.text

    art = client.get("/api/artifacts/fix-snippets/fx-001_qa_reporte-qa.md").json()
    md = art["content"]
    assert "**Código donde se detectó el error (`src/calc.py:" in md
    assert "**Solución aplicada:**" in md
    assert "if b == 0:" in md
    assert "```python" in md

    html = export.to_html_body(md)
    assert "<pre><code" in html
    docx_path = tmp_path / "qa-fx-001.docx"
    export.to_docx(md, "Reporte QA · FX-001", docx_path)
    doc = Document(str(docx_path))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "if b == 0:" in full_text


def test_bracketed_commit_code_links_to_task(client, root):
    from conftest import _git

    repo = root / "repos" / "std-commit"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "a.py").write_text("x = 1\n")
    _git(repo, "init", "-q", "-b", "dev")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "feat(core): [SC-010] implementar estándar global\n\n- Cierra CA-01")
    client.post("/api/projects", json={"id": "std-commit", "name": "Std Commit", "path": str(repo)})
    t = client.post("/api/tasks", json={"project_id": "std-commit", "code": "SC-010", "title": "Estándar"}).json()
    c = client.get(f"/api/tasks/{t['id']}/commits").json()
    assert len(c["commits"]) == 1
    assert c["commits"][0]["subject"] == "feat(core): [SC-010] implementar estándar global"
    assert "src/a.py" in c["files"]


def test_qa_export_tables_preserved_in_html_and_docx(tmp_path):
    md = """# Reporte QA · PRJ-020

## 2. Trazabilidad de Cambios (Código vs. Plan)
Tabla pegada al texto previo sin línea en blanco:
| Commit | Archivo | Tipo (Nuevo/Modificado/Fix) | Descripción del cambio |
| :--- | :--- | :--- | :--- |
| `abc1234` | `backend/app/services/export.py` | Fix | Preservar tablas QA<br>en PDF y DOCX |

## 3. Matriz de Pruebas Ejecutadas
| ID / CA | Escenario / Flujo | Precondición / Datos | Resultado Esperado | Estado (PASS/FAIL/SKIP) | Evidencia (Captura / Log) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `CA-01` | *Flujo Principal* | Datos válidos | **PASS** íntegro | **PASS** | ![captura](media/ca01.png) |
| `CA-02` | Caso Borde | Entrada vacía | Error controlado | **PASS** | [log](https://example.com/log) |
"""
    html_body = export.to_html_body(md)
    assert html_body.count("<table>") == 2
    assert "<code>abc1234</code></td>" in html_body
    html_doc = export.to_html_document(md, "Reporte QA · PRJ-020")
    assert "display: table-header-group" in html_doc

    docx_path = tmp_path / "qa-report.docx"
    export.to_docx(md, "Reporte QA · PRJ-020", docx_path, meta_line="Proyecto · qa")
    doc = Document(str(docx_path))
    assert len(doc.tables) == 2
    assert len(doc.tables[0].columns) == 4 and len(doc.tables[0].rows) == 2
    assert len(doc.tables[1].columns) == 6 and len(doc.tables[1].rows) == 3
    assert "CA-01" in doc.tables[1].rows[1].cells[0].text
    assert "[imagen: captura]" in doc.tables[1].rows[1].cells[5].text


def test_qa_screenshots_embedded_in_artifact_media_endpoint_html_and_docx(client, root, tmp_path):
    import base64

    # PNG válido de 1x1 píxel
    png_bytes = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    )
    ext_png = tmp_path / "login-ok.png"
    ext_png.write_bytes(png_bytes)

    art_dir = root / "projects" / "alpha" / "artifacts"
    discovered_dir = art_dir / "media" / "GS-060-e2e"
    discovered_dir.mkdir(parents=True, exist_ok=True)
    (discovered_dir / "01-dashboard.png").write_bytes(png_bytes)

    t = client.post(
        "/api/tasks",
        json={"project_id": "alpha", "code": "GS-060", "title": "Verificar capturas QA en artefacto"},
    ).json()
    res = client.post(
        f"/api/tasks/{t['id']}/tests",
        json={
            "status": "passed",
            "suite": "e2e",
            "command": "npx playwright test",
            "passed": 2,
            "failed": 0,
            "skipped": 0,
            "screenshots": [str(ext_png)],
            "agent": "Antigravity",
        },
    )
    assert res.status_code == 201, res.text
    run = res.json()
    assert run["screenshots"] == ["media/gs-060/gs-060_qa_login-ok.png"]

    art = client.get("/api/artifacts/alpha/gs-060_qa_reporte-qa.md").json()
    md = art["content"]
    assert "### Evidencias Visuales (Capturas QA)" in md
    assert "](media/gs-060/gs-060_qa_login-ok.png)" in md
    assert "](media/GS-060-e2e/01-dashboard.png)" in md

    # Endpoint de media sirve PNG y bloquea traversal
    img_res = client.get("/api/artifacts/alpha/media/gs-060/gs-060_qa_login-ok.png")
    assert img_res.status_code == 200
    assert img_res.headers["content-type"].startswith("image/png")
    assert img_res.content == png_bytes

    bad_res = client.get("/api/artifacts/alpha/media/%2e%2e/%2e%2e/config.json")
    assert bad_res.status_code == 400

    # HTML / PDF incrusta data URI y DOCX incrusta imágenes reales
    html_doc = export.to_html_document(md, "Reporte QA · GS-060", base_dir=art_dir)
    assert html_doc.count("data:image/png;base64,") >= 2

    docx_path = tmp_path / "qa-gs-060.docx"
    export.to_docx(md, "Reporte QA · GS-060", docx_path, base_dir=art_dir)
    doc = Document(str(docx_path))
    assert len(doc.inline_shapes) == 2


def test_artifact_naming_standard_for_creation_and_export(client, tmp_path, monkeypatch):
    from app.modules.artifacts import service as art_service
    monkeypatch.setattr(art_service, "DOWNLOADS", tmp_path)
    t = client.post(
        "/api/tasks",
        json={"project_id": "alpha", "code": "GS-099", "title": "Gestión de Notificaciones"},
    ).json()
    created = client.post(
        "/api/artifacts",
        json={
            "project_id": "alpha",
            "task_id": t["id"],
            "title": "Gestión de Notificaciones",
            "type": "cun",
            "content": "# CUN\n\nContenido de prueba.\n",
        },
    )
    assert created.status_code == 201, created.text
    meta = created.json()
    assert meta["name"] == "gs-099_cun_gestion-de-notificaciones.md"

    exp = client.post(
        f"/api/artifacts/alpha/{meta['name']}/export",
        json={"format": "docx"},
    )
    assert exp.status_code == 200, exp.text
    assert exp.json()["path"].endswith("gs-099_cun_gestion-de-notificaciones.docx")
