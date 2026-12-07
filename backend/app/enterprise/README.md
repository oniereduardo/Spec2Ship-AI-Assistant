> Copyright (c) 2026 Onier Eduardo Dip Fajardo. All rights reserved. Commercial Enterprise License required. Ver [`LICENSE`](LICENSE) y [`LICENSE-COMMERCIAL.md`](../../../LICENSE-COMMERCIAL.md).

# Paquete `app/enterprise/` — Frontera de Edición Empresarial

Este paquete contiene las extensiones exclusivas de la edición **Enterprise** de Spec2Ship (multi-workspace, RBAC, SSO, licenciamiento, servidor MCP federado, webhooks y analítica multi-equipo).

## Regla Estricta de Dependencia Unidireccional

```text
app/enterprise/  ──▶  app/modules/  ──▶  app/core/  ──▶  app/db/
       ▲
       ✖  PROHIBIDO: ningún módulo de app/modules/ (Community) puede importar app/enterprise/
```

- `app/enterprise/` puede importar contratos, servicios y utilidades desde `app/modules/` y `app/core/`.
- Ningún archivo dentro de `app/modules/` puede importar directa ni indirectamente `app/enterprise/`.
- Toda integración con el núcleo se realiza mediante:
  1. **Montaje condicional en `app/main.py`:** `register_enterprise(app)` solo se invoca cuando `settings.is_enterprise()` (`ORCH_EDITION="enterprise"`) es `True`.
  2. **Inyección de dependencias en `app/core/context.py`:** `set_workspace_context_provider(...)` para reemplazar `CommunityWorkspaceContextProvider` por un resolutor autenticado en modo Enterprise.

## Submódulos

- `auth/`: SSO, RBAC y resolutor de `WorkspaceContext` multi-usuario.
- `licensing/`: validación de licencias y estado de edición (`/api/enterprise/status`).
- `federation/`: servidor MCP federado e ingesta por webhooks cross-project.
- `analytics/`: métricas agregadas y reportes multi-equipo.
