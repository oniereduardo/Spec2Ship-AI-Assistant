# Guía de Arquitectura Empresarial y Licenciamiento — Spec2Ship Project Assistant

> **Aviso de Licenciamiento:** El uso corporativo, multi-usuario, el despliegue en servidores centrales/VPC y cualquier acceso o ejecución de `ORCH_EDITION=enterprise`, `backend/app/enterprise/` o `frontend/src/enterprise/` requieren una **Licencia Comercial Vigente** emitida por el titular de los derechos de autor. Consulta [`LICENSE-COMMERCIAL.md`](../LICENSE-COMMERCIAL.md) y [`backend/app/enterprise/LICENSE`](../backend/app/enterprise/LICENSE).

---

> **Estado actual: VISTA PREVIA (no apta para varios clientes).** Los cimientos de Enterprise existen, pero **el aislamiento multi-tenant todavía no funciona**: el contexto del token no llega a los servicios, tareas, artefactos y buzón no filtran por `workspace_id`, y no hay validación OIDC del ID token. Por eso Enterprise **falla en cerrado**: `POST /api/enterprise/auth/session` responde 503 y las cabeceras `X-Orchestrator-Workspace/User/Role` se ignoran, salvo con `ORCH_ENTERPRISE_PREVIEW=1` (solo pruebas y demos). `GET /api/enterprise/status` lo indica con `maturity: "preview"` y `multi_tenant_isolation: false`. El plan para completarlo está en el artefacto `s2s-082_spec_propuesta-multi-tenant-enterprise.md`.

## 1. Visión General: Community vs. Enterprise

**Spec2Ship Project Assistant** comparte un núcleo modular sobre **PostgreSQL 16 + SQLAlchemy 2 + Alembic** y **FastAPI + React 18**, pero separa estrictamente la operación individual local (**Community Edition**) de la operación corporativa centralizada (**Enterprise Edition**) mediante la variable `ORCH_EDITION` (`community` por defecto | `enterprise`).

- En modo `community`, `app/main.py` **nunca importa ni monta** el paquete `backend/app/enterprise/` y `CommunityWorkspaceContextProvider` resuelve siempre `workspace_id='default'` y `user_id='default'` sin login.
- En modo `enterprise`, `register_enterprise(app)` inyecta `EnterpriseWorkspaceContextProvider` en `app/core/context.py` y monta los endpoints bajo `/api/enterprise/*`, respetando la frontera unidireccional estricta:

```text
backend/app/enterprise/  ──▶  backend/app/modules/  ──▶  backend/app/core/  ──▶  backend/app/db/
frontend/src/enterprise/ ──▶  frontend/src/core/edition.jsx (<EnterpriseOnly> / useEdition)
```

---

## 2. Arquitectura de Despliegue Centralizado vs. Clientes IDE Locales

En despliegues corporativos (`[Roadmap / Enterprise]` para infraestructura empaquetada Docker/Kubernetes y pasarela remota TLS), el plano de control vive en la red privada (VPC/Cloud) mientras los desarrolladores conservan sus IDEs y agentes en local:

```text
┌────────────────────────────────────────────────────────────────────────────┐
│                     VPC / Cloud Privada Corporativa                        │
│                 [Roadmap / Enterprise: Docker / Kubernetes]                │
│                                                                            │
│   ┌────────────────────────────────────────────────────────────────────┐   │
│   │  Spec2Ship Control Plane (FastAPI · ORCH_EDITION=enterprise)       │   │
│   │  • Auth/SSO & JWT (/api/enterprise/auth/*)                         │   │
│   │  • ContextBuilder & Grafo Relacional Cross-Project                 │   │
│   │  • Servidor MCP Federado Remoto sobre TLS/mTLS [Roadmap/Enterprise]│   │
│   │  • Ingesta automática vía Webhooks Git/OpenAPI [Roadmap/Enterprise]│   │
│   │  • Retención y Export/Import Multi-Tenant (/api/enterprise/*)      │   │
│   └───────────────────────────────┬────────────────────────────────────┘   │
│                                   │ SQLAlchemy 2 + Alembic                 │
│                                   ▼                                        │
│   ┌────────────────────────────────────────────────────────────────────┐   │
│   │  PostgreSQL 16 Centralizado                                        │   │
│   │  • Tablas particionadas lógicamente por workspace_id               │   │
│   │  • Row-Level Security (RLS) [Roadmap / Enterprise]                 │   │
│   │  • Extensiones opcionales evaluadas vía Gate: pgvector / AGE       │   │
│   │    [Roadmap / Enterprise]                                          │   │
│   └────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────▲───────────────────────────────▲──────────────────┘
                          │ HTTPS / SSE + JWT             │ MCP / CLI
                          │                               │
        ┌─────────────────┴───────────────┐   ┌───────────┴──────────────────┐
        │  Panel Web Mission Control      │   │  Estaciones de Desarrollo    │
        │  (Navegador · Red Neuronal 2D)  │   │  • Claude Code / Antigravity │
        │                                 │   │  • OpenCode / Cursor / IDE   │
        │                                 │   │  • Cliente CLI `orch`        │
        └─────────────────────────────────┘   └──────────────────────────────┘
```

### Estado real en el código vs. Hoja de Ruta (`[Roadmap / Enterprise]`)

| Área | Implementado actualmente en `backend/app/enterprise/` (cimientos) | Pendiente `[Roadmap / Enterprise]` |
| :--- | :--- | :--- |
| **Edición y capacidades** | `ORCH_EDITION=enterprise`, `EditionCapabilities` (`backend/app/core/edition.py`), `GET /api/enterprise/status` (`license_state: "unconfigured"`), `EditionProvider` y `<EnterpriseOnly>` en frontend. | Validador criptográfico de claves de licencia firmadas y panel de gestión de asientos. |
| **Autenticación y SSO** | Esquema de configuración OIDC/SAML (`GET/PUT /api/enterprise/auth/sso`) y verificación local JWT HS256 (`GET /api/enterprise/auth/me`). La emisión `POST /api/enterprise/auth/session` **no valida ningún ID token del IdP**, por eso está desactivada (503) salvo `ORCH_ENTERPRISE_PREVIEW=1`. | Flujo OIDC Authorization Code + PKCE contra el IdP corporativo (Okta, Entra ID, Keycloak, WSO2 IS) con verificación JWKS; workspace y rol tomados de la membresía, no del cliente. |
| **Aislamiento Multi-Tenant** | **Aún no funcional.** Existe la columna `workspace_id` en proyectos, tareas, nodos y aristas, y la usan `projects`, el grafo y los módulos Enterprise; pero `tasks`, `artifacts`, `agents` y el buzón no filtran por ella, y el contexto del JWT no se propaga a los servicios (siempre `default`). Retención y exportación toman el workspace del cuerpo de la petición. | Contexto por petición (`ContextVar`), filtros por `workspace_id` en toda la capa de datos, PostgreSQL Row-Level Security y panel multi-workspace. |
| **Federación y Extensiones PG16** | `GET /api/enterprise/federation/extensions-gate` (benchmark reproducible y matriz de adopción de `pgvector` y Apache AGE) y `POST /api/enterprise/federation/query` (consultas de solo lectura acotadas; `raw_cypher_allowed: false`). | Backend nativo Apache AGE para grafos profundos (> 4 saltos) e indexación vectorial HNSW nativa con `pgvector`. |
| **MCP y Webhooks** | Servidor MCP local (`/api/mcp`, 9 herramientas) y watcher local de Git `HEAD` + sincronización de API Managers/Swaggers. | Servidor MCP federado remoto sobre TLS/mTLS con identidad por usuario y webhooks automáticos Git push/PR para ingesta AST/OpenAPI. |
| **Operación, Retención y Portabilidad** | `GET/PUT /api/enterprise/retention/policy`, `POST /api/enterprise/retention/run` (con `dry_run`), `GET /api/enterprise/export` y `POST /api/enterprise/import` (determinista, idempotente y sin secretos). | Manifiestos oficiales Docker/Kubernetes/Helm para VPC, Audit Logs inmutables en UI y enforcement RBAC por permiso en middleware. |

---

## 3. Modelo de Seguridad

1. **Secretos estrictamente fuera de la base de datos:**
   - Las credenciales de integraciones (GitLab, GitHub, Jira, Basecamp, Linear, Bitbucket, Slack) y de API Managers/Swaggers (OAuth2, WSO2 IS, API Keys, Bearer, Basic) se almacenan en el almacén nativo del sistema operativo vía `keyring` (o, en entornos sin llavero con `ORCH_SECRETS=file`, en `$ORCH_ROOT/config.json` con permisos estrictos `0600`).
   - La clave de firma JWT en modo Enterprise se lee desde la variable de entorno `ORCH_JWT_SECRET` y nunca se persiste en PostgreSQL.
   - `export_workspace()` (`GET /api/enterprise/export`) marca `secrets_included: false`, excluye credenciales y omite la caché Markdown `meta.content` de los nodos del grafo.
2. **Aislamiento lógico por `workspace_id`:**
   - Las tablas principales (`projects`, `project_members`, `tasks`, `graph_nodes`, `graph_edges`) incorporan `workspace_id` indexado desde la migración inicial de Alembic (`0001_initial_enterprise_schema.py`).
   - **Limitación actual:** la columna existe, pero el filtrado aún no es completo ni el contexto autenticado llega a los servicios (ver aviso de vista previa al inicio).
   - Las consultas acotadas de federación (`/api/enterprise/federation/query`) rechazan sentencias Cypher/SQL de escritura (`MATCH (…) DELETE`, `DROP TABLE`, `INSERT INTO`…) sin bloquear búsquedas en lenguaje natural, y limitan profundidad (`1..3`) y resultados (`1..100`).
3. **Protección de transporte y acceso:**
   - En **Community Edition**, `LocalOnlyMiddleware` bloquea cualquier `Host` u `Origin` no loopback (`127.0.0.1`/`localhost`/`[::1]`) y exige `X-Orchestrator-Client` + token Bearer local o cookie `HttpOnly` de navegador emparejado para escrituras.
   - En **Enterprise Edition**, el despliegue detrás de proxy inverso TLS/mTLS con validación externa de tokens OIDC/SAML y RLS en PostgreSQL forma parte de `[Roadmap / Enterprise]`.

---

## 4. Roles Soportados y Metodologías

### Catálogo de roles (`MEMBER_ROLES` en `backend/app/core/config.py`)

Estos 7 roles se utilizan hoy para registrar miembros en proyectos (`project_members`), filtrar el contexto priorizado en `ContextBuilder` (`role`) y validar sesiones en `Enterprise Auth`; su enforcement de permisos de escritura vía middleware RBAC completo corresponde a `[Roadmap / Enterprise]`:

| Rol (`id`) | Enfoque principal en el Grafo de Memoria y Orquestación |
| :--- | :--- |
| `architect` | Visión cross-project, contratos `EXPOSES`/`CONSUMES`, dependencias, reglas obligatorias y decisiones de arquitectura. |
| `pm` | Alcance funcional, planes de tareas, criterios de aceptación, estimaciones y trazabilidad de entregas. |
| `backend_dev` | Servicios, esquemas de BD, contratos API expuestos (`EXPOSES`), API Managers y pruebas de integración. |
| `frontend_dev` | Componentes web, contratos consumidos (`CONSUMES`), DTOs/clientes HTTP y pruebas de interfaz. |
| `mobile_dev` | Apps móviles (p. ej. Flutter/iOS/Android), contratos consumidos, almacenamiento offline y flujos nativos. |
| `qa_engineer` | Criterios de aceptación (`CA-XX`), reportes QA de 5 secciones, detección de *breaking changes* y pruebas de regresión. |
| `devops` | Infraestructura, CI/CD, despliegues, variables de entorno, retención, respaldos y salud de servicios. |

### Metodologías configurables (`METHODOLOGY_CATALOG`)

Cada proyecto define su `methodology_key`:
- `spec_driven`: flujo Spec-Driven (`pending → planning → in_progress → testing → done`) con revisión de plan y artefactos `spec`, `cun`, `cus`, `qa`.
- `scrum`: orientado a sprints con revisión de plan y artefactos `spec`, `qa`.
- `kanban`: flujo continuo (`pending → in_progress → testing → done`) sin puerta previa de plan, con validación `qa`.
- `enterprise_hybrid`: flujo corporativo con contratos cross-project, revisión de plan y artefactos `spec`, `cun`, `cus`, `diag-seq`, `qa`.

---

## 5. Qué Incluye el Licenciamiento Comercial Enterprise

Una **Licencia Comercial Enterprise** emitida por el titular de los derechos de autor (ver [`LICENSE-COMMERCIAL.md`](../LICENSE-COMMERCIAL.md)) autoriza:

- Uso de **Spec2Ship Project Assistant** dentro de empresas, startups, consultoras u organizaciones con fines comerciales.
- Despliegue en infraestructura compartida, servidores internos, nubes privadas o entornos VPC.
- Activación y uso en producción de `ORCH_EDITION=enterprise` y de los módulos propietarios bajo `backend/app/enterprise/` y `frontend/src/enterprise/`.
- Acceso a futuras entregas del `[Roadmap / Enterprise]` según el plan contratado, junto con soporte técnico prioritario y acompañamiento de integración.

Para conocer los términos legales completos y los canales de contacto, consulta [`LICENSE-COMMERCIAL.md`](../LICENSE-COMMERCIAL.md) y [`backend/app/enterprise/LICENSE`](../backend/app/enterprise/LICENSE).
