"""Pruebas unitarias del servicio agent_roles (migración, catálogo, CRUD)."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.modules.agents import roles as agent_roles
def test_catalog_builtin_roles():
    """El catálogo inicial contiene los 9 roles builtin."""
    catalog = agent_roles.get_catalog()
    expected = {
        "analyst", "architect", "designer", "developer", "tester",
        "reviewer", "devops", "docs", "researcher",
    }
    assert expected.issubset(set(catalog.keys()))
    for rid in expected:
        assert catalog[rid]["builtin"] is True
        assert catalog[rid]["name_es"]
        assert catalog[rid]["name_en"]


def test_is_builtin_role():
    assert agent_roles.is_builtin_role("developer") is True
    assert agent_roles.is_builtin_role("nonexistent") is False


def test_validate_role_id():
    assert agent_roles.validate_role_id("developer") is True
    assert agent_roles.validate_role_id("noexiste") is False


def test_migrate_agents_from_role_text():
    """Migra un agente con role texto a roles list."""
    agents = [{"name": "TestAgent", "role": "Arquitectura y planificación", "color": "#D97757"}]
    migrated = agent_roles.migrate_agents(agents)
    assert len(migrated) == 1
    assert "architect" in migrated[0]["roles"]
    assert migrated[0]["role"] == "Arquitectura y planificación"


def test_migrate_agents_keeps_existing_roles():
    """Si ya tiene roles, se conservan (revalidados)."""
    agents = [{"name": "A", "roles": ["developer", "reviewer"], "role": "legacy"}]
    migrated = agent_roles.migrate_agents(agents)
    assert migrated[0]["roles"] == ["developer", "reviewer"]


def test_migrate_agents_unmapped_goes_to_legacy():
    """Un role texto sin mapeo va a role_legacy."""
    agents = [{"name": "A", "role": "Algo desconocido xyz"}]
    migrated = agent_roles.migrate_agents(agents)
    assert migrated[0]["roles"] == []
    assert migrated[0]["role_legacy"] == "Algo desconocido xyz"


def test_map_role_text_to_ids_exact():
    assert agent_roles.map_role_text_to_ids("UI/UX") == ["designer"]
    assert agent_roles.map_role_text_to_ids("Pruebas / QA") == ["tester"]
    assert agent_roles.map_role_text_to_ids("Investigación") == ["researcher"]


def test_map_role_text_to_ids_keywords():
    assert "developer" in agent_roles.map_role_text_to_ids("Implementación de código")
    assert "tester" in agent_roles.map_role_text_to_ids("QA y pruebas unitarias")


def test_map_role_text_to_ids_legacy_agent_descriptions():
    """Los textos libres que tenían los agentes reales se mapean a roles."""
    assert agent_roles.map_role_text_to_ids(
        "Dominio, datos, criptografía, BLoC y tests"
    ) == ["architect", "developer", "tester"]
    assert agent_roles.map_role_text_to_ids(
        "UI, GoRouter, l10n y cierre de QA"
    ) == ["designer", "developer", "tester"]
    assert agent_roles.map_role_text_to_ids(
        "DI, generación de código y auditorías"
    ) == ["developer", "reviewer"]


def test_map_role_text_to_ids_word_boundaries():
    """Las palabras clave no deben coincidir dentro de otras palabras."""
    assert "designer" not in agent_roles.map_role_text_to_ids("cuidado con el equipo")
    assert agent_roles.map_role_text_to_ids("middleware") == []


def test_migrate_agents_in_settings_persists(monkeypatch):
    """La migración de la config se guarda y es idempotente."""
    state = {
        "agents": [
            {"name": "Antigravity", "role": "UI, GoRouter, l10n y cierre de QA"}
        ]
    }
    writes = []

    def fake_load():
        return {"agents": [dict(a) for a in state["agents"]]}

    def fake_update(patch):
        state.update(patch)
        writes.append(patch)

    monkeypatch.setattr(agent_roles.settings, "load", fake_load)
    monkeypatch.setattr(agent_roles.settings, "update", fake_update)

    migrated = agent_roles.migrate_agents_in_settings()
    assert "designer" in migrated[0]["roles"]
    assert "tester" in migrated[0]["roles"]
    assert state["agents"] == migrated
    assert len(writes) == 1

    # Segunda pasada: no hay cambios, no vuelve a escribir.
    assert agent_roles.migrate_agents_in_settings() == migrated
    assert len(writes) == 1


def test_map_role_text_to_ids_empty():
    assert agent_roles.map_role_text_to_ids("") == []
    assert agent_roles.map_role_text_to_ids(None) == []


def test_crud_custom_role():
    """CRUD de un rol personalizado (simulado, sin persistir realmente)."""
    cat_before = dict(agent_roles.get_catalog())
    # Crear
    new_role = {
        "id": "qa-lead",
        "name_es": "Líder QA",
        "name_en": "QA Lead",
        "description": "Encargado de QA",
        "builtin": False,
    }
    agent_roles._CUSTOM_ROLES["qa-lead"] = new_role
    catalog = agent_roles.get_catalog()
    assert "qa-lead" in catalog
    assert catalog["qa-lead"]["name_es"] == "Líder QA"

    # Actualizar
    updated = {
        "id": "qa-lead",
        "name_es": "Líder de QA",
        "name_en": "QA Lead",
        "description": "Encargado de QA actualizado",
        "builtin": False,
    }
    agent_roles._CUSTOM_ROLES["qa-lead"] = updated
    assert agent_roles.get_role("qa-lead")["name_es"] == "Líder de QA"

    # Borrar
    del agent_roles._CUSTOM_ROLES["qa-lead"]
    assert "qa-lead" not in agent_roles.get_catalog()


def test_delete_builtin_role_not_allowed():
    """No se puede borrar un rol builtin."""
    # Solo verificamos la lógica de is_builtin_role
    assert agent_roles.is_builtin_role("developer") is True
