"""Pruebas unitarias para el watcher automático de git HEAD (PROJECT_MAP + memory_graph)."""
from __future__ import annotations

from pathlib import Path

from app.modules.memory_graph import watcher


def _make_fake_git_repo(root: Path, sha: str, branch: str = "dev") -> None:
    git_dir = root / ".git"
    refs = git_dir / "refs" / "heads"
    refs.mkdir(parents=True, exist_ok=True)
    (git_dir / "HEAD").write_text(f"ref: refs/heads/{branch}\n", encoding="utf-8")
    (refs / branch).write_text(f"{sha}\n", encoding="utf-8")


def test_read_git_head_reads_branch_and_packed_refs(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _make_fake_git_repo(repo, "aaaa1111bbbb2222", "main")
    sha, branch = watcher.read_git_head(repo)
    assert sha == "aaaa1111bbbb2222"
    assert branch == "main"

    # Packed-refs fallback cuando el ref suelto no existe
    (repo / ".git" / "refs" / "heads" / "main").unlink()
    (repo / ".git" / "packed-refs").write_text(
        "# pack-refs with: peeled\ncccc3333dddd4444 refs/heads/main\n",
        encoding="utf-8",
    )
    sha2, branch2 = watcher.read_git_head(repo)
    assert sha2 == "cccc3333dddd4444"
    assert branch2 == "main"


def test_poll_once_detects_new_commit_and_syncs_map_graph_and_contracts(client, tmp_path: Path):
    repo = tmp_path / "demo_service"
    (repo / "app").mkdir(parents=True)
    (repo / "app" / "router.py").write_text(
        'from fastapi import APIRouter\nrouter = APIRouter(prefix="/api/v1")\n'
        '@router.get("/orders")\ndef list_orders(): return []\n',
        encoding="utf-8",
    )
    _make_fake_git_repo(repo, "1111111111111111", "dev")

    r = client.post("/api/projects", json={"id": "demo-svc", "name": "Demo Svc", "path": str(repo)})
    assert r.status_code == 201

    seen: dict[str, str] = {}
    # Primera pasada: registra línea base sin disparar resync
    first = watcher.poll_once(seen, sync_on_change=True)
    assert first == []
    assert seen["demo-svc"] == "1111111111111111"

    # Nuevo commit: cambia HEAD y añade un segundo endpoint
    (repo / "app" / "router.py").write_text(
        'from fastapi import APIRouter\nrouter = APIRouter(prefix="/api/v1")\n'
        '@router.get("/orders")\ndef list_orders(): return []\n'
        '@router.post("/orders")\ndef create_order(): return {}\n',
        encoding="utf-8",
    )
    _make_fake_git_repo(repo, "2222222222222222", "dev")

    second = watcher.poll_once(seen, sync_on_change=True)
    assert len(second) == 1
    assert second[0]["project_id"] == "demo-svc"
    assert second[0]["old_sha"] == "1111111111111111"
    assert second[0]["new_sha"] == "2222222222222222"
    assert second[0]["contracts_detected"] == 2
    assert second[0]["map_lines"] > 0

    # Verifica que los contratos aparecieron en GET /api/graph
    g = client.get("/api/graph?project_id=demo-svc").json()
    ckeys = {n.get("canonical_key") for n in g["nodes"]}
    assert "api:rest:GET:/api/v1/orders" in ckeys
    assert "api:rest:POST:/api/v1/orders" in ckeys
