"""Plantillas de módulo: marcadores, destino detectado (raíz o subcarpeta), vista previa, generación sin sobrescribir."""
import subprocess

import pytest

from app.modules.rules import module_templates as mt
def test_transforms_and_markers():
    assert mt.transform("wallet_history", "pascal") == "WalletHistory"
    assert mt.transform("WalletHistory", "snake") == "wallet_history"
    assert mt.transform("wallet history", "kebab") == "wallet-history"
    assert mt.transform("wallet_history", "camel") == "walletHistory"
    assert mt.transform("pagos_qr", "flat") == "pagosqr" and mt.transform("pagos_qr", "upper") == "PAGOS_QR"
    assert mt.transform("com.acme.app", "path") == "com/acme/app"
    v = {"name": "wallet_history", "package": "com.acme"}
    assert mt.render("{{Name}} {{name}} {{name_kebab}} {{package_path}}", v) == "WalletHistory wallet_history wallet-history com/acme"
    with pytest.raises(mt.TemplateError):
        mt.render("{{otra}}", v)


def _project(client, tmp_path, pid, files):
    d = tmp_path / pid
    for rel, text in files.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(text)
    subprocess.run(["git", "init", "-q", str(d)], check=True)
    assert client.post("/api/projects", json={"id": pid, "name": pid, "path": str(d)}).status_code == 201
    return d


def test_catalog_has_the_default_templates(client):
    ids = {t["id"]: t for t in client.get("/api/templates").json()["templates"]}
    assert {"flutter-clean", "spring-boot-modulo"} <= ids.keys()
    assert ids["flutter-clean"]["files"] == 15 and "dir" not in ids["flutter-clean"]


def test_flutter_module_like_the_old_script(client, tmp_path):
    d = _project(client, tmp_path, "app-flutter", {"pubspec.yaml": "name: demo_app\ndependencies:\n  flutter:\n    sdk: flutter\n", "lib/main.dart": "void main() {}\n"})
    try:
        tg = client.get("/api/templates/flutter-clean/targets?project_id=app-flutter").json()["targets"]
        assert [(x["path"], x["detected"]) for x in tg] == [(".", {"package": "demo_app"})]  # recién creado: «dart»
        pv = client.post("/api/templates/flutter-clean/preview", json={"project_id": "app-flutter", "values": {"name": "wallet_history"}}).json()
        paths = {f["path"] for f in pv["files"]}
        assert "lib/features/wallet_history/di/wallet_history_injection.dart" in paths and len(paths) == 15
        assert not (d / "lib" / "features").exists()  # la vista previa no escribe
        out = client.post("/api/templates/flutter-clean/generate", json={"project_id": "app-flutter", "values": {"name": "wallet_history"}}).json()
        assert len(out["created"]) == 15 and out["skipped"] == []
        inj = (d / "lib/features/wallet_history/di/wallet_history_injection.dart").read_text()
        assert "package:demo_app/features/wallet_history/index.dart" in inj and "initWalletHistoryInjection(GetIt sl)" in inj
        assert out["next_steps"] == ["Registra `initWalletHistoryInjection(sl)` en `lib/di/injection.dart`."]
        (d / "lib/features/wallet_history/index.dart").write_text("// mío\n")
        again = client.post("/api/templates/flutter-clean/generate", json={"project_id": "app-flutter", "values": {"name": "wallet_history"}}).json()
        assert again["created"] == [] and len(again["skipped"]) == 15
        assert (d / "lib/features/wallet_history/index.dart").read_text() == "// mío\n"  # nunca se sobrescribe
        bad = client.post("/api/templates/flutter-clean/preview", json={"project_id": "app-flutter", "values": {"name": "../fuera"}})
        assert bad.status_code == 400 and "no es válido" in bad.json()["detail"]
        assert client.post("/api/templates/spring-boot-modulo/preview", json={"project_id": "app-flutter", "values": {"name": "x"}}).status_code == 400
    finally:
        client.delete("/api/projects/app-flutter")


def test_spring_module_in_a_backend_subfolder(client, tmp_path):
    d = _project(client, tmp_path, "mono", {
        "backend/pom.xml": "<project><parent><artifactId>spring-boot-starter-parent</artifactId></parent></project>\n",
        "backend/src/main/java/com/acme/app/App.java": "package com.acme.app;\n\n@SpringBootApplication\npublic class App {}\n",
        "frontend/package.json": '{"name": "web", "dependencies": {"react": "18"}}\n',
        "frontend/src/main.jsx": "export {}\n",
    })
    try:
        tg = client.get("/api/templates/spring-boot-modulo/targets?project_id=mono").json()["targets"]
        assert [(t["path"], t["detected"]) for t in tg] == [("backend", {"package": "com.acme.app"})]
        out = client.post("/api/templates/spring-boot-modulo/generate",
                          json={"project_id": "mono", "values": {"name": "deudas", "entity": "Deuda"}}).json()
        base = "backend/src/main/java/com/acme/app/deudas"
        assert f"{base}/api/DeudaController.java" in out["created"] and f"{base}/infraestructura/persistencia/DeudaRepository.java" in out["created"]
        assert "backend/src/test/java/com/acme/app/deudas/aplicacion/DeudaServiceTest.java" in out["created"]
        ctl = (d / base / "api/DeudaController.java").read_text()
        assert "package com.acme.app.deudas.api;" in ctl and '@RequestMapping("/api/v1/deudas")' in ctl and '@GetMapping("/{id}")' in ctl
        assert '@Table(name = "deudas")' in (d / base / "infraestructura/persistencia/Deuda.java").read_text()
        assert "{{" not in "".join(p.read_text() for p in (d / "backend").rglob("*.java"))
        assert client.post("/api/templates/no-existe/preview", json={"project_id": "mono"}).status_code == 404
    finally:
        client.delete("/api/projects/mono")
