"""Tests para las nuevas plantillas integradas multi-lenguaje (S2S-025.14)."""
from pathlib import Path

from app.shared import defaults
from app.modules.rules import module_templates
def test_new_builtin_templates_seed_and_render(monkeypatch, tmp_path):
    # Ensure defaults seed into the test ORCH_ROOT
    defaults.seed()
    ids = {t["id"] for t in module_templates.all_templates()}
    for expected in (
        "flutter-clean",
        "spring-boot-modulo",
        "react-vite-feature",
        "python-fastapi-module",
        "node-express-module",
        "go-clean-package",
    ):
        assert expected in ids

    # Verify rendering each of the 4 new templates into a temp target dir
    cases = [
        ("react-vite-feature", "user-profile", "src/features/user-profile/UserProfileView.jsx"),
        ("python-fastapi-module", "billing", "app/modules/billing/router.py"),
        ("node-express-module", "orders", "src/modules/orders/orders.routes.js"),
        ("go-clean-package", "payments", "internal/payments/handler.go"),
    ]
    for tid, name, expected_rel in cases:
        tdir = module_templates.TEMPLATES_DIR / tid / "files"
        assert tdir.is_dir()
        rendered_paths = [
            module_templates.render(p.relative_to(tdir).as_posix(), {"name": name})
            for p in tdir.rglob("*") if p.is_file()
        ]
        assert expected_rel in rendered_paths
        for p in tdir.rglob("*"):
            if p.is_file():
                out = module_templates.render(p.read_text(encoding="utf-8"), {"name": name})
                assert "{{" not in out
